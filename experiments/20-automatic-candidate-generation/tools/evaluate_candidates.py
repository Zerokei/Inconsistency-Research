#!/usr/bin/env python3
"""Evaluate candidate recall using a strictly separate GT-derived oracle."""

from __future__ import annotations

import argparse
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from typing import Any

from common import EXP_DIR, REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


DEFAULT_CANDIDATE_INDEX = EXP_DIR / "results/structural-ranking-v1/candidate-index.json"
DEFAULT_RUN_INDEX = (
    REPO_ROOT
    / "experiments/19-lane-only-unified-replay/results/lane-only-v1/run-index.json"
)
DEFAULT_OUTPUT = EXP_DIR / "evaluation/structural-ranking-v1.json"
DEFAULT_INPUT_LINEAGE = EXP_DIR / "evaluation/input-lineage-audit-v1.json"


def percentile(values: list[int], fraction: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[math.ceil(fraction * len(ordered)) - 1]


def build_oracle(facts: dict[str, Any], candidate_refs: set[str]) -> list[dict[str, Any]]:
    functions = {item["id"]: item for item in facts["function_index"]}
    grouped: dict[str, set[str]] = defaultdict(set)
    for capsule in facts["capsules"]:
        grouped[capsule["focus_function_ref"]].update(capsule["entrypoint_refs"])

    focuses: list[dict[str, Any]] = []
    for focus_ref, entrypoint_refs in sorted(grouped.items()):
        focus = functions[focus_ref]
        if (
            focus["external_entry"]
            and focus["implemented"]
            and focus["target_scope"] == "target"
            and focus_ref in candidate_refs
        ):
            refs = {focus_ref}
            kind = "external_focus"
        else:
            refs = entrypoint_refs & candidate_refs
            kind = "reverse_reachable_entrypoints"
        focuses.append(
            {
                "focus_function_ref": focus_ref,
                "focus_canonical_name": focus["canonical_name"],
                "focus_visibility": focus["visibility"],
                "oracle_kind": kind,
                "oracle_function_refs": sorted(refs),
            }
        )
    return focuses


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate-index", type=Path, default=DEFAULT_CANDIDATE_INDEX)
    parser.add_argument("--run-index", type=Path, default=DEFAULT_RUN_INDEX)
    parser.add_argument("--input-lineage", type=Path, default=DEFAULT_INPUT_LINEAGE)
    parser.add_argument(
        "--partition",
        choices=("development", "context_neutral_validation", "context_conditioned"),
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    candidate_index_path = (
        args.candidate_index if args.candidate_index.is_absolute() else REPO_ROOT / args.candidate_index
    )
    run_index_path = args.run_index if args.run_index.is_absolute() else REPO_ROOT / args.run_index
    lineage_path = (
        args.input_lineage if args.input_lineage.is_absolute() else REPO_ROOT / args.input_lineage
    )
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    candidate_index = load_json(candidate_index_path)
    run_index = load_json(run_index_path)
    lineage = load_json(lineage_path)
    runs = {item["sample_id"]: item for item in run_index["samples"]}
    lineage_samples = {item["sample_id"]: item for item in lineage["samples"]}

    samples: list[dict[str, Any]] = []
    candidate_counts: list[int] = []
    ranks: list[int] = []
    focus_ranks: list[int] = []
    status_counts: Counter[str] = Counter()
    cohort_totals: Counter[str] = Counter()
    cohort_hits: dict[str, Counter[int]] = defaultdict(Counter)
    partition_totals: Counter[str] = Counter()
    partition_hits: dict[str, Counter[int]] = defaultdict(Counter)

    selected_items = [
        item
        for item in candidate_index["samples"]
        if args.partition is None
        or lineage_samples[item["sample_id"]]["evaluation_partition"] == args.partition
    ]
    for item in selected_items:
        run = runs[item["sample_id"]]
        candidate_output = load_json(repo_path(item["path"]))
        facts = load_json(repo_path(run["facts"]["path"]))
        ref_to_rank: dict[str, int] = {}
        for candidate in candidate_output["candidates"]:
            for function_ref in candidate["function_refs"]:
                ref_to_rank[function_ref] = candidate["rank"]
        candidate_refs = set(ref_to_rank)
        focuses = build_oracle(facts, candidate_refs)
        for focus in focuses:
            matching = [ref_to_rank[ref] for ref in focus["oracle_function_refs"] if ref in ref_to_rank]
            focus["best_rank"] = min(matching) if matching else None
            if matching:
                focus_ranks.append(min(matching))

        known_focuses = [focus for focus in focuses if focus["oracle_function_refs"]]
        best_ranks = [focus["best_rank"] for focus in known_focuses if focus["best_rank"] is not None]
        best_rank = min(best_ranks) if best_ranks else None
        all_focuses_in_universe = bool(focuses) and len(known_focuses) == len(focuses)
        if not focuses:
            status = "no_focus_oracle"
        elif not known_focuses:
            status = "no_external_entrypoint_oracle"
        elif not all_focuses_in_universe:
            status = "partial_external_entrypoint_oracle"
        else:
            status = "complete_external_entrypoint_oracle"
        status_counts[status] += 1
        if best_rank is not None:
            ranks.append(best_rank)

        cohort = item["source_cohort"]
        partition = lineage_samples[item["sample_id"]]["evaluation_partition"]
        cohort_totals[cohort] += 1
        partition_totals[partition] += 1
        for k in (1, 5, 10):
            if best_rank is not None and best_rank <= k:
                cohort_hits[cohort][k] += 1
                partition_hits[partition][k] += 1

        candidate_count = len(candidate_output["candidates"])
        candidate_counts.append(candidate_count)
        samples.append(
            {
                "sample_id": item["sample_id"],
                "case_id": item["case_id"],
                "source_cohort": cohort,
                "evaluation_partition": partition,
                "candidate_count": candidate_count,
                "oracle_status": status,
                "focus_count": len(focuses),
                "focuses_with_oracle": len(known_focuses),
                "best_rank": best_rank,
                "top_1": best_rank is not None and best_rank <= 1,
                "top_5": best_rank is not None and best_rank <= 5,
                "top_10": best_rank is not None and best_rank <= 10,
                "all_focuses_in_candidate_universe": all_focuses_in_universe,
                "focuses": focuses,
            }
        )

    denominators = {
        "all_cases": len(samples),
        "cases_with_entrypoint_oracle": sum(item["best_rank"] is not None for item in samples),
        "focuses": sum(item["focus_count"] for item in samples),
        "focuses_with_entrypoint_oracle": sum(item["focuses_with_oracle"] for item in samples),
    }
    summary = {
        "sample_count": len(samples),
        "oracle_status_counts": dict(sorted(status_counts.items())),
        "candidate_universe_case_recall": {
            "numerator": sum(item["best_rank"] is not None for item in samples),
            "denominator": len(samples),
        },
        "candidate_universe_all_focus_recall": {
            "numerator": sum(item["all_focuses_in_candidate_universe"] for item in samples),
            "denominator": len(samples),
        },
        "ranked_case_recall": {
            f"top_{k}": {
                "numerator": sum(item["best_rank"] is not None and item["best_rank"] <= k for item in samples),
                "denominator": len(samples),
            }
            for k in (1, 5, 10)
        },
        "candidate_burden": {
            "total": sum(candidate_counts),
            "median": median(candidate_counts),
            "p95": percentile(candidate_counts, 0.95),
            "max": max(candidate_counts, default=0),
        },
        "rank_distribution_for_recovered_cases": {
            "median": median(ranks) if ranks else None,
            "p95": percentile(ranks, 0.95) if ranks else None,
            "max": max(ranks, default=None),
            "mean_reciprocal_rank": (
                sum(1 / rank for rank in ranks) / len(samples) if samples else 0
            ),
        },
        "cohorts": {
            cohort: {
                "cases": count,
                **{
                    f"top_{k}": {
                        "numerator": cohort_hits[cohort][k],
                        "denominator": count,
                    }
                    for k in (1, 5, 10)
                },
            }
            for cohort, count in sorted(cohort_totals.items())
        },
        "evaluation_partitions": {
            partition: {
                "cases": count,
                **{
                    f"top_{k}": {
                        "numerator": partition_hits[partition][k],
                        "denominator": count,
                    }
                    for k in (1, 5, 10)
                },
            }
            for partition, count in sorted(partition_totals.items())
        },
    }
    output = {
        "schema_version": 1,
        "purpose": "candidate recall and burden; not detector recall",
        "selected_partition": args.partition,
        "candidate_index": rel(candidate_index_path),
        "candidate_index_sha256": sha256_file(candidate_index_path),
        "run_index": rel(run_index_path),
        "run_index_sha256": sha256_file(run_index_path),
        "input_lineage_audit": rel(lineage_path),
        "input_lineage_audit_sha256": sha256_file(lineage_path),
        "oracle_protocol": {
            "separation": "oracle is read only by this evaluator, never by candidate generation",
            "external_focus": "an external target focus is the exact candidate oracle",
            "internal_focus": (
                "the oracle is the set of target external entrypoints reverse-reachable from "
                "the known focus in the frozen source-derived capsules"
            ),
            "case_hit": "the best-ranked valid entrypoint across all focus propositions",
            "warning": (
                "reverse reachability is an over-approximation and may contain benign callers; "
                "top-k here measures path candidate recovery, not a vulnerability verdict"
            ),
        },
        "denominators": denominators,
        "summary": summary,
        "samples": samples,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print(summary)


if __name__ == "__main__":
    main()
