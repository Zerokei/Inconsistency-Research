"""Regression controls use only archived packets or typed IR from legal Solidity."""
from copy import deepcopy
import json

import pytest

from detect import CREDIT, DIRECT, ORDER, detect
from replay import HERE, UPSTREAM, compile_control


@pytest.fixture(scope="module")
def data():
    m = json.loads((HERE / "manifest.json").read_text())
    bounds = json.loads((UPSTREAM / "manifest.json").read_text())["bounds"]
    cases = {r["id"]: json.loads((HERE / r["packet"]).read_bytes())["ir"] for r in m["samples"]}
    controls = {r["signature"].split("(")[0]: compile_control(r, bounds) for r in m["controls"]}
    return cases, controls


@pytest.mark.parametrize(("case", "family", "status"), [
    (16, DIRECT, "alert"), (46, CREDIT, "review"), (65, CREDIT, "alert"),
    (77, ORDER, "alert"), (99, CREDIT, "review"),
])
def test_frozen_entry(data, case, family, status):
    ir = data[0][case]
    result = detect({"ir": ir, "sample": {"id": 0, "label": "unrelated"}})
    assert result == detect(ir)
    assert result["families"][family] == status
    assert sum(s == "alert" for s in result["families"].values()) == int(status == "alert")
    for obligation in result["obligations"]:
        assert all(e["source_sha256"] == result["source_sha256"] for e in obligation["evidence"])


@pytest.mark.parametrize(("name", "family"), [
    ("moveSelf", DIRECT), ("moveApproved", DIRECT), ("approve", CREDIT), ("pay", ORDER),
    ("claim", CREDIT), ("deposit", CREDIT),
])
def test_legal_basis(data, name, family):
    r = detect(data[1][name])
    assert r["families"][family] == "supported"
    assert all(o["status"] == "supported" for o in r["obligations"])


@pytest.mark.parametrize("change", ["spender", "amount", "time", "restore"])
def test_allowance_must_match_key_quantity_and_order(data, change):
    ir = deepcopy(data[1]["moveApproved"])
    writes = [e for e in ir["effects"] if e["kind"] == "state_write"]
    allowance, debit, _ = writes
    if change == "spender":
        allowance["storage"]["segments"][1]["key"] = deepcopy(allowance["storage"]["segments"][0]["key"])
    elif change == "amount":
        allowance["delta"] = {"kind": "literal", "text": "1", "origins": []}
    elif change == "time":
        ir["effects"].remove(allowance)
        ir["effects"].append(allowance)
    else:
        restored = {**allowance, "id": "effect:restore", "operation": "add"}
        ir["effects"].append(restored)
    assert detect(ir)["families"][DIRECT] == "review"


def test_equality_on_one_branch_cannot_discharge_other_branch(data):
    ir = deepcopy(data[1]["pay"])
    pull = next(e for e in ir["effects"] if e["kind"] == "asset_transfer_intent")
    equality_branch = pull["conditions"][0]
    # The original alternative reverts. Model a merged path with both branches surviving.
    merged = {"id": "condition:merged", "kind": "path_merge", "conditions": [],
              "alternatives": [[equality_branch], []]}
    ir["conditions"].append(merged)
    pull["conditions"] = [merged["id"]]
    assert detect(ir)["families"][ORDER] == "review"


def test_erc721_and_plain_transfer_are_not_order_requests(data):
    ir = deepcopy(data[0][77])
    for e in ir["effects"]:
        if e.get("family") == "erc20" and e["kind"] == "asset_transfer_intent":
            e["selector_declaration_evidence"]["text"] = "function transfer(address to, uint256 q);"
    assert detect(ir)["families"][ORDER] == "no_match"


def test_payer_signature_alone_does_not_prove_order_scope(data):
    ir = deepcopy(data[0][77])
    sig = next(c["predicate"]["return_frame"] for c in ir["conditions"]
               if c["evidence"]["start_line"] == 1650 and c["kind"] == "require")
    fn = next(f for f in ir["frames"] if f["id"] == sig)
    payer = next(e["from"] for e in ir["effects"] if e["kind"] == "asset_transfer_intent" and e["family"] == "erc20")
    fn["return_value"]["operands"][1] = payer
    assert detect(ir)["families"][ORDER] == "review"


def test_caught_or_incomplete_effect_is_not_an_alert(data):
    ir = deepcopy(data[0][77])
    for e in ir["effects"]:
        e["outcome"] = "attempt_caught"
    assert detect(ir)["families"][ORDER] == "review"
    ir = deepcopy(data[0][65])
    ir["bounds"]["truncated"] = True
    assert set(detect(ir)["families"].values()) == {"review"}


def test_pool_instance_and_payer_are_explicit(data):
    ir = data[0][99]
    ob = next(o for o in detect(ir)["obligations"] if o["kind"] == "share_deposit_intent")
    assert ob["reason"] == "conditional_funding_attribution"
    assert ob["roles"]["payer"]["origins"] == ["execution:entry"]
    assert ob["roles"]["beneficiary"]["origins"] == ["sender:entry"]
    assert {r["id"] for r in ob["evidence"]} == {"effect:5", "frame:7", "effect:7", "effect:14"}


def test_distinct_balance_observations_and_single_use(data):
    ir = deepcopy(data[1]["deposit"])
    w = next(e for e in ir["effects"] if e["kind"] == "state_write")
    duplicate = {**deepcopy(w), "id": "effect:duplicate"}
    ir["effects"].append(duplicate)
    assert detect(ir)["families"][CREDIT] == "review"
    ir["effects"].pop()
    w["delta"]["operands"][0] = deepcopy(w["delta"]["operands"][1])
    assert detect(ir)["families"][CREDIT] == "review"


def test_issuance_without_log_still_emits_an_obligation(data):
    ir = deepcopy(data[0][99])
    ir["effects"] = [e for e in ir["effects"] if e["kind"] not in ("issuance", "event")]
    r = detect(ir)
    assert any(o["effect"] == "effect:9" and o["reason"] == "issuance_basis_required"
               and o["scope"] == "conditional_compiled_body" for o in r["obligations"])


def test_reverting_entry_does_not_raise_alert(data):
    ir = deepcopy(data[0][65])
    ir["frames"][0].pop("return_value", None)
    assert detect(ir)["families"][CREDIT] == "review"


@pytest.mark.parametrize("value", [[], None, {"schema": "other"}])
def test_wrong_protocol(value):
    with pytest.raises(ValueError):
        detect(value)
