from __future__ import annotations

import hashlib
import json
from pathlib import Path


EXP = Path(__file__).resolve().parents[1]
ROOT = EXP.parents[1]


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_manifest_bindings_are_current() -> None:
    manifest = load(EXP / "manifest-v2.json")
    predecessor = manifest["predecessor"]
    assert digest(ROOT / predecessor["path"]) == predecessor["sha256"]
    for artifact in manifest["artifacts"].values():
        assert digest(ROOT / artifact["path"]) == artifact["sha256"]

    final_manifest = load(EXP / "manifest-v3.json")
    for section in ("predecessor", "run_config"):
        artifact = final_manifest[section]
        assert digest(ROOT / artifact["path"]) == artifact["sha256"]
    for section in ("results", "final_artifacts"):
        for artifact in final_manifest[section].values():
            assert digest(ROOT / artifact["path"]) == artifact["sha256"]


def test_registered_source_and_upstream_are_bound() -> None:
    cohort = load(EXP / "config/cohort-v1.json")
    assert digest(ROOT / cohort["dataset_manifest"]["path"]) == cohort["dataset_manifest"]["sha256"]
    assert digest(ROOT / cohort["roadmap"]["path"]) == cohort["roadmap"]["sha256"]
    for artifact in cohort["upstream"].values():
        assert digest(ROOT / artifact["path"]) == artifact["sha256"]
    source = cohort["projects"][0]["source"]
    assert digest(ROOT / source["path"]) == source["sha256"]


def test_static_lane_is_bounded_and_exact() -> None:
    bundle = load(EXP / "results/candidates/pb53-1665bef39568fbf1.json")
    by_target = {item["exact_consumer_target"]: item for item in bundle["candidates"]}
    assert set(by_target) == {
        "Pools._removeLiquidity(address,address,uint256,address)",
        "Synth._transfer(address,address,uint256)",
        "USDV._transfer(address,address,uint256)",
        "Vader._transfer(address,address,uint256)",
    }
    assert all(item["claim"]["observed_binding"]["expression"] == "tx.origin" for item in by_target.values())
    assert all(item["claim"]["competing_binding"]["expression"] == "msg.sender" for item in by_target.values())
    assert all(not item["origin_caller_equality_guard"] for item in by_target.values())


def test_exact_callsite_evidence_is_not_cross_contract_polluted() -> None:
    bundle = load(EXP / "results/candidates/pb53-1665bef39568fbf1.json")
    expected = {
        "Pools._removeLiquidity(address,address,uint256,address)": (645, 648, 656),
        "Synth._transfer(address,address,uint256)": (452, 427, 460),
        "USDV._transfer(address,address,uint256)": (3023, 2998, 3031),
        "Vader._transfer(address,address,uint256)": (3568, 3543, 3576),
    }
    for item in bundle["candidates"]:
        observed, competing, effect = expected[item["exact_consumer_target"]]
        assert [ref["start_line"] for ref in item["claim"]["observed_binding"]["source_refs"]] == [observed]
        assert [ref["start_line"] for ref in item["claim"]["competing_binding"]["source_refs"]] == [competing]
        assert effect in {ref["start_line"] for ref in item["controlled_effect_source_refs"]}


def test_static_gate_recovers_two_families_and_six_records() -> None:
    result = load(EXP / "evaluation/static-evaluation-v1.json")
    assert result["metrics"]["semantic_families_recovered"] == 2
    assert result["metrics"]["semantic_families_total"] == 2
    assert result["metrics"]["registered_gt_records_projected"] == 6
    assert result["metrics"]["registered_gt_records_total"] == 6
    assert result["metrics"]["production_candidates"] == 4
    assert not result["metrics"]["candidate_overflow"]


def test_task_gate_has_all_candidates_and_controls() -> None:
    index = load(EXP / "results/task-index-v1.json")
    assert index["metrics"] == {
        "legal_control_tasks": 2,
        "production_candidate_tasks": 4,
        "total_tasks": 6,
    }
    assert len({row["task_id"] for row in index["tasks"]}) == 6
    assert len({row["claim_id"] for row in index["tasks"]}) == 6
    for row in index["tasks"]:
        for key in ("input", "base_task", "claim"):
            path = ROOT / row[key]["path"]
            assert digest(path) == row[key]["sha256"]


def test_model_visible_inputs_have_no_evaluation_labels() -> None:
    forbidden = (
        "vader-h14", "vader-m1", "vader-m11",
        "ac-usdv-origin-01", "ac-vader-origin-01",
        "ground truth", "registered_gt_records", "expected_direction_predicates",
    )
    roots = [EXP / "inputs", EXP / "results/claims-v1"]
    for root in roots:
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="ignore").casefold()
            assert not [item for item in forbidden if item in text], path


def test_response_contract_removed_ambiguous_auxiliary_gate() -> None:
    schema = load(EXP / "schema/model-ambient-origin-output-v1.schema.json")
    rendered = json.dumps(schema, sort_keys=True)
    assert "policy_witness_assessment" not in rendered
    assert "capability_alignment" not in rendered
    assert "direction_predicates" in schema["required"]
    assert "alignment_identity" in schema["required"]
    assert schema["additionalProperties"] is False


def test_final_evaluation_passes_registered_gates() -> None:
    result = load(EXP / "evaluation/evaluation-v1.json")
    metrics = result["metrics"]
    assert metrics["target_semantic_families_recovered"] == 2
    assert metrics["target_semantic_families_total"] == 2
    assert metrics["registered_gt_records_recovered"] == 6
    assert metrics["registered_gt_records_total"] == 6
    assert metrics["legal_controls"] == 2
    assert metrics["legal_control_false_positives"] == 0
    assert metrics["model_turns"] == 6
    assert metrics["core_outputs_accepted"] == 6
    assert metrics["extra_confirmed_candidates"] == 1
    assert result["extra_confirmed_candidates"][0]["disposition"] == (
        "requires_independent_review_not_scored_as_fp"
    )
