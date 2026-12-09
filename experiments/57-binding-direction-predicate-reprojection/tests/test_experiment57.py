from __future__ import annotations

import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/57-binding-direction-predicate-reprojection"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_project_module():
    path = EXP / "tools/project.py"
    spec = importlib.util.spec_from_file_location("experiment57_project_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_scope_separates_current_future_and_routed_cases() -> None:
    scope = load(EXP / "config/scope-v1.json")
    current = scope["current_reprojection"]
    future = scope["future_atomic_replacement_roadmap"]
    assert current["target_family_count"] == 4
    assert current["control_count"] == 4
    assert future["semantic_family_count"] == 8
    assert future["record_count"] == 12
    assert future["project_count"] == 6
    routed = {item["semantic_family"]: item for item in scope["routed_out"]}
    assert set(routed) == {"ethena-m1/M-01", "malt-m5/M-05"}
    assert all(item["disposition"] == "retain_gt_not_a_negative" for item in routed.values())


def test_projection_mapping_does_not_infer_false_from_a_positive_scalar() -> None:
    module = load_project_module()
    assert module.DIRECTION_PROJECTION == {
        "escape": ("established", "not_assessed"),
        "blocked": ("not_assessed", "established"),
        "mixed": ("established", "established"),
        "none": ("refuted", "refuted"),
        "unknown": ("unknown", "unknown"),
    }


def test_saved_projection_is_deterministic() -> None:
    module = load_project_module()
    artifacts, _index, _evaluation = module.build()
    for rel_path, payload in artifacts.items():
        assert (ROOT / rel_path).read_bytes() == payload


def test_lens_preserves_both_directions() -> None:
    lens = load(EXP / "results/projected/relation-01.json")
    predicates = lens["direction_predicates"]
    assert lens["source_output"]["scalar_direction"] == "mixed"
    assert predicates["unauthorized_effect_reachable"]["status"] == "established"
    assert predicates["authorized_effect_blocked"]["status"] == "established"


def test_current_relation_level_gate_passes_without_changing_activation_ceiling() -> None:
    evaluation = load(EXP / "evaluation/evaluation-v1.json")
    metrics = evaluation["comparison"]["current_scope_direction_predicates"]
    assert evaluation["status"] == "pass"
    assert metrics["target_success"] == metrics["target_total"] == 4
    assert metrics["control_success"] == metrics["control_total"] == 4
    assert metrics["false_positives"] == 0
    by_relation = {item["relation_id"]: item for item in evaluation["outcomes"]}
    assert by_relation["relation-05"]["activation_status"] == "requires_deployment"
    assert by_relation["relation-09"]["activation_status"] == "requires_deployment"


def test_frozen_and_projected_rates_are_reported_separately() -> None:
    comparison = load(EXP / "evaluation/evaluation-v1.json")["comparison"]
    assert comparison["frozen_experiment_56"]["strict_target_rate"] == 0.6
    assert comparison["current_scope_scalar_direction"]["strict_target_rate"] == 0.75
    assert comparison["current_scope_direction_predicates"]["target_detection_rate"] == 1.0
