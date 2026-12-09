import hashlib
import json
from pathlib import Path

from summarize_judge_cost_pilot_v2 import summarize


def dump(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True), encoding="utf-8")
    return path


def sha(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture(tmp_path):
    parent = tmp_path / "parent"
    run = tmp_path / "recovery"
    (run / "parent-run-snapshot/cases").mkdir(parents=True)
    cases = []
    for stratum, n in (("empty", 2), ("small", 3), ("medium", 3), ("large", 2)):
        for i in range(n):
            sid = f"{stratum}-{i}"
            cases.append({"sample_id": sid, "case_id": sid, "stratum": stratum})
    weights = {s: {"population_n": 30, "sample_n": n} for s, n in
               (("empty", 2), ("small", 3), ("medium", 3), ("large", 2))}
    selection = dump(tmp_path / "selection.json", {"protocol_id": "test", "selection": {"weights": weights}, "sample": cases})
    pricing = dump(tmp_path / "pricing.json", {"credits_per_million": {
        "uncached_input_tokens": 250, "cached_input_tokens": 25, "output_tokens": 1250}})
    parent.mkdir()
    dump(parent / "progress.json", {"status": "stopped"})
    parent_calls = parent / "cases/small-0/attempts/attempt-001/calls"
    dump(parent_calls / "0001.cli-meta.json", {"stage": "match", "cli_process_started": True,
         "status": "completed", "usage": {"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 10}})
    dump(parent / "cases/small-1/attempts/attempt-001/calls/0001.cli-meta.json", {
        "stage": "match_lenient", "cli_process_started": True, "status": "failed"})
    # A copied parent artifact in the recovery tree is still one actual call.
    copied = run / "cases/small-0/attempts/attempt-001/calls/0001.cli-meta.json"
    copied.parent.mkdir(parents=True)
    copied.write_bytes((parent_calls / "0001.cli-meta.json").read_bytes())
    # Recovery replacement for an invalidated parent screen is effective once.
    replay_dir = run / "cases/small-0/attempts/attempt-002/calls"
    replay_meta = dump(replay_dir / "0001.cli-meta.json", {"stage": "screen", "cli_process_started": True,
         "status": "completed", "usage": {"input_tokens": 200, "cached_input_tokens": 100, "output_tokens": 20}})
    raw = [{"path": "attempts/attempt-002/calls/0001.cli-meta.json", "sha256": sha(replay_meta),
            "bytes": replay_meta.stat().st_size, "parent_snapshot_path": None,
            "provenance": {"run_id": "v2", "source": "new"}}]
    second_meta = dump(run / "cases/small-0/attempts/attempt-002/calls/0002.cli-meta.json", {
        "stage": "screen", "cli_process_started": True, "status": "completed",
        "usage": {"input_tokens": 50, "cached_input_tokens": 10, "output_tokens": 5}})
    raw2 = [{"path": "attempts/attempt-002/calls/0002.cli-meta.json", "sha256": sha(second_meta),
             "bytes": second_meta.stat().st_size, "parent_snapshot_path": None,
             "provenance": {"run_id": "v2", "source": "new"}}]
    dump(run / "cases/small-0/stage-effective-map.json", {"schema_version": 1, "sample_id": "small-0",
        "new_run_id": "v2", "effective": [
            {"stage": "screen", "stage_key": "old-screen-key", "status": "completed",
             "raw_artifacts": raw, "provenance": {"run_id": "v2", "source": "new"}},
            {"stage": "screen", "stage_key": "second-screen-key", "status": "completed",
             "raw_artifacts": raw2, "provenance": {"run_id": "v2", "source": "new"}}]})
    for row in cases:
        sid = row["sample_id"]
        if sid == "small-0":
            status = "completed"
        else:
            status = "completed_zero_task_no_report" if row["stratum"] == "empty" else "completed"
            # Every nonempty case has a successful effective stage.
            if row["stratum"] != "empty":
                d = run / "cases" / sid / "attempts/attempt-001/calls"
                meta = dump(d / "0001.cli-meta.json", {"stage": "match", "cli_process_started": True,
                    "status": "completed", "usage": {"input_tokens": 10, "cached_input_tokens": 0, "output_tokens": 2}})
                rawref = [{"path": "attempts/attempt-001/calls/0001.cli-meta.json", "sha256": sha(meta),
                           "bytes": meta.stat().st_size, "parent_snapshot_path": None,
                           "provenance": {"run_id": "v2", "source": "new"}}]
                dump(run / "cases" / sid / "stage-effective-map.json", {"schema_version": 1,
                    "sample_id": sid, "new_run_id": "v2", "effective": [{"stage": "match", "stage_key": f"key-{sid}",
                    "status": "completed", "raw_artifacts": rawref, "provenance": {"run_id": "v2", "source": "new"}}]})
        row["_status"] = status
    plan = dump(tmp_path / "plan.json", {"protocol_id": "actaint-judge-pilot-v2", "parent_run": {"path": str(parent),
        "waiver": {"meta_relative_path": "unknown"}}, "recovery": {"invalidations": [
            {"sample_id": "small-0", "stage_key": "old-screen-key"}]}})
    dump(run / "progress.json", {"plan_sha256": sha(plan), "queue": [
        {"sample_id": row["sample_id"], "status": row["_status"]} for row in cases]})
    return run, selection, plan, pricing


def test_effective_workflow_weighting_and_actual_dedup_unknown(tmp_path):
    run, selection, plan, pricing = fixture(tmp_path)
    report = summarize(run, selection, plan, pricing)
    # 2 empty zero; 8 nonempty, one case has replacement screen cost.
    assert report["effective_workflow"]["completed_cases"] == 10
    assert report["effective_workflow"]["usage_complete_cases"] == 10
    estimate = report["effective_workflow"]["estimates"]["input_tokens"]
    assert estimate["status"] == "design_weighted_point_estimate_no_CI"
    assert estimate["confidence_interval"] is None
    # Small stratum observations: 250, 10, 10. Both same-stage screen payloads count.
    assert estimate["estimated_total"] == 30 * ((250 + 10 + 10) / 3) + 30 * 10 + 30 * 10
    assert estimate["estimated_remaining_110"] == 27 * ((250 + 10 + 10) / 3) + 27 * 10 + 28 * 10
    screen = report["effective_workflow"]["estimates"]["screen_stage"]
    assert screen["valid_sample_calls"] == 2
    actual = report["actual_spend_parent_plus_recovery"]
    # Parent 2 + child new recovery 9 (one copy of parent match is deduped).
    assert actual["started_calls"] == 11
    assert actual["known_tokens"] == 110 + 7 * 12 + 220 + 55
    assert len(actual["unknown_started_tasks"]) == 1
    assert actual["exact_total_cost_available"] is False
    assert report["effective_workflow"]["estimates"]["screen_stage"]["estimated_total"] == 2750.0


def test_effective_invalidated_parent_stage_rejected(tmp_path):
    run, selection, plan, pricing = fixture(tmp_path)
    path = run / "cases/small-0/stage-effective-map.json"
    doc = json.loads(path.read_text())
    doc["effective"][0]["provenance"] = {"run_id": "v1", "source": "parent"}
    dump(path, doc)
    try:
        summarize(run, selection, plan, pricing)
    except ValueError as exc:
        assert "Invalidated parent stage" in str(exc)
    else:
        raise AssertionError("invalidated parent screen should not be accepted as effective")
