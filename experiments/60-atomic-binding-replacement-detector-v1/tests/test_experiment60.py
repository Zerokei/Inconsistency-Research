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


def test_detector_config_and_final_manifest_bindings() -> None:
    config = load(EXP / "config/detector-v1.json")
    for binding in config["bindings"].values():
        assert digest(ROOT / binding["path"]) == binding["sha256"]
    manifest = load(EXP / "manifest.json")
    for section in ("artifacts", "results"):
        for binding in manifest[section].values():
            assert digest(ROOT / binding["path"]) == binding["sha256"]


def test_all_three_lanes_run_on_every_project_without_top_k() -> None:
    index = load(EXP / "results/candidate-index-v1.json")
    expected_lanes = {
        "principal_binding_contrast",
        "effect_subject_entitlement",
        "ambient_origin_effect_subject",
    }
    assert index["metrics"]["project_count"] == 7
    assert index["metrics"]["candidate_count"] == 1120
    assert index["metrics"]["by_lane"] == {
        "ambient_origin_effect_subject": 4,
        "effect_subject_entitlement": 16,
        "principal_binding_contrast": 1100,
    }
    assert index["metrics"]["candidate_truncations"] == 0
    assert index["metrics"]["top_k"] is None
    for project in index["projects"]:
        assert set(project["by_lane"]) == expected_lanes


def test_candidate_and_claim_contracts() -> None:
    index = load(EXP / "results/candidate-index-v1.json")
    claim_schema = load(EXP / "schema/authorization-binding-replacement-claim-v2.schema.json")
    ids = []
    for project in index["projects"]:
        bundle = load(ROOT / project["candidate_bundle"]["path"])
        assert bundle["selection_policy"]["truncate_candidates"] is False
        assert bundle["selection_policy"]["top_k"] is None
        for candidate in bundle["candidates"]:
            assert set(candidate) == {
                "candidate_id", "claim", "lane_id", "lane_metadata", "priority_score",
                "project_ref", "schema_version", "signals", "source_claim",
            }
            assert candidate["project_ref"] == bundle["project_ref"]
            assert candidate["claim"]["project_ref"] == bundle["project_ref"]
            assert candidate["claim"]["origin"]["lane_id"] == candidate["lane_id"]
            assert candidate["claim"]["origin"]["detector"] == "atomic_binding_replacement"
            assert candidate["claim"]["origin"]["detector_version"] == "v1"
            assert candidate["source_claim"]["schema_version"] == (
                "authorization-binding-replacement-claim-v1"
            )
            validate_schema(candidate["claim"], claim_schema)
            ids.append(candidate["candidate_id"])
    assert len(ids) == len(set(ids)) == 1120


def test_detector_visible_artifacts_do_not_contain_gt_labels() -> None:
    forbidden = (
        "lens-m8", "traitforge-m17", "traitforge-h6", "olas-h2", "benddao-h7",
        "vault-h4", "vader-h14", "vader-m1", "vader-m11", "ground truth",
        "registered_gt_records", "expected_direction_predicates",
    )
    roots = [
        EXP / "config/detector-v1.json",
        EXP / "results/candidate-index-v1.json",
        EXP / "results/candidates",
        EXP / "results/relations",
    ]
    for root in roots:
        paths = [root] if root.is_file() else list(root.glob("*.json"))
        for path in paths:
            text = path.read_text(encoding="utf-8", errors="ignore").casefold()
            assert not [token for token in forbidden if token in text], path


def test_known_development_candidate_replay_passes_without_claiming_holdout() -> None:
    result = load(EXP / "evaluation/development-candidate-evaluation-v1.json")
    assert result["status"] == "pass"
    assert result["metrics"]["semantic_families_recovered"] == 8
    assert result["metrics"]["semantic_families_total"] == 8
    assert result["metrics"]["registered_gt_records_projected"] == 12
    assert result["metrics"]["registered_gt_records_total"] == 12
    assert result["metrics"]["new_model_calls"] == 0
    assert "not fresh-holdout" in result["claim_boundary"]


def test_historical_semantic_replay_is_complete_but_not_a_new_run() -> None:
    result = load(EXP / "evaluation/historical-semantic-replay-v1.json")
    assert result["status"] == "pass"
    assert result["metrics"] == {
        "legal_control_false_positives": 0,
        "legal_controls_refuted": 8,
        "legal_controls_total": 8,
        "new_model_calls": 0,
        "target_families_confirmed": 8,
        "target_families_total": 8,
    }
    assert "not a fresh unified model run" in result["claim_boundary"]


def test_routed_families_remain_gt_and_are_not_controls() -> None:
    oracle = load(EXP / "evaluation/development-oracle-v1.json")
    routed = {row["family_id"]: row for row in oracle["routed_out"]}
    assert routed["ethena-m1/M-01"]["destination_detector"] == (
        "authorization_coverage_omission"
    )
    assert routed["malt-m5/M-05"]["destination_detector"] == (
        "workflow_temporal_invariant"
    )
    assert all(row["disposition"] == "retain_gt_not_a_negative" for row in routed.values())


def test_verdict_contract_names_risk_reachability_explicitly() -> None:
    schema = load(EXP / "schema/atomic-binding-replacement-verdict-v1.schema.json")
    assert "unauthorized_effect_reachability" in schema["required"]
    assert "effect_reachability" not in schema["properties"]
    assert "policy_witness_assessment" not in json.dumps(schema, sort_keys=True)
    assert "capability_alignment" not in json.dumps(schema, sort_keys=True)


def test_candidate_volume_warning_is_non_destructive() -> None:
    index = load(EXP / "results/candidate-index-v1.json")
    assert index["warnings"] == [
        {
            "action": "retained_without_truncation",
            "candidate_count": 867,
            "lane_id": "principal_binding_contrast",
            "project_id": "pb53-1665bef39568fbf1",
            "soft_warning_threshold": 512,
        }
    ]
