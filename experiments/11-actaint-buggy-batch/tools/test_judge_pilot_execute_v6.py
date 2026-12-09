from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).with_name("judge_pilot_execute_v6.py")
SPEC = importlib.util.spec_from_file_location("judge_pilot_execute_v6_tests", SCRIPT)
execute_v6 = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(execute_v6)
prep = execute_v6.prep
EXP = prep.EXPERIMENT


def write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def file_ref(path: Path):
    return {"path": str(path.resolve()), "sha256": prep.sha(path)}


def test_v6_constants_are_remaining_three_only():
    assert execute_v6.BASE_CLI_TASKS == 29
    assert execute_v6.BASE_KNOWN_TOKENS == 915748
    assert execute_v6.MAX_NEW_TASKS == 31
    assert execute_v6.V6_PENDING == tuple(prep.PENDING[2:])
    assert len(execute_v6.V6_PENDING) == 3
    assert execute_v6.TOKEN_SOFT_CHECKPOINT == 1_200_000


def test_budget_gate_uses_v5_base_and_stops_on_unknown_or_cap():
    auth = {"cumulative_token_soft_checkpoint": 1_200_000}
    case = {"cli_tasks_started": 1, "cli_tasks_started_upper_bound": 1}
    stats = {"cli_tasks_started": 30, "cli_tasks_started_upper_bound": 30,
             "tokens_observed": 284251, "token_usage_complete": True}
    execute_v6.budget_gate(stats, case, auth)  # 59 tasks and 1,199,999 tokens.
    with pytest.raises(execute_v6.ExecutionStop, match="task budget"):
        execute_v6.budget_gate({**stats, "cli_tasks_started": 31,
            "cli_tasks_started_upper_bound": 31}, case, auth)
    with pytest.raises(execute_v6.ExecutionStop, match="soft checkpoint"):
        execute_v6.budget_gate({**stats, "tokens_observed": 284252}, case, auth)
    with pytest.raises(execute_v6.ExecutionStop, match="Per-case"):
        execute_v6.budget_gate(stats, {**case, "cli_tasks_started_upper_bound": 12}, auth)
    with pytest.raises(execute_v6.ExecutionStop, match="unknown"):
        execute_v6.budget_gate({**stats, "token_usage_complete": False}, case, auth)


def test_sealed_v5_parent_and_original_authorization_verify_read_only():
    parent = {"path": str(execute_v6.V5_RUN.resolve()),
        "stopped_seal": file_ref(execute_v6.V5_SEAL)}
    original_auth = file_ref(execute_v6.V5_AUTH)
    run, seal, auth = execute_v6.verify_v5_parent(parent, original_auth)
    assert run == execute_v6.V5_RUN.resolve()
    assert seal["cumulative_cli_tasks"] == 29
    assert seal["cumulative_known_tokens"] == 915748
    assert auth["max_new_cli_tasks"] == 43  # Original five-case authorization is preserved.


def _pool_recovery_fixture(tmp_path):
    pool_root = tmp_path / "pool-offline-recovery-v2"
    case_root = pool_root / "case"
    result = {"summary": {"status": "completed"}, "findings": [], "errors": []}
    write_json(case_root / "result.json", result)
    write_json(case_root / "effective-stage-index.json", {"stages": ["match", "match_lenient",
        "normalize", "align", "screen", "screen"]})
    write_json(case_root / "screen-attestation.json", {"protocol_id": "offline-screen-attestation-v2"})
    stages = [{"stage": "match", "status": "completed"},
        {"stage": "match_lenient", "status": "completed"},
        {"stage": "normalize", "status": "completed"},
        {"stage": "align", "status": "completed"},
        {"stage": "screen", "status": "completed"},
        {"stage": "screen", "status": "validated_offline_recovery"}]
    effective = prep.read_json(execute_v6.V5_RUN / "effective-stage-map.live.json")
    pool = next(row for row in effective["effective_cases"] if row["sample_id"] == prep.PENDING[1])
    pool.update({"case_status": "completed", "result_sha256": prep.sha(case_root / "result.json"),
                 "assigned_model": dict(execute_v6.MODEL_REFERENCE), "effective_stages": stages})
    for row in effective["effective_cases"]:
        if row["sample_id"] in execute_v6.V6_PENDING:
            row["case_status"] = "pending"
    write_json(pool_root / "effective-stage-map.json", effective)
    manifest = {"protocol_id": "actaint-pool-offline-case-recovery-v2",
        "status": "offline_replay_complete", "sample_id": prep.PENDING[1],
        "model_calls": 0, "docker_calls": 0,
        "parent_v5_stopped_seal_sha256": prep.sha(execute_v6.V5_SEAL),
        "result_sha256": prep.sha(case_root / "result.json"),
        "effective_stage_index_sha256": prep.sha(case_root / "effective-stage-index.json"),
        "effective_stage_map_sha256": prep.sha(pool_root / "effective-stage-map.json"),
        "compatibility_attestation_sha256": prep.sha(case_root / "screen-attestation.json")}
    write_json(pool_root / "recovery-manifest.json", manifest)
    return pool_root / "recovery-manifest.json", pool_root / "effective-stage-map.json"


def test_pool_recovery_requires_complete_result_map_and_single_offline_screen(tmp_path):
    manifest, effective = _pool_recovery_fixture(tmp_path)
    refs = {"manifest": file_ref(manifest), "effective_stage_map": file_ref(effective)}
    _path, verified_manifest, _map_path, state = execute_v6.verify_pool_recovery(
        refs, prep.sha(execute_v6.V5_SEAL))
    assert verified_manifest["model_calls"] == 0
    pool = next(row for row in state["effective_cases"] if row["sample_id"] == prep.PENDING[1])
    assert pool["case_status"] == "completed"
    assert sum(stage.get("status") == "validated_offline_recovery"
               for stage in pool["effective_stages"]) == 1
    next(row for row in state["effective_cases"] if row["sample_id"] == execute_v6.V6_PENDING[-1])["case_status"] = "completed"
    write_json(effective, state)
    refs["effective_stage_map"] = file_ref(effective)
    recovery = json.loads(manifest.read_text())
    recovery["effective_stage_map_sha256"] = prep.sha(effective)
    write_json(manifest, recovery)
    refs["manifest"] = file_ref(manifest)
    with pytest.raises(execute_v6.ExecutionStop, match="remaining three cases"):
        execute_v6.verify_pool_recovery(refs, prep.sha(execute_v6.V5_SEAL))


def test_initialization_keeps_prepared_immutable_and_starts_only_three_cases(tmp_path):
    prepared = EXP / "evaluation/judge-pilots/20261030-cost10-v4-remaining5"
    run_output = tmp_path / "v6-run"
    plan = prep.read_json(prepared / "plan.snapshot.json")
    manifest, effective = _pool_recovery_fixture(tmp_path)
    auth = {"cumulative_token_soft_checkpoint": 1_200_000,
        "user_reply_record": {}, "parent_v5": {"path": str(execute_v6.V5_RUN),
            "stopped_seal": file_ref(execute_v6.V5_SEAL)},
        "original_v5_authorization": file_ref(execute_v6.V5_AUTH),
        "pool_recovery": {"manifest": file_ref(manifest),
            "effective_stage_map": file_ref(effective)}}
    before = {p.relative_to(prepared).as_posix(): prep.sha(p)
        for p in prepared.rglob("*") if p.is_file()}
    auth_path = tmp_path / "auth.json"
    write_json(auth_path, auth)
    execute_v6.initialize_run_output(prepared, run_output, plan, auth, auth_path)
    after = {p.relative_to(prepared).as_posix(): prep.sha(p)
        for p in prepared.rglob("*") if p.is_file()}
    assert before == after
    progress = prep.read_json(run_output / "run-progress.json")
    assert [row["sample_id"] for row in progress["queue"]] == list(execute_v6.V6_PENDING)
    assert len(list((run_output / "cases").iterdir())) == 3
    effective_live = prep.read_json(run_output / "effective-stage-map.live.json")
    assert "v4_run" in effective_live["roots"] and "v6_run" in effective_live["roots"]
    assert next(row for row in effective_live["effective_cases"]
                if row["sample_id"] == prep.PENDING[1])["case_status"] == "completed"


def test_usage_ledger_extends_v5_29_calls_without_reset_or_duplication(tmp_path):
    run = tmp_path / "v6-run"
    sid = execute_v6.V6_PENDING[0]
    calls = run / "cases" / sid / "attempts/attempt-001/calls"
    calls.mkdir(parents=True)
    for name, value in (("run-manifest.json", {}), ("execution-plan.snapshot.json", {}),
                        ("authorization.snapshot.json", {})):
        write_json(run / name, value)
    meta = calls / "0001.cli-meta.json"
    write_json(meta, {"cli_process_started": True, "stage": "match", "status": "completed",
        "usage": {"input_tokens": 100, "output_tokens": 20}})
    write_json(calls / "0001.stage.json", {"stage": "match"})
    write_json(calls.parent.parent.parent / "stage-cache.json", {"schema_version": 1,
        "stages": {"match:" + "a" * 64: {"stage": "match", "status": "completed",
            "payload_sha256": "a" * 64, "response_sha256": "b" * 64,
            "raw_artifacts": [{"path": "attempts/attempt-001/calls/0001.cli-meta.json",
                "sha256": prep.sha(meta), "bytes": meta.stat().st_size}]}}})
    plan = {"model": {"name": "gpt-6.1-sol", "reasoning_effort": "high"}}
    v2 = SimpleNamespace(summarize_cli_meta=lambda _p: {"cli_tasks_started": 1,
        "tokens_observed": 120, "token_usage_complete": True})
    execute_v6.refresh_ledger(EXP / "evaluation/judge-pilots/20261030-cost10-v4-remaining5",
                              run, plan, v2)
    execute_v6.refresh_ledger(EXP / "evaluation/judge-pilots/20261030-cost10-v4-remaining5",
                              run, plan, v2)
    ledger = prep.read_json(run / "usage-ledger.live.json")
    assert len(ledger["entries"]) == 30
    assert ledger["totals"] == {"started_cli_tasks": 30, "known_tokens": 915868,
        "accepted_old_unknown_usage_tasks": 1, "new_usage_complete": True}
    assert ledger["roots"]["v6_run"]["path"] == str(run)
    assert "v4_run" in ledger["roots"]


def test_selected_rows_join_full_index_by_sample_and_prepared_hash():
    prepared = EXP / "evaluation/judge-pilots/20261030-cost10-v4-remaining5"
    plan = prep.read_json(prepared / "plan.snapshot.json")
    selected = execute_v6.selected_case_inputs(plan)
    assert tuple(sid for sid in prep.PENDING[2:] if sid in selected) == execute_v6.V6_PENDING
    for identity in plan["selection"]:
        row = selected[identity["sample_id"]]
        assert row["prepared_sha256"] == identity["prepared_sha256"]
        assert isinstance(row.get("prepared"), str) and row["prepared"]


def test_selected_rows_reject_hash_mismatch(monkeypatch, tmp_path):
    package = tmp_path / "package"
    index_path = package / "index.host-only.json"
    write_json(index_path, {"cases": [{"sample_id": "one", "prepared": "cases/one",
                                       "prepared_sha256": "b" * 64}]})
    plan = {"input_package": {"path": str(package), "index_sha256": prep.sha(index_path)},
            "selection": [{"sample_id": "one", "prepared_sha256": "a" * 64}]}
    with pytest.raises(execute_v6.ExecutionStop, match="identity or prepared hash"):
        execute_v6.selected_case_inputs(plan)


def test_incomplete_case_result_is_not_counted_as_completed(tmp_path):
    case = tmp_path / "case"
    case.mkdir()
    queue = {"sample_id": "remaining", "status": "running"}
    result = {"summary": {"status": "completed"}, "errors": []}
    complete = execute_v6.save_case_outcome(case, queue, result, usage_known=False,
                                           v9=SimpleNamespace(write_queues=lambda *_: None))
    assert not complete
    assert queue["status"] == "evaluation_incomplete"
    assert (case / "result.incomplete.json").is_file()
    assert not (case / "result.json").exists()
