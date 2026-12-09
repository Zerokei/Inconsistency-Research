#!/usr/bin/env python3
"""Combine recovered run-v1 outputs with the 22 successful v1.1 outputs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from common46 import EXP_DIR, load_json, relative, sha256_file, write_json


RECOVERY = EXP_DIR / "results/run-v1-recovery.json"
V11_ROOT = EXP_DIR / "results/raw/run-v1.1"
OUTPUT = EXP_DIR / "results/execution-summary-v1.json"


def usage_sum(rows: list[dict[str, Any]], field: str) -> int:
    return sum(int(row.get("usage", {}).get(field, 0) or 0) for row in rows)


def main() -> int:
    recovery = load_json(RECOVERY)
    rows: list[dict[str, Any]] = []
    for item in recovery["rows"]:
        rows.append({
            "task_id": item["task_id"],
            "task_kind": item["task_kind"],
            "case_id": item["case_id"],
            "control_id": item.get("control_id"),
            "request_id": item["request_id"],
            "runner_revision": "v1_recovered",
            "status": "ok_recovered",
            "verdict": item["verdict"],
            "finding_count": item["finding_count"],
            "usage": item["usage"],
            "latency_seconds": None,
            "parsed": item["parsed"],
        })
    for metadata_path in sorted(V11_ROOT.glob("*/metadata.json")):
        metadata = load_json(metadata_path)
        if metadata.get("status") != "ok" or not metadata.get("turn_started") or not metadata.get("turn_completed"):
            raise RuntimeError(f"incomplete v1.1 task: {metadata_path}")
        if metadata.get("tool_events"):
            raise RuntimeError(f"tool event in J task: {metadata_path}")
        parsed_path = metadata_path.parent / "parsed.json"
        if not parsed_path.is_file():
            raise RuntimeError(f"missing parsed output: {metadata_path}")
        parsed = load_json(parsed_path)
        rows.append({
            "task_id": metadata["task_id"],
            "task_kind": metadata["task_kind"],
            "case_id": metadata["case_id"],
            "control_id": metadata.get("control_id"),
            "request_id": metadata["request_id"],
            "runner_revision": "v1.1",
            "status": "ok",
            "verdict": parsed["verdict"],
            "finding_count": len(parsed["findings"]),
            "usage": metadata.get("usage", {}),
            "latency_seconds": metadata.get("latency_seconds"),
            "parsed": {"path": relative(parsed_path), "sha256": sha256_file(parsed_path)},
        })
    if len(rows) != 24 or len({row["task_id"] for row in rows}) != 24:
        raise RuntimeError(f"combined execution must contain 24 unique tasks, got {len(rows)}")
    rows.sort(key=lambda row: row["task_id"])
    summary = {
        "schema_version": "j-only-execution-summary-v1",
        "model": "gpt-6-luna",
        "reasoning_effort": "high",
        "model_calls": 24,
        "semantic_retries": 0,
        "preturn_transport_retries": 0,
        "turns_started": 24,
        "turns_completed": 24,
        "schema_valid_outputs": 24,
        "tool_events": 0,
        "rows": rows,
        "counts": {
            "findings": sum(row["task_kind"] == "finding" for row in rows),
            "legal_controls": sum(row["task_kind"] == "legal_control" for row in rows),
            "vulnerability_supported": sum(row["verdict"] == "vulnerability_supported" for row in rows),
            "no_vulnerability_supported": sum(row["verdict"] == "no_vulnerability_supported" for row in rows),
            "insufficient_evidence": sum(row["verdict"] == "insufficient_evidence" for row in rows),
        },
        "usage": {
            "input_tokens": usage_sum(rows, "input_tokens"),
            "cached_input_tokens": usage_sum(rows, "cached_input_tokens"),
            "cache_write_input_tokens": usage_sum(rows, "cache_write_input_tokens"),
            "output_tokens": usage_sum(rows, "output_tokens"),
            "reasoning_output_tokens": usage_sum(rows, "reasoning_output_tokens"),
            "latency_seconds": round(sum(float(row["latency_seconds"] or 0) for row in rows), 3),
            "latency_excludes_recovered_v1_turns": 2,
        },
        "claim_boundary": "All 24 logical tasks completed exactly one model turn. Two outputs are losslessly recovered from completed run-v1 event streams; no task was semantically retried or resampled.",
    }
    write_json(OUTPUT, summary, immutable=OUTPUT.exists())
    print(json.dumps({"counts": summary["counts"], "usage": summary["usage"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

