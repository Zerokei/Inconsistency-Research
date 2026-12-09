from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys


EXP = Path(__file__).resolve().parents[1]
ROOT = EXP.parents[1]
sys.path.insert(0, str(ROOT / "experiments/55-binding-replacement-taint-gate/tools"))
from common55 import validate_schema  # noqa: E402


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_builder_bindings_are_frozen() -> None:
    config = load(EXP / "config/task-builder-v1.json")
    for value in config["bindings"].values():
        assert digest(ROOT / value["path"]) == value["sha256"]


def test_final_manifest_bindings_are_frozen() -> None:
    manifest = load(EXP / "manifest.json")
    for section in ("artifacts", "results"):
        for value in manifest[section].values():
            assert digest(ROOT / value["path"]) == value["sha256"]


def test_all_candidates_have_exactly_one_task_group() -> None:
    membership = load(EXP / "results/candidate-membership-v1.json")
    rows = membership["candidate_to_task"]
    candidate_ids = [row["candidate_id"] for row in rows]
    assert len(candidate_ids) == len(set(candidate_ids)) == 1120
    assert membership["metrics"] == {
        "assigned_candidate_count": 1120,
        "cross_lane_specialized_candidates_attached": 4,
            "decision_unit_count": 565,
        "multiply_assigned_candidate_count": 0,
        "source_candidate_count": 1120,
            "taint_task_count": 565,
        "task_group_count": 85,
        "unassigned_candidate_count": 0,
    }


def test_task_counts_by_project() -> None:
    index = load(EXP / "results/task-index-v1.json")
    counts = {
        row["project_ref"]: (
            row["source_candidate_count"], row["task_group_count"], row["taint_task_count"]
        )
        for row in index["projects"]
    }
    assert counts == {
        "pb53-73b6cc1f4e63e4ba": (20, 4, 19),
        "pb53-163dfea1206ed352": (70, 13, 51),
        "pb53-4757b06508fc9fe6": (70, 13, 51),
        "pb53-258d11ee5edd5061": (4, 2, 4),
        "pb53-6de7bbae8f79278c": (24, 6, 22),
        "pb53-9c2f22d000d4b5d4": (61, 27, 44),
        "pb53-1665bef39568fbf1": (871, 20, 374),
    }
    assert index["metrics"]["source_candidate_count"] == 1120
    assert index["metrics"]["task_group_count"] == 85
    assert index["metrics"]["decision_unit_count"] == 565
    assert index["metrics"]["taint_task_count"] == 565
    assert index["metrics"]["candidate_to_group_compression_ratio"] == 0.924107
    assert index["metrics"]["candidate_to_taint_task_compression_ratio"] == 0.495536
    assert index["metrics"]["model_calls"] == 0


def test_every_task_is_valid_and_preserves_route_scoped_decisions() -> None:
    index = load(EXP / "results/task-index-v1.json")
    schema = load(EXP / "schema/abr-taint-task-group-v1.schema.json")
    for row in index["task_groups"]:
        path = ROOT / row["task"]["path"]
        assert digest(path) == row["task"]["sha256"]
        task = load(path)
        validate_schema(task, schema)
        assert task["decision_contract"]["verdict_scope"] == "per_decision_unit"
        assert task["decision_contract"]["group_wide_verdict_forbidden_when_routes_differ"]
        binding_ids = {item["binding_id"] for item in task["binding_variants"]}
        route_ids = {item["route_id"] for item in task["route_variants"]}
        assert sum(
            item["source_candidate_count"] for item in task["relation_classes"]
        ) == task["source_candidate_summary"]["count"]
        for route in task["route_variants"]:
            assert route["observed_binding_id"] in binding_ids
            assert set(route["competing_binding_ids"]) <= binding_ids
        for relation in task["relation_classes"]:
            assert set(relation["binding_ids"]) <= binding_ids
            assert set(relation["route_ids"]) <= route_ids
        assert len(task["decision_units"]) == row["decision_unit_count"]
        relation_ids = {
            item["relation_class_id"] for item in task["relation_classes"]
        }
        for unit in task["decision_units"]:
            assert unit["route_id"] in route_ids
            assert unit["relation_class_id"] in relation_ids
            assert unit["observed_binding_id"] in binding_ids
            assert unit["competing_binding_id"] in binding_ids


def test_atomic_taint_tasks_are_focused_and_valid() -> None:
    index = load(EXP / "results/task-index-v1.json")
    schema = load(EXP / "schema/abr-taint-task-v1.schema.json")
    assert len(index["taint_tasks"]) == 565
    decision_ids = set()
    for row in index["taint_tasks"]:
        path = ROOT / row["task"]["path"]
        assert digest(path) == row["task"]["sha256"]
        task = load(path)
        validate_schema(task, schema)
        assert task["decision_contract"]["assessment_count"] == 1
        assert task["decision_contract"]["decision_unit_id"] == (
            task["decision_unit"]["decision_unit_id"]
        )
        assert task["observed_route"]["route_id"] == task["decision_unit"]["route_id"]
        assert task["relation_class"]["relation_class_id"] == (
            task["decision_unit"]["relation_class_id"]
        )
        decision_ids.add(task["decision_unit"]["decision_unit_id"])
    assert len(decision_ids) == 565


def test_cross_lane_merges_require_exact_edge_containment() -> None:
    membership = load(EXP / "results/candidate-membership-v1.json")
    merged = [
        row
        for group in membership["task_groups"]
        for row in group["cross_lane_merge_proofs"]
        if row["action"] == "attached_as_specialized_facet"
    ]
    assert len(merged) == 4
    for proof in merged:
        assert proof["source_lane"] == "ambient_origin_effect_subject"
        assert proof["target_lane"] == "principal_binding_contrast"
        assert len(proof["matching_target_candidate_ids"]) == 2
        assert len(proof["proof"]["unordered_producer_pair"]) == 2
        assert proof["proof"]["unordered_normalized_expression_pair"] == [
            "msg.sender", "tx.origin"
        ]


def test_model_visible_tasks_do_not_contain_evaluation_labels() -> None:
    forbidden = (
        "lens-m8",
        "traitforge-m17",
        "traitforge-h6",
        "olas-h2",
        "benddao-h7",
        "vault-h4",
        "vader-h14",
        "vader-m1",
        "vader-m11",
        "ground truth",
        "registered_gt_records",
        "expected_direction_predicates",
    )
    for root in (EXP / "inputs/task-groups-v1", EXP / "inputs/taint-tasks-v1"):
        for path in root.glob("*.json"):
            text = path.read_text(encoding="utf-8", errors="ignore").casefold()
            assert not [token for token in forbidden if token in text], path


def test_known_development_relations_survive_grouping() -> None:
    result = load(EXP / "evaluation/development-task-coverage-v1.json")
    assert result["status"] == "pass"
    assert result["metrics"] == {
        "new_model_calls": 0,
        "registered_gt_records_projected": 12,
        "registered_gt_records_total": 12,
        "semantic_families_recovered": 8,
        "semantic_families_total": 8,
    }
    assert "not fresh-holdout recall" in result["claim_boundary"]
