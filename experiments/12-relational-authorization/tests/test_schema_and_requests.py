from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys


EXPERIMENT = Path(__file__).resolve().parents[1]
ROOT = EXPERIMENT.parents[1]
TOOLS = EXPERIMENT / "tools"
sys.path.insert(0, str(TOOLS))


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


runner = load_module("ac12_run", TOOLS / "run.py")
schemas = load_module("ac12_schema", TOOLS / "schema.py")


def test_schemas_reject_unknown_fields():
    policy = {
        "status": "completed", "scope_summary": "x", "operations": [],
        "global_identity_relations": [], "multi_transaction_workflows": [],
        "coverage": [], "uncertainties": [], "unexpected": True,
    }
    try:
        runner.validate(policy, schemas.policy_schema())
    except runner.RunnerError:
        pass
    else:
        raise AssertionError("unknown field accepted")


def test_policy_requests_are_neutral_and_frozen():
    paths = runner.prepare_all_policy()
    assert len(paths) == 5
    for path in paths:
        request = json.loads(path.read_text())
        assert request["stage"] == "policy"
        assert request["sample_id"].startswith("sample-")
        assert request["tools"] is False
        assert request["automatic_retries"] == 0
        assert request["model"] == "gpt-6-luna"
        assert request["run_label"] == "luna1"
        assert "evaluation-reference" not in request["prompt"]
        assert "ACTaint" not in request["prompt"]
        assert request["source_bundle_sha256"] == runner.sha256(
            (ROOT / request["source_bundle_path"]).read_bytes()
        )


def test_detect_request_requires_completed_policy_result():
    sample = "sample-02"
    result = EXPERIMENT / "results" / "raw" / f"{sample}-policy-v1-luna1" / "parsed.json"
    if result.exists():
        return
    try:
        runner.prepare_request(sample, "detect", run_label="luna1")
    except runner.RunnerError as error:
        assert "policy output missing" in str(error)
    else:
        raise AssertionError("detect request prepared without policy output")


def test_runner_rejects_non_primary_model_before_execution(tmp_path):
    request = {
        "request_id": "test-old-model",
        "model": "gpt-6.1-sol",
        "reasoning_effort": "high",
        "tools": False,
        "automatic_retries": 0,
    }
    path = tmp_path / "old-model.json"
    path.write_text(json.dumps(request), encoding="utf-8")
    try:
        runner.run_request(path)
    except runner.RunnerError as error:
        assert "current primary detector model" in str(error)
    else:
        raise AssertionError("runner accepted a non-primary model request")


def test_runner_protocol_is_single_process_serialized():
    assert runner.MANIFEST["budget"]["concurrency"] == 1


def test_v10_detect_request_binds_source_derived_candidates():
    path = runner.prepare_request("sample-03", "detect", run_label="luna1")
    request = json.loads(path.read_text(encoding="utf-8"))
    assert request["request_id"] == "sample-03-detect-v10-luna1"
    dependency = request["dependencies"]
    candidate_path = ROOT / dependency["candidate_result_path"]
    candidates = json.loads(candidate_path.read_text(encoding="utf-8"))
    assert runner.sha256(candidate_path.read_bytes()) == dependency["candidate_result_sha256"]
    assert candidates["sample_id"] == request["sample_id"]
    assert candidates["input_bundle_sha256"] == request["source_bundle_sha256"]
    assert "BEGIN STRUCTURAL RELATION CANDIDATES" in request["prompt"]
    assert "END STRUCTURAL RELATION CANDIDATES" in request["prompt"]


def test_candidate_review_coverage_is_enforced():
    request_path = runner.prepare_request("sample-03", "detect", run_label="luna1")
    request = json.loads(request_path.read_text(encoding="utf-8"))
    candidate_path = ROOT / request["dependencies"]["candidate_result_path"]
    candidate = json.loads(candidate_path.read_text(encoding="utf-8"))["candidates"][0]
    parsed = {
        "findings": [],
        "candidate_reviews": [{
            "candidate_id": candidate["candidate_id"],
            "decision": "rejected",
            "finding_id": "",
            "rationale": "test",
            "source_refs": candidate["source_refs"],
        }],
    }
    try:
        runner._validate_candidate_coverage(request, parsed)
    except runner.RunnerError as error:
        assert "coverage mismatch" in str(error)
    else:
        raise AssertionError("partial candidate coverage was accepted")

