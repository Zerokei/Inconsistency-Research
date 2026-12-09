from __future__ import annotations

import re
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/56-role-capability-effect-alignment"
TOOLS = EXP / "tools"
sys.path.insert(0, str(TOOLS))

from common56 import load_json, sha256_file, validate_pipeline_definition, validate_schema  # noqa: E402


SOURCE_REF_RE = re.compile(r"^(S[0-9]+):L([0-9]+)(?:-L([0-9]+))?$")


def index() -> dict:
    return load_json(EXP / "results/task-index-v1.json")


def task(row: dict) -> dict:
    return load_json(ROOT / row["input"]["path"])


def test_ra0_has_ten_complete_paired_packets() -> None:
    ra0 = load_json(EXP / "evaluation/ra0-v1.json")
    assert ra0["status"] == "pass"
    assert ra0["metrics"]["packets_complete"] == 10
    assert ra0["metrics"]["source_refs_valid"] == 10
    assert ra0["metrics"]["base_effects_preserved"] == 10
    assert ra0["metrics"]["label_leaks"] == 0
    assert ra0["metrics"]["model_calls"] == 0
    assert len(index()["tasks"]) == 10


def test_tasks_match_schema_and_frozen_claim_contract() -> None:
    schema = load_json(EXP / "schema/role-capability-effect-task-v1.schema.json")
    for row in index()["tasks"]:
        path = ROOT / row["input"]["path"]
        assert sha256_file(path) == row["input"]["sha256"]
        value = task(row)
        validate_schema(value, schema)
        validate_pipeline_definition(value["claim_snapshot"], "authorization_risk_claim")
        assert value["claim_id"] == row["claim_id"]
        assert value["project_id"] == row["project_id"]
        assert value["role_alignment"]["alignment_id"] == row["alignment_id"]


def test_role_and_capability_references_are_closed() -> None:
    for row in index()["tasks"]:
        alignment = task(row)["role_alignment"]
        roles = {item["role_id"] for item in alignment["roles"]}
        assert len(roles) >= 3
        refs = {alignment["checked_role_ref"]}
        for key in ("authority_role_refs", "affected_subject_refs", "executor_role_refs", "beneficiary_role_refs"):
            refs.update(alignment[key])
        assert refs <= roles
        for capability in alignment["capabilities"]:
            assert capability["grantee_ref"] in roles
            assert capability["grantor_ref"] is None or capability["grantor_ref"] in roles
        for constraint in alignment["constraints"]:
            for ref in (constraint["left_ref"], constraint["right_ref"]):
                assert not ref.startswith("role-") or ref in roles


def test_every_source_reference_is_in_range() -> None:
    def refs(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key == "source_refs":
                    yield from child
                else:
                    yield from refs(child)
        elif isinstance(value, list):
            for child in value:
                yield from refs(child)

    for row in index()["tasks"]:
        value = task(row)
        limits = {item["id"]: item["line_count"] for item in value["project"]["sources"]}
        for ref in refs(value["role_alignment"]):
            match = SOURCE_REF_RE.fullmatch(ref)
            assert match
            source_id, start, end = match.groups()
            assert source_id in limits
            assert 1 <= int(start) <= int(end or start) <= limits[source_id]


def test_base_claim_effects_are_preserved() -> None:
    for row in index()["tasks"]:
        value = task(row)
        base_effects = set(value["claim_snapshot"]["effect_catalog_refs"])
        protected = set(value["role_alignment"]["protected_effect"]["effect_refs"])
        assert base_effects <= protected


def test_general_closures_cover_the_five_failure_modes() -> None:
    rows = {item["relation_id"]: task(item)["role_alignment"] for item in index()["tasks"]}
    assert any("Guardian" in item["assertion"]["statement"] and "from" in item["assertion"]["statement"] for item in rows["relation-01"]["policy_witnesses"])
    assert {item["grantor_ref"] for item in rows["relation-03"]["capabilities"]} == {"role-token-owner"}
    assert rows["relation-05"]["checked_role_ref"] == "role-owner-admin"
    assert "role-configured-executor" in rows["relation-05"]["authority_role_refs"]
    assert {"source-effect:epoch-average", "source-effect:reward-throttle"} <= set(rows["relation-07"]["protected_effect"]["effect_refs"])
    assert any("messageSender" in item["assertion"]["statement"] for item in rows["relation-09"]["policy_witnesses"])


def test_model_tasks_do_not_contain_evaluation_labels() -> None:
    forbidden = [
        "lens-m8", "traitforge-m17", "traitforge-h6", "malt-m5", "olas-h2",
        '"arm"', '"expected_direction"', '"expected_authorization_status"',
        "legal-owner-transfer", "legal-owner-approval", "legal-owner-setter",
        "legal-self-bond", "legal-bridge-sender",
    ]
    for row in index()["tasks"]:
        text = (ROOT / row["input"]["path"]).read_text(encoding="utf-8").lower()
        assert all(value not in text for value in forbidden)


def test_deterministic_rebuild() -> None:
    result = subprocess.run(
        [sys.executable, str(TOOLS / "build_inputs.py"), "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_frozen_run_configuration() -> None:
    config = load_json(EXP / "config/run-RCE-GATE-v1.json")
    assert config["model"] == "gpt-6-luna"
    assert config["reasoning_effort"] == "high"
    assert config["concurrency"] == 1
    assert config["automatic_semantic_retries"] == 0
    assert config["max_tool_calls_per_turn"] == 40
    assert config["planned_tasks"] == 10
    assert config["max_transport_retries"] == 2
    for item in config["bindings"].values():
        assert sha256_file(ROOT / item["path"]) == item["sha256"]


def test_all_model_turns_and_frozen_gate_result_are_accounted_for() -> None:
    evaluation = load_json(EXP / "evaluation/evaluation-v1.json")
    metrics = evaluation["metrics"]
    assert evaluation["gate_status"] == "fail"
    assert metrics["started_model_turns"] == 10
    assert metrics["attempts"] == 10
    assert metrics["accepted_model_turns"] == 10
    assert metrics["target_authorization_direction_success"] == 3
    assert metrics["control_refutation_success"] == 5
    assert metrics["false_positives"] == 0
    assert metrics["exact_task_outputs"] == 10
    assert metrics["activation_exact"] == 9
    assert metrics["structural_outputs"] == 10


def test_expression_recoveries_preserve_raw_hashes_and_semantics() -> None:
    spec = load_json(EXP / "evaluation/expression-adjudication-spec-v1.json")
    assert len(spec["attempts"]) == 2
    for row in spec["attempts"]:
        root = ROOT / row["result_dir"]
        resolution = load_json(root / "resolution.json")
        metadata = load_json(root / "metadata.json")
        parsed = load_json(root / "parsed.json")
        assert metadata["status"] == "failed"
        assert metadata["turn_started"] is True and metadata["turn_completed"] is True
        assert resolution["resolution"] == "accepted_without_model_retry"
        assert resolution["semantic_output_modified"] is False
        assert resolution["model_retry_performed"] is False
        assert resolution["raw_metadata_sha256"] == sha256_file(root / "metadata.json") == row["metadata_sha256"]
        assert resolution["raw_output_sha256"] == sha256_file(root / "output.txt") == row["output_sha256"]
        assert resolution["tool_audit_sha256"] == sha256_file(root / "tool-audit.jsonl") == row["tool_audit_sha256"]
        assert parsed["authorization_status"] == resolution["authorization_status"]
        assert parsed["risk_direction"] == resolution["risk_direction"]


def test_run_inventory_binds_all_ten_attempts() -> None:
    inventory = load_json(EXP / "results/run-inventory-v1.json")
    assert inventory["request_count"] == 10
    assert inventory["attempt_count"] == 10
    assert sum(item["raw_status"] == "failed" for item in inventory["attempts"]) == 2
    assert sum(item["resolution"] == "accepted_without_model_retry" for item in inventory["attempts"]) == 2
    for request in inventory["requests"]:
        assert sha256_file(ROOT / request["artifact"]["path"]) == request["artifact"]["sha256"]
    for attempt in inventory["attempts"]:
        assert attempt["turn_started"] is True and attempt["turn_completed"] is True
        for artifact in attempt["files"]:
            assert sha256_file(ROOT / artifact["path"]) == artifact["sha256"]
