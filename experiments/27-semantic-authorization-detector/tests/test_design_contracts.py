import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments" / "27-semantic-authorization-detector"


def load(path: Path):
    return json.loads(path.read_text())


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_three_interface_schemas_are_bound_and_distinct():
    expected = {
        "semantic-detector-request-v1.schema.json": "semantic-detector-request-v1",
        "relational-detector-request-v1.schema.json": "relational-detector-request-v1",
        "authorization-claim-v1.schema.json": "authorization-claim-v1",
    }
    for name, schema_id in expected.items():
        schema = load(EXP / "schema" / name)
        assert schema["$id"] == schema_id
        assert schema["$schema"].endswith("2020-12/schema")
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is False


def test_detector_requests_exclude_evaluation_and_cross_detector_inputs():
    semantic = load(EXP / "schema" / "semantic-detector-request-v1.schema.json")
    relational = load(EXP / "schema" / "relational-detector-request-v1.schema.json")
    semantic_forbidden = set(
        semantic["properties"]["analysis_contract"]["properties"]["forbidden_inputs"]["items"]["enum"]
    )
    relational_forbidden = set(
        relational["properties"]["analysis_contract"]["properties"]["forbidden_inputs"]["items"]["enum"]
    )
    common = {"ground_truth", "finding_report", "fixed_source", "preclassification", "case_identity"}
    assert common <= semantic_forbidden
    assert common <= relational_forbidden
    assert "other_detector_output" in semantic_forbidden
    assert "semantic_detector_output" in relational_forbidden


def test_micro_selection_bindings_and_stratification():
    selection = load(EXP / "selection" / "micro-development-v1.json")
    manifest_path = ROOT / selection["bindings"]["dataset_manifest"]["path"]
    preclass_path = ROOT / selection["bindings"]["preclassification"]["path"]
    handoff_path = ROOT / selection["bindings"]["static_handoff_index"]["path"]
    assert sha256(manifest_path) == selection["bindings"]["dataset_manifest"]["sha256"]
    assert sha256(preclass_path) == selection["bindings"]["preclassification"]["sha256"]
    assert sha256(handoff_path) == selection["bindings"]["static_handoff_index"]["sha256"]

    anchors = selection["anchor_findings"]
    semantic = [item for item in anchors if item["role"] == "semantic_anchor"]
    assert {item["primary"] for item in semantic} == {
        "governance_control",
        "ownership_consent",
        "issuance_credential",
        "trusted_source",
        "delegated_execution",
    }
    assert [item["primary"] for item in anchors].count("relation_only") == 1
    assert len(selection["all_exposed_ground_truth"]) == 10
    assert len(selection["case_bindings"]) == 6
    assert len(selection["legitimate_controls"]) == 4


def test_selected_sources_and_samples_match_frozen_registry():
    selection = load(EXP / "selection" / "micro-development-v1.json")
    manifest = load(ROOT / "datasets" / "manifest.json")
    handoff = load(ROOT / "experiments" / "26-static-to-llm-handoff" / "results" / "all-v1" / "run-index.json")
    cases = {case["case_id"]: case for case in manifest["cases"]}
    samples = {sample["case_id"]: sample for sample in handoff["samples"]}
    selected_case_ids = {binding["case_id"] for binding in selection["case_bindings"]}
    selected_projects = {binding["project"] for binding in selection["case_bindings"]}
    selected_source_hashes = {
        source_hash
        for binding in selection["case_bindings"]
        for source_hash in binding["source_sha256"]
    }
    for binding in selection["case_bindings"]:
        case = cases[binding["case_id"]]
        assert case["status"] == "classified"
        assert case["project"] == binding["project"]
        assert [source["sha256"] for source in case["source_files"]] == binding["source_sha256"]
        assert samples[binding["case_id"]]["sample_id"] == binding["sample_id"]
        assert samples[binding["case_id"]]["status"] == "success"

    connected_cases = {
        case["case_id"]
        for case in manifest["cases"]
        if case["status"] == "classified"
        and (
            case["project"] in selected_projects
            or any(source["sha256"] in selected_source_hashes for source in case["source_files"])
        )
    }
    assert connected_cases == selected_case_ids


def test_draft_prompt_contains_no_selected_identity_or_preclassification_label():
    prompt = (EXP / "prompts" / "semantic-direct-v0-draft.md").read_text().lower()
    selection = load(EXP / "selection" / "micro-development-v1.json")
    forbidden = {
        item["case_id"].lower() for item in selection["case_bindings"]
    } | {
        item["project"].lower() for item in selection["case_bindings"]
    } | {
        "governance_control",
        "ownership_consent",
        "issuance_credential",
        "trusted_source",
        "delegated_execution",
        "relation_only",
    }
    assert not [term for term in forbidden if term in prompt]


def test_v2_prompt_is_case_neutral_and_separates_candidates_from_confirmation():
    prompt = (EXP / "prompts" / "semantic-decision-v2.md").read_text().lower()
    selection = load(EXP / "selection" / "micro-development-v1.json")
    forbidden = {
        item["case_id"].lower() for item in selection["case_bindings"]
    } | {
        item["project"].lower() for item in selection["case_bindings"]
    } | {
        "governance_control",
        "ownership_consent",
        "issuance_credential",
        "trusted_source",
        "delegated_execution",
        "relation_only",
    }
    assert not [term for term in forbidden if term in prompt]
    assert "候选不是已确认漏洞" in prompt
    assert "semantic-direct-v2" in prompt
    assert "requires_project_semantics" in prompt
    assert "requires_deployment" in prompt


def test_manifest_artifact_hashes_are_frozen():
    manifest = load(EXP / "manifest.json")
    assert manifest["current_result"]["detector_implemented"] is True
    assert manifest["current_result"]["micro_run_complete"] is True
    assert manifest["current_result"]["micro_gate"] == "failed"
    assert manifest["current_result"]["enter_checkpoint"] is False
    assert manifest["micro_run"]["model_turns_with_usage"] == 13
    for artifact in manifest["artifacts"]:
        path = ROOT / artifact["path"]
        assert path.stat().st_size == artifact["bytes"]
        assert sha256(path) == artifact["sha256"]


def test_v2_manifest_artifact_hashes_are_frozen():
    manifest = load(EXP / "manifest-v2.json")
    assert manifest["status"] == "development_complete_checkpoint_gate_failed"
    assert manifest["run"]["project_turns_completed_with_usage"] == 6
    assert manifest["evaluation"]["enter_checkpoint"] is False
    assert manifest["evaluation"]["all_exposed_gt"] == {
        "hit": 2,
        "miss": 1,
        "unknown": 7,
    }
    for artifact in manifest["artifacts"]:
        path = ROOT / artifact["path"]
        assert path.stat().st_size == artifact["bytes"]
        assert sha256(path) == artifact["sha256"]

