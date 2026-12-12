"""Verify same-occurrence, single ERC-721 delivery on a declared committed path."""

from dataclasses import dataclass

from .schema import And, Eq, MoneyAction, Neq, NodeKind, Not, Or, PersonAuthKind, valid_auth_scope


@dataclass(frozen=True)
class ReleaseCheck:
    deliveries: tuple[str, ...] = ()
    reason: str = ""
    incomplete: bool = False


def check_release(graph, model, debit, principal, recipient, guard, evidence_id, source_ref):
    # Imported locally because analyze_q1 validates the graph before solving it.
    from .solver import _feasible

    def occurrence(fact_id, role, ref):
        receipt = graph.custody_receipts.get(fact_id)
        if receipt and ref and receipt["source_ref"] == ref and receipt["role"] == role:
            return receipt["occurrence"]
        return None

    flow = occurrence(evidence_id, "public_trigger", source_ref)
    if not flow or occurrence(debit.edge_id, "erc721_custody_debit", debit.source_ref) != flow:
        return ReleaseCheck(reason="Missing same-occurrence trigger or custody evidence.", incomplete=True)
    if (debit.action != MoneyAction.CUSTODY_DEDUCT or debit.amount != "1"
            or debit.src not in graph.nodes or graph.nodes[debit.src].kind == NodeKind.CONTRACT
            or debit.dst not in graph.nodes or graph.nodes[debit.dst].kind != NodeKind.CONTRACT
            or not valid_auth_scope(PersonAuthKind.NFT_SINGLE_APPROVAL, debit.asset)):
        return ReleaseCheck(reason="Release requires one specific item held in custody.")
    base = (*graph.path_constraints, *debit.guard)

    def possible(*conditions):
        return next(_feasible(model, And(base + conditions)), None) is not None

    if graph.execution_context:
        origin = graph.execution_context["compiled_origins"]["items"].get(evidence_id, {})
        if (origin.get("target") != debit.edge_id or not origin.get("domain")
                or possible(Neq(origin["domain"], debit.dst))):
            return ReleaseCheck(reason="Commitment belongs to a different custody instance.")

    if possible(Not(And((Eq(debit.src, principal), *guard)))):
        return ReleaseCheck(reason="The commitment need not apply when the debit commits.")

    # Effects are supplied in execution order. A receipt identifies each effect
    # independently; an edge ID or a matching filename cannot establish causality.
    after_debit = False
    candidates = []
    for effect in graph.money_edges.values():
        if effect.edge_id == debit.edge_id:
            after_debit = True
            continue
        delivery_flow = occurrence(effect.edge_id, "erc721_delivery", effect.source_ref)
        if effect.asset != debit.asset and delivery_flow != flow:
            continue
        if not possible(*effect.guard):
            continue
        if delivery_flow != flow:
            return ReleaseCheck(reason="Unattributed or competing movement of the item.", incomplete=True)
        if (not after_debit or effect.action != MoneyAction.NFT_TRANSFER_FROM
                or effect.asset != debit.asset or effect.amount != "1"
                or possible(*effect.guard, Or((Neq(effect.src, debit.dst), Neq(effect.dst, recipient))))):
            return ReleaseCheck(reason="Delivery order, custody, item, quantity or recipient differs.")
        if any(possible(*effect.guard, *other.guard) for other in candidates):
            return ReleaseCheck(reason="Two deliveries can consume the same custody debit.")
        candidates.append(effect)
    if not candidates:
        return ReleaseCheck(reason="No evidenced delivery for the custody debit.", incomplete=True)
    if possible(Not(Or(tuple(And(edge.guard) for edge in candidates)))):
        return ReleaseCheck(reason="The debit can commit without delivery.")
    return ReleaseCheck(tuple(edge.edge_id for edge in candidates))
