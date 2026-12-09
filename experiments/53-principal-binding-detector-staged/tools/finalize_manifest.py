#!/usr/bin/env python3
"""Build the immutable final manifest for the stopped experiment-53 run."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from common53 import EXP_DIR, REPO_ROOT, load_json, sha256_file, write_json


def binding(path: str) -> dict[str, str]:
    target = REPO_ROOT / path
    if not target.is_file():
        raise RuntimeError(f"missing binding: {path}")
    return {"path": path, "sha256": sha256_file(target)}


def exp_binding(path: str) -> dict[str, str]:
    return binding(f"experiments/53-principal-binding-detector-staged/{path}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    cohort = load_json(EXP_DIR / "config/source-cohort-v1.json")
    ir = load_json(EXP_DIR / "results/ir-index-v1.json")
    catalog = load_json(EXP_DIR / "results/catalog-index-v1.json")
    slots = load_json(EXP_DIR / "results/principal-slot-index-v1.json")
    claims = load_json(EXP_DIR / "results/claim-index-PB-0.json")
    tasks = load_json(EXP_DIR / "results/task-index-PB-0.json")
    candidate = load_json(EXP_DIR / "evaluation/candidate-evaluation-PB-0-v1.json")
    stage = load_json(EXP_DIR / "evaluation/stage-evaluation-PB-0-v1.json")

    artifacts = {
        "dataset_manifest": binding("datasets/manifest.json"),
        "predecessor_roadmap": binding("experiments/52-principal-binding-preclassification/ROADMAP-v3.md"),
        "source_cohort": exp_binding("config/source-cohort-v1.json"),
        "stage_plan": exp_binding("config/stage-plan-v1.json"),
        "ir_index": exp_binding("results/ir-index-v1.json"),
        "catalog_index": exp_binding("results/catalog-index-v1.json"),
        "principal_slot_index": exp_binding("results/principal-slot-index-v1.json"),
        "claim_index_pb0": exp_binding("results/claim-index-PB-0.json"),
        "task_index_pb0": exp_binding("results/task-index-PB-0.json"),
        "oracle_pb0": exp_binding("evaluation/oracle-PB-0-v1.json"),
        "candidate_evaluation_pb0": exp_binding("evaluation/candidate-evaluation-PB-0-v1.json"),
        "stage_evaluation_pb0": exp_binding("evaluation/stage-evaluation-PB-0-v1.json"),
        "prompt": exp_binding("prompts/taint-principal-binding-v1.md"),
        "slot_schema": exp_binding("schema/principal-slot-index-v1.schema.json"),
        "model_output_schema": exp_binding("schema/model-taint-output-v1.schema.json"),
        "run_config_v1": exp_binding("config/run-PB-0-v1.json"),
        "run_config_v1_1": exp_binding("config/run-PB-0-v1.1.json"),
        "ethena_verdict": exp_binding("results/raw/PB-0/pipeline-43b38655008213d4-taint-preturn1/verdict.json"),
        "lens_verdict": exp_binding("results/raw/PB-0-v1.1/pipeline-3f34e3c2c3286c39-taint/verdict.json"),
        "traitforge_verdict": exp_binding("results/raw/PB-0-v1.1/pipeline-5394e76374079efd-taint/verdict.json"),
        "build_ir": exp_binding("tools/build_ir.py"),
        "build_catalog": exp_binding("tools/build_catalog.py"),
        "build_slots": exp_binding("tools/build_slots.py"),
        "detect_claims": exp_binding("tools/detect_claims.py"),
        "evaluate_candidates": exp_binding("tools/evaluate_candidates.py"),
        "build_tasks": exp_binding("tools/build_tasks.py"),
        "freeze_run": exp_binding("tools/freeze_run.py"),
        "run_taint": exp_binding("tools/run_taint.py"),
        "cached_mcp_server": exp_binding("tools/mcp_server_cached.py"),
        "evaluate_stage": exp_binding("tools/evaluate_stage.py"),
        "manifest_builder": exp_binding("tools/finalize_manifest.py"),
        "targeted_tests": exp_binding("tests/test_experiment53.py"),
        "report": exp_binding("REPORT.md"),
        "continue": exp_binding("CONTINUE.md"),
    }

    result: dict[str, Any] = {
        "schema_version": "experiment-manifest-v1",
        "experiment_id": "53-principal-binding-detector-staged",
        "status": "complete_stopped_at_pb0_gate_failure",
        "started_on": "2026-11-17",
        "completed_on": "2026-11-17",
        "question": (
            "Can a deterministic Principal Binding Detector over Authorization IR produce broad, atomic risk claims "
            "that gpt-6-luna/high can confirm stage by stage while preserving legal neighbors and class boundaries?"
        ),
        "dataset": {
            "registry_version": 203,
            "manifest_sha256": cohort["dataset_manifest"]["sha256"],
            "frozen_source_projects": len(cohort["projects"]),
            "input_membership": "registered test_cases buggy Solidity only",
            "input_isolation": (
                "Model-visible tasks contain opaque IDs, source-derived Claims and registered buggy source/IR queries. "
                "GT, reports, fixed code, case identity, Oracle and evaluator decisions remain outside production inputs."
            ),
            "development_exposure": "PB-0 targets are known development families, not a fresh holdout.",
        },
        "implementation": {
            "ir_projects": len(ir["projects"]),
            "effects": sum(row["effect_count"] for row in catalog["projects"]),
            "decisions": sum(row["decision_count"] for row in catalog["projects"]),
            "principal_slots": sum(row["slot_count"] for row in slots["projects"]),
            "call_bindings": sum(row["call_binding_count"] for row in slots["projects"]),
            "pb0_projects": len(claims["projects"]),
            "pb0_claims": sum(row["claim_count"] for row in claims["projects"]),
            "pb0_tasks": len(tasks["tasks"]),
            "max_claims_per_project": max(row["claim_count"] for row in claims["projects"]),
            "candidate_overflow_limit": claims["candidate_overflow_per_project"],
            "top_k": None,
        },
        "execution": {
            "model": "gpt-6-luna",
            "reasoning_effort": "high",
            "concurrency": 1,
            "automatic_semantic_retries": 0,
            "completed_target_turns": stage["metrics"]["started_model_turns"],
            "accepted_verdicts": stage["metrics"]["accepted_model_turns"],
            "preturn_transport_failures": 1,
            "byte_identical_preturn_retries": 1,
            "remaining_unrun_tasks": stage["metrics"]["remaining_unrun_tasks"],
            "later_stages_run": [],
        },
        "budget": {
            "token_limit": None,
            "input_tokens": stage["metrics"]["usage"]["input_tokens"],
            "cached_input_tokens": stage["metrics"]["usage"]["cached_input_tokens"],
            "output_tokens": stage["metrics"]["usage"]["output_tokens"],
            "reasoning_output_tokens": stage["metrics"]["usage"]["reasoning_output_tokens"],
        },
        "gates": {
            "static_candidate_gate": {
                "status": candidate["gate_status"],
                "recovered": candidate["metrics"]["recovered"],
                "total": candidate["metrics"]["total"],
                "warning": "Term co-occurrence did not prove atomic relation completeness.",
            },
            "taint_positive_gate": {
                "status": stage["gate_status"],
                "recovered": stage["metrics"]["taint_recovered"],
                "total": stage["metrics"]["taint_total"],
                "first_failure": stage["first_failure"],
            },
            "separation_controls": stage["separation_controls"],
            "legal_neighbors": stage["legal_neighbors"],
            "stopped_before": stage["stopped_before"]["later_stages"],
        },
        "failure": stage["failure_analysis"],
        "bindings": artifacts,
        "verification": {
            "deterministic_checks": [
                "build_ir.py --check",
                "build_catalog.py --check",
                "build_slots.py --check",
                "detect_claims.py --stage PB-0 --check",
                "evaluate_candidates.py --stage PB-0 --check",
                "build_tasks.py --stage PB-0 --check",
                "freeze_run.py --stage PB-0 --version v1.1 --check",
                "finalize_manifest.py --check",
                "pytest experiments/53-principal-binding-detector-staged/tests/test_experiment53.py",
            ],
            "stage_evaluator_expected_exit": 1,
            "stage_evaluator_reason": "The frozen PB-0 Taint gate failed 2/3 and must remain a failing gate.",
        },
        "claim_boundary": (
            "This experiment implements and executes a known-development PB-0 gate. It does not establish automatic "
            "Principal Binding recall, clean-project precision, PB-1/PB-2/PB-3 performance, or generalization. "
            "The static 3/3 result is candidate term recovery only; the accepted semantic result is 2/3."
        ),
    }
    output = EXP_DIR / "manifest.json"
    write_json(output, result, check=args.check)
    print(json.dumps({"status": result["status"], "bindings": len(artifacts)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
