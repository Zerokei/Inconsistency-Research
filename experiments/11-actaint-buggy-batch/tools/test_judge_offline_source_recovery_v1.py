"""No inference: exact EOL equivalence and typed recovered read errors only."""
from copy import deepcopy
import hashlib
import json

import pytest

import judge_offline_source_recovery_v1 as recovery
import judge_local_read_v5 as local
from test_judge_binary_screen_v1 import reply


def fixture(tmp_path, read_lo=2, read_hi=3):
    text = "contract Vault {\r\n    function withdraw() public {}\r\n    function setFee() public {}\r\n}\r\n"
    sources = [{"path": "Vault.sol", "text": text, "sha256": hashlib.sha256(text.encode()).hexdigest()}]
    audit = tmp_path / "audit.jsonl"
    audit.write_text(json.dumps({"tool": "read_lines", "ok": True, "path": "Vault.sol",
        "start_line": read_lo, "end_line": read_hi, "source_sha256": sources[0]["sha256"],
        "returned_text_sha256": hashlib.sha256("".join(text.splitlines(keepends=True)[read_lo-1:read_hi]).encode()).hexdigest()})+'\n')
    value = reply();value["source_evidence"] = [{"source_path": "Vault.sol", "start_line": 2, "end_line": 3,
        "quote": "    function withdraw() public {}\r\n    function setFee() public {}\r\n"}]
    return value, sources, audit


def test_internal_crlf_and_final_eol_are_format_only_and_immutable(tmp_path):
    value, sources, audit = fixture(tmp_path)
    original = deepcopy(value)
    fixed, changes = recovery.canonical_quotes(value, sources, audit, local.validate_read_screening)
    assert value == original
    assert fixed["source_evidence"][0]["quote"] == "    function withdraw() public {}\n    function setFee() public {}"
    assert fixed["decision"] == value["decision"] and len(changes) == 1
    assert sources[0]["sha256"] == hashlib.sha256(sources[0]["text"].encode()).hexdigest()


def test_ordinary_code_changes_cannot_be_hidden_by_eol_compatibility(tmp_path):
    value, sources, audit = fixture(tmp_path)
    value["source_evidence"][0]["quote"] = value["source_evidence"][0]["quote"].replace("setFee", "setOwner")
    with pytest.raises(ValueError, match="differs beyond"):
        recovery.canonical_quotes(value, sources, audit, local.validate_read_screening)


def test_recovery_cannot_expand_the_range_actually_read(tmp_path):
    value, sources, audit = fixture(tmp_path, read_lo=2, read_hi=2)
    with pytest.raises(ValueError, match="never returned"):
        recovery.canonical_quotes(value, sources, audit, local.validate_read_screening)


def line_events():
    large = {"path": "Vault.sol", "start_line": 1, "end_line": 331}
    good = {"path": "Vault.sol", "start_line": 2, "end_line": 4}
    error = {"ok": False, "error_code": "line_limit_exceeded", "message": "A read may return at most 300 lines"}
    events = [{"type": "item.completed", "item": {"type": "mcp_tool_call", "server": "case_sources",
        "tool": "read_lines", "status": "failed", "arguments": large,
        "result": {"content": [{"type": "text", "text": json.dumps(error)}]}}},
        {"type": "item.completed", "item": {"type": "mcp_tool_call", "server": "case_sources",
        "tool": "read_lines", "status": "completed", "arguments": good}}]
    audit = [{"tool": "read_lines", "ok": False, "arguments": large, "error_code": "line_limit_exceeded"},
             {"tool": "read_lines", "ok": True, **good}]
    sources = [{"path": "Vault.sol", "text": "// frozen\n" * 400}]
    return events, audit, sources


def test_typed_oversized_read_can_be_retained_after_real_successful_reads():
    events, audit, sources = line_events()
    assert recovery.recovered_line_limit(events, audit, sources) == [{"path": "Vault.sol", "start_line": 1, "end_line": 331}]


@pytest.mark.parametrize("mutation", ["quota", "wrong_server", "no_read", "wrong_args"])
def test_non_format_or_unbound_tool_failures_stay_fatal(mutation):
    events, audit, sources = line_events()
    if mutation == "quota":audit[0]["error_code"] = "tool_budget_exhausted"
    elif mutation == "wrong_server":events[0]["item"]["server"] = "unrelated_server"
    elif mutation == "no_read":events.pop();audit.pop()
    else:audit[0]["arguments"] = {"path": "Vault.sol", "start_line": 1, "end_line": 399}
    with pytest.raises(ValueError):
        recovery.recovered_line_limit(events, audit, sources)
