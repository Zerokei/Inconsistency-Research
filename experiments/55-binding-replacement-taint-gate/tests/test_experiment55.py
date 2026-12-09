from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/55-binding-replacement-taint-gate"
TOOLS = EXP / "tools"
sys.path.insert(0, str(TOOLS))

from common55 import load_json, normalize, sha256_file, validate_pipeline_definition  # noqa: E402


def task_index() -> dict:
    return load_json(EXP / "results/task-index-v1.json")


def oracle() -> dict:
    return load_json(EXP / "evaluation/oracle-v1.json")


def test_ten_paired_tasks() -> None:
    tasks = task_index()["tasks"]
    rows = oracle()["relations"]
    assert len(tasks) == 10
    assert sum(item["arm"] == "target" for item in rows) == 5
    assert sum(item["arm"] == "control" for item in rows) == 5
    assert {item["claim_id"] for item in tasks} == {item["claim_id"] for item in rows}


def test_claims_and_tasks_match_frozen_pipeline_schema() -> None:
    for row in task_index()["tasks"]:
        path = ROOT / row["input"]["path"]
        assert sha256_file(path) == row["input"]["sha256"]
        task = load_json(path)
        validate_pipeline_definition(task["claim_snapshot"], "authorization_risk_claim")
        validate_pipeline_definition(task, "taint_task")
        assert task["claim_sha256"] == sha256_file(ROOT / next(
            item["claim"]["path"]
            for item in load_json(EXP / "results/claim-index-v1.json")["claims"]
            if item["claim_id"] == row["claim_id"]
        ))


def test_effect_refs_are_real_catalog_effects() -> None:
    for row in task_index()["tasks"]:
        task = load_json(ROOT / row["input"]["path"])
        claim = task["claim_snapshot"]
        catalog = load_json(ROOT / f"experiments/53-principal-binding-detector-staged/results/catalog-v1/{row['project_id']}.json")
        known = {item["effect_id"] for item in catalog["effects"]}
        assert claim["effect_catalog_refs"]
        assert all(item.startswith("effect-") and item in known for item in claim["effect_catalog_refs"])
        frame_effects = {item for frame in claim["execution_hypothesis"]["frames"] for item in frame["effect_refs"]}
        assert frame_effects
        assert frame_effects <= set(claim["effect_catalog_refs"])


def test_trace_is_a_call_return_walk() -> None:
    ir_index = {item["project_id"]: item for item in load_json(ROOT / "experiments/53-principal-binding-detector-staged/results/ir-index-v1.json")["projects"]}
    for row in task_index()["tasks"]:
        task = load_json(ROOT / row["input"]["path"])
        frames = task["claim_snapshot"]["execution_hypothesis"]["frames"]
        ir = load_json(ROOT / ir_index[row["project_id"]]["ir"]["path"])
        names = {frame["name"]: frame["id"] for frame in ir["frames"]}
        edges = set()
        for frame in ir["frames"]:
            for record in frame["records"]:
                if record.get("kind") != "CALL":
                    continue
                targets = list(record.get("static_target_candidates") or [])
                if record.get("target"):
                    targets.append(record["target"])
                for target in targets:
                    if target in names:
                        edges.add((frame["id"], names[target]))
        ids = [item["frame_ref"].split(":", 1)[1] for item in frames]
        assert [item["ordinal"] for item in frames] == list(range(len(frames)))
        assert all((left, right) in edges or (right, left) in edges for left, right in zip(ids, ids[1:]))


def test_olas_effect_frontier_reaches_process_data() -> None:
    rows = {item["relation_id"]: item for item in load_json(EXP / "results/effect-resolution-v1.json")["relations"]}
    for relation_id in ("relation-09", "relation-10"):
        row = rows[relation_id]
        assert row["primary_effect_id"] == "effect-4ed7b324fb243891"
        assert row["primary_effect_object"] == "IStaking.deposit(uint256)"
        assert row["trace"][-1] == "frame:fn-2f78e347c0917feddf45"


def test_malt_control_contains_route_equality_witness() -> None:
    row = next(item for item in task_index()["tasks"] if item["relation_id"] == "relation-08")
    claim = load_json(ROOT / row["input"]["path"])["claim_snapshot"]
    statements = [item["statement"] for item in claim["witnesses"]]
    assert any("msg.sender is passed unchanged into formal account" in item for item in statements)
    assert claim["anchors"][0]["canonical_name"] == "Bonding.bond(uint256)"


def test_model_tasks_do_not_contain_evaluation_labels() -> None:
    forbidden = [
        "lens-m8",
        "traitforge-m17",
        "traitforge-h6",
        "malt-m5",
        "olas-h2",
        '"arm"',
        '"expected_direction"',
        "legal-owner-transfer",
        "legal-owner-approval",
        "legal-owner-setter",
        "legal-self-bond",
        "legal-bridge-sender",
    ]
    for row in task_index()["tasks"]:
        text = (ROOT / row["input"]["path"]).read_text(encoding="utf-8").lower()
        assert all(value not in text for value in forbidden)


def test_oracle_atom_matches_claim_without_entering_task_labels() -> None:
    rows = {item["claim_id"]: item for item in oracle()["relations"]}
    for task_row in task_index()["tasks"]:
        claim = load_json(ROOT / task_row["input"]["path"])["claim_snapshot"]
        expected = rows[task_row["claim_id"]]["expected_atom"]
        assert expected["object_ref"] == claim["observed_authorization"]["object_ref"]
        principals = {item["principal_id"]: item for item in claim["principals"]}
        assert normalize(expected["observed_expression"]) == normalize(principals[expected["observed_subject_ref"]]["expression"])
        assert normalize(expected["competing_expression"]) == normalize(principals[expected["expected_subject_ref"]]["expression"])


def test_deterministic_rebuild() -> None:
    result = subprocess.run(
        [sys.executable, str(TOOLS / "build_inputs.py"), "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_frozen_run_configuration() -> None:
    config = load_json(EXP / "config/run-BR-GATE-v1.json")
    assert config["model"] == "gpt-6-luna"
    assert config["reasoning_effort"] == "high"
    assert config["concurrency"] == 1
    assert config["automatic_semantic_retries"] == 0
    assert config["max_tool_calls_per_turn"] == 40
    assert config["planned_tasks"] == 10
    assert config["max_transport_retries"] == 2
    for item in config["bindings"].values():
        assert sha256_file(ROOT / item["path"]) == item["sha256"]


def test_all_model_turns_are_accounted_for_without_semantic_retry() -> None:
    evaluation = load_json(EXP / "evaluation/evaluation-v1.json")
    metrics = evaluation["metrics"]
    assert metrics["started_model_turns"] == 10
    assert metrics["attempts"] == 10
    assert metrics["accepted_model_turns"] == 10
    assert metrics["exact_atom_outputs"] == 10


def test_failed_query_log_validation_is_recovered_auditably() -> None:
    raw_root = EXP / "results/raw/BR-GATE-v1"
    resolutions = sorted(raw_root.glob("*/resolution.json"))
    assert len(resolutions) == 3
    for path in resolutions:
        resolution = load_json(path)
        metadata_path = path.parent / "metadata.json"
        output_path = path.parent / "output.txt"
        audit_path = path.parent / "tool-audit.jsonl"
        metadata = load_json(metadata_path)
        assert metadata["status"] == "failed"
        assert metadata["turn_started"] is True
        assert metadata["turn_completed"] is True
        assert metadata["errors"] == ["query log cites missing or failed query"]
        assert resolution["resolution"] == "accepted_without_model_retry"
        assert resolution["raw_metadata_sha256"] == sha256_file(metadata_path)
        assert resolution["raw_output_sha256"] == sha256_file(output_path)
        assert resolution["tool_audit_sha256"] == sha256_file(audit_path)
        assert resolution["superseded_queries"]


def test_observed_gate_result_is_frozen_explicitly() -> None:
    evaluation = load_json(EXP / "evaluation/evaluation-v1.json")
    metrics = evaluation["metrics"]
    assert evaluation["gate_status"] == "fail"
    assert metrics["target_mechanism_direction_success"] == 2
    assert metrics["target_confirmed_success"] == 0
    assert metrics["control_refutation_success"] == 5
    assert metrics["control_end_to_end_success"] == 5
    assert metrics["false_positives"] == 0
    assert metrics["valid_structural_outputs"] == 8


def test_run_inventory_binds_every_recorded_artifact() -> None:
    inventory = load_json(EXP / "results/run-inventory-v1.json")
    assert inventory["request_count"] == 10
    assert inventory["attempt_count"] == 10
    assert len(inventory["requests"]) == 10
    assert len(inventory["attempts"]) == 10
    for request in inventory["requests"]:
        assert sha256_file(ROOT / request["artifact"]["path"]) == request["artifact"]["sha256"]
    for attempt in inventory["attempts"]:
        assert attempt["turn_started"] is True
        assert attempt["turn_completed"] is True
        for artifact in attempt["files"]:
            assert sha256_file(ROOT / artifact["path"]) == artifact["sha256"]
