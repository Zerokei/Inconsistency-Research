from __future__ import annotations

import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/54-binding-replacement-detector"
sys.path.insert(0, str(EXP / "tools"))

from common54 import load_json, sha256_file  # noqa: E402


def claim_bundles(stage: str = "BR-1") -> list[dict]:
    index = load_json(EXP / f"results/claim-index-{stage}.json")
    return [load_json(ROOT / row["path"]) for row in index["projects"]]


def test_scope_is_replacement_only_and_ethena_is_deferred_not_deleted() -> None:
    cohort = load_json(EXP / "config/cohort-v1.json")
    assert cohort["scope"]["delta_kinds"] == ["replace"]
    assert cohort["scope"]["excluded_delta_kinds"] == ["missing", "extra"]
    deferred = cohort["deferred_from_experiment_denominator"]
    assert [(row["case_id"], row["finding_id"]) for row in deferred] == [("ethena-m1", "M-01")]
    assert "remains in the GT dataset" in deferred[0]["reason"]
    assert (ROOT / "datasets/test_cases/ethena-m1").is_dir()


def test_upstream_artifacts_and_registered_sources_are_hash_bound() -> None:
    cohort = load_json(EXP / "config/cohort-v1.json")
    assert sha256_file(ROOT / cohort["dataset_manifest"]["path"]) == cohort["dataset_manifest"]["sha256"]
    for binding in cohort["upstream"].values():
        assert sha256_file(ROOT / binding["path"]) == binding["sha256"]
    upstream_index = load_json(ROOT / cohort["upstream"]["ir_index"]["path"])
    selected = {
        project["project_id"]
        for stage in cohort["stages"]
        for project in stage["added_projects"]
    }
    for row in upstream_index["projects"]:
        if row["project_id"] not in selected:
            continue
        assert sha256_file(ROOT / row["ir"]["path"]) == row["ir"]["sha256"]
        for source in row["registered_sources"]:
            assert sha256_file(ROOT / source["path"]) == source["sha256"]


def test_relation_and_claim_indexes_are_hash_bound() -> None:
    relation_index = load_json(EXP / "results/relation-index-v1.json")
    for row in relation_index["projects"]:
        assert sha256_file(ROOT / row["path"]) == row["sha256"]
    for stage in ("BR-0", "BR-1"):
        index = load_json(EXP / f"results/claim-index-{stage}.json")
        assert sha256_file(ROOT / index["relation_index"]["path"]) == index["relation_index"]["sha256"]
        for row in index["projects"]:
            assert sha256_file(ROOT / row["path"]) == row["sha256"]


def test_every_claim_is_one_atomic_replacement_relation() -> None:
    required = {
        "schema_version", "claim_id", "project_ref", "origin", "delta_kind",
        "carrier_kind", "consumer", "observed_binding", "competing_binding",
        "controlled_continuation", "separation_condition", "benign_hypotheses",
        "open_obligations", "source_refs",
    }
    for bundle in claim_bundles():
        for claim in bundle["claims"]:
            assert set(claim) == required
            assert claim["schema_version"] == "authorization-binding-replacement-claim-v1"
            assert claim["delta_kind"] == "replace"
            assert claim["origin"]["fact_query_id"] in {
                "call_formal_contrast", "authority_reference_contrast", "keyed_state_subject_contrast"
            }
            assert isinstance(claim["observed_binding"], dict)
            assert isinstance(claim["competing_binding"], dict)
            assert isinstance(claim["observed_binding"]["expression"], str)
            assert isinstance(claim["competing_binding"]["expression"], str)
            assert claim["observed_binding"]["producer_ref"] != claim["competing_binding"]["producer_ref"]
            assert claim["observed_binding"]["normalized_expression"] != claim["competing_binding"]["normalized_expression"]
            assert len(claim["source_refs"]) >= 2


def test_production_claims_do_not_contain_evaluator_identity() -> None:
    forbidden_keys = {"case_id", "finding_id", "semantic_family", "oracle", "expected_verdict"}
    case_ids = {"lens-m8", "traitforge-m17", "traitforge-h6", "malt-m5", "olas-h2", "ethena-m1"}
    for stage in ("BR-0", "BR-1"):
        index = load_json(EXP / f"results/claim-index-{stage}.json")
        for row in index["projects"]:
            path = ROOT / row["path"]
            bundle = load_json(path)
            serialized = path.read_text(encoding="utf-8")
            assert forbidden_keys.isdisjoint(bundle)
            assert not any(case_id in serialized for case_id in case_ids)
            assert "/description/" not in serialized
            assert "/fixed/" not in serialized


def test_static_atomic_tuple_gates_pass_without_overflow() -> None:
    expected = {
        "BR-0": {"recovered": 2, "total": 2, "total_claims": 90, "max_claims_per_project": 70},
        "BR-1": {"recovered": 5, "total": 5, "total_claims": 184, "max_claims_per_project": 70},
    }
    for stage, values in expected.items():
        result = load_json(EXP / f"evaluation/candidate-evaluation-{stage}-v1.json")
        assert result["gate_status"] == "pass"
        for key, value in values.items():
            assert result["metrics"][key] == value
        assert result["metrics"]["candidate_recall"] == 1.0
        assert result["metrics"]["overflow"] is False
    assert load_json(EXP / "evaluation/candidate-evaluation-BR-1-v1.json")["metrics"]["deferred_not_counted"] == 1


def test_target_matches_are_carrier_diverse_and_tuple_complete() -> None:
    result = load_json(EXP / "evaluation/candidate-evaluation-BR-1-v1.json")
    assert all(row["status"] == "recovered" for row in result["outcomes"])
    assert all(row["matching_claims"] for row in result["outcomes"])
    for outcome in result["outcomes"]:
        assert all(all(match["checks"].values()) for match in outcome["matching_claims"])
    oracle = load_json(EXP / "evaluation/oracle-BR-1-v1.json")
    assert {row["carrier_kind"] for row in oracle["positives"]} == {
        "call_formal", "authority_reference", "keyed_state_subject"
    }


def test_no_model_turn_was_started() -> None:
    relation_index = load_json(EXP / "results/relation-index-v1.json")
    assert relation_index["model_calls"] == 0
    for stage in ("BR-0", "BR-1"):
        assert load_json(EXP / f"results/claim-index-{stage}.json")["model_calls"] == 0
    assert not (EXP / "results/raw").exists()


def test_manifest_bindings_and_source_snapshots_match() -> None:
    manifest = load_json(EXP / "manifest.json")
    assert manifest["status"] == "static_replacement_path_complete"
    for binding in manifest["bindings"].values():
        assert sha256_file(ROOT / binding["path"]) == binding["sha256"]
    for project in manifest["dataset"]["projects"]:
        for source in project["registered_sources"]:
            assert sha256_file(ROOT / source["path"]) == source["sha256"]

