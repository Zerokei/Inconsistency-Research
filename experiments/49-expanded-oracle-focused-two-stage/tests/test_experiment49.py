from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/49-expanded-oracle-focused-two-stage"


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


def test_expanded_inputs_are_complete_and_label_isolated():
    index = load(EXP / "results/input-index-v1.json")
    audit = load(EXP / "results/input-audit-v1.json")
    opaque = load(EXP / "config/opaque-map-v1.json")
    assert audit["status"] == "pass"
    assert len(index["model_visible_inputs"]) == 28
    assert index["summary"]["findings"] == 18
    assert index["summary"]["legal_controls"] == 10
    assert index["summary"]["compression_ratio_vs_whole_ir"] < 0.1
    assert len(opaque["rows"]) == 28
    forbidden = {
        "case_id", "relation_id", "relation_kind", "finding_id", "control_id",
        "expected_verdict", "manual_reason", "evidence_class", "oracle",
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


def test_focus_equals_frozen_oracle_relation_set():
    focus = load(EXP / "config/focus-spec-v1.json")
    assert focus["summary"]["relations"] == 28
    assert focus["summary"]["findings"] == 18
    assert focus["summary"]["legal_controls"] == 10
    assert focus["summary"]["oracle_requirements"] == 78
    assert len({(row["relation_kind"], row["case_id"], row["relation_id"]) for row in focus["tasks"]}) == 28


def test_frozen_run_surface():
    config = load(EXP / "config/run-v1.json")
    assert config["schema_version"] == "expanded-oracle-focused-run-v1"
    assert config["model"] == "gpt-6-luna"
    assert config["reasoning_effort"] == "high"
    assert config["allowed_tools"] == []
    assert config["automatic_semantic_retries"] == 0
    assert config["planned_pipelines"] == 28
    assert config["max_taint_tasks"] == 28
    assert config["max_cli_tasks"] == 112
    assert len(config["execution_order"]) == 28
    assert {row["arm"] for row in config["execution_order"]} == {"FOCUS"}
    assert len({row["task_id"] for row in config["execution_order"]}) == 28
    assert sum(row["task_kind"] == "finding" for row in config["execution_order"]) == 18
    assert sum(row["task_kind"] == "legal_control" for row in config["execution_order"]) == 10


def test_completed_model_and_strict_counts():
    model = load(EXP / "results/model-summary-v1.json")
    adjudication = load(EXP / "evaluation/adjudication-v1.json")
    new = adjudication["new_sample_summary"]
    aggregate = adjudication["aggregate_with_experiment48"]
    assert model["status"] == "complete"
    assert model["summary"]["successful_sink_turns"] == 28
    assert model["summary"]["successful_taint_turns"] == 26
    assert model["summary"]["transport_retries"] == 0
    assert model["summary"]["tool_events"] == 0
    assert new["finding_strict_tp"] == 5
    assert new["finding_fn"] == 13
    assert new["finding_sink_target_covered"] == 17
    assert new["control_tn"] == 5
    assert new["control_abstain"] == 5
    assert new["control_fp"] == 0
    assert aggregate["finding_strict_tp"] == 14
    assert aggregate["finding_total"] == 32
    assert adjudication["acceptance"]["status"] == "fail"
