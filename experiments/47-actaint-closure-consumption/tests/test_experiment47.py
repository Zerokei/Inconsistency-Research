from __future__ import annotations

import importlib.util
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))

import run_model  # noqa: E402
from common47 import load_json, repo_path  # noqa: E402


def test_config_and_paired_inputs() -> None:
    config = run_model.config()
    assert len(config["execution_order"]) == 48
    index = run_model.input_index(config)
    assert index["summary"]["packets"] == 48
    audit = load_json(ROOT / "results/input-audit-v1.json")
    assert audit["status"] == "pass"
    assert audit["checks"]["paired_source_payloads_identical"] == "24/24"
    assert audit["summary"] if "summary" in audit else True


def test_source_and_closure_only_differ_by_relation_and_identity() -> None:
    audit = load_json(ROOT / "results/input-audit-v1.json")
    for pair in audit["pairs"]:
        source = load_json(repo_path(pair["arms"]["SOURCE"]["path"]))
        closure = load_json(repo_path(pair["arms"]["CLOSURE"]["path"]))
        assert "relation" not in source
        relation = closure.pop("relation")
        source.pop("task_id")
        closure.pop("task_id")
        assert source == closure
        assert relation


def test_prepare_all_sink_requests_is_deterministic() -> None:
    first = run_model.prepare_all_sinks()
    second = run_model.prepare_all_sinks()
    assert first == second
    assert len(first) == 48
    for path in first:
        request = load_json(path)
        assert request["stage"] == "sink"
        assert request["allowed_tools"] == []


def test_sink_and_taint_validation() -> None:
    request_path = run_model.prepare_all_sinks()[0]
    request = load_json(request_path)
    first_window = request["source_windows"][0]
    ref = f"{first_window['source_id']}:L{first_window['start']}"
    sink = {
        "schema_version": "actaint-closure-sink-output-v1",
        "task_id": request["task_id"],
        "status": "sinks_identified",
        "sinks": [{
            "sink_id": "K1", "function": "f", "entrypoints": ["f"], "principals": ["msg.sender"],
            "protected_object": "x", "affected_subject": "subject", "effect": "write x",
            "sensitivity_reason": "controls x", "source_refs": [ref], "uncertainties": [],
        }],
        "review_summary": "one source-supported sink", "unresolved_evidence": [],
    }
    run_model.validate_sink_output(request, sink)


def test_cross_contract_subset_is_nonempty_and_frozen() -> None:
    audit = load_json(ROOT / "results/input-audit-v1.json")
    cross = [row for row in audit["pairs"] if row["relation_stats"]["cross_contract_relation"]]
    assert len(cross) == 12
    assert sum(row["task_kind"] == "finding" for row in cross) == 7
    assert sum(row["task_kind"] == "legal_control" for row in cross) == 5
    assert sum(row["relation_stats"]["cross_file_relation"] for row in audit["pairs"]) == 0


def test_completed_run_and_recovery_are_accounted_once() -> None:
    recovery = load_json(ROOT / "results/citation-recovery-v1.json")
    assert recovery["status"] == "complete"
    assert len(recovery["records"]) == 4
    assert {row["stage"] for row in recovery["records"]} == {"sink", "taint"}

    summary = load_json(ROOT / "results/model-summary-v1.json")
    assert summary["status"] == "complete_unadjudicated"
    assert summary["scope"]["relations"] == 24
    assert summary["scope"]["pipelines"] == 48
    assert summary["scope"]["model_turns"] == 96
    assert summary["scope"]["recovered_stages_without_model_rerun"] == 5


def test_strict_adjudication_preserves_paired_claim_boundary() -> None:
    adjudication = load_json(ROOT / "evaluation/adjudication-v1.json")
    assert adjudication["status"] == "complete"
    assert len(adjudication["rows"]) == 48
    assert len(adjudication["pairs"]) == 24
    assert adjudication["summary"]["SOURCE"]["finding_strict"]["tp"] == 8
    assert adjudication["summary"]["CLOSURE"]["finding_strict"]["tp"] == 8
    assert adjudication["summary"]["SOURCE"]["control_strict"]["fp"] == 1
    assert adjudication["summary"]["CLOSURE"]["control_strict"]["fp"] == 1
    assert adjudication["paired_effect"]["finding_strict_improvements"] == 0
    assert adjudication["paired_effect"]["finding_path_improvements"] == 1
