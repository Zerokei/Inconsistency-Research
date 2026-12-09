from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).with_name("judge_pilot_execute_v5.py")
SPEC = importlib.util.spec_from_file_location("judge_pilot_execute_v5_tests", SCRIPT)
execute_v4 = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(execute_v4)
prep = execute_v4.prep


def write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def test_budget_gate_inherits_parent_and_stops_unknown_usage():
    auth = {"cumulative_token_soft_checkpoint": 1_200_000}
    base = {"cli_tasks_started": 42, "cli_tasks_started_upper_bound": 42,
            "tokens_observed": 800000, "token_usage_complete": True}
    case = {"cli_tasks_started": 1, "cli_tasks_started_upper_bound": 1}
    execute_v4.budget_gate(base, case, auth)  # 17 + 42 = 59; one call remains.
    with pytest.raises(execute_v4.ExecutionStop, match="task budget"):
        execute_v4.budget_gate({**base, "cli_tasks_started": 43,
            "cli_tasks_started_upper_bound": 43}, case, auth)
    with pytest.raises(execute_v4.ExecutionStop, match="Per-case"):
        execute_v4.budget_gate(base, {**case, "cli_tasks_started_upper_bound": 12}, auth)
    with pytest.raises(execute_v4.ExecutionStop, match="unknown"):
        execute_v4.budget_gate({**base, "token_usage_complete": False}, case, auth)
    with pytest.raises(execute_v4.ExecutionStop, match="soft checkpoint"):
        execute_v4.budget_gate({**base, "tokens_observed": 870000}, case,
                               {"cumulative_token_soft_checkpoint": 1_200_000})


def _minimal_plan(prepared: Path):
    model = {"name": "gpt-6.1-sol", "reasoning_effort": "high",
             "scope": "five_pending_cases_only"}
    return {"model": model, "model_scope": {"parent_model": {"name": "gpt-6-astra",
                "reasoning_effort": "high"}, "mixed_model_pilot": True},
        "limits": {"cumulative_token_soft_checkpoint": 1_200_000},
        "selection": [{"sample_id": sid, "prepared_sha256": "a" * 64} for sid in prep.PENDING],
        "input_package": {"path": str(prepared / "input"), "index_sha256": "not-used-until-mock"}}


def _authorization(prepared: Path, run_output: Path, auth_path: Path, monkeypatch):
    plan = _minimal_plan(prepared)
    prepared.mkdir(parents=True, exist_ok=True)
    write_json(prepared / "plan.snapshot.json", plan)
    record = prepared.parent / "user-approval.json"
    write_json(record, {"approved": True, "user_reply": "用户明确批准测试预算",
        "model": plan["model"], "cumulative_token_soft_checkpoint": 1_200_000,
        "max_total_cli_tasks": 60, "max_new_cli_tasks": 43,
        "pending_sample_ids": list(prep.PENDING)})
    monkeypatch.setattr(prep, "verify_prepared", lambda _p: {"valid": True})
    auth = {"protocol_id": execute_v4.AUTH_PROTOCOL, "user_approved": True,
        "prepared_path": str(prepared.resolve()), "run_output_path": str(run_output.resolve()),
        "prepared_plan_sha256": prep.sha(prepared / "plan.snapshot.json"),
        "pending_sample_ids": list(prep.PENDING), "model": plan["model"],
        "max_total_cli_tasks": 60, "max_new_cli_tasks": 43,
        "per_case_total_cap": 12, "request_timeout_seconds": 300,
        "other_110_cases_authorized": False,
        "execution_code_sha256": prep.sha(Path(execute_v4.__file__)),
        "preparation_code_sha256": prep.sha(Path(prep.__file__)),
        "cumulative_token_soft_checkpoint": 1_200_000,
        "user_reply_record": {"path": str(record), "sha256": prep.sha(record)}}
    write_json(auth_path, auth)
    return plan, auth


def test_authorization_binds_exact_run_output_model_and_budget(tmp_path, monkeypatch):
    prepared, run_output, auth_path = tmp_path / "prepared", tmp_path / "live-run", tmp_path / "auth.json"
    _plan, _auth = _authorization(prepared, run_output, auth_path, monkeypatch)
    plan, auth = execute_v4.verify_authorization(prepared, run_output, auth_path)
    assert plan["model"]["name"] == "gpt-6.1-sol"
    assert auth["cumulative_token_soft_checkpoint"] == 1_200_000
    with pytest.raises(execute_v4.ExecutionStop, match="output path"):
        execute_v4.verify_authorization(prepared, tmp_path / "other-run", auth_path)
    auth["cumulative_token_soft_checkpoint"] = 1_300_000
    write_json(auth_path, auth)
    with pytest.raises(execute_v4.ExecutionStop, match="user-approved cumulative token checkpoint"):
        execute_v4.verify_authorization(prepared, run_output, auth_path)


def test_initialization_writes_only_sibling_run_output(tmp_path):
    prepared = tmp_path / "prepared"
    prepared.mkdir()
    run_output = tmp_path / "live"
    plan = _minimal_plan(prepared)
    for filename, data in (("plan.snapshot.json", plan), ("usage-ledger.json",
            {"entries": [], "roots": {}, "parent_totals": {"started_cli_tasks": 17,
             "known_tokens": 330727, "unknown_usage_tasks": 1}}),
            ("effective-stage-map.json", {"roots": {}, "effective_cases": [
                {"sample_id": sid, "case_status": "pending" if sid in prep.PENDING else "completed",
                 "effective_stages": [], "human_review_status": "pending"}
                for sid in prep.PENDING]})):
        write_json(prepared / filename, data)
    original = {p.name: prep.sha(p) for p in prepared.iterdir()}
    auth = {"cumulative_token_soft_checkpoint": 1_200_000,
            "user_reply_record": {"path": str(tmp_path / "approval.json"), "sha256": "x"}}
    write_json(tmp_path / "approval.json", {"approved": True})
    execute_v4.initialize_run_output(prepared, run_output, plan, auth, tmp_path / "approval.json")
    assert {p.name: prep.sha(p) for p in prepared.iterdir()} == original
    assert (run_output / "run-progress.json").is_file()
    assert (run_output / "usage-ledger.live.json").is_file() is False
    effective = prep.read_json(run_output / "effective-stage-map.live.json")
    assert effective["roots"]["v4_run"]["identity_sha256"] != "pending_run_identity"
    assert all(case["assigned_model"]["name"] == "gpt-6.1-sol" for case in effective["effective_cases"])


def test_live_ledger_refresh_rebuilds_from_parent_base_without_duplicate_rows(tmp_path):
    prepared, run_output = tmp_path / "prepared", tmp_path / "run"
    prepared.mkdir(); run_output.mkdir()
    (run_output / "cases/sample-76fcf44267f163240fd0/attempts/attempt-001/calls").mkdir(parents=True)
    for name, value in (("run-manifest.json", {}), ("execution-plan.snapshot.json", {}),
                        ("authorization.snapshot.json", {})):
        write_json(run_output / name, value)
    sid = prep.PENDING[0]
    meta_path = run_output / "cases" / sid / "attempts/attempt-001/calls/0001.cli-meta.json"
    write_json(meta_path, {"cli_process_started": True, "stage": "match", "status": "completed",
        "usage": {"input_tokens": 100, "output_tokens": 20}})
    write_json(meta_path.parent / "0001.stage.json", {"stage": "match"})
    write_json(meta_path.parent.parent.parent.parent / "stage-cache.json", {"schema_version": 1,
        "stages": {"match:" + "a" * 64: {"raw_artifacts": [{"path": "attempts/attempt-001/calls/0001.cli-meta.json"}]}}})
    write_json(prepared / "usage-ledger.json", {"roots": {}, "entries": [],
        "parent_totals": {"started_cli_tasks": 17, "known_tokens": 330727,
                          "unknown_usage_tasks": 1}})
    plan = _minimal_plan(prepared)
    v2 = SimpleNamespace(summarize_cli_meta=lambda _p: {"cli_tasks_started": 1,
        "tokens_observed": 120, "token_usage_complete": True})
    execute_v4.refresh_ledger(prepared, run_output, plan, v2)
    execute_v4.refresh_ledger(prepared, run_output, plan, v2)
    ledger = prep.read_json(run_output / "usage-ledger.live.json")
    assert len(ledger["entries"]) == 1
    assert ledger["totals"] == {"started_cli_tasks": 18, "known_tokens": 330847,
        "accepted_old_unknown_usage_tasks": 1, "new_usage_complete": True}
    assert ledger["entries"][0]["model"]["name"] == "gpt-6.1-sol"


class _QueueWriter:
    def __init__(self): self.called = False
    def write_queues(self, _case_dir, _result): self.called = True


def test_unknown_usage_preserves_incomplete_result_without_completing_case(tmp_path):
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    queue = {"sample_id": "sample", "status": "running"}
    v9 = _QueueWriter()
    result = {"summary": {"status": "completed"}, "findings": [{"id": "F-1"}], "errors": []}
    complete = execute_v4.save_case_outcome(case_dir, queue, result, usage_known=False, v9=v9)
    assert complete is False
    assert queue["status"] == "evaluation_incomplete"
    assert (case_dir / "result.incomplete.json").is_file()
    assert not (case_dir / "result.json").exists()
    assert v9.called is False


def test_terminal_resume_checks_complete_and_incomplete_result_hashes(tmp_path):
    run_dir = tmp_path / "run"
    sid = prep.PENDING[0]
    case_dir = run_dir / "cases" / sid
    case_dir.mkdir(parents=True)
    result = case_dir / "result.json"
    result.write_text("{}\n")
    progress = {"queue": [{"sample_id": sid, "status": "completed",
        "result_sha256": prep.sha(result)}]}
    execute_v4.verify_run_artifacts(run_dir, progress)
    result.write_text("{\"tampered\":true}\n")
    with pytest.raises(execute_v4.ExecutionStop, match="result is missing or changed"):
        execute_v4.verify_run_artifacts(run_dir, progress)


def test_incomplete_result_hash_is_checked_on_terminal_resume(tmp_path):
    run_dir = tmp_path / "run"
    sid = prep.PENDING[0]
    case_dir = run_dir / "cases" / sid
    case_dir.mkdir(parents=True)
    result = case_dir / "result.incomplete.json"
    result.write_text("{}\n")
    progress = {"queue": [{"sample_id": sid, "status": "evaluation_incomplete",
        "result_incomplete_sha256": prep.sha(result)}]}
    execute_v4.verify_run_artifacts(run_dir, progress)
    result.unlink()
    with pytest.raises(execute_v4.ExecutionStop, match="Incomplete result artifact"):
        execute_v4.verify_run_artifacts(run_dir, progress)


def _fake_execution_environment(monkeypatch, prepared, run_output, *, unknown=False):
    model = {"name": "gpt-6.1-sol", "reasoning_effort": "high",
             "scope": "five_pending_cases_only"}
    plan = _minimal_plan(prepared)
    plan["model"] = model
    plan["input_package"] = {"path": str(prepared / "input")}
    plan["selection"] = [{"sample_id": sid, "prepared_sha256": "a" * 64}
                         for sid in prep.PENDING]
    plan["model_scope"] = {"parent_model": {"name": "gpt-6-astra", "reasoning_effort": "high"},
                           "mixed_model_pilot": True}
    plan["limits"]["cumulative_token_soft_checkpoint"] = 1_200_000
    prepared.mkdir(parents=True, exist_ok=True)
    (prepared / "input").mkdir()
    write_json(prepared / "input/index.host-only.json", {"cases": [
        {**row, "prepared": "cases/" + row["sample_id"]} for row in plan["selection"]]})
    plan["input_package"]["index_sha256"] = prep.sha(prepared / "input/index.host-only.json")
    write_json(prepared / "usage-ledger.json", {"roots": {}, "entries": [],
        "parent_totals": {"started_cli_tasks": 17, "known_tokens": 330727,
                          "unknown_usage_tasks": 1}})
    write_json(prepared / "effective-stage-map.json", {"roots": {}, "effective_cases": [
        {"sample_id": sid, "case_status": "pending", "effective_stages": [],
         "human_review_status": "pending"} for sid in prep.PENDING]})
    write_json(prepared / "plan.snapshot.json", plan)
    authorization = {"cumulative_token_soft_checkpoint": 1_200_000,
                     "user_reply_record": {"path": str(prepared / "approval.json"), "sha256": "x"}}
    write_json(prepared / "approval.json", {"approved": True})
    write_json(prepared / "authorization.json", authorization)
    monkeypatch.setattr(execute_v4, "verify_authorization", lambda *_: (plan, authorization))

    class FakeV2:
        def summarize_cli_meta(self, path):
            path = Path(path)
            metas = list(path.rglob("*.cli-meta.json")) if path.exists() else []
            started = sum(prep.read_json(p).get("cli_process_started") is True for p in metas)
            return {"cli_tasks_started": started, "cli_tasks_started_upper_bound": started,
                "tokens_observed": 0 if not metas else 20,
                "token_usage_complete": not (unknown and bool(metas))}
        def validate_case_input(self, _package, selected):
            return prepared / "input" / selected["sample_id"], {"ignored": True}

    class FakeReplay:
        def __init__(self, case_dir): self.case_dir = case_dir
        def invoke(self, stage, _payload, _judge, _gate, _validator):
            if unknown:
                calls = self.case_dir / "attempts/attempt-001/calls"
                calls.mkdir(parents=True, exist_ok=True)
                write_json(calls / "0001.cli-meta.json", {"cli_process_started": True,
                    "stage": stage, "status": "completed"})  # missing usage is globally fatal
                write_json(calls / "0001.stage.json", {"stage": stage})
            return {"ok": True}

    class FakeCore:
        class v6: pass
        def evaluate(self, _bundle, ask):
            if unknown:
                ask("screen", {"finding": "F-1"})
            return {"summary": {"status": "completed"}, "findings": [], "errors": []}

    class FakeLocal:
        def __init__(self, *_args, **_kwargs): pass
    class FakeLocalModule:
        LocalReadJudge = FakeLocal

    class FakeV9:
        def verify_prepared(self, case): return {"case_id": case.name, "sources": []}
        def write_queues(self, _case_dir, _result): pass

    fake_v2, fake_core, fake_local, fake_v9 = FakeV2(), FakeCore(), FakeLocalModule(), FakeV9()
    fake_v2.StageReplay = FakeReplay
    monkeypatch.setattr(execute_v4, "load_components", lambda _prepared:
                        (fake_v2, fake_core, fake_local, fake_v9))
    return plan, fake_v2


def test_execute_completes_exact_pending_five_then_resume_does_not_replay(tmp_path, monkeypatch):
    prepared, run_output = tmp_path / "prepared", tmp_path / "run-output"
    _plan, fake_v2 = _fake_execution_environment(monkeypatch, prepared, run_output)
    before = {p.relative_to(prepared).as_posix(): prep.sha(p)
              for p in prepared.rglob("*") if p.is_file()}
    first = execute_v4.execute(prepared, run_output, prepared / "authorization.json", execute_live=True)
    assert first["status"] == "completed"
    assert [row["sample_id"] for row in first["queue"]] == list(prep.PENDING)
    assert all(row["status"] == "completed" for row in first["queue"])
    after = {p.relative_to(prepared).as_posix(): prep.sha(p)
             for p in prepared.rglob("*") if p.is_file()}
    assert before == after
    second = execute_v4.execute(prepared, run_output, prepared / "authorization.json", execute_live=True)
    assert second["status"] == "completed"
    assert fake_v2.summarize_cli_meta(run_output / "cases")["cli_tasks_started"] == 0


def test_unknown_usage_stops_after_first_case_and_preserves_four_pending(tmp_path, monkeypatch):
    prepared, run_output = tmp_path / "prepared", tmp_path / "run-output"
    _fake_execution_environment(monkeypatch, prepared, run_output, unknown=True)
    progress = execute_v4.execute(prepared, run_output, prepared / "authorization.json", execute_live=True)
    assert progress["status"] == "stopped"
    assert progress["queue"][0]["status"] == "evaluation_incomplete"
    assert (run_output / "cases" / prep.PENDING[0] / "result.incomplete.json").is_file()
    assert not (run_output / "cases" / prep.PENDING[0] / "result.json").exists()
    assert all(row["status"] == "pending" for row in progress["queue"][1:])


@pytest.mark.parametrize("snapshot_name", ["execution-plan.snapshot.json", "authorization.snapshot.json"])
def test_resume_rejects_changed_plan_or_authorization_snapshot(tmp_path, monkeypatch, snapshot_name):
    prepared, run_output = tmp_path / "prepared", tmp_path / "run-output"
    _fake_execution_environment(monkeypatch, prepared, run_output)
    execute_v4.execute(prepared, run_output, prepared / "authorization.json", execute_live=True)
    target = run_output / snapshot_name
    if snapshot_name == "execution-plan.snapshot.json":
        write_json(target, {"tampered": True})
    else:
        snapshot = prep.read_json(target)
        snapshot["authorization_sha256"] = "0" * 64
        write_json(target, snapshot)
    with pytest.raises(execute_v4.ExecutionStop, match="snapshot"):
        execute_v4.execute(prepared, run_output, prepared / "authorization.json", execute_live=True)


def test_real_five_frozen_inputs_resolve_via_bound_index():
    package = SCRIPT.parent.parent / "evaluation/judge-pilots/20261030-cost10-v4-remaining5"
    plan = prep.read_json(package / "plan.snapshot.json")
    rows = execute_v4.selected_case_inputs(plan)
    v2 = prep.load_v2()
    for sid in prep.PENDING:
        path, metadata = v2.validate_case_input(Path(plan["input_package"]["path"]), rows[sid])
        assert path.is_dir()
        assert metadata["status"] == "prepared_no_inference"
        assert prep.sha(path / "prepared.json") == rows[sid]["prepared_sha256"]
    assert set(rows) == {row["sample_id"] for row in plan["selection"]}
