from __future__ import annotations

import hashlib
import json
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/36-adaptive-authorization-scheduling"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_frozen_config_has_no_development_or_gt_binding() -> None:
    config = load(EXP_DIR / "config/scheduler-v1.json")
    assert config["status"] == "frozen_before_full_run"
    assert config["model_calls"] == 0
    assert "development_selection" not in config["bindings"]
    for binding in config["bindings"].values():
        path = REPO_ROOT / binding["path"]
        assert digest(path) == binding["sha256"]
    serialized = json.dumps(config, sort_keys=True).lower()
    assert "ground_truth" not in serialized
    assert "oracle" not in serialized


def test_full_run_matches_every_current_gt_project() -> None:
    manifest = load(REPO_ROOT / "datasets/manifest.json")
    registry = load(
        REPO_ROOT
        / "experiments/23-static-screening-feasibility/config/feasibility-freeze-v1.json"
    )
    index = load(EXP_DIR / "results/all-v1/index.json")
    expected = {
        row["case_id"] for row in manifest["cases"] if row["status"] == "classified"
    }
    registry_cases = {row["case_id"] for row in registry["samples"]}
    scheduled = {row["case_id"] for row in index["projects"]}
    assert manifest["counts"]["test_cases"] == 117
    assert len(expected) == 117
    assert registry_cases == expected
    assert scheduled == expected
    assert index["summary"]["projects"] == 117
    assert index["summary"]["canonical_candidates"] == 6704
    assert index["summary"]["eligible_candidates"] == 4517
    assert index["summary"]["selected_candidates"] == 1993
    assert index["summary"]["model_calls"] == 0
    assert index["production_isolation"] == {
        "ground_truth_inputs": 0,
        "finding_inputs": 0,
        "report_inputs": 0,
        "fixed_source_inputs": 0,
    }
    for row in index["projects"]:
        path = REPO_ROOT / row["schedule"]["path"]
        assert digest(path) == row["schedule"]["sha256"]


def test_full_evaluation_and_transfer_split() -> None:
    evaluation = load(EXP_DIR / "evaluation/all-v1.json")
    assert evaluation["summary"]["adaptive"] == {
        "all_root_hits": 95,
        "any_root_hits": 102,
        "cases": 117,
        "cases_with_roots": 113,
        "maximum_selected_candidates": 39,
        "median_selected_candidates": 14,
        "selected_candidates": 1993,
        "selected_estimated_cost_bytes": 5022306,
        "selected_source_bytes": 1120818,
    }
    assert evaluation["summary"]["top_20"]["any_root_hits"] == 99
    assert evaluation["summary"]["top_20"]["all_root_hits"] == 93
    assert evaluation["summary"]["top_20"]["selected_candidates"] == 2097
    assert evaluation["summary"]["top_20"]["selected_source_bytes"] == 1030150

    roles = evaluation["by_experiment36_role"]
    assert roles["development_18"]["adaptive"]["any_root_hits"] == 18
    transfer = roles["frozen_transfer_99"]
    assert transfer["adaptive"]["cases"] == 99
    assert transfer["adaptive"]["cases_with_roots"] == 95
    assert transfer["adaptive"]["any_root_hits"] == 84
    assert transfer["adaptive"]["all_root_hits"] == 79
    assert transfer["top_20"]["any_root_hits"] == 85
    assert transfer["top_20"]["all_root_hits"] == 79


def test_budget_moves_from_small_to_large_projects() -> None:
    evaluation = load(EXP_DIR / "evaluation/all-v1.json")
    by_size = evaluation["by_size"]
    small = by_size["small_le_32"]
    assert small["adaptive"]["any_root_hits"] == small["top_20"]["any_root_hits"] == 54
    assert small["adaptive"]["selected_candidates"] == 575
    assert small["top_20"]["selected_candidates"] == 897
    large = by_size["large_gt_96"]
    assert large["adaptive"]["any_root_hits"] == 17
    assert large["top_20"]["any_root_hits"] == 14
    assert large["adaptive"]["selected_candidates"] == 682
    assert large["top_20"]["selected_candidates"] == 460


def test_incomplete_audit_has_no_upstream_queue_gap() -> None:
    audit = load(EXP_DIR / "evaluation/incomplete-root-audit-v1.json")
    assert audit["summary"] == {
        "case_status_counts": {
            "no_evaluable_oracle_root": 4,
            "scheduler_budget_or_objective_gap": 17,
            "scheduler_eligibility_gap": 1,
        },
        "incomplete_or_rootless_cases": 22,
        "root_status_counts": {
            "eligible_not_selected": 37,
            "removed_by_eligibility": 1,
            "selected": 27,
        },
    }
    assert all(
        row["case_status"] != "upstream_candidate_queue_gap"
        for row in audit["cases"]
    )
    assert audit["production_isolation"]["scheduler_changed"] is False


def test_reverse_order_is_byte_deterministic_per_project() -> None:
    forward = load(EXP_DIR / "results/all-v1/index.json")
    reverse = load(EXP_DIR / "results/all-v1-reverse/index.json")
    forward_hashes = {
        row["sample_id"]: row["schedule"]["sha256"] for row in forward["projects"]
    }
    reverse_hashes = {
        row["sample_id"]: row["schedule"]["sha256"] for row in reverse["projects"]
    }
    assert forward_hashes == reverse_hashes
    assert forward["summary"] == reverse["summary"]


def test_manifest_binds_final_artifacts() -> None:
    manifest = load(EXP_DIR / "manifest.json")
    assert manifest["status"] == "complete_zero_model_mixed_transfer_result"
    assert manifest["cohorts"]["current_gt_projects"] == 117
    assert manifest["result"]["all_gt"]["adaptive_any_root_hits"] == 102
    assert manifest["result"]["frozen_transfer"]["adaptive_any_root_hits"] == 84
    assert manifest["result"]["frozen_transfer"]["top20_any_root_hits"] == 85
    assert manifest["result"]["model_calls"] == 0
    for binding in manifest["bindings"].values():
        assert digest(REPO_ROOT / binding["path"]) == binding["sha256"]
