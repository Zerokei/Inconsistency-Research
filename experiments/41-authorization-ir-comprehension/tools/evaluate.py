#!/usr/bin/env python3
"""Verify saved turns and aggregate the manually adjudicated IR/source comparison."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from common41 import EXP_DIR, load_json, parse_anchor, relative, repo_path, sha256_file, write_json
from run_model import config as load_run_config, validate_output


ADJUDICATION = EXP_DIR / "evaluation/adjudication-v1.json"
ORACLE = EXP_DIR / "evaluation/oracle-v1.json"
RESULTS = EXP_DIR / "results/raw"
OUTPUT = EXP_DIR / "results/summary-v1.json"


def overlaps(left: str, right: str) -> bool:
    left_source, left_start, left_end = parse_anchor(left)
    right_source, right_start, right_end = parse_anchor(right)
    return left_source == right_source and max(left_start, right_start) <= min(left_end, right_end)


def verify_attempt(row: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    request_path = EXP_DIR / "requests/luna-v1" / f"luna-v1-{row['attempt_id']}.json"
    request = load_json(request_path)
    destination = RESULTS / request["request_id"]
    metadata = load_json(destination / "metadata.json")
    parsed = load_json(destination / "parsed.json")
    if metadata["status"] != "ok" or not metadata["turn_started"] or not metadata["turn_completed"]:
        raise RuntimeError(f"attempt incomplete: {row['attempt_id']}")
    if metadata["errors"] or metadata["tool_events"] or metadata["automatic_retries"] != 0:
        raise RuntimeError(f"attempt isolation failed: {row['attempt_id']}")
    if sha256_file(request_path) != metadata["request_sha256"]:
        raise RuntimeError(f"request binding changed: {row['attempt_id']}")
    if sha256_file(destination / "output.txt") != metadata["output_sha256"]:
        raise RuntimeError(f"raw output binding changed: {row['attempt_id']}")
    validate_output(request, parsed)
    return request, metadata, parsed


def observations(parsed: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        observation["observation_id"]: observation
        for answer in parsed["answers"]
        for observation in answer["observations"]
    }


def validate_fact_citations(fact: dict[str, Any], cited: set[str]) -> None:
    for alternatives in fact["required_line_groups"]:
        if not any(overlaps(actual, expected) for actual in cited for expected in alternatives):
            raise RuntimeError(f"matched fact lacks required citation group: {fact['id']} {alternatives}")


def pct_delta(before: int | float, after: int | float) -> float:
    return round((float(after) - float(before)) * 100 / float(before), 2)


def evaluate() -> dict[str, Any]:
    run_config = load_run_config()
    attempt_rows = {row["attempt_id"]: row for row in run_config["execution_order"]}
    attempts = {attempt_id: verify_attempt(row) for attempt_id, row in attempt_rows.items()}
    oracle = load_json(ORACLE)
    adjudication = load_json(ADJUDICATION)
    if adjudication["status"] != "complete":
        raise RuntimeError("manual adjudication is not complete")
    decisions = {item["attempt_id"]: item for item in adjudication["attempts"]}
    if set(decisions) != set(attempts):
        raise RuntimeError("adjudication attempt coverage mismatch")

    result_rows = []
    for attempt_id, (request, metadata, parsed) in attempts.items():
        decision = decisions[attempt_id]
        if decision["task_id"] != request["task_id"] or decision["representation"] != request["representation"]:
            raise RuntimeError(f"adjudication identity mismatch: {attempt_id}")
        parsed_path = RESULTS / request["request_id"] / "parsed.json"
        binding = decision["parsed_binding"]
        if binding["path"] != relative(parsed_path) or binding["sha256"] != sha256_file(parsed_path):
            raise RuntimeError(f"adjudicated output changed: {attempt_id}")
        project_oracle = oracle["projects"][request["task_id"]]
        fact_oracle = {item["id"]: item for item in project_oracle["facts"]}
        forbidden_oracle = {item["id"]: item for item in project_oracle["forbidden"]}
        fact_decisions = {item["fact_id"]: item for item in decision["fact_decisions"]}
        forbidden_decisions = {item["forbidden_id"]: item for item in decision["forbidden_decisions"]}
        if set(fact_decisions) != set(fact_oracle) or set(forbidden_decisions) != set(forbidden_oracle):
            raise RuntimeError(f"oracle decision coverage mismatch: {attempt_id}")
        observation_map = observations(parsed)
        for item in [*decision["fact_decisions"], *decision["forbidden_decisions"], *decision["additional_errors"]]:
            if not set(item["observation_ids"]) <= set(observation_map):
                raise RuntimeError(f"adjudication cites absent observation: {attempt_id}")
        for fact_id, item in fact_decisions.items():
            if item["matched"]:
                if not item["observation_ids"]:
                    raise RuntimeError(f"matched fact has no observations: {fact_id}")
                cited = {
                    ref
                    for observation_id in item["observation_ids"]
                    for ref in observation_map[observation_id]["evidence_refs"]
                }
                validate_fact_citations(fact_oracle[fact_id], cited)
        for forbidden_id, item in forbidden_decisions.items():
            if item["present"] and not item["observation_ids"]:
                raise RuntimeError(f"present forbidden claim has no observation: {forbidden_id}")
        usage = metadata["usage"]
        result_rows.append({
            "attempt_id": attempt_id,
            "task_id": request["task_id"],
            "representation": request["representation"],
            "status": metadata["status"],
            "input_bytes": metadata["input_bytes"],
            "input_tokens": usage["input_tokens"],
            "cached_input_tokens": usage.get("cached_input_tokens", 0),
            "output_tokens": usage["output_tokens"],
            "reasoning_output_tokens": usage["reasoning_output_tokens"],
            "latency_seconds": metadata["latency_seconds"],
            "nonfatal_item_error_count": len(metadata.get("item_errors", [])),
            "observation_count": metadata["observation_count"],
            "fact_score": sum(item["matched"] for item in fact_decisions.values()),
            "fact_max": len(fact_oracle),
            "forbidden_count": sum(item["present"] for item in forbidden_decisions.values()),
            "additional_error_count": len(decision["additional_errors"]),
            "fact_decisions": decision["fact_decisions"],
            "forbidden_decisions": decision["forbidden_decisions"],
            "additional_errors": decision["additional_errors"],
        })

    by_identity = {(item["task_id"], item["representation"]): item for item in result_rows}
    comparisons = []
    for task_id in ("project-a", "project-b"):
        source = by_identity[(task_id, "source")]
        ir = by_identity[(task_id, "ir")]
        comparisons.append({
            "task_id": task_id,
            "source_fact_score": source["fact_score"],
            "ir_fact_score": ir["fact_score"],
            "fact_score_delta": ir["fact_score"] - source["fact_score"],
            "source_input_bytes": source["input_bytes"],
            "ir_input_bytes": ir["input_bytes"],
            "input_bytes_delta_pct": pct_delta(source["input_bytes"], ir["input_bytes"]),
            "source_input_tokens": source["input_tokens"],
            "ir_input_tokens": ir["input_tokens"],
            "input_tokens_delta_pct": pct_delta(source["input_tokens"], ir["input_tokens"]),
            "source_output_tokens": source["output_tokens"],
            "ir_output_tokens": ir["output_tokens"],
            "source_latency_seconds": source["latency_seconds"],
            "ir_latency_seconds": ir["latency_seconds"],
            "source_forbidden_count": source["forbidden_count"],
            "ir_forbidden_count": ir["forbidden_count"],
            "source_additional_error_count": source["additional_error_count"],
            "ir_additional_error_count": ir["additional_error_count"],
        })

    arm_totals: dict[str, dict[str, int | float]] = defaultdict(lambda: defaultdict(int))
    for row in result_rows:
        total = arm_totals[row["representation"]]
        for key in (
            "input_bytes", "input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens",
            "latency_seconds", "observation_count", "fact_score", "fact_max", "forbidden_count", "additional_error_count",
        ):
            total[key] += row[key]
    arm_totals = {key: dict(value) for key, value in arm_totals.items()}
    summary = {
        "schema_version": "authorization-ir-comprehension-summary-v1",
        "status": "complete",
        "bindings": {
            "run_config": {"path": relative(EXP_DIR / "config/run-v1.json"), "sha256": sha256_file(EXP_DIR / "config/run-v1.json")},
            "oracle": {"path": relative(ORACLE), "sha256": sha256_file(ORACLE)},
            "adjudication": {"path": relative(ADJUDICATION), "sha256": sha256_file(ADJUDICATION)},
        },
        "model_run": {
            "model": run_config["model"],
            "reasoning_effort": run_config["reasoning_effort"],
            "completed_main_tasks": len(result_rows),
            "planned_main_tasks": run_config["planned_main_tasks"],
            "failed_or_unknown": sum(item["status"] != "ok" for item in result_rows),
            "tool_events": 0,
            "semantic_retries": 0,
            "nonfatal_framework_diagnostics": sum(item["nonfatal_item_error_count"] for item in result_rows),
            "framework_diagnostic_note": "Each isolated CLI turn emitted the same three nonfatal startup diagnostics (unstable feature warning, disabled code-mode host, and stripped skill descriptions); all turns completed with valid structured output and no tool events.",
        },
        "arm_totals": arm_totals,
        "aggregate_deltas": {
            "input_bytes_pct": pct_delta(arm_totals["source"]["input_bytes"], arm_totals["ir"]["input_bytes"]),
            "input_tokens_pct": pct_delta(arm_totals["source"]["input_tokens"], arm_totals["ir"]["input_tokens"]),
            "output_tokens_pct": pct_delta(arm_totals["source"]["output_tokens"], arm_totals["ir"]["output_tokens"]),
            "reasoning_output_tokens_pct": pct_delta(arm_totals["source"]["reasoning_output_tokens"], arm_totals["ir"]["reasoning_output_tokens"]),
            "fact_score_delta": arm_totals["ir"]["fact_score"] - arm_totals["source"]["fact_score"],
        },
        "comparisons": comparisons,
        "attempts": sorted(result_rows, key=lambda item: item["attempt_id"]),
        "claim_boundary": "These two projects are exposed development cases. Fact scores measure frozen program-comprehension questions, not vulnerability recall or detector precision. One independent turn per cell means model sampling variance is not estimated.",
    }
    write_json(OUTPUT, summary)
    return summary


def main() -> int:
    summary = evaluate()
    source = summary["arm_totals"]["source"]
    ir = summary["arm_totals"]["ir"]
    print(
        f"tasks={summary['model_run']['completed_main_tasks']}/{summary['model_run']['planned_main_tasks']} "
        f"source={source['fact_score']}/{source['fact_max']} ir={ir['fact_score']}/{ir['fact_max']} "
        f"input_token_delta={summary['aggregate_deltas']['input_tokens_pct']}%"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
