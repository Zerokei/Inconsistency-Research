#!/usr/bin/env python3
"""Generate the final experiment-55 manifest from frozen artifacts."""

from __future__ import annotations

import argparse
import json

from common55 import EXP_DIR, REPO_ROOT, binding, load_json, write_json


OUTPUT = EXP_DIR / "manifest.json"
EVALUATION = EXP_DIR / "evaluation/evaluation-v1.json"
TASK_INDEX = EXP_DIR / "results/task-index-v1.json"


def artifact(relative_path: str):
    return binding(REPO_ROOT / relative_path)


def build() -> dict:
    evaluation = load_json(EVALUATION)
    tasks = load_json(TASK_INDEX)
    metrics = evaluation["metrics"]
    bound_paths = {
        "dataset_manifest": "datasets/manifest.json",
        "readme": "experiments/55-binding-replacement-taint-gate/README.md",
        "report": "experiments/55-binding-replacement-taint-gate/REPORT.md",
        "continue": "experiments/55-binding-replacement-taint-gate/CONTINUE.md",
        "selection": "experiments/55-binding-replacement-taint-gate/config/relation-selection-v1.json",
        "run_config": "experiments/55-binding-replacement-taint-gate/config/run-BR-GATE-v1.json",
        "oracle_spec": "experiments/55-binding-replacement-taint-gate/evaluation/oracle-spec-v1.json",
        "oracle": "experiments/55-binding-replacement-taint-gate/evaluation/oracle-v1.json",
        "response_schema": "experiments/55-binding-replacement-taint-gate/schema/model-taint-output-v1.schema.json",
        "prompt": "experiments/55-binding-replacement-taint-gate/prompts/taint-binding-replacement-v1.md",
        "common": "experiments/55-binding-replacement-taint-gate/tools/common55.py",
        "builder": "experiments/55-binding-replacement-taint-gate/tools/build_inputs.py",
        "freezer": "experiments/55-binding-replacement-taint-gate/tools/freeze_run.py",
        "runner": "experiments/55-binding-replacement-taint-gate/tools/run_taint.py",
        "adjudicator": "experiments/55-binding-replacement-taint-gate/tools/adjudicate_existing_v1_1.py",
        "inventory_builder": "experiments/55-binding-replacement-taint-gate/tools/build_run_inventory.py",
        "evaluator": "experiments/55-binding-replacement-taint-gate/tools/evaluate.py",
        "manifest_builder": "experiments/55-binding-replacement-taint-gate/tools/finalize_manifest.py",
        "tests": "experiments/55-binding-replacement-taint-gate/tests/test_experiment55.py",
        "claim_index": "experiments/55-binding-replacement-taint-gate/results/claim-index-v1.json",
        "task_index": "experiments/55-binding-replacement-taint-gate/results/task-index-v1.json",
        "effect_resolution": "experiments/55-binding-replacement-taint-gate/results/effect-resolution-v1.json",
        "run_inventory": "experiments/55-binding-replacement-taint-gate/results/run-inventory-v1.json",
        "evaluation": "experiments/55-binding-replacement-taint-gate/evaluation/evaluation-v1.json",
        "pipeline_schema": "experiments/51-authorization-risk-contract-freeze/schema/authorization-risk-pipeline-v1.schema.json",
    }
    return {
        "schema_version": "experiment-manifest-v1",
        "experiment_id": "55-binding-replacement-taint-gate",
        "status": "completed_gate_failed",
        "started_on": "2026-11-17",
        "completed_on": "2026-11-17",
        "question": "When five known binding-replacement target claims and five legal neighbors are converted to the frozen unified Claim/Task interface, can gpt-6-luna/high recover the exact binding mechanism and risk direction without false positives?",
        "claim_boundary": evaluation["claim_boundary"],
        "dataset": {
            "registry_version": 203,
            "manifest_sha256": artifact("datasets/manifest.json")["sha256"],
            "input_membership": "registered test_cases buggy Solidity only, materialized from frozen experiment-53 source/IR packages",
            "development_exposure": "All five targets and five paired controls are known development samples; no fresh holdout was used.",
            "projects": [
                {
                    "project_id": project["project_id"],
                    "sources": [
                        {
                            "source_id": source["id"],
                            "display_path": source["display_path"],
                            "line_count": source["line_count"],
                            "sha256": source["sha256"],
                        }
                        for source in project["sources"]
                    ],
                }
                for project in tasks["projects"]
            ],
        },
        "model": {
            "name": "gpt-6-luna",
            "reasoning_effort": "high",
            "concurrency": 1,
            "semantic_retries": 0,
            "transport_retries": 0,
            "started_turns": metrics["started_model_turns"],
            "accepted_turns": metrics["accepted_model_turns"],
            "usage": metrics["usage"],
        },
        "gates": {
            "target_mechanism_and_direction": {
                "recovered": metrics["target_mechanism_direction_success"],
                "total": metrics["target_total"],
                "status": "fail",
            },
            "target_full_confirmation": {
                "confirmed": metrics["target_confirmed_success"],
                "total": metrics["target_total"],
            },
            "legal_controls": {
                "refuted": metrics["control_refutation_success"],
                "total": metrics["control_total"],
                "false_positives": metrics["false_positives"],
                "status": "pass",
            },
            "exact_atom_outputs": {
                "valid": metrics["exact_atom_outputs"],
                "total": 10,
                "status": "pass",
            },
            "validated_records": {
                "valid": metrics["valid_structural_outputs"],
                "total": 10,
                "status": "fail",
            },
            "overall": evaluation["gate_status"],
        },
        "bindings": {name: artifact(path) for name, path in bound_paths.items()},
        "verification": {
            "deterministic_checks": [
                "build_inputs.py --check",
                "adjudicate_existing_v1_1.py --check",
                "build_run_inventory.py --check",
                "evaluate.py --check (expected exit 1 because gate failed)",
                "pytest experiments/55-binding-replacement-taint-gate/tests/test_experiment55.py",
            ],
            "targeted_tests": "14 passed",
        },
        "limitations": [
            "known development samples selected by an isolated Oracle",
            "selected-claim Taint capability only; automatic Detector recall is not measured",
            "target and policy-witness paths are not yet represented separately",
            "effect closure is too shallow for Malt M-05",
            "the source-confirmable evidence ceiling remains disputed for conditional M17 and Olas outcomes",
            "zero false positives is not a production precision claim because no target was fully confirmed",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    value = build()
    write_json(OUTPUT, value, check=args.check)
    print(json.dumps({"status": value["status"], "overall_gate": value["gates"]["overall"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
