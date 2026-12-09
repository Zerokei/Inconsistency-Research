#!/usr/bin/env python3
"""Freeze experiment-23 production, evaluator, inputs and exposure record."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from common import EXP_DIR, REPO_ROOT, load_json, rel, sha256_file, write_json


OUTPUT = EXP_DIR / "config/feasibility-freeze-v1.json"
FILES = [
    REPO_ROOT / "datasets/manifest.json",
    EXP_DIR / "README.md",
    EXP_DIR / "design/protocol.md",
    EXP_DIR / "config/candidate-paradigms-v1.json",
    EXP_DIR / "tools/common.py",
    EXP_DIR / "tools/candidate_strategies.py",
    EXP_DIR / "tools/run_candidates.py",
    EXP_DIR / "tools/compare_runs.py",
    EXP_DIR / "tools/evaluate_feasibility.py",
    EXP_DIR / "tests/test_candidate_strategies.py",
    REPO_ROOT / "experiments/20-automatic-candidate-generation/results/authorization-lanes-v3/candidate-index.json",
    REPO_ROOT / "experiments/19-lane-only-unified-replay/results/lane-only-v1/run-index.json",
    REPO_ROOT / "experiments/21-on-demand-path-facts/tools/evaluate_typed_obligations.py",
    REPO_ROOT / "experiments/22-shared-fact-store/tools/evaluate_call_connected_source_facts.py",
    REPO_ROOT / "experiments/16-gt-evidence-sufficiency-audit/oracle/gt-witnesses-v1.json",
    REPO_ROOT / "experiments/17-generic-expansion-validation/oracle/registered-source-anchors-v1.json",
    REPO_ROOT / "experiments/17-generic-expansion-validation/evaluation/gap-adjudication-v1.json",
    REPO_ROOT / "experiments/22-shared-fact-store/results/development-stores-v1/run-index.json",
    REPO_ROOT / "experiments/22-shared-fact-store/results/validation-stores-v1/run-index.json",
    REPO_ROOT / "experiments/22-shared-fact-store/results/conditioned-stores-v1/run-index.json",
    EXP_DIR / "results/development-v1/run-index.json",
    EXP_DIR / "results/development-v1-reversed/run-index.json",
    EXP_DIR / "evaluation/development-order-stability-v1.json",
]
STORE_RUNS = FILES[17:20]


def binding(path: Path) -> dict[str, object]:
    return {
        "path": rel(path),
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
    }


def main() -> int:
    samples = []
    partitions: Counter[str] = Counter()
    for path in STORE_RUNS:
        for sample in load_json(path)["samples"]:
            partitions[sample["evaluation_partition"]] += 1
            samples.append(
                {
                    "sample_id": sample["sample_id"],
                    "case_id": sample["case_id"],
                    "source_cohort": sample["source_cohort"],
                    "evaluation_partition": sample["evaluation_partition"],
                    "context_conditioning": sample["context_conditioning"],
                    "catalog": sample["catalog"],
                }
            )
    samples.sort(key=lambda item: item["sample_id"])
    output = {
        "schema_version": 1,
        "freeze": "experiment-23-static-screening-feasibility-v1",
        "frozen_before_full_117_evaluation": True,
        "sample_count": len(samples),
        "partition_counts": dict(sorted(partitions.items())),
        "exposure": {
            "previously_exposed_projects": len(samples),
            "fresh_holdout": 0,
            "claim": "retrospective architecture feasibility only; not blind generalization",
        },
        "production_isolation": {
            "gt": False,
            "reports": False,
            "fixed": False,
            "categories": False,
            "known_focus": False,
            "model_calls": 0,
        },
        "bindings": [binding(path) for path in FILES],
        "samples": samples,
    }
    write_json(OUTPUT, output)
    print(rel(OUTPUT))
    print(
        {
            "samples": len(samples),
            "partitions": dict(partitions),
            "bindings": len(FILES),
            "fresh_holdout": 0,
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
