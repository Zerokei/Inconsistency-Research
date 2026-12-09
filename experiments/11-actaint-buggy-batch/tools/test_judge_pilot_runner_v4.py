from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest


SCRIPT = Path(__file__).with_name("judge_pilot_runner_v4.py")
SPEC = importlib.util.spec_from_file_location("judge_pilot_runner_v4_tests", SCRIPT)
runner = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(runner)


@pytest.fixture(scope="module")
def plan():
    return runner.make_plan()


def test_plan_is_offline_exact_five_pending_and_preserves_budget(plan):
    assert plan["mode"] == "offline_prepare_only"
    assert plan["authorization"]["live_execution_authorized"] is False
    assert tuple(plan["pending_sample_ids"]) == runner.PENDING
    assert len(plan["selection"]) == 10
    assert plan["limits"] == {
        "max_total_cli_tasks": 60, "started_before_v4": 17, "max_new_cli_tasks": 43,
        "per_case_total_cap": 12, "request_timeout_seconds": 300,
        "cumulative_token_soft_checkpoint": 1_200_000,
        "soft_checkpoint_authorized": False, "max_input_chars": 500000,
    }
    assert plan["runtime"]["protocol_id"] == "actaint-screen-local-read-v4"
    assert plan["runtime"]["entry_module"] == "judge_local_read_v4"
    assert plan["model"] == {"name": "gpt-6-astra", "reasoning_effort": "high",
                             "scope": "five_pending_cases_only"}
    assert plan["model_scope"]["mixed_model_pilot"] is False


def test_plan_model_is_single_explicit_supported_model():
    for model in ("gpt-6.1-sol", "gpt-6.1-terra"):
        selected = runner.make_plan(model)
        assert selected["model"] == {"name": model, "reasoning_effort": "high",
                                      "scope": "five_pending_cases_only"}
        assert selected["model_scope"]["mixed_model_pilot"] is True
        assert selected["model_scope"]["single_model_cost_estimate_allowed"] is False
        assert len({x["sample_id"] for x in selected["selection"]}) == 10
    with pytest.raises(runner.PilotError, match="Model must be one"):
        runner.make_plan("gpt-6-astra+gpt-6.1-terra")


def test_offline_recovery_manifest_binds_result_and_attestation():
    recovery = runner.verify_offline_recovery()
    assert recovery["model_calls"] == recovery["docker_calls"] == 0
    assert recovery["semantic_status"] == "insufficient_evidence_pending_human_review"


def test_usage_ledger_keeps_one_old_unknown_and_all_started_tasks(plan):
    ledger = runner.build_usage_ledger(runner.PARENT_RUN, plan["selection"])
    assert len(ledger["entries"]) == 17
    assert ledger["parent_totals"] == {
        "started_cli_tasks": 17, "known_tokens": 330727, "unknown_usage_tasks": 1,
    }
    assert len({(x["sample_id"], x["stable_task_id"]) for x in ledger["entries"]}) == 17
    unknown = [x for x in ledger["entries"] if not x["usage_known"]]
    assert len(unknown) == 1
    assert unknown[0]["sample_id"] == "sample-213c65db8aa8a3546304"
    assert unknown[0]["stage"] == "match_lenient"
    assert unknown[0]["stage_key"] == "match_lenient:ae00af7f294a74a31c686250fc3728fe2d5498ea6ab369d9a4dcd0c32b45dfad"
    assert unknown[0]["usage"] is None
    assert all(x["stage_key"] for x in ledger["entries"])
    assert all(x["raw_meta"]["root_id"] == "parent_v3" for x in ledger["entries"])


def test_effective_map_preserves_recovered_screen_and_pending_cases(plan):
    effective = runner.build_effective_map(runner.PARENT_RUN, plan["selection"])
    cases = {x["sample_id"]: x for x in effective["effective_cases"]}
    assert len(cases) == 10
    assert {sid for sid, row in cases.items() if row["case_status"] == "pending"} == set(runner.PENDING)
    assert sum(row["case_status"] in {"completed", "completed_zero_task_no_report"}
               for row in cases.values()) == 5
    assert cases["sample-c460de0a903391c7b5b5"]["case_status"] == "completed_zero_task_no_report"
    repaired = cases["sample-213c65db8aa8a3546304"]
    assert repaired["case_status"] == "completed"
    assert repaired["human_review_status"] == "pending_insufficient_evidence_review"
    screens = [x for x in repaired["effective_stages"] if x["stage"] == "screen"]
    assert len(screens) == 2
    recovered = next(x for x in screens if x["status"] == "validated_offline_recovery")
    assert recovered["raw_meta"]["root_id"] == "parent_v3"
    assert recovered["usage"]["known"] is True
    assert len(recovered["recovery_artifacts"]) == 3
    assert all(ref["root_id"] == "offline_recovery" for ref in recovered["recovery_artifacts"])
    assert effective["cost_estimability"]["available"] is False


def test_real_prepare_and_check_in_temporary_directory_then_detect_tamper(tmp_path, monkeypatch):
    output = tmp_path / "v4-prepared"
    result = runner.prepare(output)
    assert result["valid"] is True
    assert result["new_model_calls"] == 0
    assert result["new_docker_calls"] == 0
    assert runner.verify_prepared(output)["pending_cases"] == 5
    (output / "unexpected.txt").write_text("unbound")
    with pytest.raises(runner.PilotError, match="top-level inventory"):
        runner.verify_prepared(output)
    (output / "unexpected.txt").unlink()
    ledger_path = output / "usage-ledger.json"
    ledger = json.loads(ledger_path.read_text())
    ledger["new_v4_tasks"] = 1
    ledger_path.write_text(json.dumps(ledger))
    with pytest.raises(runner.PilotError, match="Prepared bundle artifact changed"):
        runner.verify_prepared(output)


def test_cli_has_no_execution_entrypoint():
    with pytest.raises(SystemExit) as exc:
        runner.main(["--help"])
    assert exc.value.code == 0
    # A model-dispatch command is intentionally absent from this preparation-only version.
    with pytest.raises(SystemExit) as unknown:
        runner.main(["run", "--execute"])
    assert unknown.value.code == 2
