#!/usr/bin/env python3
"""Post-freeze attribution of validation gaps without changing v1 rules."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from typing import Any

from common import REPO_ROOT, load_json, rel, sha256_file, write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evaluation", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def resolve(path: Path) -> Path:
    return path if path.is_absolute() else REPO_ROOT / path


def category(obligation_id: str) -> str:
    return obligation_id.rsplit(":", 1)[-1]


def main() -> int:
    args = parse_args()
    evaluation_path = resolve(args.evaluation)
    output_path = resolve(args.output)
    evaluation = load_json(evaluation_path)
    ranking_gaps: list[dict[str, Any]] = []
    incomplete: list[dict[str, Any]] = []
    adaptive_missing_categories: Counter[str] = Counter()
    boundary_missing_categories: Counter[str] = Counter()
    selection_gap_categories: Counter[str] = Counter()
    recovered = 0
    complete = 0
    for case in evaluation["cases"]:
        adaptive = case["tiers"]["adaptive"]["top_10"]
        boundary = case["tiers"]["boundary"]["top_10"]
        if not adaptive["candidate_recovered"]:
            ranking_gaps.append(
                {
                    "sample_id": case["sample_id"],
                    "case_id": case["case_id"],
                    "candidate_count": case["candidate_count"],
                    "matched_candidate_ranks": case["matched_candidate_ranks"],
                }
            )
            continue
        recovered += 1
        if adaptive["complete"]:
            complete += 1
            continue
        adaptive_missing = set(adaptive["missing_obligation_ids"])
        boundary_missing = set(boundary["missing_obligation_ids"])
        selection_gap = adaptive_missing - boundary_missing
        if boundary_missing - adaptive_missing:
            raise ValueError(
                f"boundary view is not a superset for {case['sample_id']}: "
                f"{sorted(boundary_missing - adaptive_missing)}"
            )
        adaptive_missing_categories.update(map(category, adaptive_missing))
        boundary_missing_categories.update(map(category, boundary_missing))
        selection_gap_categories.update(map(category, selection_gap))
        incomplete.append(
            {
                "sample_id": case["sample_id"],
                "case_id": case["case_id"],
                "matched_candidate_ranks": case["matched_candidate_ranks"],
                "cross_boundary": case["cross_boundary"],
                "obligations": adaptive["obligations"],
                "adaptive_covered": adaptive["covered_obligations"],
                "adaptive_missing_count": len(adaptive_missing),
                "selection_gap_count": len(selection_gap),
                "boundary_reach_gap_count": len(boundary_missing),
                "selection_gap_obligation_ids": sorted(selection_gap),
                "boundary_reach_gap_obligation_ids": sorted(boundary_missing),
            }
        )
    incomplete.sort(
        key=lambda item: (-item["adaptive_missing_count"], item["sample_id"])
    )
    output = {
        "schema_version": 1,
        "purpose": "post-freeze gap attribution; does not alter experiment-21 v1",
        "evaluation": rel(evaluation_path),
        "evaluation_sha256": sha256_file(evaluation_path),
        "sample_count": evaluation["sample_count"],
        "top_10": {
            "candidate_recovered_cases": recovered,
            "candidate_ranking_gap_cases": len(ranking_gaps),
            "complete_recovered_cases": complete,
            "incomplete_recovered_cases": len(incomplete),
            "adaptive_missing_obligations": sum(adaptive_missing_categories.values()),
            "adaptive_selection_gap_obligations": sum(selection_gap_categories.values()),
            "boundary_reach_gap_obligations": sum(boundary_missing_categories.values()),
            "adaptive_missing_by_category": dict(
                adaptive_missing_categories.most_common()
            ),
            "adaptive_selection_gap_by_category": dict(
                selection_gap_categories.most_common()
            ),
            "boundary_reach_gap_by_category": dict(
                boundary_missing_categories.most_common()
            ),
        },
        "ranking_gap_cases": ranking_gaps,
        "incomplete_recovered_cases": incomplete,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print(output["top_10"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
