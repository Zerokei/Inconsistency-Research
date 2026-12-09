#!/usr/bin/env python3
"""Run all frozen static candidate paradigms over saved project fact stores."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import traceback
from typing import Any

from candidate_strategies import frozen_rank_map, generate, load_project
from common import EXP_DIR, REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


CONFIG = EXP_DIR / "config/candidate-paradigms-v1.json"
CANDIDATE_INDEX = (
    REPO_ROOT
    / "experiments/20-automatic-candidate-generation/results/authorization-lanes-v3/candidate-index.json"
)
STORE_RUNS = (
    REPO_ROOT
    / "experiments/22-shared-fact-store/results/development-stores-v1/run-index.json",
    REPO_ROOT
    / "experiments/22-shared-fact-store/results/validation-stores-v1/run-index.json",
    REPO_ROOT
    / "experiments/22-shared-fact-store/results/conditioned-stores-v1/run-index.json",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument(
        "--partition",
        choices=("development", "context_neutral_validation", "context_conditioned"),
    )
    parser.add_argument("--reverse-input", action="store_true")
    parser.add_argument("--limit", type=int)
    return parser.parse_args()


def all_store_samples() -> list[dict[str, Any]]:
    samples = []
    seen: set[str] = set()
    for path in STORE_RUNS:
        run = load_json(path)
        for sample in run["samples"]:
            if sample["sample_id"] in seen:
                raise RuntimeError(f"duplicate store sample: {sample['sample_id']}")
            seen.add(sample["sample_id"])
            samples.append(sample)
    return sorted(samples, key=lambda item: item["sample_id"])


def main() -> int:
    args = parse_args()
    output_dir = args.output_dir if args.output_dir.is_absolute() else REPO_ROOT / args.output_dir
    config = load_json(CONFIG)
    baseline_index = load_json(CANDIDATE_INDEX)
    baseline_by_sample = {item["sample_id"]: item for item in baseline_index["samples"]}
    selected = [
        sample
        for sample in all_store_samples()
        if sample["status"] == "success"
        and (args.partition is None or sample["evaluation_partition"] == args.partition)
    ]
    if args.limit is not None:
        selected = selected[: args.limit]

    results: list[dict[str, Any]] = []
    status_counts: Counter[str] = Counter()
    strategy_totals: Counter[str] = Counter()
    for sample in selected:
        sample_id = sample["sample_id"]
        destination = output_dir / sample_id / "candidates.json"
        try:
            baseline_record = baseline_by_sample[sample_id]
            baseline_path = repo_path(baseline_record["path"])
            baseline_output = load_json(baseline_path)
            catalog_path = repo_path(sample["catalog"]["path"])
            project = load_project(catalog_path, reverse_input=args.reverse_input)
            output = generate(project, config, frozen_rank_map(baseline_output))
            output.update(
                {
                    "sample_id": sample_id,
                    "source_cohort": sample["source_cohort"],
                    "evaluation_partition": sample["evaluation_partition"],
                    "context_conditioning": sample["context_conditioning"],
                    "production_isolation": {
                        "reads_gt": False,
                        "reads_reports": False,
                        "reads_fixed": False,
                        "reads_categories": False,
                        "reads_known_focus": False,
                        "model_calls": 0,
                    },
                    "bindings": {
                        "config": {
                            "path": rel(CONFIG),
                            "sha256": sha256_file(CONFIG),
                        },
                        "project_catalog": {
                            "path": rel(catalog_path),
                            "sha256": sha256_file(catalog_path),
                            "bytes": catalog_path.stat().st_size,
                        },
                        "frozen_entry_candidates": {
                            "path": rel(baseline_path),
                            "sha256": sha256_file(baseline_path),
                            "bytes": baseline_path.stat().st_size,
                        },
                    },
                }
            )
            output["project_store"]["path"] = rel(catalog_path)
            write_json(destination, output)
            counts = {
                name: strategy["candidate_count"]
                for name, strategy in output["strategies"].items()
            }
            strategy_totals.update(counts)
            results.append(
                {
                    "sample_id": sample_id,
                    "case_id": sample["case_id"],
                    "source_cohort": sample["source_cohort"],
                    "evaluation_partition": sample["evaluation_partition"],
                    "context_conditioning": sample["context_conditioning"],
                    "status": "success",
                    "eligible_roots": len(output["eligible_roots"]),
                    "strategy_candidate_counts": counts,
                    "output": {
                        "path": rel(destination),
                        "sha256": sha256_file(destination),
                        "bytes": destination.stat().st_size,
                    },
                }
            )
            status_counts["success"] += 1
        except Exception as exc:  # pragma: no cover - saved failure path
            results.append(
                {
                    "sample_id": sample_id,
                    "case_id": sample["case_id"],
                    "evaluation_partition": sample["evaluation_partition"],
                    "status": "failed",
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                }
            )
            status_counts["failed"] += 1

    index = {
        "schema_version": 1,
        "run": "static-screening-candidates-v1",
        "selected_partition": args.partition,
        "reverse_input": args.reverse_input,
        "sample_count": len(results),
        "status_counts": dict(sorted(status_counts.items())),
        "eligible_root_count": sum(item.get("eligible_roots", 0) for item in results),
        "strategy_candidate_counts": dict(sorted(strategy_totals.items())),
        "bindings": {
            "config": {"path": rel(CONFIG), "sha256": sha256_file(CONFIG)},
            "experiment20_candidate_index": {
                "path": rel(CANDIDATE_INDEX),
                "sha256": sha256_file(CANDIDATE_INDEX),
            },
            "project_store_runs": [
                {"path": rel(path), "sha256": sha256_file(path)} for path in STORE_RUNS
            ],
        },
        "production_isolation": {
            "oracle_inputs": 0,
            "gt": False,
            "known_focus": False,
            "reports": False,
            "categories": False,
            "fixed": False,
            "model_calls": 0,
        },
        "samples": results,
    }
    index_path = output_dir / "run-index.json"
    write_json(index_path, index)
    print(rel(index_path))
    print(
        {
            "samples": len(results),
            "status_counts": dict(status_counts),
            "eligible_roots": index["eligible_root_count"],
            "strategy_candidate_counts": index["strategy_candidate_counts"],
        }
    )
    return int(bool(status_counts.get("failed")))


if __name__ == "__main__":
    raise SystemExit(main())

