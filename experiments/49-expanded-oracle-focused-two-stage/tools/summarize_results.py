#!/usr/bin/env python3
"""Summarize completed experiment 49 model attempts without semantic scoring."""

from __future__ import annotations

import json
from typing import Any

from common49 import EXP_DIR, load_json, repo_path, sha256_file, write_json


CONFIG = EXP_DIR / "config/run-v1.json"
OUTPUT = EXP_DIR / "results/model-summary-v1.json"


def stage_result(root, pipeline_id: str, stage: str) -> tuple[dict[str, Any], dict[str, Any]]:
    for suffix in ("-preturn1", ""):
        path = root / f"run-v1-{pipeline_id}-{stage}{suffix}"
        metadata = path / "metadata.json"
        parsed = path / "parsed.json"
        if metadata.is_file():
            value = load_json(metadata)
            if value.get("status") == "ok" and parsed.is_file():
                return value, load_json(parsed)
    raise RuntimeError(f"missing successful {stage} result for {pipeline_id}")


def sum_usage(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
    fields = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens", "reasoning_output_tokens")
    return {field: sum(row[key].get("usage", {}).get(field, 0) for row in rows) for field in fields}


def main() -> int:
    config = load_json(CONFIG)
    for binding in config["bindings"].values():
        if sha256_file(repo_path(binding["path"])) != binding["sha256"]:
            raise RuntimeError(f"frozen binding changed: {binding['path']}")
    root = repo_path(config["results_root"])
    rows = []
    for pipeline in config["execution_order"]:
        sink_meta, sink = stage_result(root, pipeline["pipeline_id"], "sink")
        taint_meta = taint = None
        if sink["status"] == "sinks_identified":
            taint_meta, taint = stage_result(root, pipeline["pipeline_id"], "taint")
        rows.append({
            **pipeline,
            "sink": {
                "request_id": sink_meta["request_id"],
                "status": sink["status"],
                "sink_count": len(sink["sinks"]),
                "usage": sink_meta.get("usage", {}),
                "tool_events": len(sink_meta.get("tool_events", [])),
            },
            "taint": None if taint is None else {
                "request_id": taint_meta["request_id"],
                "verdict": taint["verdict"],
                "finding_count": len(taint["findings"]),
                "usage": taint_meta.get("usage", {}),
                "tool_events": len(taint_meta.get("tool_events", [])),
            },
        })
    finding_rows = [row for row in rows if row["task_kind"] == "finding"]
    control_rows = [row for row in rows if row["task_kind"] == "legal_control"]
    result = {
        "schema_version": "expanded-oracle-focused-model-summary-v1",
        "status": "complete",
        "run_config": {"path": "experiments/49-expanded-oracle-focused-two-stage/config/run-v1.json", "sha256": sha256_file(CONFIG)},
        "summary": {
            "pipelines": len(rows),
            "successful_sink_turns": len(rows),
            "successful_taint_turns": sum(row["taint"] is not None for row in rows),
            "transport_retries": sum("preturn1" in row[stage]["request_id"] for row in rows for stage in ("sink", "taint") if row.get(stage)),
            "tool_events": sum(row[stage]["tool_events"] for row in rows for stage in ("sink", "taint") if row.get(stage)),
            "finding_sink_coverage_by_status": sum(row["sink"]["status"] == "sinks_identified" for row in finding_rows),
            "finding_verdicts": {
                verdict: sum(bool(row["taint"]) and row["taint"]["verdict"] == verdict for row in finding_rows)
                for verdict in ("vulnerability_supported", "no_vulnerability_supported", "insufficient_evidence")
            },
            "finding_sink_filtered": sum(row["taint"] is None for row in finding_rows),
            "control_verdicts": {
                verdict: sum(bool(row["taint"]) and row["taint"]["verdict"] == verdict for row in control_rows)
                for verdict in ("vulnerability_supported", "no_vulnerability_supported", "insufficient_evidence")
            },
            "control_sink_filtered": sum(row["taint"] is None for row in control_rows),
            "sink_usage": sum_usage(rows, "sink"),
            "taint_usage": sum_usage([row for row in rows if row["taint"]], "taint"),
        },
        "rows": rows,
    }
    write_json(OUTPUT, result, immutable=OUTPUT.exists())
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
