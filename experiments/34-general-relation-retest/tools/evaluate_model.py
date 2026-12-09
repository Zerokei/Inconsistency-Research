#!/usr/bin/env python3
"""Verify saved experiment 34 turns and materialize the strict summary."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from common34 import EXP_DIR, load_json, rel, repo_path, sha256_file, write_json
from run_model import config as load_run_config, validate_output


ADJUDICATION = EXP_DIR / "evaluation/adjudication-v1.json"
RESULTS = EXP_DIR / "results/raw"
OUTPUT = EXP_DIR / "results/summary-v1.json"


def candidate_keys(parsed: dict[str, Any]) -> set[tuple[str, str]]:
    return {
        (atom["atom_id"], candidate["candidate_id"])
        for atom in parsed["atom_results"]
        for candidate in atom["candidates"]
    }


def verify_attempt(packet_id: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    request_path = EXP_DIR / "requests/luna-v1" / f"luna-v1-{packet_id}.json"
    request = load_json(request_path)
    destination = RESULTS / request["request_id"]
    metadata = load_json(destination / "metadata.json")
    parsed = load_json(destination / "parsed.json")
    if metadata["status"] != "ok" or not metadata["turn_started"] or not metadata["turn_completed"]:
        raise RuntimeError(f"attempt incomplete: {packet_id}")
    if metadata["errors"] or metadata["tool_events"] or metadata["automatic_retries"] != 0:
        raise RuntimeError(f"attempt isolation failed: {packet_id}")
    if sha256_file(request_path) != metadata["request_sha256"]:
        raise RuntimeError(f"request binding changed: {packet_id}")
    if sha256_file(destination / "output.txt") != metadata["output_sha256"]:
        raise RuntimeError(f"raw output binding changed: {packet_id}")
    validate_output(request, parsed)
    return request, metadata, parsed


def evaluate() -> dict[str, Any]:
    run_config = load_run_config()
    attempts = {packet_id: verify_attempt(packet_id) for packet_id in run_config["execution_order"]}
    adjudication = load_json(ADJUDICATION)
    for case in adjudication["cases"]:
        for binding in case["parsed_bindings"]:
            path = repo_path(binding["path"])
            if sha256_file(path) != binding["sha256"]:
                raise RuntimeError(f"adjudicated output changed: {binding['packet_id']}")
        for category in ("matched_candidates", "duplicate_supporting_candidates", "diagnostic_candidates"):
            for item in case.get(category, []):
                keys = candidate_keys(attempts[item["packet_id"]][2])
                if (item["atom_id"], item["candidate_id"]) not in keys:
                    raise RuntimeError(f"adjudicated candidate absent: {case['case_id']} {item['candidate_id']}")
    for item in adjudication["diagnostics"]["additional_registered_gt_candidates_not_in_primary_numerator"]:
        keys = candidate_keys(attempts[item["packet_id"]][2])
        if (item["atom_id"], item["candidate_id"]) not in keys:
            raise RuntimeError(f"diagnostic GT candidate absent: {item['candidate_id']}")

    project_usage: dict[str, dict[str, int | float]] = defaultdict(
        lambda: {
            "tasks": 0,
            "atoms": 0,
            "candidates": 0,
            "input_tokens": 0,
            "cached_input_tokens": 0,
            "output_tokens": 0,
            "reasoning_output_tokens": 0,
            "latency_seconds": 0.0,
        }
    )
    for _, metadata, _ in attempts.values():
        row = project_usage[metadata["sample_id"]]
        row["tasks"] += 1
        row["atoms"] += metadata["atom_count"]
        row["candidates"] += metadata["candidate_count"]
        row["input_tokens"] += metadata["usage"]["input_tokens"]
        row["cached_input_tokens"] += metadata["usage"].get("cached_input_tokens", 0)
        row["output_tokens"] += metadata["usage"]["output_tokens"]
        row["reasoning_output_tokens"] += metadata["usage"]["reasoning_output_tokens"]
        row["latency_seconds"] = round(float(row["latency_seconds"]) + metadata["latency_seconds"], 3)
    decisions = {item["sample_id"]: item for item in adjudication["cases"]}
    projects = [
        {
            "sample_id": sample_id,
            **metrics,
            "strict_outcome": decisions[sample_id]["strict_outcome"],
        }
        for sample_id, metrics in sorted(project_usage.items())
    ]
    metadata_rows = [metadata for _, metadata, _ in attempts.values()]
    transfer_path = repo_path(run_config["evaluation_bindings"]["frozen_system_transfer"]["path"])
    transfer = load_json(transfer_path)
    strict_hits = adjudication["aggregate"]["strict_hits"]
    input_tokens = sum(item["usage"]["input_tokens"] for item in metadata_rows)
    summary = {
        "schema_version": "general-relation-luna-summary-v1",
        "status": "complete",
        "bindings": {
            "run_config": {"path": rel(EXP_DIR / "config/run-v1.json"), "sha256": sha256_file(EXP_DIR / "config/run-v1.json")},
            "adjudication": {"path": rel(ADJUDICATION), "sha256": sha256_file(ADJUDICATION)},
            "frozen_system_transfer": {"path": rel(transfer_path), "sha256": sha256_file(transfer_path)},
        },
        "model_run": {
            "model": run_config["model"],
            "reasoning_effort": run_config["reasoning_effort"],
            "planned_main_tasks": run_config["planned_main_tasks"],
            "completed_main_tasks": len(metadata_rows),
            "completed_atoms": sum(item["atom_count"] for item in metadata_rows),
            "failed_or_unknown": sum(item["status"] != "ok" for item in metadata_rows),
            "tool_events": sum(len(item["tool_events"]) for item in metadata_rows),
            "semantic_retries": sum(item["automatic_retries"] for item in metadata_rows),
            "candidate_count": sum(item["candidate_count"] for item in metadata_rows),
            "input_tokens": input_tokens,
            "cached_input_tokens": sum(item["usage"].get("cached_input_tokens", 0) for item in metadata_rows),
            "output_tokens": sum(item["usage"]["output_tokens"] for item in metadata_rows),
            "reasoning_output_tokens": sum(item["usage"]["reasoning_output_tokens"] for item in metadata_rows),
            "latency_seconds": round(sum(item["latency_seconds"] for item in metadata_rows), 3),
        },
        "strict_evaluation": adjudication["aggregate"],
        "frozen_system_transfer": transfer["summary"],
        "cost_indicators": {
            "input_tokens_per_strict_hit": round(input_tokens / strict_hits, 1),
            "tasks_per_strict_hit": round(len(metadata_rows) / strict_hits, 2),
            "note": "These are development-cohort indicators, not a direct efficiency comparison with experiment 32 or ACTaint because the target set and relation families changed."
        },
        "diagnostics": adjudication["diagnostics"],
        "projects": projects,
        "cases": adjudication["cases"],
        "claim_boundary": "All six selected findings are exposed development data. The 5/6 result diagnoses this fixed cohort only; no precision metric is reported because the run has no frozen clean controls and unmatched candidates are not automatically false positives."
    }
    write_json(OUTPUT, summary)
    return summary


def main() -> int:
    summary = evaluate()
    strict = summary["strict_evaluation"]
    run = summary["model_run"]
    print(
        f"model={run['completed_main_tasks']}/{run['planned_main_tasks']} "
        f"atoms={run['completed_atoms']} candidates={run['candidate_count']} "
        f"strict={strict['strict_hits']}/{strict['selected_findings']} "
        f"input_tokens={run['input_tokens']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
