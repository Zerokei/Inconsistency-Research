from __future__ import annotations

import hashlib
import json
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/35-fixed-detector-validation"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_frozen_detector_bindings() -> None:
    config = load(EXP_DIR / "config/detector-v1.json")
    assert config["status"] == "frozen_before_materialization"
    assert config["model_calls"] == 0
    for section in ("detector_identity", "data_bindings", "selection_bindings"):
        for binding in config[section].values():
            if isinstance(binding, dict) and "path" in binding:
                path = REPO_ROOT / binding["path"]
                assert digest(path) == binding["sha256"]
    assert config["model_policy"] == {
        "model": "gpt-6-luna",
        "reasoning_effort": "high",
        "tools": False,
        "concurrency": 1,
        "automatic_semantic_retries": 0,
        "failure_policy": "A started failed turn is unknown and is not semantically resampled. Only a pre-turn transport failure may use a byte-identical retry.",
    }


def test_validation_selection_is_project_disjoint_and_stratified() -> None:
    selection = load(EXP_DIR / "selection/validation-v1.json")
    cases = selection["cases"]
    assert len(cases) == 16
    assert len({item["case_id"] for item in cases}) == 16
    assert len({item["sample_id"] for item in cases}) == 16
    assert {item["sample_id"] for item in cases}.isdisjoint(
        {"sample-001", "sample-002", "sample-052", "sample-073", "sample-083", "sample-30"}
    )
    counts = {}
    for item in cases:
        counts[item["stratum"]] = counts.get(item["stratum"], 0) + 1
    assert counts == {
        "ownership_consent": 3,
        "governance_control": 3,
        "issuance_credential": 3,
        "trusted_source": 3,
        "delegated_execution": 2,
        "relation_only": 2,
    }
    assert sum(item["direction"] == "blocked" for item in cases) == 2


def test_materialization_and_isolation() -> None:
    index = load(EXP_DIR / "results/task-index-v1.json")
    assert index["status"] == "materialized_zero_model"
    assert index["totals"] == {
        "projects": 24,
        "atoms": 100,
        "packets": 44,
        "model_input_bytes": 795078,
        "source_bytes": 540227,
    }
    assert index["production_isolation"] == {"violation_count": 0, "violations": []}
    assert index["model_calls"] == 0
    for row in index["packets"]:
        for key in ("packet", "model_input"):
            path = REPO_ROOT / row[key]["path"]
            assert digest(path) == row[key]["sha256"]


def test_static_gate_stops_model_run() -> None:
    evidence = load(EXP_DIR / "evaluation/evidence-sufficiency-v1.json")
    assert evidence["summary"]["validation"] == {
        "targets": 16,
        "scheduled_projects": 15,
        "focus_retained": 6,
        "evidence_complete": 4,
        "evidence_complete_rate": 0.25,
    }
    assert evidence["summary"]["checkpoint"]["evidence_complete"] == 0
    assert evidence["summary"]["controls"]["evidence_complete"] == 3
    gate = load(EXP_DIR / "config/model-gate-v1.json")
    assert gate["status"] == "stopped_before_model_due_to_static_gate"
    assert gate["predeclared_gate"]["minimum"] == 0.9
    assert gate["observed"]["validation_evidence_complete_rate"] == 0.25
    assert gate["actual_model_calls"] == 0
    assert not (EXP_DIR / "requests").exists()
    assert not (EXP_DIR / "results/raw").exists()


def test_manifest_binds_final_artifacts() -> None:
    manifest = load(EXP_DIR / "manifest.json")
    assert manifest["status"] == "complete_static_gate_failed_no_model"
    assert manifest["main_model_calls"] == 0
    assert manifest["result"]["validation_evidence_complete_rate"] == 0.25
    assert manifest["result"]["static_gate_passed"] is False
    for binding in manifest["bindings"].values():
        assert digest(REPO_ROOT / binding["path"]) == binding["sha256"]
