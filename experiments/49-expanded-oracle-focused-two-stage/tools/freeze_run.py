#!/usr/bin/env python3
"""Freeze experiment 49 execution before the first model turn."""

from __future__ import annotations

import json
from pathlib import Path

from common49 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json


OUTPUT = EXP_DIR / "config/run-v1.json"
FOCUS_PLAN = EXP_DIR / "config/focus-plan-v1.json"
FOCUS_SPEC = EXP_DIR / "config/focus-spec-v1.json"
IR_INDEX = EXP_DIR / "results/ir-index-v1.json"
CANDIDATES = EXP_DIR / "results/focus-candidates-v1.json"
INPUT_INDEX = EXP_DIR / "results/input-index-v1.json"
INPUT_AUDIT = EXP_DIR / "results/input-audit-v1.json"
OPAQUE = EXP_DIR / "config/opaque-map-v1.json"
P42 = REPO_ROOT / "experiments/42-authorization-ir-v2-check-semantics"
P47 = REPO_ROOT / "experiments/47-actaint-closure-consumption"
P48 = REPO_ROOT / "experiments/48-oracle-focused-two-stage"


def binding(path: Path) -> dict[str, str]:
    return {"path": relative(path), "sha256": sha256_file(path)}


def main() -> int:
    focus = load_json(FOCUS_SPEC)
    opaque = load_json(OPAQUE)
    by_key = {
        (row["case_id"], row["relation_kind"], row["relation_id"]): row
        for row in opaque["rows"]
    }
    findings = [row for row in focus["tasks"] if row["relation_kind"] == "finding"]
    controls = [row for row in focus["tasks"] if row["relation_kind"] == "legal_control"]
    ordered = []
    for index in range(max(len(findings), len(controls))):
        if index < len(findings):
            ordered.append(findings[index])
        if index < len(controls):
            ordered.append(controls[index])
    execution = []
    for order, item in enumerate(ordered, start=1):
        key = (item["case_id"], item["relation_kind"], item["relation_id"])
        row = by_key[key]
        digest = row["task_id"].split("-")[1]
        execution.append({
            "order": order,
            "pipeline_id": f"p{order:02d}-focus-{digest}",
            "task_id": row["task_id"],
            "parent_task_id": f"{item['project_task_id']}:{item['relation_id']}",
            "arm": "FOCUS",
            "case_id": row["case_id"],
            "control_id": row["relation_id"] if row["relation_kind"] == "legal_control" else None,
            "task_kind": row["relation_kind"],
            "evidence_class": row["evidence_class"],
        })
    if len(execution) != 28 or len({row["task_id"] for row in execution}) != 28:
        raise RuntimeError("formal execution cardinality is invalid")
    bindings = {
        "dataset_manifest": binding(REPO_ROOT / "datasets/manifest.json"),
        "parent_selection": binding(P42 / "config/selection-v4.json"),
        "evaluation_oracle": binding(P42 / "evaluation/oracle-v4.json"),
        "parent_input_index": binding(P42 / "results/input-index-v2-r4.json"),
        "ir_index": binding(IR_INDEX),
        "focus_candidates": binding(CANDIDATES),
        "focus_plan": binding(FOCUS_PLAN),
        "focus_spec": binding(FOCUS_SPEC),
        "input_index": binding(INPUT_INDEX),
        "input_audit": binding(INPUT_AUDIT),
        "opaque_map": binding(OPAQUE),
        "experiment48_report": binding(P48 / "REPORT.md"),
        "experiment48_adjudication": binding(P48 / "evaluation/adjudication-v1.json"),
        "common_prompt": binding(P47 / "prompts/common-v1.md"),
        "sink_prompt": binding(P47 / "prompts/sink-v1.md"),
        "taint_prompt": binding(P47 / "prompts/taint-v1.md"),
        "sink_schema": binding(P47 / "schema/sink-output-v1.schema.json"),
        "taint_schema": binding(P47 / "schema/taint-output-v1.schema.json"),
        "base_common": binding(P47 / "tools/common47.py"),
        "base_runner": binding(P47 / "tools/run_model.py"),
        "common": binding(EXP_DIR / "tools/common49.py"),
        "ir_builder": binding(EXP_DIR / "tools/build_ir.py"),
        "candidate_auditor": binding(EXP_DIR / "tools/audit_focus_candidates.py"),
        "focus_builder": binding(EXP_DIR / "tools/build_focus_spec.py"),
        "input_builder": binding(EXP_DIR / "tools/prepare_inputs.py"),
        "runner": binding(EXP_DIR / "tools/run_model.py"),
    }
    value = {
        "schema_version": "expanded-oracle-focused-run-v1",
        "status": "frozen_before_first_model_turn",
        "model": "gpt-6-luna",
        "reasoning_effort": "high",
        "model_context_window": 872000,
        "timeout_seconds": 3600,
        "concurrency": 1,
        "automatic_semantic_retries": 0,
        "transport_retry_policy": "One byte-identical retry only when metadata proves turn_started=false.",
        "allowed_tools": [],
        "relations": 28,
        "planned_pipelines": 28,
        "planned_sink_tasks": 28,
        "max_taint_tasks": 28,
        "max_cli_tasks": 112,
        "requests_root": "experiments/49-expanded-oracle-focused-two-stage/requests/run-v1",
        "results_root": "experiments/49-expanded-oracle-focused-two-stage/results/raw/run-v1",
        "execution_order": execution,
        "interface_canary_pipeline_id": execution[0]["pipeline_id"],
        "acceptance_thresholds": {
            "new_finding_sink_target_covered_min": 17,
            "new_finding_strict_tp_min": 10,
            "new_control_fp_max": 2,
            "aggregate_32_finding_strict_tp_min": 19,
            "zero_model_integrity_audit": "pass",
        },
        "bindings": bindings,
        "claim_boundary": (
            "This one-pass expansion measures the same frozen Sink-to-Taint architecture under evaluator-selected, "
            "single-relation focus. It is an ideal task-organizer upper bound, not automatic subgraph recall, "
            "project-level discovery, pass@k, or a clean-label benchmark."
        ),
    }
    write_json(OUTPUT, value, immutable=OUTPUT.exists())
    print(json.dumps({"pipelines": len(execution), "sha256": sha256_file(OUTPUT)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
