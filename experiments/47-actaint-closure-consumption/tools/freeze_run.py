#!/usr/bin/env python3
"""Freeze the experiment 47 formal execution protocol before model calls."""

from __future__ import annotations

import json
from pathlib import Path

from common47 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json


OUTPUT = EXP_DIR / "config/run-v1.json"
INDEX = EXP_DIR / "results/input-index-v1.json"
OPAQUE = EXP_DIR / "config/opaque-map-v1.json"
P46_RUN = REPO_ROOT / "experiments/46-j-only-authorization-judgment/config/run-v1.json"


def binding(path: Path) -> dict[str, str]:
    return {"path": relative(path), "sha256": sha256_file(path)}


def main() -> int:
    index = load_json(INDEX)
    opaque = load_json(OPAQUE)
    by_parent_arm = {(row["parent_task_id"], row["arm"]): row for row in opaque["rows"]}
    parent_order = load_json(P46_RUN)["execution_order"]
    execution = []
    order = 0
    for relation_index, parent in enumerate(parent_order, start=1):
        arms = ("SOURCE", "CLOSURE") if relation_index % 2 else ("CLOSURE", "SOURCE")
        for arm in arms:
            order += 1
            row = by_parent_arm[(parent["task_id"], arm)]
            execution.append({
                "order": order,
                "pipeline_id": f"p{order:02d}-{arm.lower()}-{row['task_id'].split('-')[1]}",
                "task_id": row["task_id"],
                "parent_task_id": row["parent_task_id"],
                "arm": arm,
                "case_id": row["case_id"],
                "control_id": row.get("control_id"),
                "task_kind": row["task_kind"],
            })
    if len(execution) != 48 or len({row["task_id"] for row in execution}) != 48:
        raise RuntimeError("formal execution cardinality is invalid")
    bindings = {
        "dataset_manifest": binding(REPO_ROOT / "datasets/manifest.json"),
        "parent_selection": binding(REPO_ROOT / "experiments/46-j-only-authorization-judgment/config/selection-v1.json"),
        "parent_input_index": binding(REPO_ROOT / "experiments/46-j-only-authorization-judgment/results/input-index-v1.json"),
        "parent_source_snapshot": binding(REPO_ROOT / "experiments/46-j-only-authorization-judgment/results/source-snapshot-v1.json"),
        "parent_evidence_audit": binding(REPO_ROOT / "experiments/46-j-only-authorization-judgment/results/evidence-audit-v1.json"),
        "evaluation_oracle": binding(REPO_ROOT / "experiments/46-j-only-authorization-judgment/evaluation/oracle-v1.json"),
        "parent_adjudication": binding(REPO_ROOT / "experiments/46-j-only-authorization-judgment/evaluation/adjudication-v1.json"),
        "parent_run_order": binding(P46_RUN),
        "input_index": binding(INDEX),
        "input_audit": binding(EXP_DIR / "results/input-audit-v1.json"),
        "opaque_map": binding(OPAQUE),
        "common_prompt": binding(EXP_DIR / "prompts/common-v1.md"),
        "sink_prompt": binding(EXP_DIR / "prompts/sink-v1.md"),
        "taint_prompt": binding(EXP_DIR / "prompts/taint-v1.md"),
        "sink_schema": binding(EXP_DIR / "schema/sink-output-v1.schema.json"),
        "taint_schema": binding(EXP_DIR / "schema/taint-output-v1.schema.json"),
        "common": binding(EXP_DIR / "tools/common47.py"),
        "input_builder": binding(EXP_DIR / "tools/prepare_inputs.py"),
        "runner": binding(EXP_DIR / "tools/run_model.py"),
    }
    value = {
        "schema_version": "actaint-closure-run-v1",
        "status": "frozen_before_first_model_turn",
        "model": "gpt-6-luna",
        "reasoning_effort": "high",
        "model_context_window": 872000,
        "timeout_seconds": 3600,
        "concurrency": 1,
        "automatic_semantic_retries": 0,
        "transport_retry_policy": "One byte-identical retry only when metadata proves turn_started=false.",
        "allowed_tools": [],
        "relations": 24,
        "planned_pipelines": 48,
        "planned_sink_tasks": 48,
        "max_taint_tasks": 48,
        "max_cli_tasks": 192,
        "requests_root": "experiments/47-actaint-closure-consumption/requests/run-v1",
        "results_root": "experiments/47-actaint-closure-consumption/results/raw/run-v1",
        "execution_order": execution,
        "interface_canary_pipeline_id": execution[0]["pipeline_id"],
        "bindings": bindings,
        "claim_boundary": (
            "This one-pass focused-evidence experiment measures paired SOURCE versus CLOSURE consumption. "
            "It is not project-level autonomous discovery, pass@k, full-GT recall, or a cross-file evaluation."
        ),
    }
    write_json(OUTPUT, value, immutable=OUTPUT.exists())
    print(json.dumps({"pipelines": len(execution), "sha256": sha256_file(OUTPUT)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
