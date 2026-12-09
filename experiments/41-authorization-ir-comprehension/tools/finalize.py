#!/usr/bin/env python3
"""Materialize the final experiment 41 manifest from frozen artifacts."""

from __future__ import annotations

from pathlib import Path

from common41 import EXP_DIR, REPO_ROOT, directory_digest, load_json, relative, sha256_file, write_json


OUTPUT = EXP_DIR / "manifest.json"


def file_binding(path: Path) -> dict[str, object]:
    return {"path": relative(path), "sha256": sha256_file(path)}


def directory_binding(path: Path) -> dict[str, object]:
    digest, file_count = directory_digest(path)
    return {"path": relative(path), "sha256": digest, "file_count": file_count, "kind": "directory"}


def main() -> int:
    summary_path = EXP_DIR / "results/summary-v1.json"
    summary = load_json(summary_path)
    if summary["status"] != "complete" or summary["model_run"]["completed_main_tasks"] != 4:
        raise RuntimeError("experiment summary is not complete")
    manifest = {
        "schema_version": "experiment-manifest-v1",
        "experiment_id": "41-authorization-ir-comprehension",
        "status": "complete",
        "question": "Can a deterministic authorization-oriented intermediate representation reduce Luna High input cost while preserving or improving program comprehension relative to the same registered Solidity source scope?",
        "model": "gpt-6-luna",
        "reasoning_effort": "high",
        "main_model_calls": 4,
        "semantic_retries": 0,
        "bindings": {
            "dataset_manifest": {**file_binding(REPO_ROOT / "datasets/manifest.json"), "registry_version": 203},
            "selection": file_binding(EXP_DIR / "config/selection-v1.json"),
            "run_config": file_binding(EXP_DIR / "config/run-v1.json"),
            "input_index": file_binding(EXP_DIR / "results/input-index-v1.json"),
            "common": file_binding(EXP_DIR / "tools/common41.py"),
            "builder": file_binding(EXP_DIR / "tools/build_inputs.py"),
            "freezer": file_binding(EXP_DIR / "tools/freeze.py"),
            "runner": file_binding(EXP_DIR / "tools/run_model.py"),
            "evaluator": file_binding(EXP_DIR / "tools/evaluate.py"),
            "finalizer": file_binding(EXP_DIR / "tools/finalize.py"),
            "prompt": file_binding(EXP_DIR / "prompts/comprehension-v1.md"),
            "ir_schema": file_binding(EXP_DIR / "schema/ir-v1.schema.json"),
            "response_schema": file_binding(EXP_DIR / "schema/model-output-v1.schema.json"),
            "oracle": file_binding(EXP_DIR / "evaluation/oracle-v1.json"),
            "adjudication": file_binding(EXP_DIR / "evaluation/adjudication-v1.json"),
            "representation_audit": file_binding(EXP_DIR / "evaluation/representation-audit-v1.json"),
            "summary": file_binding(summary_path),
            "requests": directory_binding(EXP_DIR / "requests/luna-v1"),
            "raw_results": directory_binding(EXP_DIR / "results/raw"),
            "readme": file_binding(EXP_DIR / "README.md"),
            "design": file_binding(EXP_DIR / "DESIGN.md"),
            "report": file_binding(EXP_DIR / "REPORT.md"),
            "continue": file_binding(EXP_DIR / "CONTINUE.md"),
            "ir_fidelity_tests": file_binding(EXP_DIR / "tests/test_ir_fidelity.py"),
            "run_protocol_tests": file_binding(EXP_DIR / "tests/test_run_protocol.py"),
        },
        "result": {
            "projects": 2,
            "comparison_cells": 4,
            "completed_main_tasks": summary["model_run"]["completed_main_tasks"],
            "failed_or_unknown": summary["model_run"]["failed_or_unknown"],
            "tool_events": summary["model_run"]["tool_events"],
            "nonfatal_framework_diagnostics": summary["model_run"]["nonfatal_framework_diagnostics"],
            "source_input_tokens": summary["arm_totals"]["source"]["input_tokens"],
            "ir_input_tokens": summary["arm_totals"]["ir"]["input_tokens"],
            "input_token_delta_pct": summary["aggregate_deltas"]["input_tokens_pct"],
            "source_fact_score": summary["arm_totals"]["source"]["fact_score"],
            "ir_fact_score": summary["arm_totals"]["ir"]["fact_score"],
            "fact_max_per_arm": summary["arm_totals"]["source"]["fact_max"],
            "source_forbidden_count": summary["arm_totals"]["source"]["forbidden_count"],
            "ir_forbidden_count": summary["arm_totals"]["ir"]["forbidden_count"],
            "source_additional_error_count": summary["arm_totals"]["source"]["additional_error_count"],
            "ir_additional_error_count": summary["arm_totals"]["ir"]["additional_error_count"],
        },
        "claim_boundary": "Both projects are exposed development cases and each cell has one independent model turn. Fact scores measure a frozen comprehension oracle, not vulnerability recall, precision, or population-level generalization.",
    }
    write_json(OUTPUT, manifest)
    print(relative(OUTPUT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
