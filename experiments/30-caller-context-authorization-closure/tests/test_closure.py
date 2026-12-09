from __future__ import annotations

from pathlib import Path
import sys


EXP = Path(__file__).resolve().parents[1]
TOOLS = EXP / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from common30 import load_json, repo_path, sha256_file


def test_materialized_inputs_are_bound_and_isolated():
    for version in ("v1", "v2", "v3"):
        index = load_json(EXP / f"results/closures-{version}/index.json")
        assert index["production_isolation"]["violation_count"] == 0
        assert index["model_calls"] == 0
        assert {item["sample_id"] for item in index["tasks"]} == {
            "sample-002",
            "sample-041",
            "sample-054",
            "sample-30",
        }
        for row in index["tasks"]:
            for key in ("task", "model_input"):
                assert sha256_file(repo_path(row[key]["path"])) == row[key]["sha256"]


def test_context_protocols_are_mechanical_not_policy_labels():
    forbidden = ("finding_id", "expected_authorization", "ground_truth", "violation")
    for version in ("v1", "v2", "v3"):
        index = load_json(EXP / f"results/closures-{version}/index.json")
        for row in index["tasks"]:
            text = repo_path(row["model_input"]["path"]).read_text(encoding="utf-8").lower()
            assert all(item not in text for item in forbidden)
            task = load_json(repo_path(row["task"]["path"]))
            assert task["uncertainty"]["expected_authorization_inferred"] is False
            assert task["source_units"]
            assert task["entrypoints"]


def test_relation_level_gate_distinguishes_expansions():
    evaluation = load_json(EXP / "evaluation/evidence-v1.json")
    by_version = {item["version"]: item for item in evaluation["versions"]}
    assert by_version["v1"]["gate_passed"] is False
    assert by_version["v2"]["gate_passed"] is False
    assert by_version["v3"]["gate_passed"] is True
    assert by_version["v3"]["complete_relations"] == 4
    assert evaluation["model_calls"] == 0


def test_v3_carries_no_evaluation_material():
    requirements = (EXP / "evaluation/requirements-v1.json").read_text(encoding="utf-8")
    index = load_json(EXP / "results/closures-v3/index.json")
    for row in index["tasks"]:
        text = repo_path(row["model_input"]["path"]).read_text(encoding="utf-8")
        assert requirements not in text
        assert "benddao-h7-caller-to-bidder-binding" not in text
        assert "time-erc2771-multicall-suffix-loss" not in text
        assert "holograph-m1-direct-hook-suffix-confusion" not in text
        assert "mimo-h4-auth-read-dispatch-length-mismatch" not in text


def test_saved_model_run_is_complete_and_isolated():
    summary = load_json(EXP / "results/summary-v1.json")
    assert summary["model_run"]["completed_main_tasks"] == 4
    assert summary["model_run"]["failed_or_unknown"] == 0
    assert summary["model_run"]["tool_events"] == 0
    assert summary["model_run"]["semantic_retries"] == 0
    assert summary["model_run"]["candidate_count"] == 9
    assert summary["strict_evaluation"]["strict_hits"] == 1
    assert summary["strict_evaluation"]["strict_misses"] == 3


def test_manifest_artifacts_are_hash_bound():
    manifest = load_json(EXP / "manifest.json")
    assert manifest["status"] == "complete_static_gate_passed_semantic_gate_failed"
    for artifact in manifest["artifacts"]:
        assert sha256_file(repo_path(artifact["path"])) == artifact["sha256"]
