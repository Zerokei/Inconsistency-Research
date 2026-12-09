from __future__ import annotations

import hashlib
import json
from pathlib import Path

import judge_pilot_runner_v2 as runner


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _meta(path: Path, *, stage: str, number: int, usage: dict | None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"cli_process_started": True, "stage": stage,
                                "number": number, "usage": usage}), encoding="utf-8")


def test_only_exact_parent_task_has_unknown_usage_waiver(tmp_path: Path) -> None:
    cases = tmp_path / "cases"
    parent_meta = cases / "sample-x/attempts/attempt-001/calls/0002.cli-meta.json"
    _meta(parent_meta, stage="match_lenient", number=2, usage=None)
    waiver = {"meta_relative_path": parent_meta.relative_to(tmp_path).as_posix(),
              "meta_sha256": _sha(parent_meta), "stage": "match_lenient", "call_number": 2}
    stats = runner.recovery_meta_stats(cases, waiver)
    assert stats["cli_tasks_started"] == 1
    assert stats["waiver_match_count"] == 1
    assert stats["dispatch_usage_known_except_accepted_parent_waiver"] is True

    # Same sample/stage/call number in a new attempt is not covered by the waiver.
    new_meta = cases / "sample-x/attempts/attempt-002/calls/0002.cli-meta.json"
    _meta(new_meta, stage="match_lenient", number=2, usage=None)
    stats = runner.recovery_meta_stats(cases, waiver)
    assert stats["cli_tasks_started"] == 2
    assert stats["waiver_match_count"] == 1
    assert stats["dispatch_usage_known_except_accepted_parent_waiver"] is False
    assert len(stats["unwaived_unknown_usage"]) == 1


def test_malformed_usage_is_an_unwaived_global_unknown(tmp_path: Path) -> None:
    cases = tmp_path / "cases"
    path = cases / "sample-y/attempts/attempt-001/calls/0001.cli-meta.json"
    _meta(path, stage="normalize", number=1, usage={"input_tokens": -1, "output_tokens": 9})
    stats = runner.recovery_meta_stats(cases, {"meta_relative_path": "never", "meta_sha256": "0" * 64,
        "stage": "match_lenient", "call_number": 2})
    assert stats["cli_tasks_started"] == 1
    assert stats["dispatch_usage_known_except_accepted_parent_waiver"] is False
    assert stats["unwaived_unknown_usage"][0]["reason"] == "usage_missing_or_invalid"


def test_effective_map_keeps_multiple_distinct_stage_payloads(tmp_path: Path) -> None:
    case = tmp_path / "sample-x"
    stages = {}
    expected_keys = []
    for idx in (1, 2):
        stage = "screen"
        payload_sha = f"{idx:064x}"
        stage_key = f"{stage}:{payload_sha}"
        artifact_path = case / "attempts/attempt-001/calls" / f"{idx:04d}.parsed.json"
        artifact_path.parent.mkdir(parents=True, exist_ok=True)
        artifact_path.write_text(json.dumps({"decision": "insufficient_evidence"}), encoding="utf-8")
        stages[stage_key] = {
            "status": "completed", "stage": stage, "payload_sha256": payload_sha,
            "raw_artifacts": [{"path": artifact_path.relative_to(case).as_posix(),
                               "sha256": _sha(artifact_path), "bytes": artifact_path.stat().st_size}],
        }
        expected_keys.append(stage_key)
    runner.write_json(case / "stage-cache.json", {"schema_version": 1, "stages": stages})
    result = runner.write_effective_stage_map(case, "sample-x", "parent-run", "new-run", [])
    assert set(result["effective"]) == set(expected_keys)
    assert len(result["stages"]["screen"]) == 2
    assert {entry["provenance"]["source"] for entry in result["effective"].values()} == {"new"}
    assert all(entry["raw_artifacts"][0]["parent_snapshot_path"] is None
               for entry in result["effective"].values())


def test_first_attempt_one_artifacts_are_new_without_parent_copy(tmp_path: Path) -> None:
    case = tmp_path / "active/sample-x"
    parent_case = tmp_path / "parent-run-snapshot/cases/sample-x"
    artifact = case / "attempts/attempt-001/calls/0001.parsed.json"
    artifact.parent.mkdir(parents=True)
    artifact.write_text("{}", encoding="utf-8")
    payload_sha = "b" * 64
    runner.write_json(case / "stage-cache.json", {"schema_version": 1, "stages": {
        f"screen:{payload_sha}": {"status": "completed", "stage": "screen",
            "payload_sha256": payload_sha, "raw_artifacts": [{
                "path": artifact.relative_to(case).as_posix(), "sha256": _sha(artifact),
                "bytes": artifact.stat().st_size}]}}})
    mapped = runner.write_effective_stage_map(case, "sample-x", "parent-run", "new-run", [], parent_case)
    entry = mapped["effective"][f"screen:{payload_sha}"]
    assert entry["provenance"] == {"run_id": "new-run", "source": "new"}
    assert entry["raw_artifacts"][0]["parent_snapshot_path"] is None


def test_effective_map_fails_closed_on_changed_raw_artifact(tmp_path: Path) -> None:
    case = tmp_path / "sample-x"
    artifact = case / "attempts/attempt-001/calls/0001.parsed.json"
    artifact.parent.mkdir(parents=True)
    artifact.write_text("{}", encoding="utf-8")
    payload_sha = "a" * 64
    runner.write_json(case / "stage-cache.json", {"schema_version": 1, "stages": {
        f"normalize:{payload_sha}": {"status": "completed", "stage": "normalize",
            "payload_sha256": payload_sha, "raw_artifacts": [{
                "path": artifact.relative_to(case).as_posix(), "sha256": _sha(artifact),
                "bytes": artifact.stat().st_size}]}}})
    artifact.write_text("tampered", encoding="utf-8")
    try:
        runner.write_effective_stage_map(case, "sample-x", "parent-run", "new-run", [])
    except runner.ManualRecovery:
        pass
    else:
        raise AssertionError("tampered cache artifact should be rejected")


def test_stage_replay_reuses_exact_verified_response_without_dispatch(tmp_path: Path) -> None:
    case = tmp_path / "sample-x"
    call_dir = case / "attempts/attempt-001/calls"
    call_dir.mkdir(parents=True)
    stage, payload = "match", {"reference": {"id": "R-1"}, "report_blocks": []}
    response = {"reference_id": "R-1", "decision": "not_matched", "reason": "No matching evidence.",
                "report_evidence": []}
    payload_sha = runner.canonical_payload_hash(stage, payload)
    usage = {"input_tokens": 12, "output_tokens": 4}
    artifacts = []
    files = {
        "0001.codex-reply.json": {"ok": True, "content": json.dumps(response), "usage": usage},
        "0001.cli-meta.json": {"status": "completed", "stage": stage,
                               "cli_process_started": True, "usage": usage},
        "0001.parsed.json": response,
    }
    for name, value in files.items():
        path = call_dir / name
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        artifacts.append({"path": path.relative_to(case).as_posix(), "sha256": _sha(path),
                          "bytes": path.stat().st_size})
    response_sha = runner.digest_bytes(json.dumps(response, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode())
    runner.write_json(case / "stage-cache.json", {"schema_version": 1, "stages": {
        f"{stage}:{payload_sha}": {"status": "completed", "stage": stage,
            "payload_sha256": payload_sha, "response": response, "response_sha256": response_sha,
            "raw_artifacts": artifacts}}})

    class NoDispatch:
        attempted = 0

        def __call__(self, *_args):
            raise AssertionError("A verified parent stage must replay without a model call")

    replay = runner.StageReplay(case)
    observed_validation = []
    restored = replay.invoke(stage, payload, NoDispatch(),
        lambda: (_ for _ in ()).throw(AssertionError("cache replay must not run the budget gate")),
        lambda s, p, r: observed_validation.append((s, p, r)))
    assert restored == response
    assert observed_validation == [(stage, payload, response)]


def test_completed_case_integrity_is_checked_on_terminal_resume(tmp_path: Path) -> None:
    case = tmp_path / "cases/sample-x"
    case.mkdir(parents=True)
    result = case / "result.json"
    result.write_text("{}", encoding="utf-8")
    stage_map = case / "stage-effective-map.json"
    stage_map.write_text("{}", encoding="utf-8")
    case_run = {"result_sha256": _sha(result), "stage_effective_map_sha256": _sha(stage_map)}
    (case / "case-run.json").write_text(json.dumps(case_run), encoding="utf-8")
    row = {"sample_id": "sample-x", "status": "completed", "result_sha256": _sha(result),
           "stage_effective_map_sha256": _sha(stage_map)}
    runner.verify_completed_case_artifacts(tmp_path, [row])
    result.write_text("tampered", encoding="utf-8")
    try:
        runner.verify_completed_case_artifacts(tmp_path, [row])
    except runner.PilotError:
        pass
    else:
        raise AssertionError("terminal resume must reject a changed completed result")
