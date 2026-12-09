#!/usr/bin/env python3
"""Freeze smoke v1.1 after the strict-schema compatibility failure in v1."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from common50 import EXP_DIR, load_json, relative, sha256_file, write_json


PARENT = EXP_DIR / "config/smoke-run-v1.json"
OUTPUT = EXP_DIR / "config/smoke-run-v1.1.json"
SCHEMA = EXP_DIR / "schema/taint-output-v2.1.schema.json"
RUNNER = EXP_DIR / "tools/run_model_v1_1.py"
FAILED_ROOT = EXP_DIR / "results/raw/smoke-v1"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    parent = load_json(PARENT)
    failed = sorted(FAILED_ROOT.glob("*/metadata.json"))
    if len(failed) != 6:
        raise RuntimeError("v1.1 requires all six frozen v1 schema failures")
    metadata = [load_json(path) for path in failed]
    if any(value.get("status") != "failed" or value.get("tool_audit_count", 0) != 0 for value in metadata):
        raise RuntimeError("v1 failure shape changed")
    config = dict(parent)
    config["phase"] = "smoke-v1.1"
    config["requests_root"] = "experiments/50-taint-evidence-query-closure/requests/smoke-v1.1"
    config["results_root"] = "experiments/50-taint-evidence-query-closure/results/raw/smoke-v1.1"
    config["bindings"] = dict(parent["bindings"])
    config["bindings"]["output_schema"] = {"path": relative(SCHEMA), "sha256": sha256_file(SCHEMA)}
    config["bindings"]["runner_v1_1"] = {"path": relative(RUNNER), "sha256": sha256_file(RUNNER)}
    config["parent_failed_smoke"] = {
        "config": {"path": relative(PARENT), "sha256": sha256_file(PARENT)},
        "metadata_sha256": [sha256_file(path) for path in failed],
        "failure": "strict response schema rejected uniqueItems before inference or tool use",
    }
    config["execution_order"] = [
        {**row, "pipeline_id": row["pipeline_id"].replace("smoke-v1-", "smoke-v1.1-", 1)}
        for row in parent["execution_order"]
    ]
    write_json(OUTPUT, config, check=args.check)
    print(json.dumps({"path": relative(OUTPUT), "sha256": sha256_file(OUTPUT), "tasks": config["planned_taint_tasks"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

