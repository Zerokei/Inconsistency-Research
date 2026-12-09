#!/usr/bin/env python3
"""Freeze the separately versioned smoke v2.1 approval-boundary repair."""

from __future__ import annotations

import json
from pathlib import Path

from codex_v2_1_launcher import IR_TOOLS, SOURCE_TOOLS
from common45 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json
from run_model_v2 import CODE_MODE_FEATURES


OUTPUT = EXP_DIR / "config/smoke-run-v2.1.json"
RAW = EXP_DIR / "results/raw/smoke-v2.1"


def binding(path: Path) -> dict[str, str]:
    return {"path": relative(path), "sha256": sha256_file(path)}


def main() -> int:
    if RAW.exists() and any(RAW.iterdir()):
        raise RuntimeError("cannot rewrite smoke v2.1 config after an attempt exists")
    selection = load_json(EXP_DIR / "config/selection-v1.json")
    index = load_json(EXP_DIR / "results/input-index-v2.json")
    projects = {row["case_id"]: row["project_id"] for row in index["projects"]}
    judgments = {row["case_id"]: row["task_id"] for row in index["judgment_tasks"]}
    cases = [row["case_id"] for row in selection["development"]]
    missing = sorted(set(cases) - (set(projects) & set(judgments)))
    if missing:
        raise RuntimeError(f"development v2.1 inputs missing: {missing}")

    balanced = [
        (cases[1], "S"), (cases[2], "H"), (cases[0], "J"),
        (cases[0], "S"), (cases[1], "H"), (cases[2], "J"),
        (cases[0], "H"), (cases[1], "J"), (cases[2], "S"),
    ]
    rows = []
    for order, (case_id, arm) in enumerate(balanced, 1):
        task_id = judgments[case_id] if arm == "J" else projects[case_id]
        rows.append({
            "order": order,
            "attempt_id": f"{arm.lower()}-{task_id}-v21-r1",
            "case_id": case_id,
            "arm": arm,
            "task_id": task_id,
            "replication": 1,
        })
    first_s = next(row for row in rows if row["arm"] == "S")
    first_h = next(row for row in rows if row["arm"] == "H")
    config = {
        "schema_version": "luna-authorization-capability-smoke-run-v2.1",
        "status": "frozen_before_first_smoke_v2_1_turn",
        "parent_smoke_v2_canary": binding(EXP_DIR / "results/smoke-v2-canary-summary.json"),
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
        "requests_root": "experiments/45-luna-authorization-capability-ceiling/requests/smoke-v2.1",
        "results_root": "experiments/45-luna-authorization-capability-ceiling/results/raw/smoke-v2.1",
        "transport_retry_policy": "Only a byte-identical preturn1 retry is allowed when the original metadata proves turn_started=false.",
        "cost_policy": "No token, candidate, or tool-call acceptance threshold. Usage is recorded only.",
        "development_cases": cases,
        "allowed_tools": {
            "J": [],
            "S": sorted(SOURCE_TOOLS),
            "H": sorted(SOURCE_TOOLS | IR_TOOLS),
        },
        "code_mode_policy": {
            "enabled_arms": ["S", "H"],
            "features": CODE_MODE_FEATURES,
            "nested_tool_scope": "strict_third_party_only",
            "generic_shell_exposed": False,
            "host_filesystem_tool_exposed": False,
            "network_tool_exposed": False,
        },
        "mcp_approval_policy": {
            "default_tools_approval_mode": "approve",
            "enabled_tools_by_arm": {
                "S": sorted(SOURCE_TOOLS),
                "H": sorted(SOURCE_TOOLS | IR_TOOLS),
            },
            "required": True,
            "omit_tools_from": [],
            "scope": "Only the arm-specific local read-only authz stdio server; no model-supplied paths, shell, network, write, or host filesystem tools.",
        },
        "tool_delivery_canaries": [
            {
                "attempt_id": first_s["attempt_id"],
                "arm": "S",
                "minimum_source_tool_calls": 1,
                "minimum_ir_tool_calls": 0,
                "halt_remaining_tasks_on_failure": True,
            },
            {
                "attempt_id": first_h["attempt_id"],
                "arm": "H",
                "minimum_source_tool_calls": 1,
                "minimum_ir_tool_calls": 1,
                "halt_remaining_tasks_on_failure": True,
            },
        ],
        "arm_prompts": {
            "J": "judgment_prompt",
            "S": "source_prompt_v2",
            "H": "hybrid_prompt_v2",
        },
        "bindings": {
            "dataset_manifest": binding(REPO_ROOT / "datasets/manifest.json"),
            "selection": binding(EXP_DIR / "config/selection-v1.json"),
            "protocol": binding(EXP_DIR / "config/protocol-v1.json"),
            "judgment_locators": binding(EXP_DIR / "config/smoke-v2-judgment-locators.json"),
            "input_builder_v2": binding(EXP_DIR / "tools/prepare_inputs_v2.py"),
            "input_index": binding(EXP_DIR / "results/input-index-v2.json"),
            "source_snapshot": binding(EXP_DIR / "results/source-snapshot-v1.json"),
            "common_prompt": binding(EXP_DIR / "prompts/common-v1.md"),
            "judgment_prompt": binding(EXP_DIR / "prompts/judgment-v1.md"),
            "source_prompt_v2": binding(EXP_DIR / "prompts/source-discovery-v2.md"),
            "hybrid_prompt_v2": binding(EXP_DIR / "prompts/hybrid-query-v2.md"),
            "output_schema": binding(EXP_DIR / "schema/model-output-v1.schema.json"),
            "common": binding(EXP_DIR / "tools/common45.py"),
            "runner_v1_library": binding(EXP_DIR / "tools/run_model.py"),
            "runner_v2_library": binding(EXP_DIR / "tools/run_model_v2.py"),
            "runner_v2_1": binding(EXP_DIR / "tools/run_model_v2_1.py"),
            "codex_v2_1_launcher": binding(EXP_DIR / "tools/codex_v2_1_launcher.py"),
            "mcp_server": binding(EXP_DIR / "tools/mcp_server.py"),
            "query_tool": binding(EXP_DIR / "tools/query_ir.py"),
        },
        "execution_order": rows,
        "model_calls_before_freeze": 10,
    }
    write_json(OUTPUT, config, immutable=OUTPUT.exists())
    print(json.dumps({
        "status": config["status"],
        "tasks": len(rows),
        "canaries": config["tool_delivery_canaries"],
        "output": relative(OUTPUT),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
