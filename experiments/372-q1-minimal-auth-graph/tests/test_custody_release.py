"""Single ERC-721 delivery, independent trigger evidence, and historical controls."""

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import runpy

import pytest

from q1_graph import Flag, Q1GraphBuilder, RejectionCode, analyze_q1, run_case_dict
from q1_graph.loader import load_suite

EXPERIMENTS = Path(__file__).resolve().parents[2]
BLIND = EXPERIMENTS / "373-q1-blind-astra-eval"


def release():
    asset = "NFT(Collection, 17)"
    receipts = {
        key: {"role": role, "occurrence": "pool/loan-7/current-release", "source_ref": ref}
        for key, role, ref in (
            ("terms", "public_trigger", "Terms.sol:8"),
            ("debit", "erc721_custody_debit", "Auction.sol:30"),
            ("deliver", "erc721_delivery", "Auction.sol:31"),
        )
    }
    return {
        "facts": [
            dict(kind="custody_deduct", account="owner", asset=asset, amount="1", edge_id="debit",
                 source_ref="Auction.sol:30"),
            dict(kind="nft_transfer_from", src="S", dst="winner", collection="Collection",
                 token_id="17", edge_id="deliver", source_ref="Auction.sol:31"),
            dict(kind="onchain_commitment", creator="owner", committed_assets=[asset],
                 committed_recipient="registered", guard=[{"op": "flag", "name": "expired"}],
                 evidence_id="terms", source_ref="Terms.sol:8"),
        ],
        "case_id": "modeled-due-release",
        "contracts": ["S", "Reserve"],
        "path_constraints": [
            {"op": "eq", "lhs": "winner", "rhs": "registered"},
            {"op": "flag", "name": "expired"},
        ],
        "custody_receipts": receipts,
    }


def outcome(case):
    result = run_case_dict(case)
    return result.graph, result.report


def test_one_due_delivery_does_not_require_equality_with_public_executor():
    g, r = outcome(release())
    shield, = g.edge_shields.values()
    assert shield.target_edge_id == "debit" and shield.delivery_edges == ("deliver",)
    proofs = r.checked_edges[0].coverage_proof
    assert r.verdict == "SAFE" and any(getattr(p, "delivery_edge_id", None) == "deliver" for p in proofs)
    g.money_edges["deliver"] = replace(g.money_edges["deliver"], dst="someone")
    with pytest.raises(ValueError):
        analyze_q1(g)


@pytest.mark.parametrize("change", [
    "split", "reverse", "false-guard", "two-deliveries", "other-vault", "other-order", "other-token",
    "unbound-recipient", "premature", "wrong-quantity", "stale-commitment", "fake-creator",
    "no-trigger-receipt", "wrong-location", "no-custody-receipt", "wildcard", "ordinary-transfer",
])
def test_invalid_or_unattributed_delivery_has_no_shield(change):
    case = release()
    debit, delivery, terms = case["facts"]
    receipts = case["custody_receipts"]
    if change == "split":
        # A second transfer of the same item diverts it on the same branch.
        case["facts"].append(dict(delivery, dst="U", edge_id="diverted"))
    elif change == "reverse":
        case["facts"][:2] = [delivery, debit]
    elif change == "false-guard":
        delivery["guard"] = [{"op": "flag", "name": "actuallyPaid"}]
    elif change == "two-deliveries":
        case["facts"].append(dict(delivery, edge_id="again"))
        receipts["again"] = dict(receipts["deliver"])
    elif change == "other-vault":
        delivery["src"] = "Reserve"
    elif change == "other-order":
        receipts["deliver"]["occurrence"] = "different-release-of-the-same-item"
    elif change == "other-token":
        delivery["token_id"] = "18"
    elif change == "unbound-recipient":
        case["path_constraints"].pop(0)
    elif change == "premature":
        case["path_constraints"].pop()
    elif change == "wrong-quantity":
        debit["amount"] = "100"
    elif change == "stale-commitment":
        terms["active_checked"] = False
    elif change == "fake-creator":
        terms["creator_authentic"] = False
    elif change == "no-trigger-receipt":
        del receipts["terms"]
    elif change == "wrong-location":
        receipts["terms"]["source_ref"] = "Unrelated.sol:1"
    elif change == "no-custody-receipt":
        del receipts["debit"]
    elif change == "wildcard":
        terms["committed_assets"] = ["NFT_ALL(Collection)"]
    else:
        delivery.update(kind="transfer_from", asset=debit["asset"], amount="1")
        del delivery["collection"], delivery["token_id"]
    g, r = outcome(case)
    assert r.verdict == "SUSPICIOUS" and not g.edge_shields
    assert g.rejected_evidence
    if change in {"no-trigger-receipt", "no-custody-receipt", "other-order", "wrong-location"}:
        assert g.rejected_evidence[0].code == RejectionCode.COMMITMENT_EVIDENCE_INCOMPLETE
        assert g.rejected_evidence[0].meta["status"] == "incomplete"


def test_one_delivery_per_branch_and_no_uncovered_branch():
    case = release()
    delivery = case["facts"][1]
    delivery["guard"] = [{"op": "flag", "name": "branch"}]
    other = dict(delivery, edge_id="other", guard=[{"op": "flag", "name": "branch", "expected": False}])
    case["facts"].append(other)
    case["custody_receipts"]["other"] = dict(case["custody_receipts"]["deliver"])
    graph, report = outcome(case)
    assert report.verdict == "SAFE"
    assert next(iter(graph.edge_shields.values())).delivery_edges == ("deliver", "other")


def test_addresses_and_parameters_have_distinct_semantics():
    a, b = ("0x" + c * 40 for c in "ab")
    model = Q1GraphBuilder(contracts=["S", "token", "token0"])
    model.require_eq("token", "token0").require_eq("token", a).require_eq("token0", a.upper())
    assert model.analyze()[1].verdict == "SAFE"
    model.require_eq("S", b).require_eq("token", "S")
    assert model.analyze()[1].verdict == "PATH_INFEASIBLE"
    distinct = Q1GraphBuilder(contracts=["A", "B"]).require_neq("A", "B")
    assert distinct.require_eq("A", "B").analyze()[1].verdict == "PATH_INFEASIBLE"


def test_frozen_paths_and_c48_conditional_net_payout():
    for case_id in ("C02", "C03", "C17", "C18", "C20", "C29", "C48"):
        graph, report = runpy.run_path(str(BLIND / "extracted" / f"{case_id}.py"))["build_case"]().analyze()
        assert report.verdict == "SUSPICIOUS"
        assert not any(s.mode.value == "A3_CUSTODY_RELEASE" for s in graph.edge_shields.values())
    b = runpy.run_path(str(BLIND / "extracted/C48.py"))["build_case"]()
    raw = b.analyze()[1]
    target = next(e for e in raw.checked_edges if e.edge_id == "m2")
    assert target.counterexample.flags["remainingPayout > 0"] is False
    b.add_path_constraint(Flag("remainingPayout > 0"))
    assert b.analyze()[1].verdict == "SAFE"


@pytest.mark.parametrize("case_id,expected", [("C29", "SAFE"), ("C02", "SUSPICIOUS")])
def test_benddao_control_with_independent_assumed_receipts(case_id, expected):
    frozen = load_suite(BLIND / "results/blind_suite.json")
    case = deepcopy(next(c for c in frozen if c["case_id"] == case_id))
    # Counterfactual extraction on the original delivery path; no historical receipt is asserted.
    facts = case["facts"]
    debt = next(f for f in facts if f["kind"] == "balance_deduct")
    facts.remove(debt)
    debit = next(f for f in facts if f["kind"] == "custody_deduct")
    delivery = next(f for f in facts if f["kind"] == "nft_transfer_from")
    debit["edge_id"], delivery["edge_id"] = "debit", "deliver"
    terms = dict(
        kind="onchain_commitment", creator=debit["account"], committed_assets=[debit["asset"]],
        committed_recipient="loanData.lastBidder",
        guard=[{"op": "flag", "name": "block.timestamp > vars.auctionEndTimestamp"}],
        source_ref="assumed-prior-transaction", evidence_id="terms",
    )
    facts.append(terms)
    case["custody_receipts"] = {f[key]: dict(role=role, source_ref=f["source_ref"], occurrence="auction[0]")
                                for key, role, f in (("edge_id", "erc721_custody_debit", debit),
                                                     ("edge_id", "erc721_delivery", delivery),
                                                     ("evidence_id", "public_trigger", terms))}
    assert outcome(case)[1].verdict == expected


def test_scoped_release_binds_the_actual_custodian_and_occurrence():
    c = release()
    c["contracts"].append("Collection")
    c["users"] = ["owner", "winner", "registered"]
    origins = [dict(frame="f", source_ref=f["source_ref"]) for f in c["facts"]]
    origins[-1].update(domain="S", target="f.debit")
    c["execution_context"] = dict(
        deployment={}, frames=[dict(id="f", kind="ENTRY", target="S", source_ref="Auction.sol:1")],
        origins=dict(facts=origins, constraints=[dict(frame="f", source_ref="Auction.sol:10")
                                                 for _ in c["path_constraints"]]),
    )
    c["custody_receipts"] = {"f." + k: v for k, v in c["custody_receipts"].items()}
    g, report = outcome(c)
    assert report.verdict == "SAFE"
    assert next(iter(g.edge_shields.values())).delivery_edges == ("f.deliver",)
    # A receipt from another frame cannot be recycled at the same source line.
    c["custody_receipts"]["g.debit"] = c["custody_receipts"].pop("f.debit")
    assert not outcome(c)[0].edge_shields


def test_payments_claims_and_fungible_inventory_are_not_nft_release():
    c = release()
    debit, delivery, terms = c["facts"]
    debit.update(asset="ERC20(cash)", amount="100")
    delivery.update(kind="contract_transfer", asset="ERC20(cash)", amount="50")
    del delivery["collection"], delivery["token_id"]
    c["facts"].append(dict(delivery, dst="U", edge_id="other-payment"))
    terms["committed_assets"] = ["ERC20(cash)"]
    g, report = outcome(c)
    assert report.verdict == "SUSPICIOUS" and not g.edge_shields


def test_unpaid_swap_does_not_gain_an_automatic_release_shield():
    case = release()
    case["facts"][-1].update(committed_price_asset="ETH", committed_price_amount="price")
    g, r = outcome(case)
    assert not g.edge_shields and r.verdict == "SUSPICIOUS"
