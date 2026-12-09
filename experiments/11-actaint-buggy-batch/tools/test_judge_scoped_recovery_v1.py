"""Frozen preparation and budget/accounting tests; no model subprocesses."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

import judge_scoped_recovery_v1 as runner
from test_judge_scoped_screen_v1 import CASE, fixture_reply


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


@pytest.fixture
def work(tmp_path, monkeypatch):
    data = json.loads((CASE / "result.json").read_text())
    parent = tmp_path / "parent.json"
    put(parent, data)
    budget = tmp_path / "budget.json"
    put(budget, {"authorization": {"live_execution_authorized": True},
        "selected_cases": [{"case_id": data["case_id"], "sample_id": "S-1", "parent_cli_tasks": 3}],
        "model": {"name": "TEST-NO-MODEL", "reasoning_effort": "high"},
        "limits": {"max_new_cli_tasks": 20, "per_case_cumulative_cli_cap": 64,
                   "request_timeout_seconds": 300, "token_soft_stop": None}})
    old_run = tmp_path / "old-run"
    put(old_run / "progress.json", {"status": "completed"})
    put(old_run / "cases/S-1/calls/0001.cli-meta.json", {"cli_process_started": True,
        "status": "completed", "usage": {"input_tokens": 10, "output_tokens": 2}})
    fake_exp = tmp_path / "repo/experiments/11-actaint-buggy-batch"
    for name in ("10-actaint-baseline", "11-actaint-buggy-batch"):
        directory = fake_exp.parent / name
        (directory / "tools").mkdir(parents=True)
        (directory / "tools/runtime_stub.py").write_text("# synthetic no-execution fixture\n")
        (directory / "evaluation").mkdir()
    monkeypatch.setattr(runner.local.parent, "EXPERIMENT", fake_exp)
    return data, parent, budget, old_run, tmp_path / "prepared"


def test_prepare_and_verify_never_dispatch_and_preserve_history(work):
    data, parent, budget, old, output = work
    before = parent.read_bytes()
    plan = runner.prepare(parent, budget, old, output, ["F-18", "F-36"])
    assert plan["limits"]["max_new_cli_tasks"] == 2
    assert plan["inherited_budget"]["already_used_case_cli"] == 4
    assert runner.execute(output) == {"status": "verified_no_inference", "selected_findings": 2, "model_calls": 0}
    assert not Path(plan["run_output"]).exists() and parent.read_bytes() == before
    initial = runner.read(output / "requests.json")
    assert initial["F-36"]["report_scope"][0]["contract_name"] == "Vader"


def test_reject_exhausted_budget_before_preparing(work):
    data, parent, budget, old, output = work
    limits = runner.read(budget)
    limits["limits"]["max_new_cli_tasks"] = 1
    put(budget, limits)
    with pytest.raises(ValueError, match="exceeds inherited budget"):
        runner.prepare(parent, budget, old, output, ["F-36"])
    assert not output.exists()


def test_prepared_parent_or_runtime_tampering_blocks(work):
    _, parent, budget, old, output = work
    runner.prepare(parent, budget, old, output, ["F-36"])
    (output / "requests.json").write_text("{}")
    with pytest.raises(ValueError, match="Prepared artifact changed"):
        runner.execute(output)


@pytest.mark.parametrize("unknown", [False, True])
def test_live_runner_uses_only_selected_screens_and_stops_unknown(work, monkeypatch, unknown):
    data, parent, budget, old, output = work
    plan = runner.prepare(parent, budget, old, output, ["F-18", "F-36"])
    monkeypatch.setattr(runner, "__file__", str(output / "runtime/11-actaint-buggy-batch/tools/runtime_stub.py"))
    calls = []
    class FakeJudge:
        blocked_reason = None
        def __init__(self, sources, destination, settings):
            self.attempted = 0
            self.destination = destination
            (destination / "calls").mkdir()
        def __call__(self, stage, payload):
            assert stage == "screen"
            self.attempted += 1
            calls.append(payload["finding"]["id"])
            put(self.destination / "calls" / f"{self.attempted:04d}.cli-meta.json", {
                "cli_process_started": True, "status": "completed", "usage": None if unknown else {
                    "input_tokens": 10, "output_tokens": 2}})
            return fixture_reply(payload, data)
    monkeypatch.setattr(runner.local, "LocalReadJudge", FakeJudge)
    progress = runner.execute(output, live=True)
    result = runner.read(Path(plan["run_output"]) / "result.json")
    assert result["raw_matching"] == data["raw_matching"] and result["alignment"] == data["alignment"]
    if unknown:
        assert calls == ["F-18"] and progress["status"] == "stopped"
        assert progress["pending"] == ["F-36"]
    else:
        assert calls == ["F-18", "F-36"] and progress["status"] == "completed"
        assert progress["usage"]["tokens_observed"] == 24
    assert parent.read_bytes() == (output / "parent-result.json").read_bytes()
    with pytest.raises(FileExistsError):
        runner.execute(output, live=True)
