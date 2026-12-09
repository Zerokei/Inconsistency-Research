from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("judge_pool_recover_v2.py")
SPEC = importlib.util.spec_from_file_location("judge_pool_recover_v2_tests", SCRIPT)
recover = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(recover)


def test_exact_read_limit_error_is_the_only_compatibility_case():
    row = {"tool": "read_lines", "error_code": "line_limit_exceeded",
        "path": "RngRelayAuction.sol", "start_line": 9380, "end_line": 9685,
        "arguments": {"path": "RngRelayAuction.sol", "start_line": 9380, "end_line": 9685},
        "sequence": 3}
    result = recover.verify_typed_line_limit_failure([row])
    assert result["requested_lines"] == 306
    assert result["max_lines"] == 300
    assert result["source_audit_sequence"] == 3
    for change in (
        {"error_code": "source_hash_mismatch"},
        {"tool": "search_code"},
        {"arguments": {"path": "RngRelayAuction.sol", "start_line": 9400, "end_line": 9685}},
        {"arguments": {"path": "RngRelayAuction.sol", "start_line": 9380, "end_line": 9680}},
    ):
        bad = {**row, **change}
        with pytest.raises(recover.RecoveryError):
            recover.verify_typed_line_limit_failure([bad])
    with pytest.raises(recover.RecoveryError):
        recover.verify_typed_line_limit_failure([row, row])


def test_cache_callback_is_offline_and_refuses_every_miss():
    key = "screen:" + "a" * 64
    cache = {"stages": {key: {"status": "failed"}}}
    journal = []
    response = {"decision": "insufficient_evidence"}
    ask = recover.cache_only_ask(Path("."), cache, key, response,
        lambda stage, payload: "a" * 64,
        lambda stage, payload, answer: None, journal)
    assert ask("screen", {"ignored": True}) == response
    assert journal[0]["model_call"] is False and journal[0]["docker_call"] is False
    with pytest.raises(recover.RecoveryError, match="Cache miss"):
        ask("normalize", {})


def test_paths_are_canonical_and_contained():
    assert recover.safe_relative("case/result.json") == "case/result.json"
    for bad in ("../x", "/tmp/x", "case\\result.json", "case//result.json"):
        with pytest.raises(recover.RecoveryError):
            recover.safe_relative(bad)
