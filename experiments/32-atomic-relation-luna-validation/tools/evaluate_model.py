#!/usr/bin/env python3
"""Verify saved experiment 32 turns and materialize the strict summary."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from common32 import EXP_DIR, load_json, rel, repo_path, sha256_file, write_json
from run_model import config as load_run_config, validate_output


ADJUDICATION = EXP_DIR / "evaluation/adjudication-v1.json"
RESULTS = EXP_DIR / "results/raw"
OUTPUT = EXP_DIR / "results/summary-v1.json"
BASELINE = repo_path("experiments/30-caller-context-authorization-closure/results/summary-v1.json")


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


def candidate_keys(parsed: dict[str, Any]) -> set[tuple[str, str]]:
    return {
        (atom["atom_id"], candidate["candidate_id"])
        for atom in parsed["atom_results"]
        for candidate in atom["candidates"]
    }


def evaluate() -> dict[str, Any]:
    run_config = load_run_config()
    adjudication = load_json(ADJUDICATION)
    attempts = {packet_id: verify_attempt(packet_id) for packet_id in run_config["execution_order"]}
    for decision in adjudication["cases"]:
        request, _, parsed = attempts[decision["packet_id"]]
        parsed_path = RESULTS / request["request_id"] / "parsed.json"
        if sha256_file(parsed_path) != decision["parsed_sha256"]:
            raise RuntimeError(f"adjudicated output changed: {decision['packet_id']}")
        keys = candidate_keys(parsed)
        matched = decision["matched_candidate_id"]
        if matched is not None and (decision["target_atom_id"], matched) not in keys:
            raise RuntimeError(f"matched candidate absent: {decision['case_id']}")
        for diagnostic in decision.get("diagnostic_candidates", []):
            if (diagnostic["atom_id"], diagnostic["candidate_id"]) not in keys:
                raise RuntimeError(f"diagnostic candidate absent: {decision['case_id']}")

    project_usage: dict[str, dict[str, int | float]] = defaultdict(
        lambda: {"packets": 0, "atoms": 0, "candidates": 0, "input_tokens": 0, "output_tokens": 0, "reasoning_output_tokens": 0, "latency_seconds": 0.0}
    )
    for _, metadata, _ in attempts.values():
        row = project_usage[metadata["sample_id"]]
        row["packets"] += 1
        row["atoms"] += metadata["atom_count"]
        row["candidates"] += metadata["candidate_count"]
        row["input_tokens"] += metadata["usage"]["input_tokens"]
        row["output_tokens"] += metadata["usage"]["output_tokens"]
        row["reasoning_output_tokens"] += metadata["usage"]["reasoning_output_tokens"]
        row["latency_seconds"] = round(float(row["latency_seconds"]) + metadata["latency_seconds"], 3)
    decisions = {row["sample_id"]: row for row in adjudication["cases"]}
    projects = [
        {"sample_id": sample_id, **metrics, "strict_outcome": decisions[sample_id]["strict_outcome"]}
        for sample_id, metrics in sorted(project_usage.items())
    ]
    metadata_rows = [metadata for _, metadata, _ in attempts.values()]
    baseline = load_json(BASELINE)
    current_hits = adjudication["aggregate"]["strict_hits"]
    baseline_hits = baseline["strict_evaluation"]["strict_hits"]
    current_input = sum(row["usage"]["input_tokens"] for row in metadata_rows)
    baseline_input = baseline["model_run"]["input_tokens"]
    summary = {
        "schema_version": "atomic-relation-luna-summary-v1",
        "status": "complete",
        "bindings": {
            "run_config": {"path": rel(EXP_DIR / "config/run-v1.json"), "sha256": sha256_file(EXP_DIR / "config/run-v1.json")},
            "adjudication": {"path": rel(ADJUDICATION), "sha256": sha256_file(ADJUDICATION)},
            "baseline": {"path": rel(BASELINE), "sha256": sha256_file(BASELINE)},
        },
        "model_run": {
            "model": run_config["model"],
            "reasoning_effort": run_config["reasoning_effort"],
            "planned_main_tasks": 10,
            "completed_main_tasks": len(metadata_rows),
            "completed_atoms": sum(row["atom_count"] for row in metadata_rows),
            "failed_or_unknown": sum(row["status"] != "ok" for row in metadata_rows),
            "tool_events": sum(len(row["tool_events"]) for row in metadata_rows),
            "semantic_retries": sum(row["automatic_retries"] for row in metadata_rows),
            "candidate_count": sum(row["candidate_count"] for row in metadata_rows),
            "input_tokens": current_input,
            "cached_input_tokens": sum(row["usage"].get("cached_input_tokens", 0) for row in metadata_rows),
            "output_tokens": sum(row["usage"]["output_tokens"] for row in metadata_rows),
            "reasoning_output_tokens": sum(row["usage"]["reasoning_output_tokens"] for row in metadata_rows),
            "latency_seconds": round(sum(row["latency_seconds"] for row in metadata_rows), 3),
        },
        "strict_evaluation": adjudication["aggregate"],
        "baseline_comparison": {
            "baseline_experiment": 30,
            "baseline_tasks": baseline["model_run"]["completed_main_tasks"],
            "current_tasks": len(metadata_rows),
            "baseline_candidates": baseline["model_run"]["candidate_count"],
            "current_candidates": sum(row["candidate_count"] for row in metadata_rows),
            "baseline_strict_hits": baseline_hits,
            "current_strict_hits": current_hits,
            "baseline_input_tokens": baseline_input,
            "current_input_tokens": current_input,
            "input_token_ratio": round(current_input / baseline_input, 4),
            "input_tokens_per_strict_hit_baseline": round(baseline_input / baseline_hits, 1),
            "input_tokens_per_strict_hit_current": round(current_input / current_hits, 1),
        },
        "projects": projects,
        "cases": adjudication["cases"],
        "claim_boundary": "All four cases were exposed development samples. The 2/4 strict result measures this fixed comparison only; unmatched candidates were not scored as false positives without clean controls.",
    }
    write_json(OUTPUT, summary)
    return summary


def main() -> int:
    summary = evaluate()
    strict = summary["strict_evaluation"]
    comparison = summary["baseline_comparison"]
    print(
        f"model={summary['model_run']['completed_main_tasks']}/10 atoms={summary['model_run']['completed_atoms']}/28 "
        f"strict={strict['strict_hits']}/4 baseline={comparison['baseline_strict_hits']}/4 "
        f"input_ratio={comparison['input_token_ratio']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
