#!/usr/bin/env python3
"""Read-only merge of first-run and failed-root retry inventories.

The output tracks attempt history and operational completion only. It never
loads labels, ground truth, findings, descriptions, or source files and does
not compute TP/FP/FN or vulnerability-level accuracy.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


SUCCESS_CLASSES = {"success", "no_candidates"}


class MergeError(ValueError):
    """Raised when inputs do not describe a valid failed-root retry."""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def flatten(summary: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    cases = summary.get("case_results_host_only")
    if not isinstance(cases, list):
        raise MergeError("summary is missing case_results_host_only")
    for case in cases:
        for row in case.get("roots", []):
            root_id = row.get("root_id")
            if not isinstance(root_id, str) or not root_id:
                raise MergeError("root row is missing root_id")
            if root_id in rows:
                raise MergeError(f"duplicate root_id: {root_id}")
            row = dict(row)
            row.setdefault("_case_id", case.get("case_id"))
            rows[root_id] = row
    if not rows:
        raise MergeError("summary contains no root rows")
    return rows


def load_json(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise MergeError(f"input is not a regular file: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MergeError(f"cannot read JSON input: {path}") from exc
    if not isinstance(value, dict):
        raise MergeError(f"JSON input must be an object: {path}")
    return value


IDENTITY_KEYS = (
    "sample_id", "source_dir", "entrypoint", "entrypoint_sha256",
    "source_tree_sha256", "compiler_version", "compiler_sha256",
    "compiler_settings", "remappings",
)


def _plan_entries(plan: dict[str, Any], label: str) -> dict[str, dict[str, Any]]:
    entries = plan.get("entries")
    if not isinstance(entries, list) or not entries:
        raise MergeError(f"{label} plan is missing entries")
    out: dict[str, dict[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("root_id"), str):
            raise MergeError(f"{label} plan contains an invalid entry")
        if entry["root_id"] in out:
            raise MergeError(f"{label} plan contains duplicate roots")
        out[entry["root_id"]] = entry
    return out


def _verify_row_identity(root_id: str, row: dict[str, Any], entry: dict[str, Any], label: str) -> None:
    for key in ("sample_id", "entrypoint", "entrypoint_sha256"):
        if row.get(key) != entry.get(key):
            raise MergeError(f"{label} summary identity mismatch for {root_id}: {key}")


def merge(first_path: Path, retry_path: Path, first_plan_path: Path, retry_plan_path: Path) -> dict[str, Any]:
    first = load_json(first_path)
    retry = load_json(retry_path)
    first_plan = load_json(first_plan_path)
    retry_plan = load_json(retry_plan_path)
    first_run, retry_run = first.get("run", {}), retry.get("run", {})
    if not first_run.get("terminal"):
        raise MergeError("first run must be terminal")
    if not retry_run.get("terminal"):
        raise MergeError("retry run must be terminal before merging")
    first_plan_digest = sha256(first_plan_path)
    retry_plan_digest = sha256(retry_plan_path)
    first_summary_plan_digest = first.get("inputs", {}).get("plan_sha256") or first_run.get("plan_sha256")
    retry_summary_plan_digest = retry.get("inputs", {}).get("plan_sha256") or retry_run.get("plan_sha256")
    if first_summary_plan_digest != first_plan_digest:
        raise MergeError("first summary plan hash does not match first plan")
    if retry_summary_plan_digest != retry_plan_digest:
        raise MergeError("retry summary plan hash does not match retry plan")

    first_plan_entries = _plan_entries(first_plan, "first")
    retry_plan_entries = _plan_entries(retry_plan, "retry")
    # The retry plan must retain the same fixed bundle and source/index references.
    for key in ("bundle_root", "source_map", "context_index", "compiler_selection", "official_compiler_inventory"):
        if first_plan.get(key) != retry_plan.get(key):
            raise MergeError(f"retry plan changes fixed parent-plan identity: {key}")
    for root_id, retry_entry in retry_plan_entries.items():
        original = first_plan_entries.get(root_id)
        if original is None or any(retry_entry.get(key) != original.get(key) for key in IDENTITY_KEYS):
            raise MergeError(f"retry plan changes frozen source/compiler/remapping identity for {root_id}")

    first_rows = flatten(first)
    retry_rows = flatten(retry)
    if set(first_rows) != set(first_plan_entries):
        raise MergeError("first summary roots do not match first plan")
    if set(retry_plan_entries) - set(first_rows):
        raise MergeError("retry plan contains roots absent from first summary")
    for root_id, row in first_rows.items():
        _verify_row_identity(root_id, row, first_plan_entries[root_id], "first")
    for root_id, row in retry_rows.items():
        _verify_row_identity(root_id, row, retry_plan_entries.get(root_id, {}), "retry")
    expected_retry = {
        root_id for root_id, row in first_rows.items()
        if row.get("status_class") == "failure"
    }
    if not expected_retry:
        raise MergeError("first run has no failed roots to retry")
    retry_entries = retry_plan.get("entries")
    if not isinstance(retry_entries, list):
        raise MergeError("retry plan is missing entries")
    planned_retry = [entry.get("root_id") for entry in retry_entries]
    if set(retry_plan_entries) != expected_retry:
        raise MergeError("retry plan must contain exactly the first-run failed roots")
    if set(retry_rows) != expected_retry:
        raise MergeError("retry summary must contain exactly the selected failed roots")

    merged_roots: list[dict[str, Any]] = []
    for root_id in sorted(first_rows):
        before = first_rows[root_id]
        retried = retry_rows.get(root_id)
        if retried is None:
            final_status = before.get("status")
            final_class = before.get("status_class")
        else:
            final_status = retried.get("status")
            final_class = retried.get("status_class")
            if final_class not in SUCCESS_CLASSES | {"failure", "pending"}:
                raise MergeError(f"retry root has an unsupported status class: {root_id}")
        if before.get("status_class") == "failure" and retried is None:
            raise MergeError("failed first-run roots cannot be silently omitted")
        merged_roots.append({
            "root_id": root_id,
            "sample_id": first_plan_entries[root_id]["sample_id"],
            "first_attempt": {
                "status": before.get("status"),
                "status_class": before.get("status_class"),
                "cli_tasks": before.get("actual_cli_task_artifact_count"),
                "artifact_lineage": before.get("artifacts", {}),
            },
            "retry_attempt": None if retried is None else {
                "status": retried.get("status"),
                "status_class": retried.get("status_class"),
                "cli_tasks": retried.get("actual_cli_task_artifact_count"),
                "cli_meta_records": retried.get("cli_meta_record_count"),
                "request_attempts": retried.get("cli_request_attempt_count"),
                "artifact_lineage": retried.get("artifacts", {}),
            },
            "final_operational_status": final_status,
            "final_status_class": final_class,
        })

    status_counts: dict[str, int] = {}
    for row in merged_roots:
        key = row["final_status_class"] or "unknown"
        status_counts[key] = status_counts.get(key, 0) + 1
    by_sample: dict[str, list[dict[str, Any]]] = {}
    sample_to_case: dict[str, str] = {}
    for root_id, row in first_rows.items():
        sample_id = first_plan_entries[root_id]["sample_id"]
        case_id = row.get("_case_id")
        if not isinstance(case_id, str) or not case_id:
            raise MergeError(f"first summary is missing its case grouping for {root_id}")
        sample_to_case[sample_id] = case_id
    for row in merged_roots:
        by_sample.setdefault(row["sample_id"], []).append(row)
    case_status_counts: dict[str, int] = {}
    for roots in by_sample.values():
        classes = [row["final_status_class"] for row in roots]
        case_status = "complete" if all(x in SUCCESS_CLASSES for x in classes) else "failed" if all(x == "failure" for x in classes) else "partial"
        case_status_counts[case_status] = case_status_counts.get(case_status, 0) + 1
    first_tasks = first.get("summary", {}).get("actual_cli_tasks")
    retry_tasks = retry.get("summary", {}).get("actual_cli_tasks")
    return {
        "schema_version": 1,
        "purpose": "Operational-only merge of first-attempt and retry statuses; no vulnerability judgement or TP/FP/FN metrics.",
        "inputs": {
            "first_summary": {"path": str(first_path), "sha256": sha256(first_path), "run_id": first_run.get("run_id")},
            "retry_summary": {"path": str(retry_path), "sha256": sha256(retry_path), "run_id": retry_run.get("run_id")},
            "first_plan": {"path": str(first_plan_path), "sha256": first_plan_digest},
            "retry_plan": {"path": str(retry_plan_path), "sha256": retry_plan_digest},
        },
        "counts": {
            "roots_total": len(merged_roots),
            "retry_roots": len(expected_retry),
            "final_status_class_counts": status_counts,
            "cases_total": len(by_sample),
            "first_case_status_counts": {
                "complete": first.get("summary", {}).get("cases_complete"),
                "partial": first.get("summary", {}).get("cases_partial"),
                "failed": first.get("summary", {}).get("cases_failed"),
            },
            "final_case_status_counts": case_status_counts,
            "cli_tasks_first_attempt": first_tasks,
            "cli_tasks_retry_attempt": retry_tasks,
            "cli_tasks_total_attempted": (first_tasks + retry_tasks) if isinstance(first_tasks, int) and isinstance(retry_tasks, int) else None,
        },
        "harness_variants": {
            "first_attempt": first.get("harness", {"variant_id": "actaint-batch-runner-v1", "source_note": "First-run raw summary is frozen; its batch manifest does not encode orchestrator version."}),
            "retry_attempt": retry.get("harness", {"variant_id": "retry-harness-unspecified"}),
        },
        "roots": merged_roots,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first-summary", type=Path, required=True)
    parser.add_argument("--retry-summary", type=Path, required=True)
    parser.add_argument("--first-plan", type=Path, required=True)
    parser.add_argument("--retry-plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    inputs = {args.first_summary.resolve(), args.retry_summary.resolve(), args.first_plan.resolve(), args.retry_plan.resolve()}
    output = args.output.resolve()
    if output in inputs or output.exists() or output.is_symlink():
        raise MergeError("output must be a new path distinct from all inputs")
    result = merge(args.first_summary, args.retry_summary, args.first_plan, args.retry_plan)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote operational summary for {result['counts']['roots_total']} roots: {output}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except MergeError as exc:
        raise SystemExit(f"merge rejected: {exc}") from exc
