"""Paired fact graphs exercise the public API, witness, proof and CLI together."""

import json
import os
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree as ET

import pytest

from q1_graph import (
    And, Flag, Or, Q1GraphBuilder, RejectionCode, ShieldKind, ShieldMode,
    analyze_q1, build_from_case_dict,
)


ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "cases" / "q1_suite.json"


def sale_builder(evidence="signature", **terms):
    builder = Q1GraphBuilder().require_neq("seller", "U")
    builder.add_transfer_from("seller", "buyer", asset="lot", edge_id="delivery")
    if evidence == "signature":
        builder.add_signature("seller", signed_assets=["lot"], **terms)
    else:
        builder.add_onchain_commitment("seller", committed_assets=["lot"], **terms)
    return builder


def edge(report, key):
    return next(e for e in report.checked_edges if e.edge_id == key)


@pytest.mark.parametrize("evidence,prefix", [("signature", "signed"), ("commitment", "committed")])
@pytest.mark.parametrize("deposit", ["absent", "wrong_asset", "wrong_contract", "burn", "same_asset"])
def test_relay_requires_real_matching_deposit(evidence, prefix, deposit):
    b = sale_builder(evidence, **{f"{prefix}_price_asset": "ETH", f"{prefix}_price_amount": "price"})
    b.add_contract_eth_send("seller", amount="price", edge_id="out")
    if deposit == "wrong_asset":
        b.add_transfer_from("U", "S", asset="ERC20(USDC)", amount="price")
    elif deposit == "wrong_contract":
        b.add_eth_payable_in(dst="vault")
    elif deposit == "burn":
        b.add_burn("U", asset="ETH", amount="price")
    elif deposit == "same_asset":
        b.add_eth_payable_in(edge_id="in")
    g, report = b.analyze()
    if deposit == "same_asset":
        assert report.verdict == "SAFE"
        assert edge(report, "delivery").coverage_proof[0].counter_edge_path == ("in", "out")
    else:
        assert not g.edge_shields
        assert report.verdict == edge(report, "delivery").status == "SUSPICIOUS"


@pytest.mark.parametrize("binding", ["open", "equal", "distinct"])
def test_named_caller_uses_actual_caller_and_reports_partial_match(binding):
    b = Q1GraphBuilder(caller="invoker").require_neq("seller", "invoker")
    b.add_signature("seller", signed_assets=["lot"], signed_caller="relayer")
    b.add_transfer_from("seller", "to", asset="lot", edge_id="sale")
    if binding == "equal":
        b.require_eq("relayer", "invoker")
    elif binding == "distinct":
        b.require_neq("relayer", "invoker")
    g, report = b.analyze()
    assert bool(g.edge_shields) == (binding != "distinct")
    if binding == "equal":
        assert report.verdict == "SAFE" and not g.rejected_evidence
    else:
        assert report.verdict == "SUSPICIOUS"
        assert [r.code for r in edge(report, "sale").diagnostic_breaks] == [
            RejectionCode.SIGNATURE_TERMS_UNMATCHED]


def test_quixotic_independent_payment_authority():
    b = sale_builder(signed_price_asset="USD", signed_price_amount="price")
    b.add_transfer_from("buyer", "seller", asset="USD", amount="price", edge_id="payment")
    b.add_allowance_spend("buyer", "S", asset="USD", amount="price")
    g, report = b.analyze()
    assert report.verdict == "SUSPICIOUS" and not g.auth_edges
    assert edge(report, "delivery").status == "COVERED_SHIELD"
    payment = edge(report, "payment")
    assert payment.status == "SUSPICIOUS"
    assert [r.code for r in payment.diagnostic_breaks] == [RejectionCode.HARD_RED_LINE_CONTRACT_SPENDER]
    b.require_eq("buyer", "U")
    assert b.analyze()[1].verdict == "SAFE"


def test_anyswap_external_permit_is_separate_from_caller_funding():
    b = Q1GraphBuilder().add_external_permit("from", "S")
    b.add_transfer_from("from", "path0", edge_id="debit")
    g, report = b.analyze()
    assert not g.auth_edges and not g.edge_shields
    assert report.verdict == "SUSPICIOUS"
    assert [r.code for r in edge(report, "debit").diagnostic_breaks] == [
        RejectionCode.HARD_RED_LINE_EXTERNAL_PERMIT]
    b.require_eq("from", "U")
    assert b.analyze()[1].verdict == "SAFE"


@pytest.mark.parametrize("active", [False, True])
def test_counterexample_lists_only_active_rejected_evidence(active):
    b = Q1GraphBuilder().require_flag("checked", active)
    b.add_external_permit("from", guard=[Flag("checked")])
    b.add_allowance_spend("from", "S", guard=[Flag("checked")])
    debit = b.add_transfer_from("from", "U")
    g, report = b.analyze()
    assert len(g.rejected_evidence) == 2
    assert edge(report, debit).status == "SUSPICIOUS"
    assert len(edge(report, debit).diagnostic_breaks) == (2 if active else 0)


def test_signature_threshold_requires_integer():
    with pytest.raises(ValueError, match="min_valid_signers"):
        sale_builder(signed_recipient="buyer", min_valid_signers=float("nan"))


def test_designated_payee_symbol_needs_binding():
    b = sale_builder(signed_payee="treasury", signed_price_asset="USD", signed_price_amount="price")
    b.add_transfer_from("U", "other", asset="USD", amount="price", edge_id="paid")
    assert b.analyze()[1].verdict == "SUSPICIOUS"
    b.require_eq("other", "treasury")
    _, report = b.analyze()
    assert report.verdict == "SAFE"
    assert edge(report, "delivery").coverage_proof[0].counter_edge_path == ("paid",)


def test_recipient_binding_through_two_aliases():
    b = sale_builder(signed_recipient="bob")
    b.require_eq("buyer", "to")
    assert b.analyze()[1].verdict == "SUSPICIOUS"
    b.require_eq("to", "bob")
    assert b.analyze()[1].verdict == "SAFE"


@pytest.mark.parametrize("field,code", [
    ("creator_authentic", RejectionCode.COMMITMENT_UNAUTHENTIC),
    ("active_checked", RejectionCode.COMMITMENT_INACTIVE),
])
def test_a3_requires_both_checks(field, code):
    b = sale_builder("commitment", committed_recipient="buyer", **{field: False})
    g, report = b.analyze()
    assert report.verdict == "SUSPICIOUS" and not g.edge_shields
    assert [r.code for r in edge(report, "delivery").diagnostic_breaks] == [code]


@pytest.mark.parametrize("asset,amount,ok", [("X", "q", True), ("Y", "q", False), ("X", "r", False)])
def test_transitive_allowance_carries_debit_scope(asset, amount, ok):
    b = Q1GraphBuilder().require_neq("a", "b").require_neq("U", "b").require_neq("U", "a")
    first = b.add_allowance_spend("a", "U", asset="X", amount="q")
    second = b.add_allowance_spend("b", "a", asset=asset, amount=amount)
    debit = b.add_transfer_from("b", "S", asset="X", amount="q")
    _, report = b.analyze()
    assert report.verdict == ("SAFE" if ok else "SUSPICIOUS")
    if ok:
        assert edge(report, debit).coverage_proof[0].auth_chain == (first, second)


@pytest.mark.parametrize("for_all", [False, True])
def test_nft_approval_preserves_item_and_collection(for_all):
    b = Q1GraphBuilder().require_neq("owner", "U")
    b.add_nft_approval("owner", "U", collection="C", token_id="1", is_for_all=for_all)
    for collection, token_id in (("C", "1"), ("C", "2"), ("D", "1")):
        b.add_nft_transfer_from("owner", "U", collection=collection, token_id=token_id,
                                edge_id=collection + token_id)
    _, report = b.analyze()
    assert edge(report, "C1").status == "COVERED_REACH"
    assert edge(report, "C2").status == ("COVERED_REACH" if for_all else "SUSPICIOUS")
    assert edge(report, "D1").status == "SUSPICIOUS"


def test_single_nft_approval_cannot_encode_collection_wildcard():
    b = Q1GraphBuilder()
    b.add_nft_approval("owner", "U", collection="C", token_id="*")
    with pytest.raises(ValueError, match="asset scope"):
        b.build()


def test_proven_shield_without_irrelevant_a1_splits():
    b = sale_builder(signed_caller="U")
    for i in range(12):
        b.add_allowance_spend("seller", f"spender{i}", asset="lot", guard=[Flag(f"on{i}")])
    _, report = b.analyze()
    item = edge(report, "delivery")
    assert report.verdict == "SAFE" and item.status == "COVERED_SHIELD"
    proof, = item.coverage_proof
    assert proof.rule == "A2_NAMED_CALLER" and len(proof.when) == 1


@pytest.mark.parametrize("path", [("payout",), ("usd", "payout"), ("sale", "payout"),
                                   ("eth", "eth"), ("eth", "loop", "payout")])
def test_raw_shield_cannot_bypass_relay_validation(path):
    b = Q1GraphBuilder().require_neq("seller", "U")
    b.add_transfer_from("seller", "S", asset="ETH", edge_id="sale")
    b.add_contract_eth_send("seller", edge_id="payout")
    b.add_transfer_from("U", "S", asset="USD", edge_id="usd")
    b.add_eth_payable_in(edge_id="eth")
    b.add_contract_eth_send("S", edge_id="loop")
    g = b.build()
    g.add_edge_shield("sale", kind=ShieldKind.A2_SIGNATURE, mode=ShieldMode.A2_CONSIDERATION_SWAP,
                      principal="seller", asset="ETH", counter_edge_paths=[path])
    assert edge(analyze_q1(g), "sale").status == "SUSPICIOUS"


def test_empty_or_inactive_deposit_cannot_cover_active_sale():
    b = sale_builder(signed_price_asset="ETH", signed_price_amount="price")
    b.add_eth_payable_in(guard=[Or(())])
    b.add_contract_eth_send("seller", amount="price", guard=[And(())])
    assert b.analyze()[1].verdict == "SUSPICIOUS"
    b.add_path_constraint(Or(()))
    assert b.analyze()[1].verdict == "PATH_INFEASIBLE"


@pytest.mark.parametrize("bad", [{}, "", False])
def test_malformed_json_guard_never_becomes_unconditional(bad):
    case = {"facts": [{"kind": "signature", "signer": "seller", "signed_caller": "U",
                       "signed_assets": ["lot"], "guard": bad}]}
    with pytest.raises(ValueError, match="guard"):
        build_from_case_dict(case)


def cli(*args):
    return subprocess.run([sys.executable, "-m", "q1_graph", *map(str, args)],
                          env={**os.environ, "PYTHONPATH": str(ROOT)},
                          capture_output=True, text=True, check=True).stdout


@pytest.mark.parametrize("fmt", ["text", "json", "mermaid", "svg", "html"])
def test_cli_file_matches_stdout_and_format(tmp_path, fmt):
    args = ("case", SUITE, "--case-id", "quixotic_fill_sell_order_eth_normal")
    path = tmp_path / f"sale.{fmt}"
    stdout = cli(*args, "--format", fmt)
    assert cli(*args, "--format", fmt, "--out", path) == ""
    assert path.read_text(encoding="utf-8") == stdout
    if fmt == "svg":
        assert ET.fromstring(stdout).tag == "{http://www.w3.org/2000/svg}svg"
    elif fmt == "json":
        assert json.loads(stdout)["report"]["verdict"] == "SAFE"
        assert cli(*args, "--json") == stdout
    elif fmt == "mermaid":
        assert stdout.startswith("flowchart LR") and "A2_CONSIDERATION_SWAP" in stdout
    elif fmt == "html":
        assert stdout.startswith("<!doctype html>") and "<svg " in stdout and "</html>" in stdout
    else:
        assert cli(*args) == stdout and "deposit → payout" in stdout


def test_cli_strict_entire_suite():
    assert cli("suite", SUITE, "--strict").endswith("23/23 passed\n")
