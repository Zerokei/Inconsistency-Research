import hashlib
import json
from pathlib import Path

import pytest

import summarize_judge_cost_pilot_v8 as cost_v8
from summarize_judge_cost_pilot_v8 import SummaryError, summarize


def put(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True), encoding="utf-8")
    return path


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def artifact(path: Path, root_id: str, base: Path):
    return {"root_id": root_id, "path": path.relative_to(base).as_posix(),
            "sha256": digest(path), "bytes": path.stat().st_size}


def make_fixture(tmp_path: Path, *, pending=False):
    prepared = tmp_path / "prepared"
    run = tmp_path / "run"
    parent = tmp_path / "parent"
    (prepared / "cases").mkdir(parents=True)
    selection_rows = []
    weights = {name: {"population_n": 30, "sample_n": n} for name, n in
               (("empty", 2), ("small", 3), ("medium", 3), ("large", 2))}
    model_for = {"empty": "gpt-6-astra", "small": "gpt-6-astra",
                 "medium": "gpt-6.1-sol", "large": "gpt-6.1-sol"}
    for stratum, n in (("empty", 2), ("small", 3), ("medium", 3), ("large", 2)):
        for i in range(n):
            sid = f"{stratum}-{i}"
            selection_rows.append({"case_id": sid, "sample_id": sid, "stratum": stratum})
    selection_path = put(tmp_path / "selection.json", {"protocol_id": "fixture",
        "selection": {"weights": weights}, "sample": selection_rows})
    pricing_path = put(tmp_path / "pricing.json", {"credit_rates": {
        "gpt-6-astra": {"input": 250, "cached_input": 25, "output": 1250},
        "gpt-6.1-sol": {"input": 50, "cached_input": 2.5, "output": 250},
        "gpt-6.1-terra": {"input": 25, "cached_input": 1.25, "output": 125}}})

    parent_entries = []
    effective_cases = []
    for row in selection_rows:
        sid, stratum = row["sample_id"], row["stratum"]
        terminal = not (pending and sid == "medium-2")
        status = "pending" if not terminal else ("completed_zero_task_no_report" if stratum == "empty" else "completed")
        stages = []
        if stratum != "empty":
            meta_path = put(parent / "cases" / sid / "attempt-001.cli-meta.json", {
                "cli_process_started": True, "status": "completed", "stage": "match"})
            usage = {"input_tokens": 100, "cached_input_tokens": 25, "output_tokens": 10,
                     "total_tokens": 110, "known": True}
            stages.append({"stage": "match", "stage_key": f"match:{sid}", "status": "completed",
                           "model": {"name": model_for[stratum], "reasoning_effort": "high"},
                           "raw_meta": artifact(meta_path, "parent", parent), "usage": usage,
                           "recovery_artifacts": []})
            parent_entries.append({"sample_id": sid, "logical_call_id": "attempt-001/call-0001",
                "stable_task_id": f"{sid}:attempt-001/call-0001", "stage": "match", "stage_key": f"match:{sid}",
                "origin_run_id": "parent", "started": True, "status": "completed",
                "raw_meta": artifact(meta_path, "parent", parent), "usage": usage,
                "model": {"name": model_for[stratum], "reasoning_effort": "high"}})
        effective_cases.append({"sample_id": sid, "stratum": stratum, "case_status": status,
                                "human_review_status": "pending", "effective_stages": stages})
    # Keep the sealed parent actual ledger at 17 unique tasks, including one unknown.
    for i in range(17-len(parent_entries)):
        sid = "small-0"
        usage = None if i == 0 else {"input_tokens": 10, "cached_input_tokens": 0, "output_tokens": 2, "known": True}
        meta = put(parent / "extra" / f"{i:02}.cli-meta.json", {"cli_process_started": True, "status": "failed"})
        parent_entries.append({"sample_id": sid, "logical_call_id": f"parent-extra-{i}",
            "stable_task_id": f"{sid}:parent-extra-{i}", "stage": "screen", "stage_key": f"screen:{i}",
            "origin_run_id": "parent", "started": True, "status": "failed",
            "raw_meta": artifact(meta, "parent", parent), "usage": usage, "usage_known": usage is not None,
            "model": {"name": "gpt-6-astra"}})
    roots_parent = {"parent": {"path": str(parent), "identity_sha256": "", "identity_files": []}}
    ledger = put(prepared / "usage-ledger.json", {"entries": parent_entries, "roots": roots_parent})
    base_cases = json.loads(json.dumps(effective_cases))
    for case in base_cases:
        if case["stratum"] in {"medium", "large"}:
            case["case_status"] = "pending"
    map_path = put(prepared / "effective-stage-map.json", {"effective_cases": base_cases,
        "roots": roots_parent, "cost_estimability": {"available": False}})
    put(prepared / "plan.snapshot.json", {"model_scope": {
        "parent_model": {"name": "gpt-6-astra"}, "pending_model": {"name": "gpt-6.1-sol"}}})
    # live ledger is cumulative and contains the parent entries unchanged.
    v4 = tmp_path / "v4-run"
    roots_live = {**roots_parent, "v4_run": {"path": str(v4), "identity_sha256": "", "identity_files": []}}
    live_entries = list(parent_entries)
    meta_new = put(v4 / "cases/medium-0/new.cli-meta.json", {"cli_process_started": True, "status": "completed"})
    live_entries.append({"sample_id": "medium-0", "logical_call_id": "attempt-002/call-0001",
        "stable_task_id": "medium-0:attempt-002/call-0001", "stage": "normalize", "stage_key": "normalize:medium-0",
        "origin_run_id": "v4", "started": True, "status": "completed",
        "raw_meta": artifact(meta_new, "v4_run", v4),
        "usage": {"input_tokens": 50, "cached_input_tokens": 0, "output_tokens": 5, "known": True},
        "model": {"name": "gpt-6.1-sol", "reasoning_effort": "high"}})
    put(run / "usage-ledger.live.json", {"entries": live_entries, "roots": roots_live})
    # New effective map adds the new stage, preserving all prior stages.
    live_cases = json.loads(json.dumps(effective_cases))
    for case in live_cases:
        if case["sample_id"] == "medium-0":
            case["effective_stages"].append({"stage": "normalize", "stage_key": "normalize:medium-0",
                "status": "completed", "model": {"name": "gpt-6.1-sol", "reasoning_effort": "high"},
                "raw_meta": artifact(meta_new, "v4_run", v4),
                "usage": {"input_tokens": 50, "cached_input_tokens": 0, "output_tokens": 5, "known": True},
                "recovery_artifacts": []})
    put(run / "effective-stage-map.live.json", {"effective_cases": live_cases, "roots": roots_live,
        "cost_estimability": {"available": False}})
    return prepared, run, selection_path, pricing_path


def test_combines_cumulative_ledger_and_estimates_fixed_mixed_strategy(tmp_path):
    prepared, run, selection, pricing = make_fixture(tmp_path)
    report = summarize(prepared, run, selection, pricing)
    assert report["actual_spend"]["started_calls"] == 18
    assert report["actual_spend"]["unknown_calls"] == 1
    assert report["actual_spend"]["unknown_is_not_zero"] is True
    assert report["effective_workflow"]["all_10_terminal_and_usage_complete"] is True
    assert report["effective_workflow"]["estimates"]["credits_standard_equivalent"]["available"] is True
    assert report["design"]["single_model_population_estimate"] is False
    assert report["design"]["mixed_model_strategy"]["medium"] == ["gpt-6.1-sol"]
    assert report["effective_workflow"]["by_stage"]["screen"]["total_tokens"]["available"] is False


def test_pending_case_blocks_all_population_estimates(tmp_path):
    prepared, run, selection, pricing = make_fixture(tmp_path, pending=True)
    report = summarize(prepared, run, selection, pricing)
    assert report["effective_workflow"]["all_10_terminal_and_usage_complete"] is False
    assert report["effective_workflow"]["estimates"]["total_tokens"]["estimate"] is None
    assert report["effective_workflow"]["estimates"]["total_tokens"]["available"] is False
    assert "尚未完成" in __import__("summarize_judge_cost_pilot_v8").render_text(report)


def test_unstarted_actual_artifact_is_rejected(tmp_path):
    prepared, run, selection, pricing = make_fixture(tmp_path)
    ledger_path = prepared / "usage-ledger.json"
    ledger = json.loads(ledger_path.read_text())
    ref = ledger["entries"][0]["raw_meta"]
    raw = Path(ledger["roots"][ref["root_id"]]["path"]) / ref["path"]
    put(raw, {"cli_process_started": False})
    ref["sha256"] = digest(raw)
    ref["bytes"] = raw.stat().st_size
    # Update the same row in the live cumulative ledger too.
    live_path = run / "usage-ledger.live.json"
    live = json.loads(live_path.read_text())
    live["entries"][0]["raw_meta"] = ref
    put(ledger_path, ledger)
    put(live_path, live)
    with pytest.raises(SummaryError, match="does not"):
        summarize(prepared, run, selection, pricing)


def test_pool_typed_read_limit_recovery_is_manifest_and_event_bound(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    fake_module = repo / "experiments/11-actaint-buggy-batch/tools/summarize_judge_cost_pilot_v8.py"
    fake_module.parent.mkdir(parents=True)
    monkeypatch.setattr(cost_v8, "__file__", str(fake_module))
    v5 = repo / "experiments/11-actaint-buggy-batch/evaluation/judge-pilots/20261030-cost10-v5-sol"
    pool = repo / "experiments/11-actaint-buggy-batch/results/judge-cost-pilot-v5-finalization/pool-partial-recovery-v3"
    sample = "sample-7df6670605862b5b51c1"
    call_dir = v5 / "cases" / sample / "attempts/attempt-001/calls"
    stage = {"stage": "screen", "stage_key": "screen:pool", "status": "validated_offline_recovery",
             "usage": {"input_tokens": 100, "cached_input_tokens": 50, "output_tokens": 10, "known": True}}
    raw_refs = []
    roles = ("0006.cli-events.jsonl", "0006.source-reads.jsonl", "0006.cli-meta.json",
             "0006.codex-reply.json", "0006.cli-final.txt", "0006.codex-job.json",
             "0006.cli-prompt.txt", "0006.cli-system.txt", "0006.stage.json")
    for name in roles:
        path = call_dir / name
        value = {"cli_process_started": True, "status": "failed", "usage": stage["usage"]} if name.endswith(".cli-meta.json") else f"{name} test data\n"
        if isinstance(value, dict):
            put(path, value)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value, encoding="utf-8")
        raw_refs.append({"root_id": "v5_run", "path": path.relative_to(v5).as_posix(),
                         "sha256": digest(path), "bytes": path.stat().st_size})
    for name in ("catalog.json", "manifest.json"):
        path = v5 / "cases" / sample / "attempts/attempt-001/source-workspace" / name
        put(path, {"source": name})
        raw_refs.append({"root_id": "v5_run", "path": path.relative_to(v5).as_posix(),
                         "sha256": digest(path), "bytes": path.stat().st_size})

    audit_rows, event_rows = [], []
    for seq in range(1, 20):
        if seq == 3:
            tool = "read_lines"
            args = {"path": "RngRelayAuction.sol", "start_line": 9380, "end_line": 9685}
            audit = {"sequence": seq, "request_id": seq + 1, "tool": tool, "arguments": args,
                     "ok": False, "path": args["path"], "error_code": "line_limit_exceeded", "returned_chars": 0}
            item = {"type": "mcp_tool_call", "server": "case_sources", "tool": tool, "arguments": args,
                    "status": "failed", "result": {"content": [{"type": "text", "text": json.dumps({
                        "ok": False, "error_code": "line_limit_exceeded",
                        "message": "A read may return at most 300 lines"})}]}}
        else:
            tool = "read_lines" if 4 <= seq <= 11 else "search_code"
            args = ({"path": "RngRelayAuction.sol", "start_line": 1, "end_line": 10}
                    if tool == "read_lines" else {"query": f"q{seq}", "max_results": 10})
            audit = {"sequence": seq, "request_id": seq + 1, "tool": tool, "arguments": args, "ok": True}
            if tool == "read_lines":
                audit.update({"path": args["path"], "start_line": 1, "end_line": 10,
                              "source_sha256": "a"*64, "returned_text_sha256": "b"*64})
            item = {"type": "mcp_tool_call", "server": "case_sources", "tool": tool,
                    "arguments": args, "status": "completed", "result": {"content": []}}
        audit_rows.append(audit)
        event_rows.append({"type": "item.completed", "item": item})
    audit_path = call_dir / "0006.source-reads.jsonl"
    audit_path.write_text("".join(json.dumps(x)+"\n" for x in audit_rows), encoding="utf-8")
    event_path = call_dir / "0006.cli-events.jsonl"
    event_path.write_text("".join(json.dumps(x)+"\n" for x in event_rows), encoding="utf-8")
    # Refresh the two raw references after writing audit/events bytes.
    for row in raw_refs:
        path = v5 / row["path"]
        row.update({"sha256": digest(path), "bytes": path.stat().st_size})
    review_path = repo / "experiments/11-actaint-buggy-batch/results/review.json"
    put(review_path, {"review": "verified"})
    review_ref = {"path": review_path.relative_to(repo).as_posix(), "sha256": digest(review_path),
                  "bytes": review_path.stat().st_size, "artifact_count": 8}
    usage = stage["usage"]
    attestation = {"protocol_id": "actaint-pool-screen-offline-recovery-v2",
        "status": "validated_offline_screen_recovery", "sample_id": sample, "stage": "screen",
        "stage_key": stage["stage_key"], "usage": usage, "model_calls": 0, "docker_calls": 0,
        "raw_failed_call_artifacts": raw_refs, "independent_review": review_ref,
        "compatibility": {"failed_call": {"tool": "read_lines", "error_code": "line_limit_exceeded",
            "path": "RngRelayAuction.sol", "start_line": 9380, "end_line": 9685, "requested_lines": 306,
            "max_lines": 300, "source_audit_sequence": 3,
            "mcp_server_message": "A read may return at most 300 lines"}},
        "validation": {"passed": True, "validator": "frozen judge_local_read_v4.validate_read_screening",
            "successful_read_lines": 8, "successful_tool_calls": 18, "failed_tool_calls": 1,
            "all_citations_covered_by_successful_read_lines": True, "all_quotes_exact_source_substrings": True}}
    att_path = put(pool / "case/screen-attestation.json", attestation)
    result_path = put(pool / "case/result.incomplete.json", {"sample_id": sample, "complete": False})
    index_path = put(pool / "case/effective-stage-index.json", {"sample_id": sample})
    stage_keys = ["screen:pool"] + [f"screen:cached-{i}" for i in range(5)]
    stage_rows = [{"stage": "screen", "stage_key": key,
                   "status": "validated_offline_recovery" if key == "screen:pool" else "verified_cached_response"}
                  for key in stage_keys]
    map_path = put(pool / "effective-stage-map.json", {"effective_cases": [{"sample_id": sample,
        "case_status": "evaluation_incomplete", "effective_stages": stage_rows}]})
    responses = {key: {"stage_key": key, "stage": "screen", "response": f"response for {key}",
                       "response_sha256": hashlib.sha256(f"response for {key}".encode()).hexdigest(),
                       "payload_sha256": "a" * 64, "status": "verified_cached_response"}
                 for key in stage_keys}
    missing_keys = ["screen:missing-1", "screen:missing-2"]
    snapshot_path = put(pool / "case/responses.snapshot.json", {"protocol_id": "actaint-pool-partial-cache-recovery-v3",
        "sample_id": sample, "case_is_complete": False, "missing_stage_keys": missing_keys, "stages": responses})
    seal_path = repo / "experiments/11-actaint-buggy-batch/results/judge-cost-pilot-v5-finalization/stopped-run-seal.json"
    put(seal_path, {"sealed": True})
    put(v5 / "run-progress.json", {"status": "stopped"})
    put(v5 / "execution-plan.snapshot.json", {"protocol_id": "v5"})
    manifest = {"protocol_id": "actaint-pool-partial-cache-recovery-v3", "status": "partial_replay_ready",
        "case_is_complete": False, "missing_stage_keys": missing_keys,
        "sample_id": sample, "run_id": v5.name, "model_calls": 0, "docker_calls": 0,
        "cumulative_cli_tasks_before_recovery": 29, "cumulative_known_tokens_before_recovery": 915748,
        "accepted_old_unknown_usage_tasks": 1, "new_unknown_usage_tasks": 0,
        "parent_v5_stopped_seal_sha256": digest(seal_path),
        "parent_v5_run_progress_sha256": digest(v5/"run-progress.json"),
        "v5_execution_plan_sha256": digest(v5/"execution-plan.snapshot.json"),
        "compatibility_attestation_sha256": digest(att_path), "result_sha256": digest(result_path),
        "effective_stage_index_sha256": digest(index_path), "effective_stage_map_sha256": digest(map_path),
        "responses_snapshot_sha256": digest(snapshot_path),
        "artifacts": {"result": {"root_id":"pool_offline_recovery","path":"case/result.incomplete.json","sha256":digest(result_path)},
            "effective_stage_index":{"root_id":"pool_offline_recovery","path":"case/effective-stage-index.json","sha256":digest(index_path)},
            "effective_stage_map":{"root_id":"pool_offline_recovery","path":"effective-stage-map.json","sha256":digest(map_path)},
            "compatibility_attestation":{"root_id":"pool_offline_recovery","path":"case/screen-attestation.json","sha256":digest(att_path)},
            "responses_snapshot":{"root_id":"pool_offline_recovery","path":"case/responses.snapshot.json","sha256":digest(snapshot_path)}}}
    put(pool / "recovery-manifest.json", manifest)
    root_ref = {"root_id": "pool_offline_recovery", "path": "case/screen-attestation.json",
                "protocol_id": "actaint-pool-screen-offline-recovery-v2",
                "sha256": digest(att_path), "bytes": att_path.stat().st_size}
    roots = {"v5_run": v5, "pool_offline_recovery": pool}
    verify = cost_v8._verify_pool_read_recovery(pool, roots, root_ref, sample, stage,
        {"root_id":"v5_run","path":raw_refs[2]["path"],"sha256":raw_refs[2]["sha256"]},
        {"status":"failed","usage":usage,"error_category":"mcp_tool_failed"})
    assert verify["protocol_id"] == "actaint-pool-screen-offline-recovery-v2"
