#!/usr/bin/env python3
"""Freeze smoke or evaluation run configuration for experiment 50."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from common50 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json
from run_model import ALLOWED_TOOLS


INPUT_INDEX = EXP_DIR / "results/input-index-v1.json"
INPUT_AUDIT = EXP_DIR / "results/input-audit-v1.json"
OBLIGATION_AUDIT = EXP_DIR / "results/evidence-obligation-audit-v1.json"
SMOKE_RESULTS = EXP_DIR / "results/raw/smoke-v1"


def binding(path: Path) -> dict[str, Any]:
    return {"path": relative(path), "sha256": sha256_file(path)}


def output_path(phase: str) -> Path:
    return EXP_DIR / "config" / ("smoke-run-v1.json" if phase == "smoke" else "run-v1.json")


def smoke_complete() -> dict[str, Any]:
    metadata = sorted(SMOKE_RESULTS.glob("*/metadata.json"))
    if len(metadata) != 6:
        raise RuntimeError("evaluation freeze requires six completed smoke turns")
    values = [load_json(path) for path in metadata]
    if any(value.get("status") != "ok" for value in values):
        raise RuntimeError("evaluation freeze requires all smoke turns to be valid")
    return {
        "turns": len(values),
        "tool_calls": sum(value.get("tool_audit_count", 0) for value in values),
        "path": relative(SMOKE_RESULTS),
        "metadata_sha256": sorted(sha256_file(path) for path in metadata),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["smoke", "evaluation"])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    index = load_json(INPUT_INDEX)
    if load_json(INPUT_AUDIT)["status"] != "pass" or load_json(OBLIGATION_AUDIT)["status"] != "pass":
        raise RuntimeError("zero-model evidence gates must pass before freeze")
    tasks = index["tasks"]
    if args.phase == "smoke":
        selected = [row for row in tasks if row["split"] == "development" and row["run_taint"]]
        if len(selected) != 6:
            raise RuntimeError("smoke cohort must contain six Taint tasks")
        prefix = "smoke-v1"
        results_root = EXP_DIR / "results/raw/smoke-v1"
        requests_root = EXP_DIR / "requests/smoke-v1"
        prior_smoke = None
    else:
        selected = tasks
        if len(selected) != 27:
            raise RuntimeError("evaluation cohort must contain 27 pipelines")
        prefix = "run-v1"
        results_root = EXP_DIR / "results/raw/run-v1"
        requests_root = EXP_DIR / "requests/run-v1"
        prior_smoke = smoke_complete()
    execution = [
        {
            "order": order,
            "pipeline_id": f"{prefix}-p{order:02d}-{row['task_id'].split('-', 1)[1]}",
            "task_id": row["task_id"],
            "run_taint": row["run_taint"],
        }
        for order, row in enumerate(selected, start=1)
    ]
    tool_paths = {
        "common": EXP_DIR / "tools/common50.py",
        "evidence_index": EXP_DIR / "tools/evidence_index.py",
        "query_tool": EXP_DIR / "tools/query_evidence.py",
        "mcp_server": EXP_DIR / "tools/mcp_server.py",
        "runner": EXP_DIR / "tools/run_model.py",
        "launcher": EXP_DIR / "tools/codex_launcher.py",
        "input_index": INPUT_INDEX,
        "input_audit": INPUT_AUDIT,
        "obligation_audit": OBLIGATION_AUDIT,
        "common_prompt": EXP_DIR / "prompts/common-v2.md",
        "taint_prompt": EXP_DIR / "prompts/taint-v2.md",
        "output_schema": EXP_DIR / "schema/taint-output-v2.schema.json",
        "dataset_manifest": REPO_ROOT / "datasets/manifest.json",
    }
    config = {
        "schema_version": "taint-evidence-run-v1",
        "status": "frozen_before_first_model_turn",
        "phase": args.phase,
        "model": "gpt-6-luna",
        "reasoning_effort": "high",
        "model_context_window": 872000,
        "concurrency": 1,
        "automatic_semantic_retries": 0,
        "transport_retry_policy": "Only one byte-identical preturn1 retry is allowed when turn_started=false.",
        "timeout_seconds": 3600,
        "mcp_startup_timeout_seconds": 30,
        "mcp_tool_timeout_seconds": 180,
        "allowed_tools": sorted(ALLOWED_TOOLS),
        "tool_policy": {
            "max_calls_per_turn": 40,
            "max_result_bytes": 524288,
            "generic_shell": False,
            "network": False,
            "arbitrary_paths": False,
        },
        "planned_pipelines": len(execution),
        "planned_taint_tasks": sum(row["run_taint"] for row in execution),
        "max_cli_tasks": 2 * sum(row["run_taint"] for row in execution),
        "requests_root": relative(requests_root),
        "results_root": relative(results_root),
        "bindings": {name: binding(path) for name, path in sorted(tool_paths.items())},
        "prior_smoke": prior_smoke,
        "execution_order": execution,
    }
    path = output_path(args.phase)
    write_json(path, config, check=args.check)
    print(json.dumps({
        "path": relative(path),
        "phase": args.phase,
        "pipelines": len(execution),
        "taint_tasks": config["planned_taint_tasks"],
        "sha256": sha256_file(path),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

