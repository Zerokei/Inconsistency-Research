from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/58-abr2-effect-subject-detection"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_static_gate_and_external_reachability() -> None:
    index = load(EXP / "results/static-index-v1.json")
    assert index["metrics"] == {
        "project_count": 2,
        "legacy_replacement_claim_count": 73,
        "effect_subject_candidate_count": 16,
        "max_candidates_per_project": 8,
        "overflow": False,
        "model_calls": 0,
    }
    for row in index["projects"]:
        bundle = load(ROOT / row["candidate_bundle"]["path"])
        assert all(candidate["claim"]["consumer"]["entrypoint_refs"] for candidate in bundle["candidates"])
        assert all("externally_reachable_entry" in candidate["candidate_signals"] for candidate in bundle["candidates"])


def test_static_oracle_recovery() -> None:
    evaluation = load(EXP / "evaluation/static-evaluation-v1.json")
    assert evaluation["metrics"]["legacy_static_target_recovery"] == 0
    assert evaluation["metrics"]["effect_subject_static_target_recovery"] == 2
    assert all(row["status"] == "recovered" for row in evaluation["relations"])


def test_task_population_and_effect_projection() -> None:
    index = load(EXP / "results/task-index-v1.json")
    assert index["metrics"] == {
        "production_candidate_tasks": 16,
        "legal_control_tasks": 2,
        "total_tasks": 18,
    }
    rows = {row["relation_id"]: row for row in index["tasks"]}
    assert rows["candidate-br-claim-816e4e7d3a9212a8"]["effect_resolution"]["primary_effect_object"] == "tokenData.owner"
    assert rows["candidate-br-claim-f7e0e31d871e4517"]["effect_resolution"]["primary_effect_object"] == "Vault._mint(address,uint256)"
    assert "safeTransfer" in rows["control-bend-redeem-last-bidder"]["effect_resolution"]["primary_effect_object"]
    assert rows["control-vault-funded-deposit-receiver"]["effect_resolution"]["primary_effect_object"] == "Vault._mint(address,uint256)"


def test_model_tasks_do_not_contain_evaluation_labels() -> None:
    index = load(EXP / "results/task-index-v1.json")
    forbidden = ("benddao-h7", "vault-h4", '"expected_direction"', '"arm"', "ground truth")
    for row in index["tasks"]:
        text = (ROOT / row["input"]["path"]).read_text(encoding="utf-8").lower()
        assert not any(marker in text for marker in forbidden)


def test_frozen_v2_bindings() -> None:
    config = load(EXP / "config/run-ABR2-GATE-v2.json")
    assert config["planned_tasks"] == 18
    assert len(config["execution_order"]) == 18
    assert config["automatic_semantic_retries"] == 0
    for value in config["bindings"].values():
        assert digest(ROOT / value["path"]) == value["sha256"]


def test_all_v2_turns_are_complete_once() -> None:
    config = load(EXP / "config/run-ABR2-GATE-v2.json")
    root = EXP / "results/raw/ABR2-GATE-v2"
    for row in config["execution_order"]:
        metadata = load(root / f"{row['pipeline_id']}-taint/metadata.json")
        assert metadata["turn_started"] is True
        assert metadata["turn_completed"] is True
        assert metadata["exit_code"] == 0
        assert metadata["usage"]["input_tokens"] > 0


def test_adjudication_and_evaluation() -> None:
    adjudicated = load(EXP / "results/adjudicated-v2/index.json")
    assert adjudicated["metrics"] == {
        "raw_turns": 18,
        "core_accepted": 18,
        "strict_auxiliary_accepted": 3,
        "confirmed": 2,
        "conditional": 1,
        "refuted": 15,
    }
    evaluation = load(EXP / "evaluation/evaluation-v2.json")
    metrics = evaluation["metrics"]
    assert metrics["target_relations_recovered"] == metrics["target_relations_total"] == 2
    assert metrics["target_branches_confirmed"] == 2
    assert metrics["target_branches_total"] == 3
    assert metrics["production_candidates_confirmed"] == 2
    assert metrics["extra_confirmed_candidates"] == 0
    assert metrics["legal_control_false_positives"] == 0


def test_v1_protocol_failure_is_preserved() -> None:
    root = EXP / "results/raw/ABR2-GATE-v1"
    metadata = [load(path) for path in root.glob("*/metadata.json")]
    assert len(metadata) == 11
    assert sum(row["status"] == "failed" for row in metadata) == 10
    assert sum(row["status"] == "running" and not row["turn_started"] for row in metadata) == 1
    assert all(row.get("usage") is None for row in metadata)
