#!/usr/bin/env python3
"""Validate the six saved turns and derive the experiment 29 summary."""

from __future__ import annotations

import argparse
from collections import Counter
from typing import Any

from common29 import (
    EXP_DIR,
    canonical_bytes,
    load_json,
    sha256_file,
    verify,
    write_json,
)


ADJUDICATION = EXP_DIR / "evaluation/adjudication-v1.json"
POSTRUN_AUDIT = EXP_DIR / "evaluation/postrun-audit-v1.json"
RUN_CONFIG = EXP_DIR / "config/run-v1.json"
SUMMARY = EXP_DIR / "results/summary-v1.json"
ARMS = ("source_only", "query_augmented")
OUTCOMES = ("hit", "miss", "unknown")


class EvaluationError(RuntimeError):
    """Raised when a saved result no longer matches the frozen adjudication."""


def _empty_arm() -> dict[str, Any]:
    return {
        "calls": 0,
        "valid_outputs": 0,
        "candidate_count": 0,
        "input_bytes": 0,
        "usage": {
            "input_tokens": 0,
            "output_tokens": 0,
            "reasoning_output_tokens": 0,
        },
        "latency_seconds": 0.0,
        "frozen_oracle": {name: 0 for name in OUTCOMES},
        "evidence_calibrated": {name: 0 for name in OUTCOMES},
        "unsupported_control_burdens": 0,
    }


def _validate_binding(binding: dict[str, str]) -> Path:
    try:
        return verify(binding["path"], binding["sha256"])
    except (KeyError, RuntimeError) as exc:
        raise EvaluationError(str(exc)) from exc


def _validate_row(row: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    metadata = load_json(_validate_binding(row["metadata"]))
    parsed = load_json(_validate_binding(row["parsed_output"]))
    identity = (row["task_id"], row["arm"], row["request_id"])
    observed = (metadata.get("task_id"), metadata.get("arm"), metadata.get("request_id"))
    if identity != observed:
        raise EvaluationError(f"metadata identity mismatch: {identity} != {observed}")
    if parsed.get("task_id") != row["task_id"] or parsed.get("arm") != row["arm"]:
        raise EvaluationError(f"parsed identity mismatch: {row['request_id']}")
    if metadata.get("status") != "ok" or not row.get("output_valid"):
        raise EvaluationError(f"turn is not a valid saved output: {row['request_id']}")
    if not metadata.get("turn_started") or not metadata.get("turn_completed"):
        raise EvaluationError(f"turn lifecycle incomplete: {row['request_id']}")
    if metadata.get("tool_events") or metadata.get("errors"):
        raise EvaluationError(f"turn isolation failed: {row['request_id']}")
    if metadata.get("candidate_count") != len(parsed.get("candidates", [])):
        raise EvaluationError(f"candidate count mismatch: {row['request_id']}")
    candidate_ids = {item["candidate_id"] for item in parsed.get("candidates", [])}
    if not set(row["matched_candidate_ids"]) <= candidate_ids:
        raise EvaluationError(f"adjudication cites absent candidate: {row['request_id']}")
    for key in ("frozen_oracle_outcome", "evidence_calibrated_outcome"):
        if row[key] not in OUTCOMES:
            raise EvaluationError(f"unsupported outcome {row[key]} in {row['request_id']}")
    return metadata, parsed


def build_summary() -> dict[str, Any]:
    run_config = load_json(RUN_CONFIG)
    adjudication = load_json(ADJUDICATION)
    audit = load_json(POSTRUN_AUDIT)
    _validate_binding(adjudication["evaluation_protocol"])
    _validate_binding(adjudication["frozen_oracle"])
    if audit.get("status") != "frozen_postrun_correction":
        raise EvaluationError("post-run audit is not frozen")
    if adjudication.get("status") != "frozen_after_six_model_turns":
        raise EvaluationError("adjudication is not frozen")

    arm_stats = {arm: _empty_arm() for arm in ARMS}
    matrix: list[dict[str, Any]] = []
    request_ids: set[str] = set()
    pair_counts: Counter[tuple[str, str]] = Counter()
    for row in adjudication["rows"]:
        if row["request_id"] in request_ids:
            raise EvaluationError(f"duplicate request: {row['request_id']}")
        request_ids.add(row["request_id"])
        pair_counts[(row["task_id"], row["arm"])] += 1
        metadata, parsed = _validate_row(row)
        arm = row["arm"]
        if arm not in arm_stats:
            raise EvaluationError(f"unknown arm: {arm}")
        stats = arm_stats[arm]
        stats["calls"] += 1
        stats["valid_outputs"] += 1
        stats["candidate_count"] += len(parsed["candidates"])
        stats["input_bytes"] += metadata["input_bytes"]
        stats["latency_seconds"] += metadata["latency_seconds"]
        for key in stats["usage"]:
            stats["usage"][key] += metadata["usage"][key]
        stats["frozen_oracle"][row["frozen_oracle_outcome"]] += 1
        stats["evidence_calibrated"][row["evidence_calibrated_outcome"]] += 1
        stats["unsupported_control_burdens"] += row["unsupported_control_burdens"]
        matrix.append(
            {
                "task_id": row["task_id"],
                "finding_id": row["finding_id"],
                "arm": arm,
                "candidate_count": len(parsed["candidates"]),
                "matched_candidate_ids": row["matched_candidate_ids"],
                "frozen_oracle_outcome": row["frozen_oracle_outcome"],
                "evidence_calibrated_outcome": row["evidence_calibrated_outcome"],
                "unsupported_control_burdens": row["unsupported_control_burdens"],
            }
        )

    expected = {
        (item["task_id"], item["arm"])
        for item in run_config["execution_order"]
    }
    if set(pair_counts) != expected or any(value != 1 for value in pair_counts.values()):
        raise EvaluationError("saved results do not exactly cover the frozen execution order")
    if len(request_ids) != run_config["planned_main_tasks"]:
        raise EvaluationError("main task count changed")

    for stats in arm_stats.values():
        stats["latency_seconds"] = round(stats["latency_seconds"], 3)

    source = arm_stats["source_only"]
    query = arm_stats["query_augmented"]
    total_usage = {
        key: source["usage"][key] + query["usage"][key]
        for key in source["usage"]
    }
    comparison = {
        "gt_hit_gain_frozen_oracle": (
            query["frozen_oracle"]["hit"] - source["frozen_oracle"]["hit"]
        ),
        "gt_hit_gain_evidence_calibrated": (
            query["evidence_calibrated"]["hit"]
            - source["evidence_calibrated"]["hit"]
        ),
        "candidate_count_gain": query["candidate_count"] - source["candidate_count"],
        "input_byte_ratio": round(query["input_bytes"] / source["input_bytes"], 6),
        "input_token_ratio": round(
            query["usage"]["input_tokens"] / source["usage"]["input_tokens"], 6
        ),
        "input_token_delta": (
            query["usage"]["input_tokens"] - source["usage"]["input_tokens"]
        ),
        "output_token_delta": (
            query["usage"]["output_tokens"] - source["usage"]["output_tokens"]
        ),
        "reasoning_token_delta": (
            query["usage"]["reasoning_output_tokens"]
            - source["usage"]["reasoning_output_tokens"]
        ),
        "latency_seconds_delta": round(
            query["latency_seconds"] - source["latency_seconds"], 3
        ),
        "interpretation": "The generic deterministic query supplement produced no recall or candidate-count gain in this three-task development smoke while more than doubling model input tokens.",
    }
    return {
        "schema_version": "source-task-paired-run-summary-v1",
        "status": "complete_with_postrun_evidence_correction",
        "development_only": True,
        "model": run_config["model"],
        "reasoning_effort": run_config["reasoning_effort"],
        "bindings": {
            "run_config": {
                "path": "experiments/29-source-first-luna-smoke/config/run-v1.json",
                "sha256": sha256_file(RUN_CONFIG),
            },
            "adjudication": {
                "path": "experiments/29-source-first-luna-smoke/evaluation/adjudication-v1.json",
                "sha256": sha256_file(ADJUDICATION),
            },
            "postrun_audit": {
                "path": "experiments/29-source-first-luna-smoke/evaluation/postrun-audit-v1.json",
                "sha256": sha256_file(POSTRUN_AUDIT),
            },
        },
        "execution": {
            "planned_main_calls": run_config["planned_main_tasks"],
            "completed_valid_calls": len(request_ids),
            "reserve_calls_used": 0,
            "semantic_retries": 0,
            "tool_events": 0,
        },
        "arms": arm_stats,
        "comparison": comparison,
        "total": {
            "calls": len(request_ids),
            "candidate_count": source["candidate_count"] + query["candidate_count"],
            "input_bytes": source["input_bytes"] + query["input_bytes"],
            "usage": total_usage,
            "latency_seconds": round(
                source["latency_seconds"] + query["latency_seconds"], 3
            ),
        },
        "match_matrix": sorted(
            matrix, key=lambda item: (item["task_id"], item["arm"])
        ),
        "claim_boundary": "Three exposed development findings only. Evidence-calibrated unknown is not a model false negative, and zero unsupported-control burdens is not a project-level false-positive rate.",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    summary = build_summary()
    payload = canonical_bytes(summary)
    if args.write:
        write_json(SUMMARY, summary)
    if args.check:
        if not SUMMARY.exists() or SUMMARY.read_bytes() != payload:
            raise EvaluationError("saved summary differs from deterministic evaluation")
    print(
        "experiment 29: "
        f"source={summary['arms']['source_only']['frozen_oracle']} "
        f"query={summary['arms']['query_augmented']['frozen_oracle']} "
        f"calibrated_unknown={summary['arms']['source_only']['evidence_calibrated']['unknown']}+"
        f"{summary['arms']['query_augmented']['evidence_calibrated']['unknown']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
