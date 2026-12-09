from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

from summarize_raw_detection import summarize


def put(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def fixture(tmp_path: Path):
    plan = tmp_path / "plan.json"
    entries = [
        {"root_id": "root-a", "sample_id": "sample-a", "entrypoint": "A.sol", "entrypoint_sha256": "a" * 64},
        {"root_id": "root-b", "sample_id": "sample-a", "entrypoint": "B.sol", "entrypoint_sha256": "b" * 64},
        {"root_id": "root-c", "sample_id": "sample-b", "entrypoint": "C.sol", "entrypoint_sha256": "c" * 64},
    ]
    put(plan, {"bundle_root": ".", "entries": entries})
    index = tmp_path / "index.json"
    put(index, {"contexts": [{"neutral_key": x["root_id"], "sample_id": x["sample_id"]} for x in entries]})
    source_map = tmp_path / "source-map.json"
    put(source_map, {"cases": [
        {"case_id": "case-a", "opaque_alias": "sample-a", "input_status": "included"},
        {"case_id": "case-b", "opaque_alias": "sample-b", "input_status": "included"},
    ]})
    run = tmp_path / "run"
    plan_hash = hashlib.sha256(plan.read_bytes()).hexdigest()
    put(run / "batch-manifest.json", {"mode": "detect", "run_id": "run-1", "plan_sha256": plan_hash})
    put(run / "batch-result.json", {"run_id": "run-1", "mode": "detect", "status": "partial_or_failed", "plan_sha256": plan_hash,
        "entries": [
            {"root_id": "root-a", "status": "completed", "preflight_status": "preflight_ready", "candidate_contracts": 1,
             "model_tasks_used": 1, "analyzed_contracts": 2},
            {"root_id": "root-b", "status": "detect_failed", "preflight_status": "preflight_ready", "candidate_contracts": 1,
             "model_tasks_used": 0},
            {"root_id": "root-c", "status": "completed_without_model_calls", "preflight_status": "preflight_no_model_candidates",
             "candidate_contracts": 0, "model_tasks_used": 0},
        ]})
    root_a = run / "roots/root-a"
    put(root_a / "preflight/output/result.json", {"contracts": [{"contract": "Same", "source_mapping": "A.sol#1-2", "critical_variables": [], "tx_origin_reports": []}]})
    put(root_a / "detect/output/result.json", {"contracts": [{"contract": "Same", "source_mapping": "A.sol#1-2", "critical_variables": ["owner"], "tx_origin_reports": []}], "issues": []})
    calls = root_a / "detect/output/calls"
    put(calls / "0001.meta.json", {"number": 1, "contract": "Same", "stage": "taint", "status": "completed", "usage": {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13}})
    put(calls / "0001.cli-meta.json", {"number": 1, "status": "completed"})
    put(root_a / "preflight/output/candidate-0001.sink.messages.json", [{"role": "assistant", "content": "raw report"}])
    put(run / "roots/root-c/preflight/output/result.json", {"contracts": [], "issues": []})
    return plan, index, source_map, run


def test_raw_summary_keeps_root_contracts_separate_and_never_scores_them(tmp_path):
    plan, index, source_map, run = fixture(tmp_path)
    report = summarize(plan, index, source_map, run)
    assert report["summary"]["root_status_counts"] == {"success": 1, "failure": 1, "no_candidates": 1}
    assert report["summary"]["actual_cli_tasks"] == 1
    assert report["summary"]["model_token_usage"] == {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13}
    assert report["run"]["terminal"] is True
    assert report["summary"]["provisional"] is False
    case_a = next(case for case in report["case_results_host_only"] if case["case_id"] == "case-a")
    assert case_a["case_status"] == "partial"
    assert len(case_a["roots"]) == 2
    assert case_a["roots"][0]["contracts_by_root_and_result_source"][0]["contract"] == "Same"
    assert case_a["roots"][0]["raw_report_references"][0]["path"].endswith("candidate-0001.sink.messages.json")
    assert "metrics" not in report and "evaluation" not in report


def test_summary_rejects_plan_mismatch(tmp_path):
    plan, index, source_map, run = fixture(tmp_path)
    manifest_path = run / "batch-manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["plan_sha256"] = "0" * 64
    put(manifest_path, manifest)
    try:
        summarize(plan, index, source_map, run)
    except ValueError as error:
        assert "exact supplied detection plan" in str(error)
    else:
        raise AssertionError("expected exact plan binding validation")


def test_running_batch_marks_snapshot_nonterminal(tmp_path):
    plan, index, source_map, run = fixture(tmp_path)
    result_path = run / "batch-result.json"
    result = json.loads(result_path.read_text())
    result["status"] = "running"
    put(result_path, result)
    report = summarize(plan, index, source_map, run)
    assert report["run"]["terminal"] is False
    assert report["summary"]["provisional"] is True
