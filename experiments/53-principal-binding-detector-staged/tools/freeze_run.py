#!/usr/bin/env python3
"""Freeze an immutable Luna/high execution plan before the first stage turn."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from common53 import EXP_DIR, REPO_ROOT, load_json, sha256_file, stable_id, write_json


BINDINGS = {
    "dataset_manifest": REPO_ROOT / "datasets/manifest.json",
    "stage_plan": EXP_DIR / "config/stage-plan-v1.json",
    "pipeline_schema": REPO_ROOT / "experiments/51-authorization-risk-contract-freeze/schema/authorization-risk-pipeline-v1.schema.json",
    "prompt": EXP_DIR / "prompts/taint-principal-binding-v1.md",
    "response_schema": EXP_DIR / "schema/model-taint-output-v1.schema.json",
    "launcher": REPO_ROOT / "experiments/50-taint-evidence-query-closure/tools/codex_launcher_v1_1.py",
    "mcp_server": REPO_ROOT / "experiments/50-taint-evidence-query-closure/tools/mcp_server_v1_1.py",
    "query_tool": REPO_ROOT / "experiments/50-taint-evidence-query-closure/tools/query_evidence_v1_3.py",
}


def binding(path: Path) -> dict[str, str]:
    return {"path": str(path.relative_to(REPO_ROOT)), "sha256": sha256_file(path)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", required=True, choices=["PB-0", "PB-1", "PB-2", "PB-3"])
    parser.add_argument("--version", default="v1", choices=["v1", "v1.1"])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    task_index_path = EXP_DIR / f"results/task-index-{args.stage}.json"
    oracle_path = EXP_DIR / f"evaluation/oracle-{args.stage}-v1.json"
    if not oracle_path.is_file():
        raise RuntimeError("stage Oracle must be frozen before the model run")
    oracle = load_json(oracle_path)
    if oracle.get("status") != "frozen_before_first_model_turn":
        raise RuntimeError("stage Oracle is not frozen")
    task_index = load_json(task_index_path)
    run_suffix = args.stage if args.version == "v1" else f"{args.stage}-{args.version}"
    results_root = EXP_DIR / f"results/raw/{run_suffix}"
    if results_root.exists() and any(results_root.iterdir()) and not args.check:
        raise RuntimeError("cannot refreeze after model results exist")
    consumed_claim_ids: set[str] = set()
    consumed_parent_attempts = []
    extra_bindings: dict[str, dict[str, str]] = {}
    effective_bindings = dict(BINDINGS)
    if args.version == "v1.1":
        effective_bindings["mcp_server"] = EXP_DIR / "tools/mcp_server_cached.py"
        parent_config = EXP_DIR / f"config/run-{args.stage}-v1.json"
        extra_bindings["parent_run"] = binding(parent_config)
        parent = load_json(parent_config)
        parent_results = REPO_ROOT / parent["results_root"]
        for resolution_path in sorted(parent_results.glob("*/resolution.json")):
            resolution = load_json(resolution_path)
            metadata = load_json(resolution_path.parent / "metadata.json")
            if resolution.get("resolution") == "accepted_without_model_retry":
                consumed_claim_ids.add(metadata["claim_id"])
                consumed_parent_attempts.append({
                    "claim_id": metadata["claim_id"],
                    "request_id": metadata["request_id"],
                    "resolution": {"path": str(resolution_path.relative_to(REPO_ROOT)), "sha256": sha256_file(resolution_path)},
                })
    rows = []
    for task in task_index["tasks"]:
        if task["claim_id"] in consumed_claim_ids:
            continue
        rows.append({
            "order": task["order"],
            "pipeline_id": stable_id("pipeline", args.stage, task["task_id"]),
            "task_id": task["task_id"],
            "claim_id": task["claim_id"],
            "project_id": task["project_id"],
        })
    config = {
        "schema_version": "principal-binding-taint-run-v1",
        "status": "frozen_before_first_model_turn",
        "stage_id": args.stage,
        "run_version": args.version,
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
        "transport_retry_policy": "one byte-identical retry per task only when turn_started=false; at most two retries in this stage",
        "max_transport_retries": 2,
        "requests_root": str((EXP_DIR / f"requests/{run_suffix}").relative_to(REPO_ROOT)),
        "results_root": str(results_root.relative_to(REPO_ROOT)),
        "planned_tasks": len(rows),
        "max_cli_attempts": len(rows) + 2,
        "allowed_tools": [
            "audit_principal_bindings", "compare_authorization_routes", "expand_evidence", "get_frame",
            "inspect_state", "list_sources", "read_source", "resolve_boundary", "search_source",
            "trace_authorization_path",
        ],
        "bindings": {
            **{name: binding(path) for name, path in effective_bindings.items()},
            **extra_bindings,
            "task_index": binding(task_index_path),
            "oracle": binding(oracle_path),
        },
        "consumed_parent_attempts": consumed_parent_attempts,
        "execution_order": rows,
    }
    output = EXP_DIR / f"config/run-{args.stage}-{args.version}.json"
    write_json(output, config, check=args.check)
    print(json.dumps({"stage": args.stage, "tasks": len(rows), "config": str(output.relative_to(REPO_ROOT)), "sha256": sha256_file(output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
