from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("judge_pool_recover_v3.py")
SPEC = importlib.util.spec_from_file_location("judge_pool_recover_v3_tests", SCRIPT)
recover = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(recover)
recover.DEFAULT_OUTPUT = recover.DEFAULT_OUTPUT.with_name("pool-partial-recovery-v4")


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


def test_actual_partial_artifact_preserves_missing_screens_and_parent():
    output = recover.DEFAULT_OUTPUT
    manifest = recover.read_json(output / "recovery-manifest.json")
    assert manifest["status"] == "partial_replay_ready"
    assert manifest["case_is_complete"] is False
    assert manifest["model_calls"] == manifest["docker_calls"] == 0
    responses = recover.read_json(output / "case/responses.snapshot.json")
    assert len(responses["stages"]) == 6
    assert len(responses["missing_stage_keys"]) == 2
    assert not set(responses["stages"]) & set(responses["missing_stage_keys"])
    for row in responses["stages"].values():
        assert recover.canonical_sha(row["response"]) == row["response_sha256"]
    result = recover.read_json(output / "case/result.incomplete.json")
    assert result["summary"]["status"] == "evaluation_incomplete"
    assert {row["finding_id"] for row in result["errors"]} == {"F-3", "F-4"}
    effective = recover.read_json(output / "effective-stage-map.json")
    before = recover.read_json(recover.DEFAULT_RUN / "effective-stage-map.live.json")
    original = {r["sample_id"]:r for r in before["effective_cases"]}
    for row in effective["effective_cases"]:
        if row["sample_id"] == recover.SAMPLE:
            assert row["case_status"] == "evaluation_incomplete"
            assert len(row["effective_stages"]) == 6
        else:
            assert row == original[row["sample_id"]]
    root = effective["roots"]["pool_offline_recovery"]
    assert recover.canonical_sha(root["identity_files"]) == root["identity_sha256"]
    recover.verify_stopped_run(recover.DEFAULT_RUN, recover.DEFAULT_SEAL)
