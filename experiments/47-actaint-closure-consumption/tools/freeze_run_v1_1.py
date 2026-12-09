#!/usr/bin/env python3
"""Freeze v1.1 after losslessly recovering the completed v1 canary."""

from __future__ import annotations

import json
from pathlib import Path

from common47 import EXP_DIR, load_json, relative, sha256_file, write_json


PARENT = EXP_DIR / "config/run-v1.json"
RECOVERY = EXP_DIR / "results/run-v1-canary-recovery.json"
OUTPUT = EXP_DIR / "config/run-v1.1.json"


def binding(path: Path) -> dict[str, str]:
    return {"path": relative(path), "sha256": sha256_file(path)}


def main() -> int:
    parent = load_json(PARENT)
    recovery = load_json(RECOVERY)
    completed = recovery["pipeline_id"]
    if recovery["status"] != "recovered_without_model_rerun" or completed != parent["execution_order"][0]["pipeline_id"]:
        raise RuntimeError("canary recovery is invalid")
    remaining = [row for row in parent["execution_order"] if row["pipeline_id"] != completed]
    if len(remaining) != 47:
        raise RuntimeError("run-v1.1 must contain exactly 47 pipelines")
    value = {
        **parent,
        "schema_version": "actaint-closure-run-v1.1",
        "status": "frozen_before_first_v1_1_model_turn",
        "planned_pipelines": 47,
        "planned_sink_tasks": 47,
        "max_taint_tasks": 47,
        "max_cli_tasks": 188,
        "requests_root": "experiments/47-actaint-closure-consumption/requests/run-v1.1",
        "results_root": "experiments/47-actaint-closure-consumption/results/raw/run-v1.1",
        "execution_order": remaining,
        "interface_canary_pipeline_id": remaining[0]["pipeline_id"],
        "parent_run": binding(PARENT),
        "recovered_completed_pipeline": binding(RECOVERY),
        "bindings": {
            **parent["bindings"],
            "runner_v1_1": binding(EXP_DIR / "tools/run_model_v1_1.py"),
            "canary_recovery": binding(RECOVERY),
        },
        "operational_note": (
            "The first pipeline's Sink and Taint turns completed. v1 incorrectly imposed a non-positive "
            "finding-cardinality rule absent from the frozen JSON Schema. The complete response was recovered "
            "without resampling. v1.1 changes only that local validator and runs the remaining 47 pipelines."
        ),
    }
    write_json(OUTPUT, value, immutable=OUTPUT.exists())
    print(json.dumps({"remaining_pipelines": len(remaining), "sha256": sha256_file(OUTPUT)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
