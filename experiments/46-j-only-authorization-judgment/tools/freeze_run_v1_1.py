#!/usr/bin/env python3
"""Freeze run-v1.1 for the 22 tasks not started by the halted v1 queue."""

from __future__ import annotations

import json
from pathlib import Path

from common46 import EXP_DIR, load_json, relative, sha256_file, write_json


PARENT = EXP_DIR / "config/run-v1.json"
RECOVERY = EXP_DIR / "results/run-v1-recovery.json"
OUTPUT = EXP_DIR / "config/run-v1.1.json"


def binding(path: Path) -> dict[str, str]:
    return {"path": relative(path), "sha256": sha256_file(path)}


def main() -> int:
    parent = load_json(PARENT)
    recovery = load_json(RECOVERY)
    completed = {row["logical_attempt_id"] for row in recovery["rows"]}
    if recovery["summary"]["schema_valid_outputs"] != 2 or len(completed) != 2:
        raise RuntimeError("run-v1 recovery is incomplete")
    remaining = [row for row in parent["execution_order"] if row["attempt_id"] not in completed]
    if len(remaining) != 22:
        raise RuntimeError("run-v1.1 must contain exactly 22 remaining tasks")
    config = {
        **parent,
        "schema_version": "j-only-run-v1.1",
        "status": "frozen_before_first_model_turn",
        "planned_main_tasks": 22,
        "max_cli_tasks": 44,
        "requests_root": "experiments/46-j-only-authorization-judgment/requests/run-v1.1",
        "results_root": "experiments/46-j-only-authorization-judgment/results/raw/run-v1.1",
        "execution_order": remaining,
        "parent_run": binding(PARENT),
        "recovered_completed_turns": binding(RECOVERY),
        "allowed_nonfatal_item_diagnostics": [
            "Under-development features enabled: skip_host_skill_discovery.",
            "Code Mode is unavailable because code-mode host is disabled.",
            "Exceeded skills context budget."
        ],
        "bindings": {
            **parent["bindings"],
            "runner_v1_1": binding(EXP_DIR / "tools/run_model_v1_1.py"),
        },
        "interface_canary_attempt_id": remaining[0]["attempt_id"],
        "claim_boundary": "v1.1 runs only the 22 tasks not started by run-v1. The two completed v1 event streams are recovered without resampling.",
    }
    write_json(OUTPUT, config, immutable=OUTPUT.exists())
    print(json.dumps({"remaining_tasks": len(remaining), "sha256": sha256_file(OUTPUT)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

