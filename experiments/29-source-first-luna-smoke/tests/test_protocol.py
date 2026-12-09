from __future__ import annotations

import json
import importlib.util
from pathlib import Path
import sys


EXP = Path(__file__).resolve().parents[1]
TOOLS = EXP / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from common29 import load_json, repo_path, sha256_file


def load_runner():
    spec = importlib.util.spec_from_file_location("exp29_runner", TOOLS / "run_model.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_schedule_is_gt_neutral_and_project_diverse():
    schedule = load_json(EXP / "selection/schedule-v2.json")
    assert schedule["gt_or_evaluation_inputs_read"] is False
    selected = schedule["selected_tasks"]
    assert len(selected) == 3
    assert len({item["opaque_project_id"] for item in selected}) == 3
    assert [item["selection_lane"] for item in selected] == [
        "enforcement_anomaly_direct",
        "caller_context_transform",
        "multi_entry_relation",
    ]


def test_paired_inputs_share_exact_source_task_and_are_isolated():
    index = load_json(EXP / "inputs-v3/index.json")
    assert index["production_isolation"]["violation_count"] == 0
    by_task = {}
    for row in index["inputs"]:
        assert sha256_file(repo_path(row["path"])) == row["sha256"]
        by_task.setdefault(row["task_id"], []).append(row)
    assert len(by_task) == 3
    for rows in by_task.values():
        assert {item["arm"] for item in rows} == {"source_only", "query_augmented"}
        assert len({item["source_task_rendered_sha256"] for item in rows}) == 1
        assert next(item for item in rows if item["arm"] == "source_only")["query_bytes"] == 0
        assert next(item for item in rows if item["arm"] == "query_augmented")["query_results"] > 0


def test_output_schema_uses_simple_strict_subset():
    raw = (EXP / "schema/candidate-output-v1.schema.json").read_text(encoding="utf-8")
    schema = json.loads(raw)
    assert schema["additionalProperties"] is False
    assert "oneOf" not in raw
    assert "allOf" not in raw
    assert "uniqueItems" not in raw


def test_frozen_luna_requests_are_paired_neutral_and_deterministic():
    runner = load_runner()
    config = runner.config()
    assert config["model"] == "gpt-6-luna"
    assert config["reasoning_effort"] == "high"
    assert config["tools"] is False
    assert config["planned_main_tasks"] == 6
    paths = runner.prepare_all()
    assert len(paths) == 6
    identities = set()
    for path in paths:
        first = path.read_bytes()
        request = load_json(path)
        identities.add((request["task_id"], request["arm"]))
        payload = repo_path(request["input_path"]).read_text(encoding="utf-8")
        assert "case_id" not in payload
        assert "finding_id" not in payload
        assert "datasets/test_cases/" not in payload
        assert runner.prepare_request(request["task_id"], request["arm"]).read_bytes() == first
    assert len({task for task, _ in identities}) == 3
    assert {arm for _, arm in identities} == {"source_only", "query_augmented"}


def test_six_saved_turns_are_valid_isolated_outputs():
    paths = sorted((EXP / "results/raw").glob("*/metadata.json"))
    assert len(paths) == 6
    for path in paths:
        metadata = load_json(path)
        assert metadata["status"] == "ok"
        assert metadata["turn_started"] is True
        assert metadata["turn_completed"] is True
        assert metadata["tool_events"] == []
        assert metadata["errors"] == []
        assert metadata["usage"]["input_tokens"] > 0


def test_deterministic_summary_preserves_nominal_and_calibrated_scores():
    from evaluate import build_summary

    summary = build_summary()
    for arm in ("source_only", "query_augmented"):
        assert summary["arms"][arm]["frozen_oracle"] == {
            "hit": 2,
            "miss": 1,
            "unknown": 0,
        }
        assert summary["arms"][arm]["evidence_calibrated"] == {
            "hit": 2,
            "miss": 0,
            "unknown": 1,
        }
        assert summary["arms"][arm]["candidate_count"] == 3
        assert summary["arms"][arm]["unsupported_control_burdens"] == 0
    assert summary["comparison"]["gt_hit_gain_frozen_oracle"] == 0
    assert summary["comparison"]["input_token_ratio"] > 2


def test_holograph_evidence_gap_is_reproducible():
    audit = load_json(EXP / "evaluation/postrun-audit-v1.json")
    issue = next(
        item
        for item in audit["issues"]
        if item["issue_id"] == "holograph-task-evidence-closure"
    )
    source = repo_path(issue["registered_source"]["path"]).read_text(encoding="utf-8")
    for marker in issue["missing_markers"]:
        assert marker in source
    for binding in issue["input_bindings"]:
        task = repo_path(binding["path"]).read_text(encoding="utf-8")
        for marker in issue["missing_markers"]:
            assert marker not in task

