#!/usr/bin/env python3
"""Freeze smoke v1.5 after the complete v1.4 development round."""

from __future__ import annotations

import argparse
import json

from common50 import EXP_DIR, load_json, relative, sha256_file, write_json


PARENT = EXP_DIR / "config/smoke-run-v1.4.json"
OUTPUT = EXP_DIR / "config/smoke-run-v1.5.json"
PROMPT = EXP_DIR / "prompts/taint-v2.5.md"
RUNNER = EXP_DIR / "tools/run_model_v1_5.py"
QUERY_TOOL = EXP_DIR / "tools/query_evidence_v1_3.py"
PARENT_RESULTS = EXP_DIR / "results/raw/smoke-v1.4"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    parent = load_json(PARENT)
    paths = sorted(PARENT_RESULTS.glob("*/metadata.json"))
    if len(paths) != 6:
        raise RuntimeError("v1.5 requires all six v1.4 development turns")
    metadata = [load_json(path) for path in paths]
    if any(not value.get("turn_started") or not value.get("turn_completed") for value in metadata):
        raise RuntimeError("v1.4 development set is incomplete")

    config = dict(parent)
    config["phase"] = "smoke-v1.5"
    config["requests_root"] = "experiments/50-taint-evidence-query-closure/requests/smoke-v1.5"
    config["results_root"] = "experiments/50-taint-evidence-query-closure/results/raw/smoke-v1.5"
    config["bindings"] = dict(parent["bindings"])
    config["bindings"]["taint_prompt"] = {"path": relative(PROMPT), "sha256": sha256_file(PROMPT)}
    config["bindings"]["query_tool_v1_3"] = {"path": relative(QUERY_TOOL), "sha256": sha256_file(QUERY_TOOL)}
    config["bindings"]["runner_v1_5"] = {"path": relative(RUNNER), "sha256": sha256_file(RUNNER)}
    config["citation_normalization_policy"] = {
        "scope": "optional source_refs arrays only",
        "raw_output_preserved": True,
        "all_refs_removed_is_failure": True,
        "required_call_path_and_guard_refs_remain_strict": True,
    }
    config["evidence_closure_delta"] = {
        "shared_state_writes": "cross-entry candidates list source-resolved common writes for order/snapshot review",
        "role_separation_witness": "role aliases cite source showing when owner and spender/operator can differ",
        "claim_boundary": "both are neutral review obligations and do not encode a case-specific policy verdict",
    }
    config["parent_smoke_v1_4"] = {
        "config": {"path": relative(PARENT), "sha256": sha256_file(PARENT)},
        "metadata_sha256": [sha256_file(path) for path in paths],
        "observed": {
            "valid_outputs": sum(value.get("status") == "ok" for value in metadata),
            "validation_failures": sum(value.get("status") != "ok" for value in metadata),
            "semantic_review": (
                "Ethena and Maia were stable; Malt found the cross-entry witness but did not inspect its common "
                "state writer; TraitForge saw the owner/spender alias but did not treat role separability as "
                "source evidence; Lybra's semantic answer was lost to one unsupported optional citation."
            ),
        },
    }
    config["execution_order"] = [
        {**row, "pipeline_id": row["pipeline_id"].replace("smoke-v1.4-", "smoke-v1.5-", 1)}
        for row in parent["execution_order"]
    ]
    write_json(OUTPUT, config, check=args.check)
    print(json.dumps({
        "path": relative(OUTPUT),
        "sha256": sha256_file(OUTPUT),
        "tasks": config["planned_taint_tasks"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
