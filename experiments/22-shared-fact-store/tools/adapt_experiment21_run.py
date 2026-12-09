#!/usr/bin/env python3
"""Create an evaluation-only adapter for experiment-21 adaptive views."""

from __future__ import annotations

import argparse
from pathlib import Path

from common import REPO_ROOT, load_json, rel, sha256_file, write_json


SOURCE = REPO_ROOT / "experiments/21-on-demand-path-facts/results/full-v1/run-index.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    source = load_json(SOURCE)
    samples = []
    for sample in source["samples"]:
        if sample["evaluation_partition"] != "context_neutral_validation":
            continue
        candidates = []
        for candidate in sample["candidates"]:
            tier = candidate["adaptive_tier"]
            candidates.append(
                {
                    "rank": candidate["rank"],
                    "candidate_id": candidate["candidate_id"],
                    "function_ref": candidate["function_ref"],
                    "canonical_name": candidate["canonical_name"],
                    "view": candidate["tiers"][tier],
                    "adaptive_tier": tier,
                }
            )
        samples.append(
            {
                "sample_id": sample["sample_id"],
                "case_id": sample["case_id"],
                "source_cohort": sample["source_cohort"],
                "evaluation_partition": sample["evaluation_partition"],
                "context_conditioning": sample["context_conditioning"],
                "status": sample["status"],
                "candidate_count": len(candidates),
                "candidates": candidates,
            }
        )
    output = {
        "schema_version": 1,
        "scope": "evaluation-only experiment-21 adaptive-view adapter",
        "source_run": rel(SOURCE),
        "source_run_sha256": sha256_file(SOURCE),
        "sample_count": len(samples),
        "candidate_count": sum(item["candidate_count"] for item in samples),
        "samples": samples,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print({"samples": len(samples), "candidates": output["candidate_count"]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
