#!/usr/bin/env python3
"""Freeze smoke v1.2 after reviewing the completed v1.1 development turns."""

from __future__ import annotations

import argparse
import json

from common50 import EXP_DIR, load_json, relative, sha256_file, write_json


PARENT = EXP_DIR / "config/smoke-run-v1.1.json"
OUTPUT = EXP_DIR / "config/smoke-run-v1.2.json"
SCHEMA = EXP_DIR / "schema/taint-output-v2.2.schema.json"
PROMPT = EXP_DIR / "prompts/taint-v2.2.md"
RUNNER = EXP_DIR / "tools/run_model_v1_2.py"
PARENT_RESULTS = EXP_DIR / "results/raw/smoke-v1.1"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    parent = load_json(PARENT)
    paths = sorted(PARENT_RESULTS.glob("*/metadata.json"))
    if len(paths) != 6:
        raise RuntimeError("v1.2 requires all six completed v1.1 development turns")
    metadata = [load_json(path) for path in paths]
    if any(not value.get("turn_started") or not value.get("turn_completed") for value in metadata):
        raise RuntimeError("v1.1 development set is incomplete")

    config = dict(parent)
    config["phase"] = "smoke-v1.2"
    config["requests_root"] = "experiments/50-taint-evidence-query-closure/requests/smoke-v1.2"
    config["results_root"] = "experiments/50-taint-evidence-query-closure/results/raw/smoke-v1.2"
    config["bindings"] = dict(parent["bindings"])
    config["bindings"]["output_schema"] = {"path": relative(SCHEMA), "sha256": sha256_file(SCHEMA)}
    config["bindings"]["taint_prompt"] = {"path": relative(PROMPT), "sha256": sha256_file(PROMPT)}
    config["bindings"]["runner_v1_2"] = {"path": relative(RUNNER), "sha256": sha256_file(RUNNER)}
    config["parent_smoke_v1_1"] = {
        "config": {"path": relative(PARENT), "sha256": sha256_file(PARENT)},
        "metadata_sha256": [sha256_file(path) for path in paths],
        "observed": {
            "valid_outputs": sum(value.get("status") == "ok" for value in metadata),
            "validation_failures": sum(value.get("status") != "ok" for value in metadata),
            "diagnosis": "candidate ledger and confirmed findings were conflated; violation direction was ambiguous; supplied source windows required interval-union validation",
        },
    }
    config["execution_order"] = [
        {**row, "pipeline_id": row["pipeline_id"].replace("smoke-v1.1-", "smoke-v1.2-", 1)}
        for row in parent["execution_order"]
    ]
    write_json(OUTPUT, config, check=args.check)
    print(json.dumps({"path": relative(OUTPUT), "sha256": sha256_file(OUTPUT), "tasks": config["planned_taint_tasks"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
