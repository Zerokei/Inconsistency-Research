#!/usr/bin/env python3
"""Summarize the frozen experiment-50 formal run without semantic adjudication."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from typing import Any

from common50 import EXP_DIR, load_json, relative, sha256_file, write_json


CONFIG = EXP_DIR / "config/run-v1.json"
OPAQUE = EXP_DIR / "config/opaque-map-v1.json"
OUTPUT = EXP_DIR / "results/model-summary-v1.json"


def error_strings(values: list[Any]) -> list[str]:
    result = []
    for value in values:
        if isinstance(value, str):
            result.append(value)
        elif isinstance(value, dict):
            result.append(str(value.get("message") or value.get("error") or value.get("type") or value))
        else:
            result.append(str(value))
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    config = load_json(CONFIG)
    identities = {row["task_id"]: row for row in load_json(OPAQUE)["rows"]}
    results_root = EXP_DIR.parents[1] / config["results_root"]
    rows = []
    usage = Counter()
    verdicts = Counter()
    mechanisms = Counter()
    directions = Counter()
    statuses = Counter()
    total_tool_calls = 0
    total_tool_errors = 0
    total_recoverable_errors = 0
    total_normalizations = 0

    for execution in config["execution_order"]:
        identity = identities[execution["task_id"]]
        row: dict[str, Any] = {
            "order": execution["order"],
            "pipeline_id": execution["pipeline_id"],
            "task_id": execution["task_id"],
            "parent_task_id": identity["parent_task_id"],
            "case_id": identity["case_id"],
            "control_id": identity.get("control_id"),
            "task_kind": "legal_control" if identity.get("control_id") else "finding",
            "cohort": identity["cohort"],
            "split": identity["split"],
            "run_taint": execution["run_taint"],
        }
        if not execution["run_taint"]:
            row.update({
                "status": "sink_filtered",
                "turn_started": False,
                "turn_completed": False,
                "final_verdict": None,
                "mechanism_verdict": None,
                "direction": None,
                "overall_evidence_ceiling": None,
                "candidate_dispositions": [],
                "finding_count": 0,
                "tool_calls": 0,
                "tool_errors": 0,
                "recoverable_tool_errors": 0,
                "citation_normalizations": 0,
                "usage": {},
                "errors": [],
            })
        else:
            result_dir = results_root / f"{execution['pipeline_id']}-taint"
            metadata_path = result_dir / "metadata.json"
            if not metadata_path.is_file():
                raise RuntimeError(f"missing formal metadata: {relative(metadata_path)}")
            metadata = load_json(metadata_path)
            parsed_path = result_dir / "parsed.json"
            parsed = load_json(parsed_path) if parsed_path.is_file() else None
            row.update({
                "status": metadata["status"],
                "turn_started": metadata.get("turn_started", False),
                "turn_completed": metadata.get("turn_completed", False),
                "final_verdict": metadata.get("model_verdict"),
                "mechanism_verdict": metadata.get("mechanism_verdict"),
                "direction": metadata.get("direction"),
                "overall_evidence_ceiling": metadata.get("evidence_ceiling"),
                "candidate_dispositions": (
                    [value["disposition"] for value in parsed["candidate_assessments"]] if parsed else []
                ),
                "finding_count": len(parsed["findings"]) if parsed else 0,
                "tool_calls": metadata.get("tool_audit_count", 0),
                "tool_errors": metadata.get("tool_error_count", 0),
                "recoverable_tool_errors": metadata.get("recoverable_tool_error_count", 0),
                "citation_normalizations": metadata.get("citation_normalization_count", 0),
                "usage": metadata.get("usage") or {},
                "latency_seconds": metadata.get("latency_seconds"),
                "errors": error_strings(metadata.get("errors", [])),
                "metadata": {"path": relative(metadata_path), "sha256": sha256_file(metadata_path)},
            })

        statuses[row["status"]] += 1
        if row["final_verdict"]:
            verdicts[row["final_verdict"]] += 1
        if row["mechanism_verdict"]:
            mechanisms[row["mechanism_verdict"]] += 1
        if row["direction"]:
            directions[row["direction"]] += 1
        usage.update(row["usage"])
        total_tool_calls += row["tool_calls"]
        total_tool_errors += row["tool_errors"]
        total_recoverable_errors += row["recoverable_tool_errors"]
        total_normalizations += row["citation_normalizations"]
        rows.append(row)

    output = {
        "schema_version": "taint-evidence-model-summary-v1",
        "status": "complete",
        "bindings": {
            "run_config": {"path": relative(CONFIG), "sha256": sha256_file(CONFIG)},
            "opaque_map": {"path": relative(OPAQUE), "sha256": sha256_file(OPAQUE)},
        },
        "summary": {
            "pipelines": len(rows),
            "taint_tasks": sum(row["run_taint"] for row in rows),
            "findings": sum(row["task_kind"] == "finding" for row in rows),
            "legal_controls": sum(row["task_kind"] == "legal_control" for row in rows),
            "statuses": dict(sorted(statuses.items())),
            "verdicts": dict(sorted(verdicts.items())),
            "mechanisms": dict(sorted(mechanisms.items())),
            "directions": dict(sorted(directions.items())),
            "turns_started": sum(row["turn_started"] for row in rows),
            "turns_completed": sum(row["turn_completed"] for row in rows),
            "tool_calls": total_tool_calls,
            "tool_errors": total_tool_errors,
            "recoverable_tool_errors": total_recoverable_errors,
            "citation_normalizations": total_normalizations,
            "usage": dict(sorted(usage.items())),
        },
        "rows": rows,
    }
    write_json(OUTPUT, output, check=args.check)
    print(json.dumps(output["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
