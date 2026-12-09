#!/usr/bin/env python3
"""Freeze experiment 48 execution before the first model turn."""

from __future__ import annotations

import json
from pathlib import Path

from common48 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json


OUTPUT = EXP_DIR / "config/run-v1.json"
FOCUS_SPEC = EXP_DIR / "config/focus-spec-v1.json"
INDEX = EXP_DIR / "results/input-index-v1.json"
AUDIT = EXP_DIR / "results/input-audit-v1.json"
OPAQUE = EXP_DIR / "config/opaque-map-v1.json"
P46 = REPO_ROOT / "experiments/46-j-only-authorization-judgment"
P47 = REPO_ROOT / "experiments/47-actaint-closure-consumption"


def binding(path: Path) -> dict[str, str]:
    return {"path": relative(path), "sha256": sha256_file(path)}


def main() -> int:
    focus = load_json(FOCUS_SPEC)
    opaque = load_json(OPAQUE)
    by_parent = {row["parent_task_id"]: row for row in opaque["rows"]}
    findings = [item for item in focus["tasks"] if item["task_kind"] == "finding"]
    controls = [item for item in focus["tasks"] if item["task_kind"] == "legal_control"]
    ordered = []
    for index in range(max(len(findings), len(controls))):
        if index < len(findings):
            ordered.append(findings[index])
        if index < len(controls):
            ordered.append(controls[index])
    execution = []
    for order, item in enumerate(ordered, start=1):
        row = by_parent[item["parent_task_id"]]
        digest = row["task_id"].split("-")[1]
        execution.append({
            "order": order,
            "pipeline_id": f"p{order:02d}-focus-{digest}",
            "task_id": row["task_id"],
            "parent_task_id": row["parent_task_id"],
            "arm": "FOCUS",
            "case_id": row["case_id"],
            "control_id": row.get("control_id"),
            "task_kind": row["task_kind"],
            "evidence_class": row["evidence_class"],
        })
    if len(execution) != 24 or len({row["task_id"] for row in execution}) != 24:
        raise RuntimeError("formal execution cardinality is invalid")
    bindings = {
        "dataset_manifest": binding(REPO_ROOT / "datasets/manifest.json"),
        "focus_spec": binding(FOCUS_SPEC),
        "parent_input_index": binding(P46 / "results/input-index-v1.json"),
        "parent_source_snapshot": binding(P46 / "results/source-snapshot-v1.json"),
        "parent_evidence_audit": binding(P46 / "results/evidence-audit-v1.json"),
        "evaluation_oracle": binding(P46 / "evaluation/oracle-v1.json"),
        "parent_adjudication": binding(P46 / "evaluation/adjudication-v1.json"),
        "parent_experiment47_report": binding(P47 / "REPORT.md"),
        "input_index": binding(INDEX),
        "input_audit": binding(AUDIT),
        "opaque_map": binding(OPAQUE),
        "common_prompt": binding(P47 / "prompts/common-v1.md"),
        "sink_prompt": binding(P47 / "prompts/sink-v1.md"),
        "taint_prompt": binding(P47 / "prompts/taint-v1.md"),
        "sink_schema": binding(P47 / "schema/sink-output-v1.schema.json"),
        "taint_schema": binding(P47 / "schema/taint-output-v1.schema.json"),
        "base_common": binding(P47 / "tools/common47.py"),
        "base_runner": binding(P47 / "tools/run_model.py"),
        "common": binding(EXP_DIR / "tools/common48.py"),
        "input_builder": binding(EXP_DIR / "tools/prepare_inputs.py"),
        "runner": binding(EXP_DIR / "tools/run_model.py"),
    }
    value = {
        "schema_version": "oracle-focused-run-v1",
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
        "planned_pipelines": 24,
        "planned_sink_tasks": 24,
        "max_taint_tasks": 24,
        "max_cli_tasks": 96,
        "requests_root": "experiments/48-oracle-focused-two-stage/requests/run-v1",
        "results_root": "experiments/48-oracle-focused-two-stage/results/raw/run-v1",
        "execution_order": execution,
        "interface_canary_pipeline_id": execution[0]["pipeline_id"],
        "bindings": bindings,
        "claim_boundary": (
            "This one-pass experiment measures the Sink-to-Taint architecture under evaluator-selected, "
            "single-relation focus. It is an ideal task-organizer upper bound, not automatic subgraph recall, "
            "project-level discovery, pass@k, or a clean-label benchmark."
        ),
    }
    write_json(OUTPUT, value, immutable=OUTPUT.exists())
    print(json.dumps({"pipelines": len(execution), "sha256": sha256_file(OUTPUT)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
