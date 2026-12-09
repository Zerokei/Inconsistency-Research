#!/usr/bin/env python3
"""Freeze experiment-22 inputs, implementation, development evidence and exposure."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from common import EXP_DIR, REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


DATASET = REPO_ROOT / "datasets/manifest.json"
PLAN_INDEX = (
    REPO_ROOT
    / "experiments/20-automatic-candidate-generation/config/neutral-plan-index-v1.json"
)
CANDIDATE_RUN = (
    REPO_ROOT
    / "experiments/20-automatic-candidate-generation/results/candidate-lanes-v3/run-index.json"
)
FILES = [
    EXP_DIR / "config/retrieval-v1.json",
    EXP_DIR / "schemas/authorization-path-facts-v2.schema.json",
    EXP_DIR / "design/protocol.md",
    EXP_DIR / "tools/common.py",
    EXP_DIR / "tools/extract_project_fact_store.py",
    EXP_DIR / "tools/run_project_stores.py",
    EXP_DIR / "tools/query_on_demand_view.py",
    EXP_DIR / "tools/run_on_demand_views.py",
    EXP_DIR / "tools/validate_views.py",
    EXP_DIR / "tools/evaluate_typed_obligations.py",
    EXP_DIR / "tools/audit_fact_stores.py",
    EXP_DIR / "tools/compare_runs.py",
]
DEVELOPMENT = [
    EXP_DIR / "results/development-stores-v1/run-index.json",
    EXP_DIR / "results/development-views-v2/run-index.json",
    EXP_DIR / "results/development-views-v2-repeat/run-index.json",
    EXP_DIR / "evaluation/development-store-audit-v1.json",
    EXP_DIR / "evaluation/development-structure-v2.json",
    EXP_DIR / "evaluation/development-typed-v2.json",
    EXP_DIR / "evaluation/development-stability-v2.json",
]


def artifact(path: Path) -> dict[str, Any]:
    return {"path": rel(path), "sha256": sha256_file(path), "bytes": path.stat().st_size}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    manifest = load_json(DATASET)
    plans = load_json(PLAN_INDEX)
    candidate_run = load_json(CANDIDATE_RUN)
    classified = {
        item["case_id"]: item for item in manifest["cases"] if item["status"] == "classified"
    }
    candidates = {item["sample_id"]: item for item in candidate_run["samples"]}
    samples: list[dict[str, Any]] = []
    for item in plans["samples"]:
        case = classified[item["case_id"]]
        plan_path = repo_path(item["plan"])
        if sha256_file(plan_path) != item["plan_sha256"]:
            raise ValueError(f"plan changed: {item['sample_id']}")
        plan = load_json(plan_path)
        if "focus" in plan:
            raise ValueError(f"focus leaked into neutral plan: {item['sample_id']}")
        target_paths = sorted(
            {
                path
                for unit in plan["compilation_units"]
                for path in unit["target_source_paths"]
            }
        )
        source_by_path = {source["path"]: source for source in case["source_files"]}
        target_sources = []
        for path in target_paths:
            source = source_by_path[path]
            if sha256_file(repo_path(path)) != source["sha256"]:
                raise ValueError(f"registered source changed: {path}")
            target_sources.append(
                {
                    "path": path,
                    "sha256": source["sha256"],
                    "target_scope": source.get("target_scope"),
                }
            )
        candidate = candidates[item["sample_id"]]
        samples.append(
            {
                "sample_id": item["sample_id"],
                "case_id": item["case_id"],
                "evaluation_partition": item["evaluation_partition"],
                "context_conditioning": item["context_conditioning"],
                "plan": item["plan"],
                "plan_sha256": item["plan_sha256"],
                "candidate_count": len(candidate["capsules"]),
                "candidate_output": candidate["candidate_output"],
                "candidate_output_sha256": candidate["candidate_output_sha256"],
                "target_sources": target_sources,
                "previous_exposure": ["experiment_20", "experiment_21"],
            }
        )
    partition_counts: dict[str, int] = {}
    for sample in samples:
        key = sample["evaluation_partition"]
        partition_counts[key] = partition_counts.get(key, 0) + 1
    output = {
        "schema_version": 1,
        "freeze": "experiment-22-regression-v1",
        "frozen_before_context_neutral_regression": True,
        "dataset_manifest": artifact(DATASET),
        "registry_version": manifest["registry_version"],
        "neutral_plan_index": artifact(PLAN_INDEX),
        "candidate_run": artifact(CANDIDATE_RUN),
        "implementation": [artifact(path) for path in FILES],
        "development_evidence": [artifact(path) for path in DEVELOPMENT],
        "sample_count": len(samples),
        "partition_counts": dict(sorted(partition_counts.items())),
        "candidate_count": sum(item["candidate_count"] for item in samples),
        "exposure_audit": {
            "samples_previously_exposed": len(samples),
            "fresh_project_holdout": 0,
            "holdout_status": "unavailable",
            "reason": "all 117 classified registry cases were already used by experiments 20 and 21",
            "claim_constraint": "context_neutral_validation is an exposed engineering regression, not a blind holdout"
        },
        "samples": samples,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print(
        {
            "samples": len(samples),
            "candidate_count": output["candidate_count"],
            "partitions": output["partition_counts"],
            "fresh_project_holdout": 0,
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
