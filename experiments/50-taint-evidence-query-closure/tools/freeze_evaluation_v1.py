#!/usr/bin/env python3
"""Freeze the formal 27-pipeline / 26-Taint evaluation after smoke v1.5."""

from __future__ import annotations

import argparse
import json

from common50 import EXP_DIR, load_json, relative, sha256_file, write_json


PARENT = EXP_DIR / "config/smoke-run-v1.5.json"
OUTPUT = EXP_DIR / "config/run-v1.json"
INPUT_INDEX = EXP_DIR / "results/input-index-v1.json"
SMOKE_RESULTS = EXP_DIR / "results/raw/smoke-v1.5"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    parent = load_json(PARENT)
    index = load_json(INPUT_INDEX)
    paths = sorted(SMOKE_RESULTS.glob("*/metadata.json"))
    if len(paths) != 6:
        raise RuntimeError("formal freeze requires six smoke-v1.5 attempts")
    metadata = [load_json(path) for path in paths]
    if any(
        value.get("status") != "ok"
        or not value.get("turn_started")
        or not value.get("turn_completed")
        for value in metadata
    ):
        raise RuntimeError("formal freeze requires six valid completed smoke-v1.5 turns")
    tasks = index["tasks"]
    if len(tasks) != 27 or sum(value["run_taint"] for value in tasks) != 26:
        raise RuntimeError("formal cohort must remain 27 pipelines / 26 Taint tasks")

    execution = [
        {
            "order": order,
            "pipeline_id": f"run-v1-p{order:02d}-{row['task_id'].split('-', 1)[1]}",
            "task_id": row["task_id"],
            "run_taint": row["run_taint"],
        }
        for order, row in enumerate(tasks, start=1)
    ]
    config = dict(parent)
    config["phase"] = "evaluation-v1"
    config["planned_pipelines"] = len(execution)
    config["planned_taint_tasks"] = sum(value["run_taint"] for value in execution)
    config["max_cli_tasks"] = 2 * config["planned_taint_tasks"]
    config["requests_root"] = "experiments/50-taint-evidence-query-closure/requests/run-v1"
    config["results_root"] = "experiments/50-taint-evidence-query-closure/results/raw/run-v1"
    config["execution_order"] = execution
    config["prior_smoke_v1_5"] = {
        "config": {"path": relative(PARENT), "sha256": sha256_file(PARENT)},
        "result_root": relative(SMOKE_RESULTS),
        "metadata_sha256": [sha256_file(path) for path in paths],
        "observed": {
            "valid_outputs": 6,
            "tool_errors": sum(value.get("tool_error_count", 0) for value in metadata),
            "recoverable_tool_errors": sum(value.get("recoverable_tool_error_count", 0) for value in metadata),
            "citation_normalizations": sum(value.get("citation_normalization_count", 0) for value in metadata),
            "mechanisms_supported": sum(value.get("mechanism_verdict") == "supported" for value in metadata),
            "known_development_miss": (
                "Malt sequence feasibility and shared writes were recovered, but the model classified the "
                "non-commutative accounting consequence as outside authorization and refuted the candidate."
            ),
        },
    }
    config["evaluation_protocol"] = {
        "model_input_blinding": "opaque task packets, frozen Sink outputs, registered buggy source and neutral IR only",
        "development_tasks": sum(value["split"] == "development" for value in tasks),
        "held_out_tasks": sum(value["split"] == "evaluation" for value in tasks),
        "sink_filtered_pipelines": sum(not value["run_taint"] for value in tasks),
        "counting_unit": "fixed task identity; no resampling of a started turn",
    }
    write_json(OUTPUT, config, check=args.check)
    print(json.dumps({
        "path": relative(OUTPUT),
        "sha256": sha256_file(OUTPUT),
        "pipelines": config["planned_pipelines"],
        "taint_tasks": config["planned_taint_tasks"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
