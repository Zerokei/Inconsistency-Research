#!/usr/bin/env python3
"""Verify saved model attempts and materialize the experiment 30 summary."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from common30 import EXP_DIR, load_json, rel, repo_path, sha256_file, write_json
from run_model import config as load_run_config, validate_output


ADJUDICATION = EXP_DIR / "evaluation/adjudication-v1.json"
EVIDENCE = EXP_DIR / "evaluation/evidence-v1.json"
RESULTS = EXP_DIR / "results/raw"
OUTPUT = EXP_DIR / "results/summary-v1.json"


def verify_attempt(task_id: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    request_path = EXP_DIR / "requests/luna-v1" / f"luna-v1-{task_id}.json"
    request = load_json(request_path)
    destination = RESULTS / request["request_id"]
    metadata = load_json(destination / "metadata.json")
    parsed_path = destination / "parsed.json"
    parsed = load_json(parsed_path)
    if metadata["status"] != "ok" or not metadata["turn_started"] or not metadata["turn_completed"]:
        raise RuntimeError(f"attempt incomplete: {task_id}")
    if metadata["errors"] or metadata["tool_events"] or metadata["automatic_retries"] != 0:
        raise RuntimeError(f"attempt isolation failed: {task_id}")
    if sha256_file(request_path) != metadata["request_sha256"]:
        raise RuntimeError(f"request binding changed: {task_id}")
    if sha256_file(destination / "output.txt") != metadata["output_sha256"]:
        raise RuntimeError(f"raw output binding changed: {task_id}")
    validate_output(request, parsed)
    return request, metadata, parsed


def evaluate() -> dict[str, Any]:
    run_config = load_run_config()
    evidence = load_json(EVIDENCE)
    adjudication = load_json(ADJUDICATION)
    attempts: dict[str, tuple[dict[str, Any], dict[str, Any], dict[str, Any]]] = {}
    for row in run_config["execution_order"]:
        attempts[row["task_id"]] = verify_attempt(row["task_id"])

    case_rows = []
    for decision in adjudication["cases"]:
        task_id = decision["task_id"]
        request, metadata, parsed = attempts[task_id]
        parsed_path = RESULTS / request["request_id"] / "parsed.json"
        if sha256_file(parsed_path) != decision["parsed_sha256"]:
            raise RuntimeError(f"adjudicated output changed: {task_id}")
        candidate_ids = {item["candidate_id"] for item in parsed["candidates"]}
        matched = decision["matched_candidate_id"]
        if matched is not None and matched not in candidate_ids:
            raise RuntimeError(f"matched candidate absent: {task_id}/{matched}")
        for diagnostic in decision.get("diagnostic_candidates", []):
            if diagnostic not in candidate_ids:
                raise RuntimeError(f"diagnostic candidate absent: {task_id}/{diagnostic}")
        case_rows.append(
            {
                "sample_id": decision["sample_id"],
                "case_id": decision["case_id"],
                "task_id": task_id,
                "input_bytes": metadata["input_bytes"],
                "candidate_count": metadata["candidate_count"],
                "strict_outcome": decision["strict_outcome"],
                "matched_candidate_id": matched,
                "model_status": metadata["model_status"],
                "latency_seconds": metadata["latency_seconds"],
                "usage": metadata["usage"],
            }
        )

    metadata_rows = [item[1] for item in attempts.values()]
    version_rows = {
        item["version"]: {
            "complete_relations": item["complete_relations"],
            "relation_count": item["relation_count"],
            "gate_passed": item["gate_passed"],
        }
        for item in evidence["versions"]
    }
    summary = {
        "schema_version": "caller-context-experiment-summary-v1",
        "status": "complete",
        "bindings": {
            "run_config": {"path": rel(EXP_DIR / "config/run-v1.json"), "sha256": sha256_file(EXP_DIR / "config/run-v1.json")},
            "evidence": {"path": rel(EVIDENCE), "sha256": sha256_file(EVIDENCE)},
            "adjudication": {"path": rel(ADJUDICATION), "sha256": sha256_file(ADJUDICATION)},
        },
        "static_relation_evidence": version_rows,
        "model_run": {
            "model": run_config["model"],
            "reasoning_effort": run_config["reasoning_effort"],
            "planned_main_tasks": run_config["planned_main_tasks"],
            "completed_main_tasks": len(metadata_rows),
            "failed_or_unknown": sum(item["status"] != "ok" for item in metadata_rows),
            "tool_events": sum(len(item["tool_events"]) for item in metadata_rows),
            "semantic_retries": sum(item["automatic_retries"] for item in metadata_rows),
            "candidate_count": sum(item["candidate_count"] for item in metadata_rows),
            "input_tokens": sum(item["usage"]["input_tokens"] for item in metadata_rows),
            "cached_input_tokens": sum(item["usage"].get("cached_input_tokens", 0) for item in metadata_rows),
            "output_tokens": sum(item["usage"]["output_tokens"] for item in metadata_rows),
            "reasoning_output_tokens": sum(item["usage"]["reasoning_output_tokens"] for item in metadata_rows),
            "latency_seconds": round(sum(item["latency_seconds"] for item in metadata_rows), 3),
        },
        "strict_evaluation": adjudication["aggregate"],
        "cases": case_rows,
        "claim_boundary": "All four cases were exposed development samples. The 4/4 static evidence gate and 1/4 semantic hit rate do not estimate fresh-project recall or precision; unmatched candidates were not scored as false positives without clean controls.",
    }
    write_json(OUTPUT, summary)
    return summary


def main() -> int:
    summary = evaluate()
    strict = summary["strict_evaluation"]
    print(
        f"static_v3={summary['static_relation_evidence']['v3']['complete_relations']}/"
        f"{summary['static_relation_evidence']['v3']['relation_count']} "
        f"model={summary['model_run']['completed_main_tasks']}/"
        f"{summary['model_run']['planned_main_tasks']} "
        f"strict={strict['strict_hits']}/{strict['strict_hits'] + strict['strict_misses']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
