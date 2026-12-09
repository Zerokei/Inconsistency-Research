"""Offline tests of the debit queue and of the evidence required to discharge one debit."""
from copy import deepcopy
import json
import subprocess
import sys

import pytest

from direct_debit import HERE, authorize, queue


@pytest.fixture(scope="module")
def packet():
    # Standard authorized token movement. Include a public non-balance address ledger.
    source = """
    pragma solidity 0.8.17;
    contract Token {
        mapping(address => uint256) public balanceOf;
        mapping(address => mapping(address => uint256)) public allowance;
        mapping(address => uint256) public counters;
        uint256 public totalSupply;
        function transfer(address dst, uint256 q) external returns (bool) {
            balanceOf[msg.sender] -= q;
            balanceOf[dst] += q;
            return true;
        }
        function transferFrom(address src, address dst, uint256 q) external {
            uint256 available = allowance[src][msg.sender];
            if (available != type(uint256).max) {
                require(available >= q);
                allowance[src][msg.sender] = available - q;
            }
            uint256 beforeDebit = balanceOf[src];
            balanceOf[src] = beforeDebit - q;
            balanceOf[dst] += q;
            counters[msg.sender] += 1;
        }
    }"""
    request = dict(source=source, compiler_version="0.8.17", target={"contract": "Token", "function": "transferFrom"})
    raw = subprocess.check_output(["node", HERE / "extract.cjs"], input=json.dumps(request).encode())
    return json.loads(raw)["ir"]


def statuses(ir):
    q = queue(ir)
    return [r["status"] for r in authorize(ir, q)["judgments"]]


def test_standard(packet):
    q = queue(packet)
    row, = q["candidates"]
    assert row["kind"] == "direct_debit" and "status" not in row
    assert row["ledger"]["name"] == "balanceOf" and row["holder"]["text"] == "src"
    assert (row["amount"]["units"], row["amount"]["text"]) == ("token", "q")
    assert row["source"]["source_sha256"] == q["entry"]["source"]["source_sha256"]
    assert statuses(packet) == ["supported"]


@pytest.mark.parametrize("change", ["holder", "spender", "quantity", "slot", "branch", "duplicate", "late", "truncated"])
def test_bad_allowance_cannot_discharge(packet, change):
    ir = deepcopy(packet)
    allowance, debit, *_ = [e for e in ir["effects"] if e["kind"] == "state_write"]
    if change in ("holder", "spender"):
        allowance["storage"]["segments"][int(change == "spender")]["key"] = ir["frames"][0]["arguments"][1]
    elif change == "quantity":
        debit["value"]["operands"][1] = dict(kind="literal", text="7", origins=[])
    elif change == "slot":
        ir["debit_profile"]["allowances"] = {}
    elif change == "branch":
        maximum = next(c for c in ir["conditions"] if c.get("holds") is False)
        maximum["predicate"]["operands"][1]["text"] = "12"
    elif change == "duplicate":
        ir["effects"].append({**debit, "id": "effect:second-debit"})
    elif change == "late":
        ir["effects"].remove(allowance)
        ir["effects"].append(allowance)
    else:
        ir["bounds"]["truncated"] = True
    assert set(statuses(ir)) == {"review"}


@pytest.mark.parametrize("change", ["credit", "zero", "other_account", "non_token", "unrelated_slot", "remote", "self"])
def test_only_local_third_party_decrease_enters(packet, change):
    ir = deepcopy(packet)
    debit = next(e for e in ir["effects"] if e.get("target") == "balanceOf[src]")
    if change == "credit":
        debit["value"]["operator"] = "+"
    elif change == "zero":
        debit["value"]["operands"][1] = dict(kind="literal", text="0x000", origins=[])
    elif change == "other_account":
        debit["value"]["operands"][0]["text"] = "balanceOf[dst]"
    elif change == "non_token":
        ir["debit_profile"]["fungible"] = False
    elif change == "unrelated_slot":
        ir["debit_profile"]["ledgers"] = {}
    elif change == "remote":
        debit["implementation_scope"] = "conditional_compiled_body"
    else:
        debit["operation"] = "delete"
        debit["storage"]["segments"][0]["key"] = ir["frames"][0]["sender"]
    result = queue(ir)
    assert not result["candidates"]
    assert bool(result["self_debits"]) == (change == "self")


def test_snapshot_binds_complete_queue_to_ir(packet, tmp_path):
    for altered in (dict(queue(packet), candidates=[]), dict(queue(packet), ir_sha256="stale")):
        with pytest.raises(ValueError):
            authorize(packet, altered)
    wrapped = json.dumps({"ir": packet, "evaluation": "ignored"}).encode()
    script = [sys.executable, HERE / "direct_debit.py"]
    selected = subprocess.check_output([*script, "select", "-"], input=wrapped)
    file = tmp_path / "queue.json"
    file.write_bytes(selected)
    reviewed = subprocess.check_output([*script, "review", "-", "--candidates", file], input=wrapped)
    assert json.loads(selected) == queue(packet)
    assert json.loads(reviewed) == authorize(packet, queue(packet))


def test_legacy_packet_and_clear(packet):
    old = json.loads((HERE.parent / "218-function-semantics/results/016-shadowfi.json").read_text())["ir"]
    snapshot = queue(old)
    assert snapshot["ledger_scope"] == "legacy_ir_balance_role"
    assert {r["source"]["start_line"] for r in snapshot["candidates"]} == {687, 702}
    ir = deepcopy(packet)
    debit = next(e for e in ir["effects"] if e.get("target") == "balanceOf[src]")
    debit.update(operation="set", value=dict(kind="literal", text="0", origins=[]))
    row, = queue(ir)["candidates"]
    assert row["operation"] == "clear" and row["amount"]["kind"] == "prior_balance"


@pytest.mark.parametrize("with_binding", [False, True])
def test_origin_needs_explicit_identity(packet, with_binding):
    ir = deepcopy(packet)
    origin = dict(kind="member", text="tx.origin", origins=[])
    debit = next(e for e in ir["effects"] if e.get("target") == "balanceOf[src]")
    debit["operation"] = "subtract"
    debit["delta"] = debit["value"]["operands"][1]
    debit["storage"]["segments"][0]["key"] = origin
    debit["target"] = "balanceOf[tx.origin]"
    if with_binding:
        id_ = "condition:identity"
        caller = ir["frames"][0]["sender"]
        ir["conditions"].append(dict(id=id_, kind="require", frame=ir["entry"]["frame"], conditions=[],
                                     predicate=dict(operator="==", operands=[origin, caller]), holds=True,
                                     evidence=ir["entry"]["evidence"]))
        debit["conditions"].append(id_)
    q = queue(ir)
    assert q["candidates"][0]["holder"] == origin
    assert statuses(ir) == (["supported"] if with_binding else ["review"])
