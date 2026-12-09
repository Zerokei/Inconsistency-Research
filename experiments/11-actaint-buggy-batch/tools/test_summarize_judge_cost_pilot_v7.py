import hashlib
import json
from pathlib import Path

import pytest

from summarize_judge_cost_pilot_v7 import SummaryError, summarize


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
    assert "尚未完成" in __import__("summarize_judge_cost_pilot_v7").render_text(report)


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
