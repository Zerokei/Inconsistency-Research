"""Lower manually declared, single-path Q1 facts into graph primitives."""

from __future__ import annotations

from collections.abc import Sequence
from copy import deepcopy
from dataclasses import dataclass
from functools import partial

from .custody import check_release
from .graph import AuthorizationGraph, _fresh_id
from .schema import (
    And, Constraint, Eq, Flag, MoneyAction, MoneyEdge, Neq, NodeKind, PersonAuthKind,
    RejectionCode, ShieldKind, ShieldMode, asset_matches,
)
from .solver import AnalysisReport, _feasible, _initial_model, _Model, analyze_q1


@dataclass(frozen=True)
class _Terms:
    kind: ShieldKind
    principal: str
    assets: tuple[str, ...]
    caller: str | None
    recipient: str | None
    price_asset: str | None
    price_amount: str | None
    payee: str | None
    guard: tuple[Constraint, ...]
    source_ref: str | None
    rejection: RejectionCode | None


def _settlements(graph: AuthorizationGraph, target: MoneyEdge, terms: _Terms, possible):
    """Enumerate same-path settlements, retaining both relay legs in their proof."""
    edges = [e for e in graph.money_edges.values()
             if e.edge_id != target.edge_id and e.asset == terms.price_asset
             and e.action not in (MoneyAction.BURN, MoneyAction.MINT)]
    payee = terms.payee or terms.principal

    def priced(edge):
        return terms.price_amount is None or terms.price_amount in (edge.amount, edge.satisfies_price)

    paths = []
    for last in edges:
        recipient_check = Eq(last.dst, payee)
        if not possible(*last.guard, recipient_check):
            continue
        if graph.nodes[last.src].kind == NodeKind.CONTRACT:
            for first in edges:
                if (first.edge_id not in (last.edge_id, target.edge_id)
                        and first.dst == last.src and graph.nodes[first.src].kind != NodeKind.CONTRACT
                        and (priced(first) or priced(last))
                        and possible(*first.guard, *last.guard, recipient_check)):
                    paths.append((first.edge_id, last.edge_id))
        elif priced(last):
            paths.append((last.edge_id,))
    return paths


def _lower_terms(graph: AuthorizationGraph, initial: _Model, caller: str, key: str, terms: _Terms) -> None:
    signature = terms.kind == ShieldKind.A2_SIGNATURE
    mismatch = (RejectionCode.SIGNATURE_TERMS_UNMATCHED if signature
                else RejectionCode.COMMITMENT_TERMS_MISMATCH)

    def reject(code, reason, target=None, *, when=()):
        meta = {"evidence_id": key}
        if code == RejectionCode.COMMITMENT_EVIDENCE_INCOMPLETE:
            meta["status"] = "incomplete"
        graph.record_rejected_evidence(code, reason, subject=terms.principal,
                                       target_edge_id=target, source_ref=terms.source_ref,
                                       meta=meta, guard=(*terms.guard, *when))

    if terms.rejection:
        reject(terms.rejection, terms.rejection.value)
        return
    if graph.nodes[terms.principal].kind == NodeKind.CONTRACT:
        reject(mismatch, "Personal authorization requires a person as principal.")
        return

    matched_target = False
    for edge in graph.money_edges.values():
        if graph.execution_context and graph.execution_context["compiled_origins"]["items"][key]["target"] != edge.edge_id:
            continue
        if graph.nodes[edge.src].kind == NodeKind.CONTRACT:
            continue
        if not any(asset_matches(asset, edge.asset) for asset in terms.assets):
            continue
        base = (*graph.path_constraints, *edge.guard, *terms.guard, Eq(edge.src, terms.principal))

        def possible(*checks):
            return next(_feasible(initial, And(base + checks)), None) is not None

        if not possible():
            continue
        matched_target = True
        shield = partial(graph.add_edge_shield, edge.edge_id, kind=terms.kind,
                         principal=terms.principal, asset=edge.asset, guard=terms.guard,
                         evidence_id=key, source_ref=terms.source_ref)
        if terms.caller is not None:
            if possible(Eq(terms.caller, caller)):
                shield(mode=ShieldMode.A2_NAMED_CALLER, named_caller=terms.caller)
            if possible(Neq(terms.caller, caller)):
                reject(mismatch, "The caller can differ from the signed caller.", edge.edge_id,
                       when=(Eq(edge.src, terms.principal), Neq(terms.caller, caller)))
        custody = (not signature and terms.recipient is not None and terms.price_asset is None
                   and edge.action == MoneyAction.CUSTODY_DEDUCT and edge.asset.startswith("NFT("))
        if custody:
            if edge.asset not in terms.assets:
                reject(mismatch, "Custody release requires the exact committed item.", edge.edge_id)
            else:
                check = check_release(graph, initial, edge, terms.principal, terms.recipient,
                                      terms.guard, key, terms.source_ref)
                if check.deliveries:
                    graph._add_custody_shield(edge, terms, key, check.deliveries)
                else:
                    code = RejectionCode.COMMITMENT_EVIDENCE_INCOMPLETE if check.incomplete else mismatch
                    reject(code, check.reason, edge.edge_id)
        elif terms.recipient is not None:
            if possible(Eq(edge.dst, terms.recipient)):
                mode = ShieldMode.A2_FIXED_RECIPIENT if signature else ShieldMode.A3_FIXED_RECIPIENT
                shield(mode=mode, bound_recipient=terms.recipient)
            if possible(Neq(edge.dst, terms.recipient)):
                reject(mismatch, "The destination can differ from the bound recipient.", edge.edge_id,
                       when=(Eq(edge.src, terms.principal), Neq(edge.dst, terms.recipient)))
        if terms.price_asset is not None:
            paths = _settlements(graph, edge, terms, possible)
            if graph.execution_context:
                origin = graph.execution_context["compiled_origins"]["items"][key]
                paths = [path for path in paths if list(path) in origin["counter_edge_paths"]]
            if paths:
                mode = (ShieldMode.A2_CONSIDERATION_SWAP if signature
                        else ShieldMode.A3_CONSIDERATION_SWAP)
                shield(mode=mode, bound_payee=terms.payee or terms.principal, counter_edge_paths=paths)
            else:
                reject(mismatch, "No feasible payment path matches the price and payee.", edge.edge_id)
        if terms.caller is None and terms.recipient is None and terms.price_asset is None:
            reject(mismatch, "No caller, recipient or price was bound.", edge.edge_id)
    if not matched_target:
        reject(mismatch, "No feasible personal outflow matches the principal and asset.")


class Q1GraphBuilder:
    def __init__(self, name: str = "", *, caller: str = "U", contracts: Sequence[str] = ("S",),
                 users: Sequence[str] = (), caller_code_domain: str = "either"):
        self.caller_code_domain = caller_code_domain
        self.use_proofs = {}
        self.verified_use_ids = frozenset()
        self.execution_context = None
        self.custody_receipts = {}
        self.name = name
        self.caller = caller
        self._nodes = {}
        self._parties: set[str] = set()
        self._constraints: list[Constraint] = []
        self._money = {}
        self._auth = {}
        self._permits = []
        self._terms: dict[str, _Terms] = {}
        self._node(caller, NodeKind.CALLER, "caller")
        for node in contracts:
            self.contract(node)
        for node in users:
            self.user(node)

    def _node(self, node_id, kind, role_hint):
        if not isinstance(node_id, str) or not node_id:
            raise ValueError("A party must have a nonempty string ID")
        old_kind, old_hint = self._nodes.get(node_id, (kind, None))
        if old_kind != kind and not (old_kind == NodeKind.CALLER and kind == NodeKind.USER):
            raise ValueError(f"Incompatible node kinds for {node_id}: {old_kind.value}, {kind.value}")
        self._nodes[node_id] = (old_kind, role_hint if role_hint is not None else old_hint)
        return self

    def user(self, node_id, *, role_hint=None):
        return self._node(node_id, NodeKind.USER, role_hint)

    def contract(self, node_id, *, role_hint=None):
        return self._node(node_id, NodeKind.CONTRACT, role_hint)

    def add_path_constraint(self, c):
        self._constraints.append(c)
        return self

    def require_eq(self, lhs, rhs):
        return self.add_path_constraint(Eq(lhs, rhs))

    def require_neq(self, lhs, rhs):
        return self.add_path_constraint(Neq(lhs, rhs))

    def require_flag(self, name, expected=True):
        return self.add_path_constraint(Flag(name, expected))

    def _flow(self, src, dst, action, asset, amount, guard, satisfies_price, source_ref, edge_id):
        key = _fresh_id("m", self._money, edge_id)
        self._parties.update((src, dst))
        self._money[key] = partial(AuthorizationGraph.add_money_edge, src=src, dst=dst, action=action,
                                   asset=asset, amount=amount, guard=tuple(guard), edge_id=key,
                                   satisfies_price=satisfies_price, source_ref=source_ref)
        return key

    def add_balance_deduct(self, account, *, dst="S", asset="LEDGER", amount="pos", guard=(),
                           satisfies_price=None, source_ref=None, edge_id=None):
        self.contract(dst)
        return self._flow(account, dst, MoneyAction.BALANCE_DEDUCT, asset, amount, guard,
                          satisfies_price, source_ref, edge_id)

    def add_burn(self, account, *, dst="S", asset="TOKEN", amount="pos", guard=(), satisfies_price=None,
                 source_ref=None, edge_id=None):
        self.contract(dst)
        return self._flow(account, dst, MoneyAction.BURN, asset, amount, guard,
                          satisfies_price, source_ref, edge_id)

    def add_custody_deduct(self, account, *, dst="S", asset="CUSTODY", amount="pos", guard=(),
                           satisfies_price=None, source_ref=None, edge_id=None):
        self.contract(dst)
        return self._flow(account, dst, MoneyAction.CUSTODY_DEDUCT, asset, amount, guard,
                          satisfies_price, source_ref, edge_id)

    def add_transfer_from(self, src, dst, *, asset="ERC20", amount="pos", guard=(),
                          satisfies_price=None, source_ref=None, edge_id=None):
        return self._flow(src, dst, MoneyAction.TRANSFER_FROM, asset, amount, guard,
                          satisfies_price, source_ref, edge_id)

    def add_nft_transfer_from(self, src, dst, *, collection="NFT", token_id="id", guard=(),
                              source_ref=None, edge_id=None):
        return self._flow(src, dst, MoneyAction.NFT_TRANSFER_FROM, f"NFT({collection}, {token_id})",
                          "1", guard, None, source_ref, edge_id)

    def add_eth_payable_in(self, *, src=None, amount="msg.value", dst="S", guard=(), satisfies_price=None,
                           source_ref=None, edge_id=None):
        self.contract(dst)
        return self._flow(self.caller if src is None else src, dst, MoneyAction.ETH_PAYABLE_IN, "ETH", amount, guard,
                          satisfies_price, source_ref, edge_id)

    def add_contract_transfer(self, dst, *, src="S", asset="ERC20", amount="pos", guard=(),
                              satisfies_price=None, source_ref=None, edge_id=None):
        self.contract(src)
        return self._flow(src, dst, MoneyAction.CONTRACT_TRANSFER, asset, amount, guard,
                          satisfies_price, source_ref, edge_id)

    def add_contract_eth_send(self, dst, *, src="S", amount="pos", guard=(), satisfies_price=None,
                              source_ref=None, edge_id=None):
        self.contract(src)
        return self._flow(src, dst, MoneyAction.CONTRACT_ETH_SEND, "ETH", amount, guard,
                          satisfies_price, source_ref, edge_id)

    def add_mint(self, dst, *, src="S", asset="TOKEN", amount="pos", guard=(),
                 source_ref=None, edge_id=None):
        self.contract(src)
        return self._flow(src, dst, MoneyAction.MINT, asset, amount, guard, None, source_ref, edge_id)

    def add_balance_credit(self, dst, *, src="S", asset="LEDGER", amount="pos", guard=(),
                           satisfies_price=None, source_ref=None, edge_id=None):
        self.contract(src)
        return self._flow(src, dst, MoneyAction.BALANCE_CREDIT, asset, amount, guard,
                          satisfies_price, source_ref, edge_id)

    def _approval(self, owner, grantee, kind, asset, amount, enforced, consumed, guard, source_ref,
                  edge_id):
        key = _fresh_id("a", self._auth, edge_id)
        self._parties.update((owner, grantee))
        self._auth[key] = partial(AuthorizationGraph.add_auth_edge, grantee=grantee, owner=owner,
                                  auth_kind=kind, asset=asset, amount=amount, enforced=enforced,
                                  consumed=consumed, guard=tuple(guard), source_ref=source_ref,
                                  edge_id=key)
        return key

    def add_delegation(self, owner, grantee, *, scope, use_proof, amount=None, guard=(),
                       source_ref=None, edge_id=None):
        key = _fresh_id("a", self._auth, edge_id)
        self._parties.update((owner, grantee))
        self._auth[key] = partial(AuthorizationGraph._add_delegation, owner=owner, grantee=grantee,
                                  scope=scope, use_proof=use_proof, amount=amount, guard=tuple(guard),
                                  source_ref=source_ref, edge_id=key)
        return key

    def add_allowance_spend(self, owner, spender, *, asset="ERC20", amount="pos", enforced=True,
                            consumed=True, guard=(), source_ref=None, edge_id=None):
        return self._approval(owner, spender, PersonAuthKind.ERC20_ALLOWANCE, asset, amount,
                              enforced, consumed, guard, source_ref, edge_id)

    def add_nft_approval(self, owner, operator, *, collection="NFT", token_id=None, is_for_all=False,
                         enforced=True, guard=(), source_ref=None, edge_id=None):
        if not isinstance(is_for_all, bool):
            raise ValueError("is_for_all must be boolean")
        if is_for_all:
            kind, asset = PersonAuthKind.NFT_OPERATOR_APPROVAL, f"NFT_ALL({collection})"
        else:
            if token_id is None:
                raise ValueError("single NFT approval requires a token_id")
            kind, asset = PersonAuthKind.NFT_SINGLE_APPROVAL, f"NFT({collection}, {token_id})"
        return self._approval(owner, operator, kind, asset, None, enforced, True, guard,
                              source_ref, edge_id)

    def add_external_permit(self, owner, spender="S", *, asset="ERC20", amount="pos", guard=(),
                            source_ref=None):
        self._parties.update((owner, spender))
        self._permits.append(partial(AuthorizationGraph.record_rejected_evidence,
                                     code=RejectionCode.HARD_RED_LINE_EXTERNAL_PERMIT,
                                     message="External permit does not authorize the caller.",
                                     subject=owner, source_ref=source_ref, guard=tuple(guard),
                                     meta={"spender": spender, "asset": asset, "amount": amount}))
        return self

    def _evidence(self, evidence_id, terms):
        key = _fresh_id("e", self._terms, evidence_id)
        self._terms[key] = terms
        self._parties.update(p for p in (terms.principal, terms.caller, terms.recipient, terms.payee)
                             if p is not None)
        return key

    def add_signature(
        self, signer: str, *, enforced: bool = True, min_valid_signers: int = 1,
        non_zero_signer: bool = True, signed_assets: Sequence[str] = (), signed_caller: str | None = None,
        signed_recipient: str | None = None, signed_price_asset: str | None = None,
        signed_price_amount: str | None = None, signed_payee: str | None = None,
        guard: Sequence[Constraint] = (), source_ref: str | None = None, evidence_id: str | None = None,
    ) -> str:
        rejection = None
        if type(min_valid_signers) is not int:
            raise ValueError("min_valid_signers must be an integer")
        if isinstance(signed_assets, str):
            raise ValueError("signed_assets must be a sequence of asset names")
        if enforced is not True:
            rejection = RejectionCode.UNENFORCED_CHECK
        elif min_valid_signers < 1:
            rejection = RejectionCode.SIGNATURE_BYPASSABLE_ZERO_SIGNERS
        elif non_zero_signer is not True:
            rejection = RejectionCode.ZERO_SIGNER_ALLOWED
        return self._evidence(evidence_id, _Terms(
            ShieldKind.A2_SIGNATURE, signer, tuple(signed_assets), signed_caller, signed_recipient,
            signed_price_asset, signed_price_amount, signed_payee, tuple(guard), source_ref, rejection,
        ))

    def add_onchain_commitment(
        self, creator: str, *, creator_authentic: bool = True, active_checked: bool = True,
        committed_assets: Sequence[str] = (), committed_recipient: str | None = None,
        committed_price_asset: str | None = None, committed_price_amount: str | None = None,
        committed_payee: str | None = None, guard: Sequence[Constraint] = (),
        source_ref: str | None = None, evidence_id: str | None = None,
    ) -> str:
        rejection = None
        if isinstance(committed_assets, str):
            raise ValueError("committed_assets must be a sequence of asset names")
        if creator_authentic is not True:
            rejection = RejectionCode.COMMITMENT_UNAUTHENTIC
        elif active_checked is not True:
            rejection = RejectionCode.COMMITMENT_INACTIVE
        return self._evidence(evidence_id, _Terms(
            ShieldKind.A3_ONCHAIN_COMMITMENT, creator, tuple(committed_assets), None,
            committed_recipient, committed_price_asset, committed_price_amount, committed_payee,
            tuple(guard), source_ref, rejection,
        ))

    def build(self) -> AuthorizationGraph:
        graph = AuthorizationGraph(caller_code_domain=self.caller_code_domain)
        if not isinstance(self.use_proofs, dict):
            raise ValueError("use_proofs must be a receipt map")
        graph.use_proofs = deepcopy(self.use_proofs)
        graph.verified_use_ids = frozenset(self.verified_use_ids)
        graph.execution_context = self.execution_context
        graph._load_custody_receipts(self.custody_receipts)
        add_node = {NodeKind.CALLER: graph.add_caller_node, NodeKind.CONTRACT: graph.add_contract_node,
                    NodeKind.USER: graph.add_user_node}
        for node_id, (kind, hint) in self._nodes.items():
            add_node[kind](node_id, role_hint=hint)
        for party in sorted(self._parties.difference(self._nodes)):
            graph.add_user_node(party)
        for condition in self._constraints:
            graph.add_path_constraint(condition)
        for lower in (*self._money.values(), *self._auth.values(), *self._permits):
            lower(graph)
        initial = _initial_model(graph)
        for key, terms in self._terms.items():
            _lower_terms(graph, initial, self.caller, key, terms)
        errors = graph.validate()
        if errors:
            raise ValueError(", ".join(errors))
        return graph

    def analyze(self) -> tuple[AuthorizationGraph, AnalysisReport]:
        graph = self.build()
        return graph, analyze_q1(graph)
