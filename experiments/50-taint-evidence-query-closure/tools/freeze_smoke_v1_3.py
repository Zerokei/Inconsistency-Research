#!/usr/bin/env python3
"""Freeze smoke v1.3 after the complete v1.2 development round."""

from __future__ import annotations

import argparse
import json

from common50 import EXP_DIR, load_json, relative, sha256_file, write_json


PARENT = EXP_DIR / "config/smoke-run-v1.2.json"
OUTPUT = EXP_DIR / "config/smoke-run-v1.3.json"
PROMPT = EXP_DIR / "prompts/taint-v2.3.md"
RUNNER = EXP_DIR / "tools/run_model_v1_3.py"
QUERY_TOOL = EXP_DIR / "tools/query_evidence_v1_1.py"
MCP_SERVER = EXP_DIR / "tools/mcp_server_v1_1.py"
LAUNCHER = EXP_DIR / "tools/codex_launcher_v1_1.py"
PARENT_RESULTS = EXP_DIR / "results/raw/smoke-v1.2"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    parent = load_json(PARENT)
    paths = sorted(PARENT_RESULTS.glob("*/metadata.json"))
    if len(paths) != 6:
        raise RuntimeError("v1.3 requires all six completed v1.2 development turns")
    metadata = [load_json(path) for path in paths]
    if any(not value.get("turn_started") or not value.get("turn_completed") for value in metadata):
        raise RuntimeError("v1.2 development set is incomplete")

    config = dict(parent)
    config["phase"] = "smoke-v1.3"
    config["requests_root"] = "experiments/50-taint-evidence-query-closure/requests/smoke-v1.3"
    config["results_root"] = "experiments/50-taint-evidence-query-closure/results/raw/smoke-v1.3"
    config["allowed_tools"] = sorted([*parent["allowed_tools"], "audit_principal_bindings"])
    config["bindings"] = dict(parent["bindings"])
    config["bindings"]["taint_prompt"] = {"path": relative(PROMPT), "sha256": sha256_file(PROMPT)}
    config["bindings"]["query_tool_v1_1"] = {"path": relative(QUERY_TOOL), "sha256": sha256_file(QUERY_TOOL)}
    config["bindings"]["mcp_server_v1_1"] = {"path": relative(MCP_SERVER), "sha256": sha256_file(MCP_SERVER)}
    config["bindings"]["launcher_v1_1"] = {"path": relative(LAUNCHER), "sha256": sha256_file(LAUNCHER)}
    config["bindings"]["runner_v1_3"] = {"path": relative(RUNNER), "sha256": sha256_file(RUNNER)}
    config["parent_smoke_v1_2"] = {
        "config": {"path": relative(PARENT), "sha256": sha256_file(PARENT)},
        "metadata_sha256": [sha256_file(path) for path in paths],
        "observed": {
            "valid_outputs": sum(value.get("status") == "ok" for value in metadata),
            "validation_failures": sum(value.get("status") != "ok" for value in metadata),
            "semantic_review": "Malt and TraitForge did not systematically compare guard/storage-key principals with affected subjects; one material unresolved obligation lacked a query binding",
        },
    }
    config["execution_order"] = [
        {**row, "pipeline_id": row["pipeline_id"].replace("smoke-v1.2-", "smoke-v1.3-", 1)}
        for row in parent["execution_order"]
    ]
    write_json(OUTPUT, config, check=args.check)
    print(json.dumps({"path": relative(OUTPUT), "sha256": sha256_file(OUTPUT), "tasks": config["planned_taint_tasks"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
