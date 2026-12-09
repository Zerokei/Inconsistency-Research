from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import batch_runner
from summarize_preflight import classify_failure, summarize


ROOT_ID = "root-1234567890abcdefabcd"
SAMPLE_ID = "sample-1234567890abcdefabcd"
SETTINGS = {"optimizer": {"enabled": True, "runs": 200}}
RUNTIME_SETTINGS = {
    "backend": "codex-cli", "model": "gpt-6-luna", "reasoning_effort": "high",
    "request_timeout_seconds": 120, "wall_timeout_seconds": 300, "max_requests": 0,
    "sdk_max_retries": 0, "temperature": None, "top_p": None,
    "request_budget_unit": "Codex CLI tasks; internal retries unobservable",
}


def fixture(tmp_path: Path):
    bundle = tmp_path / "bundle"
    source = bundle / "inputs/root/src"
    source.mkdir(parents=True)
    entry = source / "Root.sol"
    entry.write_text("pragma solidity ^0.8.20; contract Root {}\n")
    plan_entry = {
        "sample_id": SAMPLE_ID, "root_id": ROOT_ID, "source_dir": "inputs/root/src",
        "entrypoint": "Root.sol", "entrypoint_sha256": batch_runner.sha256(entry),
        "source_tree_sha256": batch_runner.tree_sha256(source), "compiler_version": "0.8.20",
        "compiler_sha256": "a" * 64, "compiler_settings": SETTINGS,
        "compiler_args": batch_runner.solc_args_for_settings(SETTINGS), "remappings": [],
    }
    plan = bundle / "plan.json"
    plan.write_text(json.dumps({"schema_version": 1, "bundle_root": ".", "entries": [plan_entry]}, indent=2))
    index = tmp_path / "context-index.json"
    index.write_text(json.dumps({"contexts": [{
        "neutral_key": ROOT_ID, "sample_id": SAMPLE_ID,
        "registered_path_host_only": "datasets/test_cases/case-alpha/buggy/Root.sol",
        "registered_sha256": plan_entry["entrypoint_sha256"], "entrypoint": "Root.sol",
        "source_tree_sha256": plan_entry["source_tree_sha256"],
    }]}))
    return plan, index, plan_entry


def make_run(run_dir: Path, plan: Path, entry: dict, *, status="preflight_ready", candidates=1, tree_sha=None, include_result=True):
    run_dir.mkdir(parents=True)
    (run_dir / "roots" / ROOT_ID / "preflight").mkdir(parents=True)
    manifest = {
        "mode": "preflight", "plan_sha256": batch_runner.sha256(plan), "image": batch_runner.IMAGE,
        "image_id": batch_runner.EXPECTED_IMAGE_ID, "request_timeout_seconds": 120, "wall_timeout_seconds": 300,
    }
    (run_dir / "batch-manifest.json").write_text(json.dumps(manifest))
    run_record = {
        "mode": "preflight", "sample_id": entry["sample_id"], "root_id": entry["root_id"],
        "entrypoint": entry["entrypoint"], "entrypoint_sha256": entry["entrypoint_sha256"],
        "source_tree_sha256": tree_sha or entry["source_tree_sha256"],
        "compiler_version": entry["compiler_version"], "compiler_sha256": entry["compiler_sha256"],
        "compiler_settings": SETTINGS, "compiler_args": entry["compiler_args"],
        "remappings": entry["remappings"], "settings": RUNTIME_SETTINGS,
    }
    phase = run_dir / "roots" / ROOT_ID / "preflight"
    (phase / "run.json").write_text(json.dumps(run_record))
    if include_result:
        output = phase / "output"
        output.mkdir()
        host = {"mode": "preflight", "status": status, "candidate_contracts": candidates,
                "analyzed_contracts": 1, "verified_image_id": batch_runner.EXPECTED_IMAGE_ID}
        if status == "failed":
            host.update({"error_type": "SlitherError", "error": "Invalid compilation: Stack too deep"})
        (output / "host-result.json").write_text(json.dumps(host))
        (output / "result.json").write_text(json.dumps({"mode": "preflight", "status": status}))


def test_later_matching_failure_wins_but_later_root_id_only_attempt_is_rejected(tmp_path):
    plan, index, entry = fixture(tmp_path)
    old = tmp_path / "run-old"
    failed = tmp_path / "run-matching-failure"
    mismatched = tmp_path / "run-mismatched-newest"
    make_run(old, plan, entry, status="preflight_ready", candidates=2)
    make_run(failed, plan, entry, status="failed", candidates=99)
    make_run(mismatched, plan, entry, status="preflight_ready", tree_sha="f" * 64)

    report = summarize(plan, [old, failed, mismatched], index)
    root = report["root_results"][0]
    assert root["state"] == "failure"
    assert root["failure_class"] == "compile"
    assert root["selected_run"] == str(failed.resolve())
    assert report["summary"]["candidate_contracts_C"] == 0  # Failed runs are not detector candidates/FNs.
    assert report["summary"]["preflight_task_cap_upper_bound_2C"] == 0
    rejected = report["attempts_all_including_mismatches"][-1]
    assert rejected["state"] == "rejected"
    assert "source_tree_sha256" in rejected["mismatches"]


def test_matching_run_without_host_result_is_provisional_and_never_formal(tmp_path):
    plan, index, entry = fixture(tmp_path)
    running = tmp_path / "run-running"
    make_run(running, plan, entry, include_result=False)

    report = summarize(plan, [running], index)
    assert report["root_results"][0]["state"] == "provisional"
    assert report["summary"]["provisional_summary"] is True
    assert report["summary"]["formal_full_173_summary"] is False
    assert report["summary"]["roots_provisional_running"] == 1


def test_no_candidate_is_a_completed_outcome_not_a_failure(tmp_path):
    plan, index, entry = fixture(tmp_path)
    run = tmp_path / "run-no-candidate"
    make_run(run, plan, entry, status="preflight_no_model_candidates", candidates=0)

    report = summarize(plan, [run], index)
    assert report["root_results"][0]["state"] == "no_candidate"
    assert report["case_results_host_only"][0]["case_state"] == "complete"
    assert report["summary"]["root_failure"] == 0
    assert report["summary"]["candidate_contracts_C"] == 0


def test_unexpected_image_is_rejected_even_when_root_id_matches(tmp_path):
    plan, index, entry = fixture(tmp_path)
    run = tmp_path / "run-wrong-image"
    make_run(run, plan, entry)
    manifest_path = run / "batch-manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["image"] = "unapproved:tag"
    manifest_path.write_text(json.dumps(manifest))

    report = summarize(plan, [run], index)
    assert report["root_results"][0]["state"] == "no_matching_artifact"
    assert "unexpected_image_name" in report["attempts_all_including_mismatches"][0]["mismatches"]


def test_same_root_execution_identity_can_be_reused_across_verified_plan_snapshots(tmp_path):
    old_plan, index, entry = fixture(tmp_path)
    run = tmp_path / "run-old-plan"
    make_run(run, old_plan, entry, status="preflight_ready", candidates=3)
    latest_plan = old_plan.parent / "plan-latest.json"
    payload = json.loads(old_plan.read_text())
    payload["research_note"] = "full plan now includes additional roots"
    latest_plan.write_text(json.dumps(payload))

    report = summarize(latest_plan, [run], index)
    result = report["root_results"][0]
    assert result["state"] == "ready"
    assert result["selected_artifact"]["cross_plan_reuse"] is True
    assert result["selected_artifact"]["source_plan_sha256"] == batch_runner.sha256(old_plan)
    assert result["selected_artifact"]["latest_plan_sha256"] == batch_runner.sha256(latest_plan)


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        ({"status": "wall_timeout"}, "timeout"),
        ({"status": "failed", "error_type": "SlitherError", "error": "Invalid compilation: Stack too deep"}, "compile"),
        ({"status": "failed", "error_type": "ValueError", "error": "bad static configuration"}, "static_analysis"),
    ],
)
def test_failures_are_classified_as_operational_outcomes(result, expected):
    assert classify_failure(result) == expected
