"""Graph construction primitives. A rejected fact never becomes authority."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from .use_receipt import inspect_use, ReceiptError
from .schema import (
    And, AuthEdge, Constraint, EdgeShield, Eq, Flag, MoneyAction, MoneyEdge, Neq,
    Node, NodeKind, Not, Or, PersonAuthKind, RejectedEvidence, RejectionCode,
    CustodyReleaseShield, ShieldKind, ShieldMode, _json_value, valid_auth_scope,
)


def _fresh_id(prefix: str, existing: dict, requested: str | None) -> str:
    if requested is not None:
        if not isinstance(requested, str) or not requested or requested in existing:
            raise ValueError(f"Empty or duplicate ID: {requested!r}")
        return requested
    number = len(existing) + 1
    while f"{prefix}{number}" in existing:
        number += 1
    return f"{prefix}{number}"


def _constraint_ok(c: Constraint) -> bool:
    match c:
        case Eq(str(), str()) | Neq(str(), str()) | Flag(str(), bool()):
            return True
        case And(tuple(children)) | Or(tuple(children)):
            return all(_constraint_ok(child) for child in children)
        case Not(child):
            return _constraint_ok(child)
        case _:
            return False


class AuthorizationGraph:
    def __init__(self, *, caller_code_domain="no_code") -> None:
        if caller_code_domain not in ("either", "code", "no_code"):
            raise ValueError("Invalid caller_code_domain")
        self.caller_code_domain = caller_code_domain
        self.execution_context: dict | None = None
        self.use_proofs = {}
        self.verified_use_ids = frozenset()
        self.custody_receipts: dict[str, dict[str, str]] = {}
        self.nodes: dict[str, Node] = {}
        self.path_constraints: list[Constraint] = []
        self.money_edges: dict[str, MoneyEdge] = {}
        self.auth_edges: dict[str, AuthEdge] = {}
        self.edge_shields: dict[str, EdgeShield] = {}
        self.rejected_evidence: list[RejectedEvidence] = []

    def _load_custody_receipts(self, receipts):
        roles = {"public_trigger", "erc721_custody_debit", "erc721_delivery"}
        if not isinstance(receipts, dict):
            raise ValueError("custody_receipts must be a fact-ID map")
        for key, row in receipts.items():
            if (not isinstance(key, str) or not key or not isinstance(row, dict)
                    or set(row) != {"role", "source_ref", "occurrence"}
                    or not all(isinstance(v, str) and v.strip() for v in row.values())
                    or row["role"] not in roles):
                raise ValueError("Invalid scoped custody receipt")
        self.custody_receipts = {key: dict(row) for key, row in receipts.items()}

    def _add_custody_shield(self, debit, terms, evidence_id, deliveries):
        mode = ShieldMode.A3_CUSTODY_RELEASE
        scoped = f"{evidence_id}.{debit.edge_id}.{mode.value}" if self.execution_context else None
        key = _fresh_id("s", self.edge_shields, scoped)
        self.edge_shields[key] = CustodyReleaseShield(
            key, debit.edge_id, terms.kind, mode, terms.principal, debit.asset,
            bound_recipient=terms.recipient, guard=terms.guard, source_ref=terms.source_ref,
            evidence_id=evidence_id, delivery_edges=deliveries,
        )

    def _node(self, node_id: str, kind: NodeKind, role_hint: str | None,
              meta: dict | None) -> Node:
        _fresh_id("n", self.nodes, node_id)
        if kind == NodeKind.CALLER and any(n.kind == kind for n in self.nodes.values()):
            raise ValueError("Caller already exists")
        node = Node(node_id, kind, role_hint, dict(meta or {}))
        self.nodes[node_id] = node
        return node

    def add_caller_node(self, node_id: str = "U", *, role_hint: str | None = "caller",
                        meta: dict | None = None) -> Node:
        return self._node(node_id, NodeKind.CALLER, role_hint, meta)

    def add_user_node(self, node_id: str, *, role_hint: str | None = None,
                      meta: dict | None = None) -> Node:
        return self._node(node_id, NodeKind.USER, role_hint, meta)

    def add_contract_node(self, node_id: str = "S", *, role_hint: str | None = "contract",
                          meta: dict | None = None) -> Node:
        return self._node(node_id, NodeKind.CONTRACT, role_hint, meta)

    def add_path_constraint(self, constraint: Constraint) -> None:
        if not _constraint_ok(constraint):
            raise ValueError(f"Invalid constraint: {constraint!r}")
        self.path_constraints.append(constraint)

    def require_eq(self, lhs: str, rhs: str) -> None:
        self.add_path_constraint(Eq(lhs, rhs))

    def require_neq(self, lhs: str, rhs: str) -> None:
        self.add_path_constraint(Neq(lhs, rhs))

    def require_flag(self, name: str, expected: bool = True) -> None:
        self.add_path_constraint(Flag(name, expected))

    def add_money_edge(self, src: str, dst: str, *, asset: str, amount: str = "pos",
                       action: MoneyAction = MoneyAction.TRANSFER_FROM,
                       guard: Sequence[Constraint] = (), satisfies_price: str | None = None,
                       source_ref: str | None = None, edge_id: str | None = None,
                       meta: dict | None = None) -> str | None:
        if amount in ("0", 0):
            self.record_rejected_evidence(RejectionCode.ZERO_AMOUNT_IGNORED,
                                          "Zero amount has no Q1 effect.", subject=src,
                                          target_edge_id=edge_id, source_ref=source_ref, meta=meta, guard=guard)
            return None
        key = _fresh_id("m", self.money_edges, edge_id)
        self.money_edges[key] = MoneyEdge(key, src, dst, asset, amount, action, tuple(guard),
                                          satisfies_price, source_ref, dict(meta or {}))
        return key

    def add_auth_edge(self, grantee: str, owner: str, *, auth_kind: PersonAuthKind,
                      asset: str, amount: str | None = None, enforced: bool = True,
                      consumed: bool = True, guard: Sequence[Constraint] = (),
                      source_ref: str | None = None, edge_id: str | None = None,
                      meta: dict | None = None) -> str | None:
        if auth_kind == PersonAuthKind.DELEGATION:
            raise ValueError("use add_delegation with a bound receipt")
        if owner not in self.nodes or self.nodes[owner].kind == NodeKind.CONTRACT:
            raise ValueError(f"Authorization owner must be a registered person: {owner}")
        if grantee not in self.nodes:
            raise ValueError(f"Unknown grantee: {grantee}")
        if self.nodes[grantee].kind == NodeKind.CONTRACT:
            code = RejectionCode.HARD_RED_LINE_CONTRACT_SPENDER
            message = "Contract allowance does not authorize the caller."
        elif not enforced:
            code = RejectionCode.UNENFORCED_CHECK
            message = "An unenforced check cannot authorize the debit."
        elif auth_kind == PersonAuthKind.ERC20_ALLOWANCE and not consumed:
            code = RejectionCode.ALLOWANCE_NOT_CONSUMED
            message = "ERC20 allowance was not consumed."
        else:
            key = _fresh_id("a", self.auth_edges, edge_id)
            self.auth_edges[key] = AuthEdge(key, grantee, owner, auth_kind, asset, amount,
                                            enforced, consumed, tuple(guard), source_ref,
                                            dict(meta or {}))
            return key
        details = {**(meta or {}), "grantee": grantee, "asset": asset}
        self.record_rejected_evidence(code, message, subject=owner, source_ref=source_ref,
                                      meta=details, guard=guard)
        return None

    def _delegation_mode(self, auth):
        meta = auth.meta
        receipt = self.use_proofs.get(meta["use_proof"])
        if not isinstance(receipt, dict) or not isinstance(receipt.get("use"), dict):
            raise ReceiptError("missing use receipt")
        target = receipt["use"].get("target")
        debit = self.money_edges.get(target) if isinstance(target, str) else None
        if debit is None or debit.src != auth.owner or target != meta["target"]:
            raise ReceiptError("missing debit from the grant owner")
        prefix = ""
        if self.execution_context:
            origins = self.execution_context["compiled_origins"]["items"]
            origin = origins[auth.edge_id]
            prefix = origin["frame"] + "."
            if origin["target"] != target or origin["frame"] != origins[target]["frame"]:
                raise ReceiptError("different frame or debit")
            frame = next(f for f in self.execution_context["frames"] if f["id"] == origin["frame"])
            if receipt["use"].get("operation_ref") != frame["source_ref"]:
                raise ReceiptError("different operation occurrence")
            scope = meta["scope"].partition("(")[2].split(",")[0].rstrip(")")
            if frame["storage"] != scope:
                raise ReceiptError("grant belongs to a different storage frame")
        mode = inspect_use(receipt, owner=auth.owner, grantee=auth.grantee, scope=meta["scope"],
                           amount=auth.amount, target=target, asset=debit.asset,
                           action=debit.action.value, debit_amount=debit.amount,
                           debit_ref=debit.source_ref, check_ref=auth.source_ref,
                           guard_flags={c.name.removeprefix(prefix) for c in auth.guard
                                        if isinstance(c, Flag) and c.expected})
        if auth.asset != debit.asset:
            raise ReceiptError("target resource has changed")
        if receipt["grant"]["form"] in ("item", "collection"):
            instance = meta["scope"].partition("(")[2].split(",")[0].rstrip(")")
            token = receipt["item"]["item"]
            for earlier in self.money_edges.values():
                if earlier.edge_id == target:
                    break
                if earlier.asset == f"NFT({instance}, {token})" and earlier.action in (
                        MoneyAction.NFT_TRANSFER_FROM, MoneyAction.BURN):
                    raise ReceiptError("ownership changed before this use; split the state history")
        if meta["use_proof"] not in self.verified_use_ids:
            raise ReceiptError("no independently confirmed use receipt for this path")
        return mode

    def _add_delegation(self, *, owner, grantee, scope, use_proof, amount, guard, source_ref, edge_id):
        if not isinstance(use_proof, str) or not isinstance(scope, str) or "*" in scope:
            raise ValueError("delegation needs a receipt ID and a concrete scope")
        if self.nodes[owner].kind == NodeKind.CONTRACT:
            raise ValueError("delegation requires a personal principal")
        receipt = self.use_proofs.get(use_proof)
        use = receipt.get("use") if isinstance(receipt, dict) else None
        target = use.get("target") if isinstance(use, dict) else None
        debit = self.money_edges.get(target) if isinstance(target, str) else None
        meta = dict(scope=scope, use_proof=use_proof, target=target)
        auth = AuthEdge(edge_id, grantee, owner, PersonAuthKind.DELEGATION,
                        debit.asset if debit else scope, amount, guard=guard, source_ref=source_ref, meta=meta)
        if self.nodes[grantee].kind == NodeKind.CONTRACT:
            code, reason = RejectionCode.HARD_RED_LINE_CONTRACT_SPENDER, "Intermediary holds the grant."
        else:
            try:
                meta["mode"] = self._delegation_mode(auth)
            except ReceiptError as exc:
                code = {"unchecked": RejectionCode.UNENFORCED_CHECK,
                        "unconsumed": RejectionCode.ALLOWANCE_NOT_CONSUMED}.get(
                            exc.issue, RejectionCode.DELEGATION_PROOF_INVALID)
                reason = str(exc)
            else:
                self.auth_edges[edge_id] = replace(auth, consumed=meta["mode"] == "finite")
                return
        if self.execution_context:
            target = self.execution_context["compiled_origins"]["items"][edge_id]["target"]
        self.record_rejected_evidence(code, reason, subject=owner, target_edge_id=target,
                                      guard=guard, source_ref=source_ref, meta=meta)

    def add_edge_shield(self, target_edge_id: str, *, kind: ShieldKind, mode: ShieldMode,
                        principal: str, asset: str, named_caller: str | None = None,
                        bound_recipient: str | None = None, bound_payee: str | None = None,
                        counter_edge_paths: Sequence[Sequence[str]] = (),
                        guard: Sequence[Constraint] = (), evidence_id: str = "", reason: str = "",
                        source_ref: str | None = None, shield_id: str | None = None) -> str:
        paths = tuple(tuple(path) for path in counter_edge_paths)
        for ref in (target_edge_id, *(edge for path in paths for edge in path)):
            if ref not in self.money_edges:
                raise ValueError(f"Unknown money edge: {ref}")
        if self.execution_context and shield_id is None:
            shield_id = f"{evidence_id}.{target_edge_id}.{mode.value}"
        key = _fresh_id("s", self.edge_shields, shield_id)
        shield = EdgeShield(key, target_edge_id, kind, mode, principal, asset, named_caller,
                            bound_recipient, bound_payee, paths, tuple(guard), evidence_id,
                            reason, source_ref)
        errors = self._shield_errors(shield)
        if errors:
            raise ValueError(", ".join(errors))
        self.edge_shields[key] = shield
        return key

    def record_rejected_evidence(self, code: RejectionCode, message: str, *,
                                 subject: str | None = None, target_edge_id: str | None = None,
                                 source_ref: str | None = None, meta: dict | None = None,
                                 guard: Sequence[Constraint] = ()) -> str:
        key = f"r{len(self.rejected_evidence) + 1}"
        self.rejected_evidence.append(RejectedEvidence(key, code, subject, target_edge_id,
                                                      message, source_ref, dict(meta or {}), tuple(guard)))
        return key

    def _shield_errors(self, shield: EdgeShield) -> list[str]:
        errors = []
        if not isinstance(shield.kind, ShieldKind) or not isinstance(shield.mode, ShieldMode):
            errors.append(f"{shield.shield_id}: invalid shield kind or mode")
        elif shield.kind.name[:2] != shield.mode.name[:2]:
            errors.append(f"{shield.shield_id}: incompatible shield kind and mode")
        bindings = (shield.principal, shield.named_caller, shield.bound_recipient, shield.bound_payee)
        if any(v is not None and v not in self.nodes for v in bindings):
            errors.append(f"{shield.shield_id}: unknown shield party")
        refs = (shield.target_edge_id, *(e for p in shield.counter_edge_paths for e in p))
        if any(ref not in self.money_edges for ref in refs):
            errors.append(f"{shield.shield_id}: unknown money edge")
        if isinstance(shield, CustodyReleaseShield) or shield.mode == ShieldMode.A3_CUSTODY_RELEASE:
            if not isinstance(shield, CustodyReleaseShield) or not shield.bound_recipient:
                errors.append("Custody release requires a recipient and verified delivery edges")
            elif shield.mode != ShieldMode.A3_CUSTODY_RELEASE:
                errors.append("Invalid mode for custody release")
            elif not errors:
                from .custody import check_release
                from .solver import _initial_model
                debit = self.money_edges[shield.target_edge_id]
                check = check_release(self, _initial_model(self), debit, shield.principal,
                                      shield.bound_recipient, shield.guard, shield.evidence_id, shield.source_ref)
                if not check.deliveries or shield.delivery_edges != check.deliveries or shield.asset != debit.asset:
                    errors.append(f"{shield.shield_id}: invalid custody release proof")
        return errors

    def validate(self) -> list[str]:
        errors = []
        if sum(n.kind == NodeKind.CALLER for n in self.nodes.values()) != 1:
            errors.append("Graph needs exactly one CALLER")
        for key, node in self.nodes.items():
            if key != node.node_id or not isinstance(node.kind, NodeKind):
                errors.append(f"{key}: invalid node")
        if self.execution_context is not None:
            origins = self.execution_context.get("compiled_origins", {})
            items = origins.get("items", {})
            if len(origins.get("constraints", ())) != len(self.path_constraints):
                errors.append("context constraint origins out of sync")
            for key in (*self.money_edges, *self.auth_edges):
                if key not in items:
                    errors.append(f"missing origin for {key}")
            for key in self.auth_edges:
                if not items.get(key, {}).get("target"):
                    errors.append(f"missing authorization target for {key}")
            for shield in self.edge_shields.values():
                origin = items.get(shield.evidence_id, {})
                if origin.get("target") != shield.target_edge_id or not origin.get("domain"):
                    errors.append(f"shield scope mismatch: {shield.shield_id}")
        guards = list(self.path_constraints)
        for key, money in self.money_edges.items():
            if key != money.edge_id or money.src not in self.nodes or money.dst not in self.nodes:
                errors.append(f"{key}: invalid money edge ID or endpoint")
            if not isinstance(money.action, MoneyAction) or money.amount in ("0", 0):
                errors.append(f"{key}: invalid action or zero amount")
            guards.extend(money.guard)
        finite_uses = {}
        for key, auth in self.auth_edges.items():
            parties = (auth.owner, auth.grantee)
            if key != auth.edge_id or any(p not in self.nodes or self.nodes[p].kind == NodeKind.CONTRACT
                                          for p in parties):
                errors.append(f"{key}: invalid authorization ID or party")
            if (not isinstance(auth.auth_kind, PersonAuthKind) or auth.enforced is not True
                    or (auth.auth_kind == PersonAuthKind.ERC20_ALLOWANCE and auth.consumed is not True)):
                errors.append(f"{key}: ineffective authorization")
            if not valid_auth_scope(auth.auth_kind, auth.asset):
                errors.append(f"{key}: invalid asset scope for authorization")
            if auth.auth_kind == PersonAuthKind.DELEGATION:
                try:
                    mode = self._delegation_mode(auth)
                    if mode != auth.meta.get("mode") or auth.consumed != (mode == "finite"):
                        errors.append(f"{key}: inconsistent receipt mode")
                    if mode == "finite":
                        grant = self.use_proofs[auth.meta["use_proof"]]["grant"]
                        cell = (grant["cell"], grant["owner"], grant["grantee"], grant["version"])
                        if finite_uses.setdefault(cell, auth.meta["target"]) != auth.meta["target"]:
                            errors.append(f"{key}: subtraction version already used by another debit")
                except (ReceiptError, KeyError, TypeError) as exc:
                    errors.append(f"{key}: invalid delegation receipt: {exc}")
            guards.extend(auth.guard)
        for key, shield in self.edge_shields.items():
            if key != shield.shield_id:
                errors.append(f"{key}: invalid shield ID")
            errors.extend(self._shield_errors(shield))
            guards.extend(shield.guard)
        for item in self.rejected_evidence:
            guards.extend(item.guard)
        if not all(_constraint_ok(c) for c in guards):
            errors.append("Invalid path or guard constraint")
        return errors

    def to_dict(self) -> dict[str, Any]:
        context = {}
        if self.use_proofs:
            context["use_proofs"] = _json_value(self.use_proofs)
        if self.caller_code_domain != "no_code":
            context["caller_code_domain"] = self.caller_code_domain
        if self.custody_receipts:
            context["custody_receipts"] = _json_value(self.custody_receipts)
        if self.execution_context:
            compiled = _json_value(self.execution_context)
            origins = compiled["compiled_origins"]
            origins["shields"] = {key: origins["items"][shield.evidence_id]
                                  for key, shield in self.edge_shields.items()}
            context["execution_context"] = compiled
        return {
            **context,
            "nodes": _json_value(list(self.nodes.values())),
            "path_constraints": _json_value(self.path_constraints),
            "money_edges": _json_value(list(self.money_edges.values())),
            "auth_edges": _json_value(list(self.auth_edges.values())),
            "edge_shields": _json_value(list(self.edge_shields.values())),
            "rejected_evidence": _json_value(self.rejected_evidence),
        }
