#!/usr/bin/env python3
"""Freeze the two Taint turns skipped by the citation-range runner failure."""

from __future__ import annotations

import json

from common47 import EXP_DIR, load_json, relative, sha256_file, write_json


PARENT = EXP_DIR / "config/run-v1.1.json"
RECOVERY = EXP_DIR / "results/citation-recovery-v1.json"
OUTPUT = EXP_DIR / "config/run-v1.2.json"
PIPELINES = {
    "p35-closure-203ee8a2a7ba2c49",
    "p40-source-d76379f747cddaa8",
}


def binding(path):
    return {"path": relative(path), "sha256": sha256_file(path)}


def main() -> int:
    parent = load_json(PARENT)
    recovery = load_json(RECOVERY)
    if recovery.get("status") != "complete":
        raise RuntimeError("citation recovery is incomplete")
    recovered_sinks = {
        row["pipeline_id"]: row
        for row in recovery["records"]
        if row["stage"] == "sink"
    }
    if set(recovered_sinks) != PIPELINES:
        raise RuntimeError("unexpected recovered sink set")
    order = [row for row in parent["execution_order"] if row["pipeline_id"] in PIPELINES]
    if len(order) != 2:
        raise RuntimeError("missing recovery pipeline")
    bindings = {
        key: value
        for key, value in parent["bindings"].items()
        if key in {"common_prompt", "taint_prompt", "taint_schema", "input_index", "dataset_manifest", "evaluation_oracle"}
    }
    bindings.update({
        "parent_run": binding(PARENT),
        "citation_recovery": binding(RECOVERY),
        "base_runner": binding(EXP_DIR / "tools/run_model.py"),
        "validator_v1_1": binding(EXP_DIR / "tools/run_model_v1_1.py"),
        "runner_v1_2": binding(EXP_DIR / "tools/run_model_v1_2.py"),
    })
    config = {
        "schema_version": "actaint-closure-run-v1.2",
        "status": "frozen_before_first_v1_2_model_turn",
        "purpose": "Run only the two originally planned Taint turns whose completed Sink outputs were rejected by an over-strict local citation-range check.",
        "model": "gpt-6-luna",
        "reasoning_effort": "high",
        "model_context_window": parent["model_context_window"],
        "concurrency": 1,
        "automatic_semantic_retries": 0,
        "transport_retry_policy": "No retry in this recovery run.",
        "allowed_tools": [],
        "timeout_seconds": parent["timeout_seconds"],
        "planned_pipelines": 2,
        "planned_sink_tasks": 0,
        "planned_taint_tasks": 2,
        "max_cli_tasks": 2,
        "execution_order": order,
        "recovered_sinks": {
            pipeline_id: recovered_sinks[pipeline_id]["recovered_parsed"]
            for pipeline_id in sorted(PIPELINES)
        },
        "requests_root": "experiments/47-actaint-closure-consumption/requests/run-v1.2",
        "results_root": "experiments/47-actaint-closure-consumption/results/raw/run-v1.2",
        "bindings": bindings,
    }
    write_json(OUTPUT, config, immutable=OUTPUT.exists())
    print(json.dumps({
        "config": relative(OUTPUT),
        "sha256": sha256_file(OUTPUT),
        "pipelines": [row["pipeline_id"] for row in order],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
