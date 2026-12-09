#!/usr/bin/env python3
"""Freeze the RCE-GATE Luna High run before its first model turn."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from common56 import EXP_DIR, REPO_ROOT, binding, load_json, stable_id, write_json


STAGE = "RCE-GATE"
TASK_INDEX = EXP_DIR / "results/task-index-v1.json"
ORACLE = EXP_DIR / "evaluation/oracle-v1.json"
OUTPUT = EXP_DIR / "config/run-RCE-GATE-v1.json"
RESULTS = EXP_DIR / "results/raw/RCE-GATE-v1"

BOUND = {
    "experiment_manifest": EXP_DIR / "manifest.json",
    "dataset_manifest": REPO_ROOT / "datasets/manifest.json",
    "source_task_index": REPO_ROOT / "experiments/55-binding-replacement-taint-gate/results/task-index-v1.json",
    "role_packet_spec": EXP_DIR / "config/role-packet-spec-v1.json",
    "oracle": ORACLE,
    "task_index": TASK_INDEX,
    "pipeline_schema": REPO_ROOT / "experiments/51-authorization-risk-contract-freeze/schema/authorization-risk-pipeline-v1.schema.json",
    "task_schema": EXP_DIR / "schema/role-capability-effect-task-v1.schema.json",
    "prompt": EXP_DIR / "prompts/taint-role-alignment-v1.md",
    "response_schema": EXP_DIR / "schema/model-role-alignment-output-v1.schema.json",
    "launcher": REPO_ROOT / "experiments/50-taint-evidence-query-closure/tools/codex_launcher_v1_1.py",
    "mcp_server": REPO_ROOT / "experiments/53-principal-binding-detector-staged/tools/mcp_server_cached.py",
    "query_tool": REPO_ROOT / "experiments/50-taint-evidence-query-closure/tools/query_evidence_v1_3.py",
    "builder": EXP_DIR / "tools/build_inputs.py",
    "runner": EXP_DIR / "tools/run_taint.py",
    "evaluator": EXP_DIR / "tools/evaluate.py",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if RESULTS.exists() and any(RESULTS.iterdir()) and not args.check:
        raise RuntimeError("cannot refreeze after model results exist")
    task_index = load_json(TASK_INDEX)
    oracle = load_json(ORACLE)
    if len(task_index["tasks"]) != 10 or len(oracle["relations"]) != 10:
        raise RuntimeError("the frozen gate requires exactly ten tasks")
    oracle_claims = {item["claim_id"] for item in oracle["relations"]}
    if oracle_claims != {item["claim_id"] for item in task_index["tasks"]}:
        raise RuntimeError("Oracle and task claims differ")
    execution = [
        {
            "order": row["order"],
            "pipeline_id": stable_id("pipeline", STAGE, row["task_id"]),
            "task_id": row["task_id"],
            "claim_id": row["claim_id"],
            "project_id": row["project_id"],
        }
        for row in task_index["tasks"]
    ]
    config = {
        "schema_version": "principal-binding-taint-run-v1",
        "status": "frozen_before_first_model_turn",
        "stage_id": STAGE,
        "run_version": "v1",
        "model": "gpt-6-luna",
        "reasoning_effort": "high",
        "model_context_window": 872000,
        "concurrency": 1,
        "automatic_semantic_retries": 0,
        "timeout_seconds": 3600,
        "mcp_startup_timeout_seconds": 30,
        "mcp_tool_timeout_seconds": 180,
        "max_tool_calls_per_turn": 40,
        "max_tool_result_bytes": 524288,
        "transport_retry_policy": "one byte-identical retry per task only when turn_started=false; at most two retries in this experiment",
        "max_transport_retries": 2,
        "requests_root": "experiments/56-role-capability-effect-alignment/requests/RCE-GATE-v1",
        "results_root": "experiments/56-role-capability-effect-alignment/results/raw/RCE-GATE-v1",
        "planned_tasks": len(execution),
        "max_cli_attempts": len(execution) + 2,
        "allowed_tools": [
            "audit_principal_bindings",
            "compare_authorization_routes",
            "expand_evidence",
            "get_frame",
            "inspect_state",
            "list_sources",
            "read_source",
            "resolve_boundary",
            "search_source",
            "trace_authorization_path"
        ],
        "bindings": {name: binding(path) for name, path in BOUND.items()},
        "execution_order": execution,
    }
    write_json(OUTPUT, config, check=args.check)
    print(json.dumps({"status": "pass", "planned_tasks": len(execution), "output": str(OUTPUT.relative_to(REPO_ROOT))}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
