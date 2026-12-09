from __future__ import annotations

import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/53-principal-binding-detector-staged"
sys.path.insert(0, str(EXP / "tools"))

from common53 import load_json, sha256_file  # noqa: E402


def test_frozen_cohort_and_ir_inputs() -> None:
    cohort = load_json(EXP / "config/source-cohort-v1.json")
    assert len(cohort["projects"]) == 16
    assert len({row["project_id"] for row in cohort["projects"]}) == 16
    assert all(row["project_id"].startswith("pb53-") for row in cohort["projects"])
    manifest = cohort["dataset_manifest"]
    assert sha256_file(ROOT / manifest["path"]) == manifest["sha256"]

    index = load_json(EXP / "results/ir-index-v1.json")
    assert len(index["projects"]) == 16
    for row in index["projects"]:
        assert sha256_file(ROOT / row["ir"]["path"]) == row["ir"]["sha256"]
        assert sha256_file(ROOT / row["rendered_ir"]["path"]) == row["rendered_ir"]["sha256"]
        for source in row["registered_sources"]:
            assert sha256_file(ROOT / source["path"]) == source["sha256"]


def test_static_indexes_are_hash_bound() -> None:
    expected = {
        "catalog-index-v1.json": "projects",
        "principal-slot-index-v1.json": "projects",
        "claim-index-PB-0.json": "projects",
        "task-index-PB-0.json": "tasks",
    }
    for filename, rows_key in expected.items():
        index = load_json(EXP / "results" / filename)
        for row in index[rows_key]:
            binding = row.get("input") or {key: row[key] for key in ("path", "sha256")}
            assert sha256_file(ROOT / binding["path"]) == binding["sha256"]


def test_pb0_candidate_gate_is_broad_and_untruncated() -> None:
    evaluation = load_json(EXP / "evaluation/candidate-evaluation-PB-0-v1.json")
    assert evaluation["gate_status"] == "pass"
    assert evaluation["metrics"] == {
        "candidate_recall": 1.0,
        "max_claims_per_project": 13,
        "overflow": False,
        "recovered": 3,
        "total": 3,
        "total_claims": 36,
    }
    claim_index = load_json(EXP / "results/claim-index-PB-0.json")
    assert claim_index["candidate_overflow_per_project"] == 256
    assert max(row["claim_count"] for row in claim_index["projects"]) == 13


def test_model_visible_tasks_exclude_evaluator_identity() -> None:
    cohort = load_json(EXP / "config/source-cohort-v1.json")
    cases_by_project = {row["project_id"]: row["case_id"] for row in cohort["projects"]}
    task_index = load_json(EXP / "results/task-index-PB-0.json")
    forbidden_keys = {"case_id", "finding_id", "semantic_family", "oracle", "expected_verdict"}
    for row in task_index["tasks"]:
        path = ROOT / row["input"]["path"]
        payload = load_json(path)
        assert forbidden_keys.isdisjoint(payload)
        serialized = path.read_text(encoding="utf-8")
        assert cases_by_project[row["project_id"]] not in serialized
        assert "/description/" not in serialized
        assert "/fixed/" not in serialized
        assert "evaluation-reference" not in serialized


def test_pb0_stops_at_first_failed_gate() -> None:
    result = load_json(EXP / "evaluation/stage-evaluation-PB-0-v1.json")
    assert result["status"] == "stopped_at_first_failed_gate"
    assert result["gate_status"] == "fail"
    assert result["first_failure"] == "traitforge-m17/M17"
    assert result["metrics"]["taint_recovered"] == 2
    assert result["metrics"]["taint_total"] == 3
    assert result["metrics"]["accepted_model_turns"] == 3
    assert result["metrics"]["started_model_turns"] == 3
    assert result["metrics"]["remaining_unrun_tasks"] == 33
    assert result["stopped_before"]["later_stages"] == ["PB-1", "PB-2", "PB-3"]
    assert result["separation_controls"]["completed"] == 0

    outcomes = {row["semantic_family"]: row for row in result["target_outcomes"]}
    assert outcomes["ethena-m1/M-01"]["status"] == "recovered"
    assert outcomes["lens-m8/M-08"]["status"] == "recovered"
    assert outcomes["traitforge-m17/M17"]["status"] == "failed"
    assert outcomes["traitforge-m17/M17"]["verdicts"][0]["resolved_direction"] == "none"


def test_only_three_model_turns_started_and_no_later_stage_exists() -> None:
    metadata = list((EXP / "results/raw").glob("PB-0*/*/metadata.json"))
    started = [load_json(path) for path in metadata if load_json(path).get("turn_started")]
    assert len(started) == 3
    assert all(row["turn_completed"] for row in started)
    assert len(list((EXP / "results/raw").glob("PB-0*/*/verdict.json"))) == 3
    for stage in ("PB-1", "PB-2", "PB-3"):
        assert not (EXP / f"results/raw/{stage}").exists()


def test_failed_claim_exposes_non_atomic_grouping() -> None:
    bundle = load_json(EXP / "results/claims/PB-0/pb53-163dfea1206ed352.json")
    claim = next(row for row in bundle["claims"] if row["claim_id"] == "claim-2064f09764790229")
    affected = next(row["expression"] for row in claim["principals"] if row["role"] == "affected_subject")
    assert "formal(owner)@IERC721.isApprovedForAll(address,address)" in affected
    assert "initialOwners[tokenId]" in affected
    assert "formal(account)@ERC20._burn(address,uint256)" in affected
    assert len(claim["effect_catalog_refs"]) == 7

    verdict = load_json(
        EXP / "results/raw/PB-0-v1.1/pipeline-5394e76374079efd-taint/verdict.json"
    )
    assert verdict["mechanism_state"] == "refuted"
    assert verdict["resolved_direction"] == "none"
    assert "payout" in verdict["expected_relation_assessment"]["statement"].lower()


def test_manifest_bindings_match() -> None:
    manifest = load_json(EXP / "manifest.json")
    assert manifest["status"] == "complete_stopped_at_pb0_gate_failure"
    for binding in manifest["bindings"].values():
        assert sha256_file(ROOT / binding["path"]) == binding["sha256"]
