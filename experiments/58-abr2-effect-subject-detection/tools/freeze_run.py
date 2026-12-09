#!/usr/bin/env python3
"""Freeze the ABR-2 Luna run configuration before the first model turn."""

from __future__ import annotations

import json
from pathlib import Path
import sys

from common58 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json


EXP55_TOOLS = REPO_ROOT / "experiments/55-binding-replacement-taint-gate/tools"
sys.path.insert(0, str(EXP55_TOOLS))
from common55 import stable_id  # noqa: E402


TASK_INDEX = EXP_DIR / "results/task-index-v1.json"
OUTPUT = EXP_DIR / "config/run-ABR2-GATE-v1.json"


def binding(path: Path) -> dict[str, str]:
    return {"path": relative(path), "sha256": sha256_file(path)}


def main() -> int:
    index = load_json(TASK_INDEX)
    prompt = EXP_DIR / "prompts/taint-effect-subject-v1.md"
    response_schema = EXP_DIR / "schema/model-effect-subject-output-v1.schema.json"
    runner = EXP_DIR / "tools/run_taint.py"
    builder = EXP_DIR / "tools/build_inputs.py"
    manifest = EXP_DIR / "manifest.json"
    execution = []
    for row in index["tasks"]:
        execution.append({
            "order": row["order"],
            "pipeline_id": stable_id("pipeline", "ABR2-GATE-v1", row["task_id"]),
            "project_id": row["project_id"],
            "task_id": row["task_id"],
            "claim_id": row["claim_id"],
        })
    config = {
        "schema_version": "principal-binding-taint-run-v1",
        "stage_id": "ABR2-GATE",
        "run_version": "v1",
        "status": "frozen_before_first_model_turn",
        "model": "gpt-6-luna",
        "reasoning_effort": "high",
        "model_context_window": 872000,
        "concurrency": 1,
        "automatic_semantic_retries": 0,
        "planned_tasks": len(execution),
        "max_cli_attempts": len(execution) + 2,
        "max_transport_retries": 2,
        "transport_retry_policy": "one byte-identical retry per task only when turn_started=false; at most two retries in this experiment",
        "max_tool_calls_per_turn": 40,
        "max_tool_result_bytes": 524288,
        "mcp_startup_timeout_seconds": 30,
        "mcp_tool_timeout_seconds": 180,
        "timeout_seconds": 3600,
        "allowed_tools": [
            "audit_principal_bindings", "compare_authorization_routes", "expand_evidence", "get_frame",
            "inspect_state", "list_sources", "read_source", "resolve_boundary", "search_source",
            "trace_authorization_path",
        ],
        "requests_root": "experiments/58-abr2-effect-subject-detection/requests/ABR2-GATE-v1",
        "results_root": "experiments/58-abr2-effect-subject-detection/results/raw/ABR2-GATE-v1",
        "bindings": {
            "builder": binding(builder),
            "dataset_manifest": binding(REPO_ROOT / "datasets/manifest.json"),
            "experiment_manifest": binding(manifest),
            "launcher": binding(REPO_ROOT / "experiments/50-taint-evidence-query-closure/tools/codex_launcher_v1_1.py"),
            "mcp_server": binding(REPO_ROOT / "experiments/53-principal-binding-detector-staged/tools/mcp_server_cached.py"),
            "pipeline_schema": binding(REPO_ROOT / "experiments/51-authorization-risk-contract-freeze/schema/authorization-risk-pipeline-v1.schema.json"),
            "prompt": binding(prompt),
            "query_tool": binding(REPO_ROOT / "experiments/50-taint-evidence-query-closure/tools/query_evidence_v1_3.py"),
            "response_schema": binding(response_schema),
            "runner": binding(runner),
            "task_index": binding(TASK_INDEX),
            "task_schema": binding(REPO_ROOT / "experiments/56-role-capability-effect-alignment/schema/role-capability-effect-task-v1.schema.json"),
        },
        "execution_order": execution,
    }
    write_json(OUTPUT, config, check=OUTPUT.exists())
    print(json.dumps({"planned_tasks": len(execution), "config": binding(OUTPUT)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
