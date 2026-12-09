from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/48-oracle-focused-two-stage"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def walk_keys(value):
    keys = set()
    if isinstance(value, dict):
        keys.update(value)
        for child in value.values():
            keys.update(walk_keys(child))
    elif isinstance(value, list):
        for child in value:
            keys.update(walk_keys(child))
    return keys


def test_focused_inputs_are_complete_and_label_isolated():
    index = load(EXP / "results/input-index-v1.json")
    audit = load(EXP / "results/input-audit-v1.json")
    assert audit["status"] == "pass"
    assert len(index["model_visible_inputs"]) == 24
    assert index["summary"]["findings"] == 14
    assert index["summary"]["legal_controls"] == 10
    assert index["summary"]["compression_ratio_vs_parent_closure"] < 1
    forbidden = {
        "case_id", "control_id", "task_kind", "expected_verdict", "target_title",
        "target_description", "manual_reason", "evidence_class", "oracle",
    }
    for row in index["model_visible_inputs"]:
        packet = load(ROOT / row["input"]["path"])
        assert packet["schema_version"] == "oracle-focused-authorization-packet-v1"
        assert packet["focus"]["entry_frame_ids"]
        assert packet["focus"]["effect_frame_ids"]
        assert not forbidden.intersection(walk_keys(packet))
        frame_ids = {frame["id"] for frame in packet["relation"]["frames"]}
        assert set(packet["focus"]["entry_frame_ids"]) <= frame_ids
        assert set(packet["focus"]["effect_frame_ids"]) <= frame_ids
        assert set(packet["focus"]["support_frame_ids"]) <= frame_ids


def test_frozen_run_surface():
    config = load(EXP / "config/run-v1.json")
    assert config["schema_version"] == "oracle-focused-run-v1"
    assert config["model"] == "gpt-6-luna"
    assert config["reasoning_effort"] == "high"
    assert config["allowed_tools"] == []
    assert config["automatic_semantic_retries"] == 0
    assert config["planned_pipelines"] == 24
    assert config["max_taint_tasks"] == 24
    assert len(config["execution_order"]) == 24
    assert {row["arm"] for row in config["execution_order"]} == {"FOCUS"}
    assert len({row["task_id"] for row in config["execution_order"]}) == 24


def test_completed_model_and_strict_counts():
    model = load(EXP / "results/model-summary-v1.json")
    adjudication = load(EXP / "evaluation/adjudication-v1.json")
    summary = adjudication["summary"]
    assert model["status"] == "complete"
    assert model["summary"]["successful_sink_turns"] == 24
    assert model["summary"]["successful_taint_turns"] == 24
    assert model["summary"]["transport_retries"] == 0
    assert model["summary"]["tool_events"] == 0
    assert summary["finding_strict_tp"] + summary["finding_fn"] == 14
    assert summary["control_tn"] + summary["control_abstain"] + summary["control_fp"] == 10
    assert summary["finding_sink_target_covered"] == 14
    assert summary["focus_solvable_strict_tp"] == 8
    assert adjudication["comparison_to_experiment47_closure"]["strict_tp_delta"] == 1
    assert adjudication["acceptance"]["status"] == "fail"
