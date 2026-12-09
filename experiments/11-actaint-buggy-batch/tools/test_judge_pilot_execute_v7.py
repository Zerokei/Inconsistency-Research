from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).with_name("judge_pilot_execute_v7.py")
SPEC = importlib.util.spec_from_file_location("judge_pilot_execute_v7_tests", SCRIPT)
execute_v7 = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(execute_v7)
prep = execute_v7.prep
EXP = prep.EXPERIMENT


def write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def file_ref(path: Path):
    return {"path": str(path.resolve()), "sha256": prep.sha(path)}


def test_v7_scope_and_budget_are_parent29_plus_remaining4():
    assert execute_v7.BASE_CLI_TASKS == 29
    assert execute_v7.BASE_KNOWN_TOKENS == 915748
    assert execute_v7.MAX_NEW_TASKS == 31
    assert execute_v7.V7_PENDING == tuple(prep.PENDING[1:])
    assert len(execute_v7.V7_PENDING) == 4
    auth = {"cumulative_token_soft_checkpoint": 1_200_000}
    global_stats = {"cli_tasks_started": 30, "cli_tasks_started_upper_bound": 30,
        "tokens_observed": 284000, "token_usage_complete": True}
    case_stats = {"cli_tasks_started": 5, "cli_tasks_started_upper_bound": 5}
    execute_v7.budget_gate(global_stats, case_stats, auth, inherited_case_tasks=6)
    with pytest.raises(execute_v7.ExecutionStop, match="Per-case"):
        execute_v7.budget_gate(global_stats,
            {**case_stats, "cli_tasks_started_upper_bound": 6}, auth, inherited_case_tasks=6)
    with pytest.raises(execute_v7.ExecutionStop, match="task budget"):
        execute_v7.budget_gate({**global_stats, "cli_tasks_started_upper_bound": 31},
            case_stats, auth, inherited_case_tasks=6)
    with pytest.raises(execute_v7.ExecutionStop, match="unknown"):
        execute_v7.budget_gate({**global_stats, "token_usage_complete": False},
            case_stats, auth, inherited_case_tasks=6)


def _pool_recovery_refs():
    root = EXP / "results/judge-cost-pilot-v5-finalization/pool-partial-recovery-v4"
    return {"manifest": file_ref(root / "recovery-manifest.json"),
        "effective_stage_map": file_ref(root / "effective-stage-map.json"),
        "responses_snapshot": file_ref(root / "case/responses.snapshot.json")}


def test_partial_pool_requires_six_bound_responses_and_two_missing_screens(tmp_path):
    refs = _pool_recovery_refs()
    manifest_path, verified, effective_path, state, loaded = execute_v7.verify_pool_recovery(
        refs, prep.sha(execute_v7.V5_SEAL))
    assert manifest_path.name == "recovery-manifest.json"
    assert verified["case_is_complete"] is False
    assert effective_path == Path(refs["effective_stage_map"]["path"])
    assert len(loaded["stages"]) == 6
    assert len(loaded["missing_stage_keys"]) == 2
    loaded["stages"].pop(next(iter(loaded["stages"])))
    bad_snapshot = tmp_path / "bad-snapshot.json"
    write_json(bad_snapshot, loaded)
    refs["responses_snapshot"] = file_ref(bad_snapshot)
    with pytest.raises(execute_v7.ExecutionStop, match="recovery|six exact"):
        execute_v7.verify_pool_recovery(refs, prep.sha(execute_v7.V5_SEAL))


def test_inherited_replay_only_returns_exact_keys_and_validates_response(tmp_path):
    stage, payload = "screen", {"finding": "F-3", "source": "Pool.sol"}
    payload_hash = prep.load_v2().canonical_payload_hash(stage, payload)
    key = f"{stage}:{payload_hash}"
    response = {"status": "supported"}
    snapshot = {"stages": {key: {"stage": stage, "stage_key": key,
        "payload_sha256": payload_hash, "response": response,
        "response_sha256": execute_v7._response_sha(response)}}}
    snapshot_path = tmp_path / "responses.json"
    write_json(snapshot_path, snapshot)
    audit = tmp_path / "replay.jsonl"
    replay = execute_v7.InheritedResponseReplay(file_ref(snapshot_path), audit)
    validate_calls = []
    found = replay.invoke(stage, payload, lambda *args: validate_calls.append(args),
        prep.load_v2().canonical_payload_hash)
    assert found == response and len(validate_calls) == 1
    assert replay.invoke(stage, {"different": True}, lambda *_: None,
        prep.load_v2().canonical_payload_hash) is None
    replay.assert_all_replayed()
    assert len(audit.read_text().splitlines()) == 1


def test_initialization_keeps_prepared_immutable_and_starts_pool_plus_last_three(tmp_path):
    prepared = EXP / "evaluation/judge-pilots/20261030-cost10-v4-remaining5"
    run_output = tmp_path / "v7-run"
    plan = prep.read_json(prepared / "plan.snapshot.json")
    refs = _pool_recovery_refs()
    auth = {"cumulative_token_soft_checkpoint": 1_200_000,
        "user_reply_record": {}, "parent_v5": {"path": str(execute_v7.V5_RUN),
            "stopped_seal": file_ref(execute_v7.V5_SEAL)},
        "original_v5_authorization": file_ref(execute_v7.V5_AUTH),
        "pool_recovery": refs}
    auth_path = tmp_path / "auth.json"
    write_json(auth_path, auth)
    before = {p.relative_to(prepared).as_posix(): prep.sha(p)
        for p in prepared.rglob("*") if p.is_file()}
    execute_v7.initialize_run_output(prepared, run_output, plan, auth, auth_path)
    after = {p.relative_to(prepared).as_posix(): prep.sha(p)
        for p in prepared.rglob("*") if p.is_file()}
    assert before == after
    progress = prep.read_json(run_output / "run-progress.json")
    assert [row["sample_id"] for row in progress["queue"]] == list(execute_v7.V7_PENDING)
    assert len(list((run_output / "cases").iterdir())) == 4
    effective_live = prep.read_json(run_output / "effective-stage-map.live.json")
    pool = next(row for row in effective_live["effective_cases"] if row["sample_id"] == prep.PENDING[1])
    assert pool["case_status"] == "pending"
    assert len(pool["effective_stages"]) == 6
    assert "v4_run" in effective_live["roots"] and "v7_run" in effective_live["roots"]


def test_pool_new_attempt_is_002_and_inherited_stages_count_toward_case_cap():
    assert execute_v7.PER_CASE_CAP - 6 == 6
    assert execute_v7.V7_PENDING[0] == prep.PENDING[1]
    assert execute_v7.attempt_name(prep.PENDING[1]) == "attempt-002"
    assert execute_v7.attempt_name(execute_v7.V7_PENDING[1]) == "attempt-001"


def test_actual_pool_source_read_budget_is_carried_forward():
    refs = _pool_recovery_refs()
    _mp, _manifest, _ep, _effective, snapshot = execute_v7.verify_pool_recovery(
        refs, prep.sha(execute_v7.V5_SEAL))
    assert execute_v7.inherited_screen_usage(snapshot) == (27, 152171)


def test_selected_rows_join_full_index_by_sample_and_prepared_hash():
    prepared = EXP / "evaluation/judge-pilots/20261030-cost10-v4-remaining5"
    plan = prep.read_json(prepared / "plan.snapshot.json")
    selected = execute_v7.selected_case_inputs(plan)
    assert tuple(sid for sid in prep.PENDING[1:] if sid in selected) == execute_v7.V7_PENDING
    for identity in plan["selection"]:
        row = selected[identity["sample_id"]]
        assert row["prepared_sha256"] == identity["prepared_sha256"]
        assert isinstance(row.get("prepared"), str) and row["prepared"]
