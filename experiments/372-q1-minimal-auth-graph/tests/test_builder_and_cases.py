import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from q1_graph.builder import Q1GraphBuilder
from q1_graph.loader import build_from_case_dict, load_suite, parse_constraint, run_case_dict
from q1_graph.schema import And, Eq, Flag, Neq, Not, Or, RejectionCode, ShieldMode


ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "cases" / "q1_suite.json"
CASES = load_suite(SUITE)


def statuses(report):
    return {edge.edge_id: edge.status for edge in report.checked_edges}


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["case_id"])
def test_declared_case(case):
    result = run_case_dict(case)
    assert result.graph.validate() == []
    assert result.report.verdict == case["expected_verdict"]
    assert statuses(result.report) == case["expected_edge_statuses"]
    assert set(case["expected_rejection_codes"]) <= {r.code.value for r in result.graph.rejected_evidence}
    assert result.passed_expectations, result.mismatches


def test_signature_order_and_repeat_build():
    def build(signature_first):
        builder = Q1GraphBuilder().require_neq("seller", "U")
        def signature():
            return builder.add_signature("seller", signed_assets=["NFT(art, id)"], signed_recipient="to")

        if signature_first:
            signature()
        builder.add_nft_transfer_from("seller", "to", collection="art")
        if not signature_first:
            signature()
        graph, report = builder.analyze()
        assert builder.build().to_dict() == graph.to_dict()
        return graph.to_dict(), report

    declared_first = build(True)
    assert declared_first == build(False)
    assert declared_first[1].verdict == "SAFE"


@pytest.mark.parametrize(("currency", "caller_funds", "expected"), [
    ("ETH", False, "SAFE"), ("ERC20", False, "SUSPICIOUS"), ("ERC20", True, "SAFE"),
])
def test_quixotic_payment_and_delivery(currency, caller_funds, expected):
    builder = Q1GraphBuilder().require_neq("seller", "U")
    builder.add_signature("seller", signed_assets=["NFT(art, id)"], signed_price_asset=currency,
                          signed_price_amount="price", signed_payee="seller")
    delivery = builder.add_nft_transfer_from("seller", "buyer", collection="art")
    if currency == "ETH":
        payment = builder.add_eth_payable_in()
        payout = builder.add_contract_eth_send("seller", amount="net", satisfies_price="price")
        path = (payment, payout)
    else:
        payment = builder.add_transfer_from("buyer", "seller", asset=currency, amount="price")
        path = (payment,)
    if caller_funds:
        builder.require_eq("buyer", "U")
    graph, report = builder.analyze()
    assert report.verdict == expected
    assert statuses(report)[delivery] == "COVERED_SHIELD"
    assert statuses(report)[payment] == ("SUSPICIOUS" if expected == "SUSPICIOUS" else "COVERED_REACH")
    assert path in next(iter(graph.edge_shields.values())).counter_edge_paths
    assert not graph.auth_edges


@pytest.mark.parametrize("local_signature", [False, True])
def test_anyswap_external_permit_and_bound_local_signature(local_signature):
    builder = Q1GraphBuilder().require_neq("owner", "U")
    if local_signature:
        builder.add_signature("owner", signed_assets=["ERC20"], signed_recipient="to")
    else:
        builder.add_external_permit("owner", source_ref="permit call")
    builder.add_transfer_from("owner", "to")
    graph, report = builder.analyze()
    assert not graph.auth_edges
    if local_signature:
        assert report.verdict == "SAFE"
        assert len(graph.edge_shields) == 1
    else:
        assert report.verdict == "SUSPICIOUS"
        assert not graph.edge_shields
        rejected, = graph.rejected_evidence
        assert rejected.code == RejectionCode.HARD_RED_LINE_EXTERNAL_PERMIT
        assert rejected.subject == "owner" and rejected.source_ref == "permit call"
        assert rejected.meta == {"spender": "S", "asset": "ERC20", "amount": "pos"}


@pytest.mark.parametrize("distinct", [False, True])
def test_bad_permit_and_steal(distinct):
    builder = Q1GraphBuilder().require_neq("b", "U")
    builder.add_signature("b", signed_assets=["ERC20"], signed_recipient="recipient")
    signed = builder.add_transfer_from("b", "recipient")
    other = builder.add_transfer_from("b", "other")
    if distinct:
        builder.require_neq("recipient", "other")
    graph, report = builder.analyze()
    assert statuses(report) == {signed: "COVERED_SHIELD", other: "SUSPICIOUS"}
    assert not graph.auth_edges
    assert all(s.bound_recipient == "recipient" for s in graph.edge_shields.values())
    assert any(s.target_edge_id == other for s in graph.edge_shields.values()) == (not distinct)


@pytest.mark.parametrize("payment", ["absent", "wrong_asset", "wrong_amount", "incompatible_guards"])
@pytest.mark.parametrize("signature", [True, False])
def test_consideration_requires_compatible_settlement(payment, signature):
    builder = Q1GraphBuilder().require_neq("seller", "U")
    if signature:
        builder.add_signature("seller", signed_assets=["lot"], signed_price_asset="cash",
                              signed_price_amount="agreed", guard=[Flag("sale")])
    else:
        builder.add_onchain_commitment("seller", committed_assets=["lot"], committed_price_asset="cash",
                                       committed_price_amount="agreed", guard=[Flag("sale")])
    lot = builder.add_transfer_from("seller", "buyer", asset="lot")
    if payment == "wrong_asset":
        builder.add_transfer_from("U", "seller", asset="other", amount="agreed")
    elif payment == "wrong_amount":
        builder.add_transfer_from("U", "seller", asset="cash", amount="different")
    elif payment == "incompatible_guards":
        builder.add_transfer_from("U", "S", asset="cash", amount="agreed", guard=[Flag("sale")])
        builder.add_contract_transfer("seller", asset="cash", amount="net", guard=[Not(Flag("sale"))])
    graph, report = builder.analyze()
    assert statuses(report)[lot] == "SUSPICIOUS"
    assert not graph.edge_shields
    rejected, = graph.rejected_evidence
    expected_code = (RejectionCode.SIGNATURE_TERMS_UNMATCHED if signature
                     else RejectionCode.COMMITMENT_TERMS_MISMATCH)
    assert rejected.code == expected_code and rejected.target_edge_id == lot


@pytest.mark.parametrize("signature", [True, False])
def test_consideration_price_attested_on_inbound_and_guarded_payout(signature):
    builder = Q1GraphBuilder().require_neq("owner", "U")
    if signature:
        builder.add_signature("owner", signed_assets=["lot"], signed_price_asset="cash",
                              signed_price_amount="price")
    else:
        builder.add_onchain_commitment("owner", committed_assets=["lot"], committed_price_asset="cash",
                                       committed_price_amount="price")
    sale = builder.add_transfer_from("owner", "U", asset="lot")
    deposit = builder.add_transfer_from("U", "vault", asset="cash", amount="price")
    payout = builder.add_contract_transfer("owner", src="vault", asset="cash", guard=[Flag("paid")])
    graph, report = builder.analyze()
    shield, = graph.edge_shields.values()
    assert shield.counter_edge_paths == ((deposit, payout),)
    assert shield.mode == (ShieldMode.A2_CONSIDERATION_SWAP if signature else ShieldMode.A3_CONSIDERATION_SWAP)
    assert statuses(report)[sale] == "SUSPICIOUS"
    builder.require_flag("paid")
    assert builder.analyze()[1].verdict == "SAFE"


@pytest.mark.parametrize(("method", "options", "code"), [
    ("add_signature", {"enforced": False}, RejectionCode.UNENFORCED_CHECK),
    ("add_signature", {"non_zero_signer": False}, RejectionCode.ZERO_SIGNER_ALLOWED),
    ("add_signature", {"min_valid_signers": 0}, RejectionCode.SIGNATURE_BYPASSABLE_ZERO_SIGNERS),
    ("add_onchain_commitment", {"creator_authentic": False}, RejectionCode.COMMITMENT_UNAUTHENTIC),
    ("add_onchain_commitment", {"active_checked": False}, RejectionCode.COMMITMENT_INACTIVE),
])
def test_ineffective_evidence(method, options, code):
    builder = Q1GraphBuilder()
    getattr(builder, method)("alice", **options, source_ref="check", evidence_id="fact")
    graph = builder.build()
    assert not graph.edge_shields and not graph.auth_edges
    item, = graph.rejected_evidence
    assert (item.code, item.source_ref, item.meta["evidence_id"]) == (code, "check", "fact")


def test_nodes_and_principal_aliasing():
    builder = Q1GraphBuilder(caller="caller", contracts=["vault"])
    builder.contract("vault").user("caller").user("owner").user("owner", role_hint="maker")
    with pytest.raises(ValueError, match="Incompatible node kinds"):
        builder.contract("owner")
    builder.add_signature("vault", signed_assets=["ERC20"], signed_recipient="to")
    builder.add_signature("alias", signed_assets=["ERC20"], signed_recipient="to")
    debit = builder.add_transfer_from("owner", "to")
    graph, report = builder.analyze()
    assert graph.nodes["owner"].role_hint == "maker"
    shield, = graph.edge_shields.values()
    assert shield.principal == "alias" and shield.target_edge_id == debit
    assert statuses(report)[debit] == "SUSPICIOUS"
    builder.require_eq("alias", "owner")
    assert builder.analyze()[1].verdict == "SAFE"


def test_mint_single_nft_approval_and_zero_amount():
    builder = Q1GraphBuilder(caller="relayer")
    builder.add_nft_approval("seller", "relayer", collection="NFT", token_id="id")
    token = builder.add_nft_transfer_from("seller", "recipient")
    minted = builder.add_mint("recipient")
    builder.add_burn("seller", amount="0")
    graph, report = builder.analyze()
    assert statuses(report) == {token: "COVERED_REACH"}
    assert [e.edge_id for e in report.non_q1_edges] == [minted]
    assert [r.code for r in graph.rejected_evidence] == [RejectionCode.ZERO_AMOUNT_IGNORED]


def test_parse_nested_constraint_and_unknown_kind():
    condition = Or((Flag("on"), Not(And((Eq("a", "b"), Neq("c", "d"))))))
    assert parse_constraint(condition.to_dict()) == condition
    with pytest.raises(ValueError, match="unknown fact kind"):
        build_from_case_dict({"facts": [{"kind": "build"}]})


def run_cli(*args):
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    return subprocess.run([sys.executable, "-m", "q1_graph", *map(str, args)], env=env,
                          text=True, capture_output=True, check=False)


def test_suite_strict_cli():
    result = run_cli("suite", SUITE, "--strict")
    assert result.returncode == 0, result.stderr
    assert len(CASES) == 23 and "23/23 passed" in result.stdout


def test_cli_mismatches_and_case_selection(tmp_path):
    case = {"case_id": "self", "facts": [{"kind": "burn", "account": "U", "edge_id": "debit"}],
            "expected_verdict": "SUSPICIOUS", "expected_edge_statuses": {"debit": "SUSPICIOUS"},
            "expected_rejection_codes": ["UNENFORCED_CHECK"]}
    path = tmp_path / "data.json"
    path.write_text(json.dumps({"cases": [case]}))
    result = run_cli("suite", path, "--strict", "--json")
    assert result.returncode == 1
    record, = json.loads(result.stdout)["cases"]
    assert len(record["mismatches"]) == 3
    selected = run_cli("case", path, "--case-id", "self", "--json")
    assert selected.returncode == 0 and json.loads(selected.stdout) == record
    assert run_cli("case", path, "--case-id", "missing").returncode == 2
    path.write_text(json.dumps(case))
    assert json.loads(run_cli("case", path, "--json").stdout) == record
