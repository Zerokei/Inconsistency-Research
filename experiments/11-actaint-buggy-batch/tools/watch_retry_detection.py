#!/usr/bin/env python3
"""Quietly watch one retry run and write isolated operational summaries.

This watcher only reads the specified retry run and frozen plans. It never
starts Docker, a detector, a model, or a notification. It never edits the
experiment's primary manifest or the first-run sealed artifacts.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time
from typing import Any

from merge_retry_summaries import MergeError, merge
from summarize_raw_detection import safe_ref, sha256, summarize


EXPERIMENT = Path(__file__).resolve().parents[1]
REPOSITORY = EXPERIMENT.parents[1]


def write_atomic(path: Path, document: dict[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def _calls_metrics(run: Path) -> dict[str, Any]:
    totals = Counter()
    roots: dict[str, dict[str, int]] = {}
    for root_dir in sorted((run / "roots").glob("root-*")):
        root_id = root_dir.name
        calls_dir = root_dir / "detect/output/calls"
        rows = Counter()
        if calls_dir.is_dir():
            for path in sorted(calls_dir.glob("*.cli-meta.json")):
                rows["cli_meta_records"] += 1
                try:
                    metadata = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    # A malformed record cannot prove the process was not started.
                    rows["started_unknown"] += 1
                    rows["conservative_started"] += 1
                    continue
                flag = metadata.get("cli_process_started") if isinstance(metadata, dict) else None
                if flag is True:
                    rows["started_true"] += 1
                    rows["conservative_started"] += 1
                elif flag is False:
                    rows["started_false"] += 1
                else:
                    # Legacy metadata or malformed shape: count conservatively as started.
                    rows["started_unknown"] += 1
                    rows["conservative_started"] += 1
            rows["request_attempts"] = len(list(calls_dir.glob("*.codex-job.json")))
        roots[root_id] = dict(rows)
        totals.update(rows)
    return {
        "cli_meta_records": totals["cli_meta_records"],
        "cli_processes_started_true": totals["started_true"],
        "cli_processes_not_started": totals["started_false"],
        "cli_processes_started_unknown": totals["started_unknown"],
        "cli_processes_started_conservative": totals["conservative_started"],
        "cli_request_attempts": totals["request_attempts"],
        "all_observed_started_flags_true": totals["started_false"] == 0 and totals["started_unknown"] == 0,
        "by_root": roots,
    }


def apply_actual_task_accounting(report: dict[str, Any], metrics: dict[str, Any]) -> None:
    """Correct summary task counts to started CLI processes; retain attempts too."""
    by_root = metrics["by_root"]
    for case in report.get("case_results_host_only", []):
        case_started = case_meta = case_requests = 0
        for root in case.get("roots", []):
            root_metrics = by_root.get(root["root_id"], {})
            root["cli_meta_record_count"] = root_metrics.get("cli_meta_records", 0)
            root["cli_request_attempt_count"] = root_metrics.get("request_attempts", 0)
            root["cli_processes_started_true"] = root_metrics.get("started_true", 0)
            root["cli_processes_not_started"] = root_metrics.get("started_false", 0)
            root["cli_processes_started_unknown"] = root_metrics.get("started_unknown", 0)
            # Match batch_runner_v2's conservative accounting for missing/malformed flags.
            root["actual_cli_task_artifact_count"] = root_metrics.get("conservative_started", 0)
            recorded = root.get("model_tasks_used_batch_record")
            root["cli_task_count_matches_batch_record"] = recorded == root["actual_cli_task_artifact_count"] if isinstance(recorded, int) else None
            case_started += root["actual_cli_task_artifact_count"]
            case_meta += root["cli_meta_record_count"]
            case_requests += root["cli_request_attempt_count"]
        case["cli_tasks"] = case_started
        case["cli_meta_records"] = case_meta
        case["cli_request_attempts"] = case_requests
    report["summary"]["actual_cli_tasks"] = metrics["cli_processes_started_conservative"]
    report["summary"]["cli_meta_records"] = metrics["cli_meta_records"]
    report["summary"]["cli_processes_started_true"] = metrics["cli_processes_started_true"]
    report["summary"]["cli_processes_not_started"] = metrics["cli_processes_not_started"]
    report["summary"]["cli_processes_started_unknown"] = metrics["cli_processes_started_unknown"]
    report["summary"]["cli_request_attempts"] = metrics["cli_request_attempts"]
    report["execution_accounting"] = {
        key: value for key, value in metrics.items() if key != "by_root"
    }
    report["execution_accounting"]["counting_rule"] = (
        "Actual CLI tasks count cli_process_started=true. Missing or malformed flags are conservatively counted as started. "
        "False flags are excluded from actual CLI tasks but retained in cli_meta_records and request-attempt counts."
    )


def observe(run: Path, expected_run_id: str, plan_path: Path) -> dict[str, Any] | None:
    manifest = _read_json(run / "batch-manifest.json")
    result = _read_json(run / "batch-result.json")
    if manifest is None or result is None:
        return None
    if manifest.get("run_id") != expected_run_id or result.get("run_id") != expected_run_id:
        raise ValueError("retry run ID differs from the requested run ID")
    if manifest.get("mode") != "detect" or result.get("mode") != "detect":
        raise ValueError("specified run is not a detect-mode run")
    if manifest.get("plan_sha256") != sha256(plan_path) or result.get("plan_sha256") != sha256(plan_path):
        raise ValueError("retry run does not use the supplied retry plan")
    metrics = _calls_metrics(run)
    entries = result.get("entries", [])
    statuses = Counter(row.get("status", "unknown") for row in entries)
    task_budget = result.get("global_task_budget")
    started = metrics["cli_processes_started_conservative"]
    return {
        "observed_utc": datetime.now(timezone.utc).isoformat(),
        "run_id": expected_run_id,
        "batch_status": result.get("status"),
        "roots_checkpointed": len(entries),
        "root_statuses": dict(statuses),
        "failed_root_count": sum(count for status, count in statuses.items() if status in {"failed", "preflight_failed", "container_failed_without_result"}),
        "cli_task_accounting": {key: value for key, value in metrics.items() if key != "by_root"},
        "global_tasks_remaining": result.get("global_tasks_remaining"),
        "global_task_budget": task_budget,
        "task_budget_headroom_from_started_count": task_budget - started if isinstance(task_budget, int) else None,
    }


def _harness_metadata(run: Path) -> dict[str, Any]:
    controller = EXPERIMENT / "tools/batch_runner_v2.py"
    runner_prov_path = next(iter(sorted(run.glob("roots/*/detect/runner/runner-provenance.json"))), None)
    runner_prov = _read_json(runner_prov_path) if runner_prov_path else None
    return {
        "variant_id": "actaint-batch-runner-v2-retry",
        "controller_source_observed_path": controller.relative_to(REPOSITORY).as_posix(),
        "controller_source_observed_sha256": sha256(controller) if controller.is_file() else None,
        "controller_hash_note": "Hash sampled at finalization; the batch manifest does not seal the controller source hash.",
        "container_runner_provenance": runner_prov,
        "container_runner_provenance_sha256": sha256(runner_prov_path) if runner_prov_path else None,
    }


def finalize(args: argparse.Namespace, observation: dict[str, Any]) -> dict[str, Any]:
    out = args.output_dir
    raw_path = out / "raw-summary-final.json"
    merged_path = out / "merged-summary.json"
    execution_path = out / "retry_execution.json"
    if any(path.exists() or path.is_symlink() for path in (raw_path, merged_path, execution_path)):
        raise FileExistsError("Refusing to overwrite retry finalization artifacts")
    report = summarize(args.plan.resolve(), args.index.resolve(), args.source_map.resolve(), args.run.resolve())
    if not report["run"]["terminal"]:
        raise ValueError("batch result is not terminal")
    metrics = _calls_metrics(args.run)
    apply_actual_task_accounting(report, metrics)
    report["harness"] = _harness_metadata(args.run)
    report["run"]["expected_run_id"] = args.run_id
    raw_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    execution = {
        "schema_version": 1,
        "run_id": args.run_id,
        "run_status": report["run"]["status"],
        "run_manifest": safe_ref(args.run / "batch-manifest.json"),
        "batch_result": safe_ref(args.run / "batch-result.json"),
        "retry_plan": safe_ref(args.plan),
        "retry_plan_sha256": sha256(args.plan),
        "harness": report["harness"],
        "task_accounting": report["execution_accounting"],
        "first_run_id": "20261030T024311Z-detect-all-v1",
        "first_run_summary": safe_ref(args.first_summary),
        "raw_summary": safe_ref(raw_path),
        "merged_summary_path": (out / "merged-summary.json").relative_to(EXPERIMENT).as_posix(),
        "primary_manifest_updated": False,
        "model_or_container_started_by_watcher": False,
    }
    write_atomic(execution_path, execution)
    merged = merge(args.first_summary.resolve(), raw_path.resolve(), args.first_plan.resolve(), args.plan.resolve())
    merged["retry_execution"] = safe_ref(execution_path)
    write_atomic(merged_path, merged)
    observation = dict(observation)
    observation.update({
        "finalized": True,
        "raw_summary": safe_ref(raw_path),
        "merged_summary": safe_ref(merged_path),
        "retry_execution": safe_ref(execution_path),
        "merged_counts": merged["counts"],
    })
    write_atomic(out / "progress.json", observation)
    return merged


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--plan", required=True, type=Path, help="plan.retry-failed-v1.json")
    parser.add_argument("--index", required=True, type=Path)
    parser.add_argument("--source-map", required=True, type=Path)
    parser.add_argument("--first-plan", required=True, type=Path, help="frozen plan.ready-v2.json")
    parser.add_argument("--first-summary", required=True, type=Path, help="frozen first-run raw-summary-final.json")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--poll-seconds", type=int, default=30)
    args = parser.parse_args(argv)
    if not 1 <= args.poll_seconds <= 60:
        parser.error("poll-seconds must be between 1 and 60")
    args.run = args.run.resolve()
    args.plan = args.plan.resolve()
    args.index = args.index.resolve()
    args.source_map = args.source_map.resolve()
    args.first_plan = args.first_plan.resolve()
    args.first_summary = args.first_summary.resolve()
    args.output_dir = args.output_dir.resolve()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if args.output_dir == args.run or args.run in args.output_dir.parents:
        parser.error("output-dir must be separate from the retry run directory")
    lock = args.output_dir / "watcher.lock"
    try:
        descriptor = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        parser.error("watcher lock already exists")
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(str(os.getpid()) + "\n")
    progress_path = args.output_dir / "progress.json"
    while True:
        observation = observe(args.run, args.run_id, args.plan)
        if observation is None:
            write_atomic(progress_path, {"observed_utc": datetime.now(timezone.utc).isoformat(), "run_id": args.run_id, "batch_status": "awaiting_run_artifacts", "finalized": False})
            time.sleep(args.poll_seconds)
            continue
        write_atomic(progress_path, observation)
        if observation["batch_status"] != "running":
            merged = finalize(args, observation)
            # Quiet by design during the wait; print one final machine-readable line only.
            print(json.dumps(merged["counts"], ensure_ascii=False), flush=True)
            return 0
        time.sleep(args.poll_seconds)


if __name__ == "__main__":
    raise SystemExit(main())
