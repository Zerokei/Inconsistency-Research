from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile

import pytest

import judge_pilot_runner_v3 as runner


ROOT = Path(__file__).resolve().parents[3]
EXPERIMENT = ROOT / "experiments/11-actaint-buggy-batch"
PARENT = EXPERIMENT / "evaluation/judge-pilots/20261030-cost10-v2"
SEAL = EXPERIMENT / "results/judge-cost-pilot-v2-finalization/stopped-run-seal.json"
PLAN = EXPERIMENT / "results/judge-cost-pilot-v2-preparation/plan.live-v2.json"
SAMPLE_CASE = PARENT / "cases/sample-527232f672b606605ca1"


def test_raw_health_call_passes_v3_reader_and_citation_validation_without_rewriting_reply():
    attestation, response = runner.build_attestation(SAMPLE_CASE, PARENT.name,
                                                     runner.sha(PARENT / "plan.snapshot.json"))
    assert attestation["validation"]["passed"] is True
    assert attestation["validation"]["successful_read_lines"] == 9
    assert attestation["validation"]["final_citation_count"] == 4
    assert len(attestation["validation"]["failed_tools"]) == 2
    assert {row["error_code"] for row in attestation["validation"]["failed_tools"]} == {"invalid_params"}
    assert response["decision"] == "apparently_invalid"
    raw_reply = json.loads((SAMPLE_CASE / "attempts/attempt-002/calls/0001.codex-reply.json").read_text())
    assert raw_reply["ok"] is False
    assert raw_reply["error_category"] == "mcp_tool_failed"


def test_stopped_v2_lineage_is_exactly_bound():
    lineage = runner.verify_stopped_run(PARENT, SEAL)
    assert lineage["base_cli_tasks"] == 12
    assert lineage["base_known_tokens"] == 185324
    assert lineage["accepted_unknown_usage_tasks"] == 1
    assert lineage["max_new_cli_tasks"] == 48
    assert lineage["total_token_soft_stop"] == 300000


def test_offline_prepare_and_check_clone_parent_and_bind_attestation():
    with tempfile.TemporaryDirectory(prefix="actaint-v3-compat-test-") as td:
        output = Path(td) / "pilot-v3"
        prepared = runner.prepare(PARENT, SEAL, PLAN, output)
        checked = runner.verify_prepared(output)
        assert prepared["new_model_calls"] == 0
        assert checked["compatibility_screen"] == "validated"
        assert checked["max_new_cli_tasks"] == 48
        assert checked["base_cli_tasks"] == 12
        plan = json.loads((output / "v3-wrapper-plan.json").read_text())
        case_dir = output / "cases/sample-527232f672b606605ca1"
        att_path = output / plan["compatibility_attestation"]["path"]
        assert att_path.is_file()
        assert json.loads((case_dir / "attempts/attempt-002/calls/0001.codex-reply.json").read_text())["ok"] is False
        assert (output / "v3-parent-snapshot/cases/sample-527232f672b606605ca1/attempts/attempt-002/calls/0001.codex-reply.json").is_file()
        map_row = json.loads((case_dir / "stage-effective-map.json").read_text())["effective"][runner.STAGE_KEY]
        assert map_row["compatibility_recovery"]["sha256"] == runner.sha(att_path)


def test_offline_check_rejects_tampered_raw_events():
    with tempfile.TemporaryDirectory(prefix="actaint-v3-compat-tamper-") as td:
        output = Path(td) / "pilot-v3"
        runner.prepare(PARENT, SEAL, PLAN, output)
        event = output / "cases/sample-527232f672b606605ca1/attempts/attempt-002/calls/0001.cli-events.jsonl"
        event.write_text(event.read_text() + "\n")
        with pytest.raises(runner.RecoveryError, match="raw compatibility source artifact changed"):
            runner.verify_prepared(output)


def test_execute_path_loads_the_cloned_runtime_and_inherited_budget_without_model_call(monkeypatch):
    with tempfile.TemporaryDirectory(prefix="actaint-v3-runtime-check-") as td:
        output = Path(td) / "pilot-v3"
        runner.prepare(PARENT, SEAL, PLAN, output)
        v2 = runner.load_v2()
        observed = {}

        def stub_run_pilot(plan, plan_path, run_output, execute=False):
            assert execute is True
            assert plan == json.loads((output / "plan.snapshot.json").read_text())
            assert run_output == output
            core, local_reader, llm = v2._load_recovery_judge(output)
            expected = output / "runtime/11-actaint-buggy-batch/tools"
            transport = sys.modules["judge_codex_transport_v2"]
            assert Path(local_reader.__file__).resolve() == (expected / "judge_local_read_v3.py").resolve()
            assert Path(transport.__file__).resolve() == (expected / "judge_codex_transport_v2.py").resolve()
            assert hasattr(transport, "_recoverable_validation_errors")
            stats = v2.recovery_meta_stats(output / "cases", plan["parent_run"]["waiver"])
            assert stats["cli_tasks_started_upper_bound"] == 12
            assert stats["tokens_observed"] == 185324
            assert stats["waiver_match_count"] == 1
            observed["loaded"] = True
            return {"stubbed": True}

        v2.run_pilot = stub_run_pilot
        monkeypatch.setattr(runner, "load_v2", lambda: v2)
        assert runner.run(output, execute=True) == {"stubbed": True}
        assert observed["loaded"] is True
        lineage = json.loads((output / "v3-wrapper-lineage.json").read_text())
        assert lineage["last_observed"]["cli_tasks_started"] == 12


def test_prepare_refuses_to_overwrite_or_use_parent_as_output():
    with tempfile.TemporaryDirectory(prefix="actaint-v3-compat-dest-") as td:
        output = Path(td) / "exists"
        output.mkdir()
        with pytest.raises(runner.RecoveryError, match="must be new"):
            runner.prepare(PARENT, SEAL, PLAN, output)
        with pytest.raises(runner.RecoveryError, match="must be new"):
            runner.prepare(PARENT, SEAL, PLAN, PARENT / "nested-output")
