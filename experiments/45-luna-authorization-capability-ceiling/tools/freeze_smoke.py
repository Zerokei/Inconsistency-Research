#!/usr/bin/env python3
"""Freeze the nine-task development smoke config after zero-model checks."""

from __future__ import annotations

import json
from pathlib import Path
import sys

from common45 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json


OUTPUT = EXP_DIR / "config/smoke-run-v1.json"
RAW = EXP_DIR / "results/raw/smoke-v1"


def binding(path: Path) -> dict[str, str]:
    return {"path": relative(path), "sha256": sha256_file(path)}


def main() -> int:
    if RAW.exists() and any(RAW.iterdir()):
        raise RuntimeError("cannot rewrite smoke config after an attempt exists")
    selection = load_json(EXP_DIR / "config/selection-v1.json")
    index = load_json(EXP_DIR / "results/input-index-v1.json")
    projects = {row["case_id"]: row["project_id"] for row in index["projects"]}
    judgments = {
        row["case_id"]: row["task_id"]
        for row in index["judgment_tasks"]
        if row["task_kind"] == "development_finding"
    }
    cases = [row["case_id"] for row in selection["development"]]
    missing = sorted(set(cases) - (set(projects) & set(judgments)))
    if missing:
        raise RuntimeError(f"development inputs missing: {missing}")
    balanced = [
        (cases[0], "J"), (cases[1], "S"), (cases[2], "H"),
        (cases[0], "S"), (cases[1], "H"), (cases[2], "J"),
        (cases[0], "H"), (cases[1], "J"), (cases[2], "S"),
    ]
    rows = []
    for order, (case_id, arm) in enumerate(balanced, 1):
        task_id = judgments[case_id] if arm == "J" else projects[case_id]
        rows.append({
            "order": order,
            "attempt_id": f"{arm.lower()}-{task_id}-r1",
            "case_id": case_id,
            "arm": arm,
            "task_id": task_id,
            "replication": 1,
        })
    config = {
        "schema_version": "luna-authorization-capability-smoke-run-v1",
        "status": "frozen_before_first_smoke_turn",
        "model": "gpt-6-luna",
        "reasoning_effort": "high",
        "model_context_window": 872000,
        "concurrency": 1,
        "automatic_semantic_retries": 0,
        "timeout_seconds": 3600,
        "mcp_startup_timeout_seconds": 30,
        "mcp_tool_timeout_seconds": 180,
        "planned_main_tasks": 9,
        "max_cli_tasks": 18,
        "requests_root": "experiments/45-luna-authorization-capability-ceiling/requests/smoke-v1",
        "results_root": "experiments/45-luna-authorization-capability-ceiling/results/raw/smoke-v1",
        "transport_retry_policy": "Only a byte-identical preturn1 retry is allowed when the original metadata proves turn_started=false.",
        "cost_policy": "No token, candidate, or tool-call acceptance threshold. Usage is recorded only.",
        "development_cases": cases,
        "allowed_tools": {
            "J": [],
            "S": sorted(["list_sources", "read_source", "search_source"]),
            "H": sorted([
                "list_sources", "read_source", "search_source", "ir_overview", "ir_entries", "ir_frames",
                "ir_frame", "ir_search", "ir_callers", "ir_callees", "ir_expand", "ir_trace", "ir_state",
                "ir_modifiers", "ir_compare",
            ]),
        },
        "arm_prompts": {
            "J": "judgment_prompt",
            "S": "source_prompt",
            "H": "hybrid_prompt",
        },
        "bindings": {
            "dataset_manifest": binding(REPO_ROOT / "datasets/manifest.json"),
            "selection": binding(EXP_DIR / "config/selection-v1.json"),
            "protocol": binding(EXP_DIR / "config/protocol-v1.json"),
            "input_index": binding(EXP_DIR / "results/input-index-v1.json"),
            "source_snapshot": binding(EXP_DIR / "results/source-snapshot-v1.json"),
            "common_prompt": binding(EXP_DIR / "prompts/common-v1.md"),
            "judgment_prompt": binding(EXP_DIR / "prompts/judgment-v1.md"),
            "source_prompt": binding(EXP_DIR / "prompts/source-discovery-v1.md"),
            "hybrid_prompt": binding(EXP_DIR / "prompts/hybrid-query-v1.md"),
            "output_schema": binding(EXP_DIR / "schema/model-output-v1.schema.json"),
            "common": binding(EXP_DIR / "tools/common45.py"),
            "runner": binding(EXP_DIR / "tools/run_model.py"),
            "mcp_server": binding(EXP_DIR / "tools/mcp_server.py"),
            "query_tool": binding(EXP_DIR / "tools/query_ir.py"),
        },
        "execution_order": rows,
        "model_calls_before_freeze": 0,
    }
    write_json(OUTPUT, config, immutable=OUTPUT.exists())
    print(json.dumps({"status": config["status"], "tasks": len(rows), "output": relative(OUTPUT)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

