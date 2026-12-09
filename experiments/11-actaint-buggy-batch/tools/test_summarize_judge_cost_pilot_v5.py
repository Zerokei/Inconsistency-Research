import hashlib
import json
from pathlib import Path

from summarize_judge_cost_pilot_v5 import _estimate, _screen_estimate, render_text, summarize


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
    parent_snapshot_meta = run / "parent-run-snapshot/cases/small-0/attempts/attempt-001/calls/0001.cli-meta.json"
    parent_snapshot_meta.parent.mkdir(parents=True)
    parent_snapshot_meta.write_bytes((parent_calls / "0001.cli-meta.json").read_bytes())
    parent_meta_ref = {"path": "attempts/attempt-001/calls/0001.cli-meta.json",
        "sha256": sha(copied), "bytes": copied.stat().st_size,
        "provenance": {"run_id": "parent", "source": "parent"}}
    # Recovery replacement for an invalidated parent screen is effective once.
    replay_dir = run / "cases/small-0/attempts/attempt-002/calls"
    replay_meta = dump(replay_dir / "0001.cli-meta.json", {"stage": "screen", "cli_process_started": True,
         "status": "completed", "usage": {"input_tokens": 200, "cached_input_tokens": 100, "output_tokens": 20}})
    raw = [{"path": "attempts/attempt-002/calls/0001.cli-meta.json", "sha256": sha(replay_meta),
            "bytes": replay_meta.stat().st_size,
            "provenance": {"run_id": "v2", "source": "new"}}]
    second_meta = dump(run / "cases/small-0/attempts/attempt-002/calls/0002.cli-meta.json", {
        "stage": "screen", "cli_process_started": True, "status": "completed",
        "usage": {"input_tokens": 50, "cached_input_tokens": 10, "output_tokens": 5}})
    raw2 = [{"path": "attempts/attempt-002/calls/0002.cli-meta.json", "sha256": sha(second_meta),
             "bytes": second_meta.stat().st_size,
             "provenance": {"run_id": "v2", "source": "new"}}]
    dump(run / "cases/small-0/stage-effective-map.json", {"schema_version": 1, "sample_id": "small-0",
        "new_run_id": "v2", "parent_run_id": "parent", "effective": [
            {"stage": "match", "stage_key": "parent-match-key", "status": "completed",
             "raw_artifacts": [parent_meta_ref], "provenance": {"run_id": "parent", "source": "parent"}},
            {"stage": "screen", "stage_key": "old-screen-key", "payload_sha256": "c" * 64, "status": "completed",
             "raw_artifacts": raw, "provenance": {"run_id": "v2", "source": "new"}},
            {"stage": "screen", "stage_key": "second-screen-key", "payload_sha256": "d" * 64, "status": "completed",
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
                           "bytes": meta.stat().st_size,
                           "provenance": {"run_id": "v2", "source": "new"}}]
                dump(run / "cases" / sid / "stage-effective-map.json", {"schema_version": 1,
                    "sample_id": sid, "new_run_id": "v2", "effective": [{"stage": "match", "stage_key": f"key-{sid}",
                    "status": "completed", "raw_artifacts": rawref, "provenance": {"run_id": "v2", "source": "new"}}]})
        row["_status"] = status
    parent_progress_sha = sha(parent / "progress.json")
    plan = dump(tmp_path / "plan.json", {"protocol_id": "actaint-judge-pilot-v2", "parent_run": {"path": str(parent),
        "progress_sha256": parent_progress_sha, "plan_sha256": "a" * 64,
        "waiver": {"meta_relative_path": "unknown"}}, "recovery": {"invalidations": [
            {"sample_id": "small-0", "stage_key": "old-screen-key"}]}})
    dump(run / "progress.json", {"plan_sha256": sha(plan), "queue": [
        {"sample_id": row["sample_id"], "status": row["_status"],
         **({"stage_effective_map_sha256": sha(run / "cases" / row["sample_id"] / "stage-effective-map.json")}
            if (run / "cases" / row["sample_id"] / "stage-effective-map.json").is_file() else {})}
        for row in cases]})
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
    # Small stratum observations: inherited match + two screens + another case's match.
    assert estimate["estimated_total"] == 30 * ((350 + 10 + 10) / 3) + 30 * 10 + 30 * 10
    assert estimate["estimated_remaining_110"] == 27 * ((350 + 10 + 10) / 3) + 27 * 10 + 28 * 10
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
    doc["effective"][1]["provenance"] = {"run_id": "v1", "source": "parent"}
    dump(path, doc)
    progress_path = run / "progress.json"
    progress = json.loads(progress_path.read_text())
    for row in progress["queue"]:
        if row["sample_id"] == "small-0":
            row["stage_effective_map_sha256"] = sha(path)
    dump(progress_path, progress)
    try:
        summarize(run, selection, plan, pricing)
    except ValueError as exc:
        assert "Invalidated parent stage" in str(exc)
    else:
        raise AssertionError("invalidated parent screen should not be accepted as effective")


def test_failed_transport_stage_counts_normally_only_with_bound_compatibility_attestation(tmp_path):
    run, selection, plan, pricing = fixture(tmp_path)
    case_dir = run / "cases/small-0"
    map_path = case_dir / "stage-effective-map.json"
    mapping = json.loads(map_path.read_text())
    stage = mapping["effective"][1]
    meta_path = case_dir / stage["raw_artifacts"][0]["path"]
    meta = json.loads(meta_path.read_text())
    meta["status"] = "failed"
    meta["error_category"] = "mcp_tool_failed"
    dump(meta_path, meta)
    meta_ref = stage["raw_artifacts"][0]
    meta_ref["sha256"] = sha(meta_path)
    meta_ref["bytes"] = meta_path.stat().st_size
    recovery_dir = case_dir / "compatibility-recoveries"
    recovery_dir.mkdir()
    artifacts = {}
    roles = ("meta", "reply", "final", "audit", "events", "catalog", "workspace_manifest",
             "job", "prompt", "system", "stage", "review")
    role_paths = {
        "meta": "attempts/attempt-002/calls/0001.cli-meta.json",
        "reply": "attempts/attempt-002/calls/0001.codex-reply.json",
        "final": "attempts/attempt-002/calls/0001.cli-final.txt",
        "audit": "attempts/attempt-002/calls/0001.source-reads.jsonl",
        "events": "attempts/attempt-002/calls/0001.cli-events.jsonl",
        "catalog": "attempts/attempt-002/source-workspace/catalog.json",
        "workspace_manifest": "attempts/attempt-002/source-workspace/manifest.json",
        "job": "attempts/attempt-002/calls/0001.codex-job.json",
        "prompt": "attempts/attempt-002/calls/0001.cli-prompt.txt",
        "system": "attempts/attempt-002/calls/0001.cli-system.txt",
        "stage": "attempts/attempt-002/calls/0001.stage.json",
        "review": "compatibility-recoveries/screen-recovery-review.json",
    }
    review_src = Path(__file__).resolve().parents[1] / "results/judge-cost-pilot-v2-finalization/screen-recovery-review.json"
    for role in roles:
        target = case_dir / role_paths[role]
        target.parent.mkdir(parents=True, exist_ok=True)
        if role == "meta":
            evidence_path = meta_path
        else:
            if role == "review":
                target.write_bytes(review_src.read_bytes())
            else:
                target.write_text(f"{role} evidence", encoding="utf-8")
            evidence_path = target
        artifacts[role] = {"path": evidence_path.relative_to(case_dir).as_posix(),
                           "sha256": sha(evidence_path), "bytes": evidence_path.stat().st_size}
    runtime_root = run / "runtime"
    runtime_files = {
        "protocol_sha256": (runtime_root / "11-actaint-buggy-batch/evaluation/protocol-screen-local-read-v3.json", "protocol"),
        "prompt_sha256": (runtime_root / "11-actaint-buggy-batch/evaluation/prompts/screen-local-read-v3.txt", "prompt"),
        "reader_sha256": (runtime_root / "11-actaint-buggy-batch/tools/judge_local_read_v3.py", "reader"),
        "schema_sha256": (runtime_root / "10-actaint-baseline/evaluation/schemas-v9/screen.json", "schema"),
        "transport_v3_source_sha256": (runtime_root / "11-actaint-buggy-batch/tools/judge_codex_transport_v2.py", "transport"),
    }
    runtime_hashes = {"runtime_tree_sha256": "a" * 64}
    for key, (path, content) in runtime_files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        runtime_hashes[key] = sha(path)
    dump(run / "runtime-overlay.json", {"runtime_sha256": "a" * 64,
        "compatibility_transport_alias": {"source_sha256": runtime_hashes["transport_v3_source_sha256"],
            "adapted_runtime_sha256": "a" * 64}})
    inner_plan_path = run / "plan.snapshot.json"
    dump(inner_plan_path, {"protocol_id": "test-inner"})
    inner_plan_sha = sha(inner_plan_path)
    attestation = {
        "schema_version": 1, "protocol_id": "actaint-screen-compat-recovery-v1",
        "status": "validated_compatibility_recovery", "sample_id": "small-0", "stage": "screen",
        "stage_key": stage["stage_key"], "payload_sha256": stage["payload_sha256"],
        "origin_run_id": "parent", "inherited_plan_sha256": inner_plan_sha,
        "artifacts": artifacts,
        "runtime_hashes": runtime_hashes,
        "validation": {"validator": "actaint-screen-local-read-v3.validate_read_screening", "passed": True,
            "decision": "apparently_invalid", "successful_read_lines": 9,
            "failed_tools": [{"tool": "search_code", "args": {}, "error_code": "invalid_params"},
                             {"tool": "search_code", "args": {}, "error_code": "invalid_params"}],
            "nonrecoverable_errors": [], "final_citation_count": 4},
        "usage": meta["usage"], "raw_transport_status_preserved": "mcp_tool_failed",
        "recovery_does_not_claim_tool_calls_succeeded": True,
    }
    attestation_path = recovery_dir / f"screen-{stage['stage_key'].split(':', 1)[-1]}.json"
    dump(attestation_path, attestation)
    stage["compatibility_recovery"] = {"path": attestation_path.relative_to(case_dir).as_posix(),
        "sha256": sha(attestation_path), "protocol_id": "actaint-screen-compat-recovery-v1"}
    dump(map_path, mapping)
    progress_path = run / "progress.json"
    progress = json.loads(progress_path.read_text())
    for queue in progress["queue"]:
        if queue["sample_id"] == "small-0":
            queue["stage_effective_map_sha256"] = sha(map_path)
    dump(progress_path, progress)
    relative_attestation = attestation_path.relative_to(run).as_posix()
    wrapper_plan_path = run / "v3-wrapper-plan.json"
    dump(wrapper_plan_path, {"protocol_id": "actaint-judge-pilot-v3-compat-resume",
        "inherited_plan": {"path": "unused-inner-plan", "sha256": inner_plan_sha},
        "effective_inherited_plan_sha256": inner_plan_sha,
        "parent_run": {"parent_run": "/tmp/parent", "inherited_plan_sha256": inner_plan_sha},
        "compatibility_attestation": {"path": relative_attestation, "sha256": sha(attestation_path)}})
    dump(run / "v3-wrapper-lineage.json", {"protocol_id": "actaint-judge-pilot-v3-compat-resume",
        "outer_wrapper_plan_sha256": sha(wrapper_plan_path), "effective_inherited_plan_sha256": inner_plan_sha,
        "parent_run": "/tmp/parent", "compatibility_attestation": relative_attestation,
        "compatibility_attestation_sha256": sha(attestation_path)})
    accepted = summarize(run, selection, plan, pricing)
    compat = accepted["effective_workflow"]["cases"][2]["effective_stages"][1]["compatibility_recovery"]
    assert compat["review_sha256"] == "956e39fedf9ab9d69614647b8bc3aad01aa5a8b933cbe08e0e156142e1f953dc"
    assert set(compat["runtime_hashes"]) == {"runtime_tree_sha256", "protocol_sha256", "prompt_sha256",
        "reader_sha256", "schema_sha256", "transport_v3_source_sha256"}
    assert accepted["effective_workflow"]["estimates"]["screen_stage"]["valid_sample_calls"] == 2
    changed_runtime = run / "runtime/11-actaint-buggy-batch/tools/judge_local_read_v3.py"
    changed_runtime.write_text("changed after runner verification", encoding="utf-8")
    try:
        summarize(run, selection, plan, pricing)
    except ValueError as exc:
        assert "runtime file hash mismatch" in str(exc)
    else:
        raise AssertionError("attestation must be checked against actual runtime files")



def test_failed_transport_stage_without_compatibility_attestation_is_rejected(tmp_path):
    run, selection, plan, pricing = fixture(tmp_path)
    case_dir = run / "cases/small-0"
    map_path = case_dir / "stage-effective-map.json"
    mapping = json.loads(map_path.read_text())
    stage = mapping["effective"][1]
    meta_path = case_dir / stage["raw_artifacts"][0]["path"]
    meta = json.loads(meta_path.read_text())
    meta["status"] = "failed"
    dump(meta_path, meta)
    stage["raw_artifacts"][0]["sha256"] = sha(meta_path)
    stage["raw_artifacts"][0]["bytes"] = meta_path.stat().st_size
    dump(map_path, mapping)
    progress_path = run / "progress.json"
    progress = json.loads(progress_path.read_text())
    for queue in progress["queue"]:
        if queue["sample_id"] == "small-0":
            queue["stage_effective_map_sha256"] = sha(map_path)
    dump(progress_path, progress)
    try:
        summarize(run, selection, plan, pricing)
    except ValueError as exc:
        assert "lacks validated compatibility recovery" in str(exc)
    else:
        raise AssertionError("failed raw transport must not enter effective cost without attestation")


def test_four_complete_one_incomplete_five_pending_never_extrapolates_stage_zeros():
    cases = []
    stratum_statuses = {
        "empty": ["completed_zero_task_no_report", "completed_zero_task_no_report"],
        "small": ["completed", "evaluation_incomplete", "pending"],
        "medium": ["completed", "pending", "pending"],
        "large": ["pending", "pending"],
    }
    for stratum, statuses in stratum_statuses.items():
        for index, status in enumerate(statuses):
            cases.append({"sample_id": f"{stratum}-{index}", "stratum": stratum,
                          "case_status": status,
                          # Recreate the v4 bug: zero-filled stage rows looked usage-complete
                          # even though the corresponding cases were not terminal.
                          "normal_workflow": {"usage_complete": True, "total_tokens": 0},
                          "stage_usage": {"screen": {"usage_complete": True, "total_tokens": 0}}})
    strata = {name: {"N_h": 30, "n_h": len(statuses)} for name, statuses in stratum_statuses.items()}
    assert sum(row["case_status"] in {"completed", "completed_zero_task_no_report"} for row in cases) == 4
    assert sum(row["case_status"] == "evaluation_incomplete" for row in cases) == 1
    assert sum(row["case_status"] == "pending" for row in cases) == 5

    overall = _estimate(cases, strata, "total_tokens")
    assert overall["status"] == "incomplete_no_total_estimate"
    assert overall["estimated_total"] is None
    stage_cases = []
    for row in cases:
        stage_row = dict(row)
        stage_row["normal_workflow"] = row.get("stage_usage", {}).get("screen", {
            "usage_complete": True, "total_tokens": 0})
        stage_cases.append(stage_row)
    screen_tokens = _estimate(stage_cases, strata, "total_tokens")
    screen = _screen_estimate([{"stage": "screen"}], screen_tokens)
    assert screen_tokens["status"] == "incomplete_no_total_estimate"
    assert screen["status"] == "incomplete_no_total_estimate"
    assert screen["estimated_total"] is None
    assert screen["estimated_remaining_110"] is None

    report = {"effective_workflow": {"completed_cases": 4, "usage_complete_cases": 4,
        "observed": {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0, "total_tokens": 0,
                     "credits_standard_equivalent": 0},
        "estimates": {metric: overall for metric in ("input_tokens", "cached_input_tokens", "output_tokens",
            "total_tokens", "credits_standard_equivalent")} | {"screen_stage": screen}},
        "actual_spend_parent_plus_recovery": {"started_calls": 17, "known_tokens": 330727,
            "unknown_started_tasks": ["unknown"], "known_credits_standard_equivalent": 0,
            "exact_total_cost_available": False}}
    text_report = render_text(report)
    assert "尚未完成，暂不估算" in text_report
    assert "None" not in text_report
    assert "incomplete_no_total_estimate" not in text_report
