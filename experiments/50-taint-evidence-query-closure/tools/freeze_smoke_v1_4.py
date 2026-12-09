#!/usr/bin/env python3
"""Freeze smoke v1.4 after reviewing the complete v1.3 development round."""

from __future__ import annotations

import argparse
import json

from common50 import EXP_DIR, load_json, relative, sha256_file, write_json


PARENT = EXP_DIR / "config/smoke-run-v1.3.json"
OUTPUT = EXP_DIR / "config/smoke-run-v1.4.json"
PROMPT = EXP_DIR / "prompts/taint-v2.4.md"
RUNNER = EXP_DIR / "tools/run_model_v1_4.py"
QUERY_TOOL = EXP_DIR / "tools/query_evidence_v1_2.py"
PARENT_RESULTS = EXP_DIR / "results/raw/smoke-v1.3"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    parent = load_json(PARENT)
    paths = sorted(PARENT_RESULTS.glob("*/metadata.json"))
    if len(paths) != 6:
        raise RuntimeError("v1.4 requires all six completed v1.3 development turns")
    metadata = [load_json(path) for path in paths]
    if any(not value.get("turn_started") or not value.get("turn_completed") for value in metadata):
        raise RuntimeError("v1.3 development set is incomplete")

    config = dict(parent)
    config["phase"] = "smoke-v1.4"
    config["requests_root"] = "experiments/50-taint-evidence-query-closure/requests/smoke-v1.4"
    config["results_root"] = "experiments/50-taint-evidence-query-closure/results/raw/smoke-v1.4"
    config["bindings"] = dict(parent["bindings"])
    config["bindings"]["taint_prompt"] = {"path": relative(PROMPT), "sha256": sha256_file(PROMPT)}
    config["bindings"]["query_tool_v1_2"] = {"path": relative(QUERY_TOOL), "sha256": sha256_file(QUERY_TOOL)}
    config["bindings"]["runner_v1_4"] = {"path": relative(RUNNER), "sha256": sha256_file(RUNNER)}
    config["recoverable_tool_error_policy"] = {
        "maximum_per_turn": 2,
        "scope": "model argument or bounded-result errors only; errors remain audited and cannot be cited",
    }
    config["citation_policy"] = "A cited interval may bridge only registered-source blank lines between supplied windows."
    config["parent_smoke_v1_3"] = {
        "config": {"path": relative(PARENT), "sha256": sha256_file(PARENT)},
        "metadata_sha256": [sha256_file(path) for path in paths],
        "observed": {
            "valid_outputs": sum(value.get("status") == "ok" for value in metadata),
            "validation_failures": sum(value.get("status") != "ok" for value in metadata),
            "semantic_review": "TraitForge recovered the target role-binding mechanism; Malt still lacked cross-entry symbolic sequence composition; one malformed query and one blank-gap citation invalidated otherwise complete outputs",
        },
    }
    config["execution_order"] = [
        {**row, "pipeline_id": row["pipeline_id"].replace("smoke-v1.3-", "smoke-v1.4-", 1)}
        for row in parent["execution_order"]
    ]
    write_json(OUTPUT, config, check=args.check)
    print(json.dumps({"path": relative(OUTPUT), "sha256": sha256_file(OUTPUT), "tasks": config["planned_taint_tasks"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
