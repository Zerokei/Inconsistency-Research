import json
import hashlib
import fcntl
from pathlib import Path

import pytest

from judge_pilot_runner_v1 import (
    ManualRecovery,
    PilotError,
    PilotAbort,
    StageReplay,
    canonical_payload_hash,
    run_pilot,
    summarize_cli_meta,
    summarize_source_reads,
    validate_plan,
    package_context,
)


class FakeJudge:
    def __init__(self, output):
        self.output = output
        self.attempted = 0

    def __call__(self, stage, payload):
        self.attempted += 1
        response = {"stage": stage, "decision": "match"}
        calls = self.output / "calls"
        calls.mkdir(parents=True, exist_ok=True)
        prefix = calls / f"{self.attempted:04d}"
        (prefix.with_suffix(".codex-reply.json")).write_text(json.dumps({
            "ok": True, "content": json.dumps(response), "usage": {"total_tokens": 3},
        }))
        (prefix.with_suffix(".cli-meta.json")).write_text(json.dumps({
            "cli_process_started": True, "status": "completed", "stage": stage,
            "usage": {"total_tokens": 3},
        }))
        (prefix.with_suffix(".parsed.json")).write_text(json.dumps(response))
        return response


def base_plan(package: Path, prepared_hash: str = "a" * 64):
    return {
        "schema_version": 1,
        "protocol_id": "actaint-judge-pilot-v1",
        "input_package": {"path": str(package), "prepared_sha256": hashlib.sha256(b"sealed\n").hexdigest()},
        "selected_cases": [{"sample_id": "sample-test", "prepared_sha256": prepared_hash,
                             "stratum": "one-gt", "selection_reason": "fixture"}],
        "model": {"name": "gpt-6-astra", "reasoning_effort": "high"},
        "limits": {"max_cli_tasks": 60, "per_case_cli_cap": 12,
                   "request_timeout_seconds": 300, "total_token_soft_stop": 300_000,
                   "max_input_chars": 500_000},
        "authorization": {"live_execution_authorized": False},
    }


def fixture_context(tmp_path):
    package = tmp_path / "package"
    package.mkdir()
    (package / "prepared.json").write_text("sealed\n")
    manifest = {"protocol_id": "actaint-case-inputs-v1"}
    index = {"cases": [{"sample_id": "sample-test", "prepared_sha256": "a" * 64}]}
    paths = {"verification": {"status": "verified", "case_count": 1}}
    return package, manifest, index, paths


def test_plan_binds_package_sample_model_and_finite_budgets(tmp_path):
    package, manifest, index, _ = fixture_context(tmp_path)
    plan = base_plan(package)
    validated = validate_plan(plan, package, index, manifest)
    assert validated["selected_cases"][0]["stratum"] == "one-gt"
    for mutation in (
        lambda p: p["limits"].update(max_cli_tasks=61),
        lambda p: p["limits"].update(max_input_chars=500001),
        lambda p: p["model"].update(name="other-model"),
        lambda p: p["selected_cases"].append(dict(p["selected_cases"][0])),
        lambda p: p["selected_cases"][0].update(prepared_sha256="0" * 64),
    ):
        bad = base_plan(package)
        mutation(bad)
        with pytest.raises(PilotError):
            validate_plan(bad, package, index, manifest)


def test_stage_cache_replays_only_exact_completed_payload(tmp_path):
    case = tmp_path / "case"
    replay = StageReplay(case)
    judge = FakeJudge(case / "attempts/attempt-001")
    payload = {"report_blocks": [{"id": "R1", "text": "locked"}]}
    first = replay.invoke("match", payload, judge, lambda: None)
    second = StageReplay(case).invoke("match", payload, judge,
                            lambda: pytest.fail("replay must not call model"))
    assert first == second == {"stage": "match", "decision": "match"}
    assert judge.attempted == 1
    assert canonical_payload_hash("match", payload) == next(iter(replay.cache["stages"].values()))["payload_sha256"]
    changed = {"report_blocks": [{"id": "R1", "text": "different"}]}
    StageReplay(case).invoke("match", changed, judge, lambda: None)
    assert judge.attempted == 2


def test_dangling_reservation_requires_manual_recovery(tmp_path):
    case = tmp_path / "case"
    case.mkdir()
    (case / "stage-journal.jsonl").write_text(json.dumps({
        "event": "reserved", "stage_key": "screen:" + "a" * 64,
    }) + "\n")
    with pytest.raises(ManualRecovery):
        StageReplay(case)


def test_replay_refuses_changed_raw_artifact(tmp_path):
    case = tmp_path / "case"
    replay = StageReplay(case)
    judge = FakeJudge(case / "attempts/attempt-001")
    payload = {"report_blocks": []}
    replay.invoke("match", payload, judge, lambda: None)
    reply = case / "attempts/attempt-001/calls/0001.codex-reply.json"
    reply.write_text(reply.read_text() + " ")
    with pytest.raises(ManualRecovery, match="raw artifact hash changed"):
        StageReplay(case).invoke("match", payload, judge, lambda: None)


def test_failed_stage_is_terminal_and_never_automatically_retried(tmp_path):
    replay = StageReplay(tmp_path / "case")
    with pytest.raises(PilotAbort):
        replay.invoke("screen", {"finding": {"id": "F-1"}},
                      lambda *_: (_ for _ in ()).throw(TimeoutError("timeout")), lambda: None)
    resumed = StageReplay(tmp_path / "case")
    with pytest.raises(ManualRecovery):
        resumed.invoke("screen", {"finding": {"id": "F-1"}},
                       lambda *_: pytest.fail("failed CLI task must not be repeated"), lambda: None)


def test_post_transport_validator_failure_stops_stage_and_is_not_retried(tmp_path):
    case = tmp_path / "case"
    replay = StageReplay(case)
    judge = FakeJudge(case / "attempts/attempt-001")
    payload = {"report_blocks": []}
    invalid = lambda *_: (_ for _ in ()).throw(ValueError("invalid schema"))
    with pytest.raises(PilotAbort):
        replay.invoke("normalize", payload, judge, lambda: None, invalid)
    assert judge.attempted == 1
    with pytest.raises(ManualRecovery):
        StageReplay(case).invoke("normalize", payload,
            lambda *_: pytest.fail("schema-invalid response must not trigger another model call"), lambda: None)


def test_started_failure_usage_counts_against_task_and_token_budgets(tmp_path):
    call = tmp_path / "calls"
    call.mkdir()
    (call / "0001.cli-meta.json").write_text(json.dumps({
        "cli_process_started": True,
        "status": "failed",
        "error_category": "cli_timeout",
        "usage": {"input_tokens": 90, "output_tokens": 10, "total_tokens": 100},
    }))
    (call / "0002.cli-meta.json").write_text(json.dumps({
        "cli_process_started": False, "status": "failed", "error_category": "spawn_error",
    }))
    result = summarize_cli_meta(tmp_path)
    assert result["cli_task_attempts"] == 2
    assert result["cli_tasks_started"] == 1
    assert result["tokens_observed"] == 100
    assert result["token_usage_complete"] is True


def test_invalid_meta_is_unknown_and_conservatively_counts_toward_cap(tmp_path):
    call = tmp_path / "0001.cli-meta.json"
    for raw in ("{", "[]", json.dumps({"stage": "screen"}),
                json.dumps({"cli_process_started": True, "usage": {"total_tokens": -1}})):
        call.write_text(raw)
        result = summarize_cli_meta(tmp_path)
        assert result["cli_tasks_started"] == 0
        assert result["cli_tasks_started_upper_bound"] == 1
        assert result["invalid_cli_meta_count"] == 1
        assert result["token_usage_complete"] is False


def test_source_read_budget_sums_across_attempts(tmp_path):
    for attempt, rows in (("attempt-001", [{"ok": True, "returned_chars": 25}, {"ok": False}]),
                          ("attempt-002", [{"ok": True, "returned_chars": 40}])):
        folder = tmp_path / "attempts" / attempt / "calls"
        folder.mkdir(parents=True)
        (folder / "0001.source-reads.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    assert summarize_source_reads(tmp_path) == {"tool_calls": 3, "returned_chars": 65}


def test_prepare_only_is_zero_inference_and_execute_requires_plan_authorization(tmp_path):
    package, manifest, index, paths = fixture_context(tmp_path)
    plan = base_plan(package)
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(plan))
    output = tmp_path / "pilot"
    context = (manifest, index, paths)
    progress = run_pilot(plan, plan_path, output, False, verifier_context=context)
    assert progress["queue"][0]["status"] == "pending"
    assert progress["cli_tasks_started"] == 0
    assert not (output / "cases").exists()
    rejected = tmp_path / "rejected"
    with pytest.raises(PilotError, match="explicit plan authorization"):
        run_pilot(plan, plan_path, rejected, True, verifier_context=context)
    assert not rejected.exists()
    lock_file = (output / ".runner.lock").open("a+")
    fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    with pytest.raises(PilotError, match="already holds the output lock"):
        run_pilot(plan, plan_path, output, False, verifier_context=context)
    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
    lock_file.close()


def test_package_import_guard_disables_bytecode_writes_before_runtime_import(tmp_path):
    package = tmp_path / "package"
    package.mkdir()
    (package / "prepared.json").write_text(json.dumps({"schema_version": 1}))
    with pytest.raises(PilotError, match="runtime is incomplete"):
        package_context(package)
    import sys
    assert sys.dont_write_bytecode is True

