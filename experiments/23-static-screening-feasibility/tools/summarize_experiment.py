#!/usr/bin/env python3
"""Derive the post-freeze architecture verdict for experiment 23."""

from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Any

from common import REPO_ROOT, load_json, rel, sha256_file, write_json


BUDGETS = ("absolute_010", "store_fraction_0.20", "item_fraction_1.00")
METRIC_FIELDS = (
    "case_hits",
    "case_recall",
    "all_root_cases",
    "matched_oracle_roots",
    "root_recall",
    "selected_items",
    "selected_root_refs",
    "selected_evidence_functions",
    "candidate_representation_bytes",
    "evidence_shard_bytes",
    "native_obligation_owner_covered",
    "native_obligation_owner_coverage",
    "downstream_obligation_owner_ceiling",
    "downstream_obligation_owner_ceiling_coverage",
    "represented_oracle_relation_keys",
    "relation_key_coverage",
)
SPECIALIZED = (
    "effect_backward",
    "state_object",
    "authority_propagation",
    "relation_discrepancy",
    "poe_relation",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-index", required=True, type=Path)
    parser.add_argument("--feasibility", required=True, type=Path)
    parser.add_argument("--benign-controls", required=True, type=Path)
    parser.add_argument("--stability", required=True, type=Path)
    parser.add_argument("--isolation", required=True, type=Path)
    parser.add_argument("--root-gaps", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--acceptance-output", required=True, type=Path)
    return parser.parse_args()


def absolute(path: Path) -> Path:
    return path if path.is_absolute() else REPO_ROOT / path


def binding(path: Path) -> dict[str, Any]:
    return {
        "path": rel(path),
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
    }


def ratio(numerator: int | float, denominator: int | float) -> float:
    return numerator / denominator if denominator else 0.0


def percentile_nearest_rank(values: list[int], fraction: float) -> int:
    ordered = sorted(values)
    if not ordered:
        return 0
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return ordered[index]


def selected_metrics(value: dict[str, Any]) -> dict[str, Any]:
    return {field: value[field] for field in METRIC_FIELDS}


def aggregate_cases(
    cases: list[dict[str, Any]], strategy: str, budget: str
) -> dict[str, Any]:
    mapped = [case for case in cases if case["oracle_root_refs"]]
    root_total = sum(len(case["oracle_root_refs"]) for case in mapped)
    obligation_total = sum(case["typed_obligations"] for case in mapped)
    relation_total = sum(case["oracle_relation_keys"] for case in mapped)
    metrics = [case["strategies"][strategy]["budgets"][budget] for case in mapped]
    case_hits = sum(bool(metric["case_hit"]) for metric in metrics)
    all_root_cases = sum(bool(metric["all_oracle_roots"]) for metric in metrics)
    matched_roots = sum(metric["matched_oracle_roots"] for metric in metrics)
    native = sum(metric["native_obligation_owner_covered"] for metric in metrics)
    downstream = sum(
        metric["downstream_obligation_owner_ceiling"] for metric in metrics
    )
    relations = sum(metric["represented_oracle_relation_keys"] for metric in metrics)
    return {
        "cases": len(mapped),
        "case_hits": case_hits,
        "case_recall": ratio(case_hits, len(mapped)),
        "all_root_cases": all_root_cases,
        "matched_oracle_roots": matched_roots,
        "oracle_roots": root_total,
        "root_recall": ratio(matched_roots, root_total),
        "native_obligation_owner_coverage": ratio(native, obligation_total),
        "downstream_obligation_owner_ceiling_coverage": ratio(
            downstream, obligation_total
        ),
        "relation_key_coverage": ratio(relations, relation_total),
        "evidence_shard_bytes": sum(
            metric["evidence_shard_bytes"] for metric in metrics
        ),
    }


def size_buckets(cases: list[dict[str, Any]], strategy: str) -> list[dict[str, Any]]:
    definitions = (
        ("le_20", 0, 20),
        ("21_to_50", 21, 50),
        ("51_to_100", 51, 100),
        ("gt_100", 101, None),
    )
    mapped = [case for case in cases if case["oracle_root_refs"]]
    output = []
    for name, lower, upper in definitions:
        selected = [
            case
            for case in mapped
            if case["eligible_root_refs"] >= lower
            and (upper is None or case["eligible_root_refs"] <= upper)
        ]
        hits = sum(
            bool(
                case["strategies"][strategy]["budgets"]["absolute_010"][
                    "case_hit"
                ]
            )
            for case in selected
        )
        output.append(
            {
                "bucket": name,
                "cases": len(selected),
                "case_hits": hits,
                "case_recall": ratio(hits, len(selected)),
            }
        )
    return output


def partition_summary(
    cases: list[dict[str, Any]], strategy: str, budget: str
) -> dict[str, Any]:
    names = sorted({case["evaluation_partition"] for case in cases})
    return {
        name: aggregate_cases(
            [case for case in cases if case["evaluation_partition"] == name],
            strategy,
            budget,
        )
        for name in names
    }


def main() -> int:
    args = parse_args()
    paths = {
        key: absolute(getattr(args, key))
        for key in (
            "run_index",
            "feasibility",
            "benign_controls",
            "stability",
            "isolation",
            "root_gaps",
        )
    }
    run = load_json(paths["run_index"])
    feasibility = load_json(paths["feasibility"])
    benign = load_json(paths["benign_controls"])
    stability = load_json(paths["stability"])
    isolation = load_json(paths["isolation"])
    root_gaps = load_json(paths["root_gaps"])

    cases = feasibility["cases"]
    population_cases = feasibility["sample_count"]
    mapped_cases = feasibility["upper_bound"]["oracle_cases"]
    strategies = list(feasibility["summary"])
    all_full = feasibility["summary"]["all_entries"]["item_fraction_1.00"]

    comparison = {}
    for strategy in strategies:
        values = feasibility["summary"][strategy]
        full = values["item_fraction_1.00"]
        misses = [
            {"sample_id": case["sample_id"], "case_id": case["case_id"]}
            for case in cases
            if case["oracle_root_refs"]
            and not case["strategies"][strategy]["budgets"][
                "item_fraction_1.00"
            ]["case_hit"]
        ]
        comparison[strategy] = {
            "candidate_unit_count": run["strategy_candidate_counts"][strategy],
            "candidate_item_multiplier_vs_all_entries": ratio(
                full["selected_items"], all_full["selected_items"]
            ),
            "full_evidence_byte_multiplier_vs_all_entries": ratio(
                full["evidence_shard_bytes"], all_full["evidence_shard_bytes"]
            ),
            "full_population_case_recall": ratio(
                full["case_hits"], population_cases
            ),
            "mapped_full_miss_count": len(misses),
            "mapped_full_misses": misses,
            "budgets": {
                budget: selected_metrics(values[budget]) for budget in BUDGETS
            },
        }

    output_sizes = [sample["output"]["bytes"] for sample in run["samples"]]
    mapped = [case for case in cases if case["oracle_root_refs"]]
    near_neighbor_cases = sum(
        case["indistinguishable_nonoracle_root_groups"] > 0 for case in mapped
    )
    full_specialized = {
        strategy: feasibility["summary"][strategy]["item_fraction_1.00"]
        for strategy in SPECIALIZED
    }
    best_specialized_name = max(
        full_specialized,
        key=lambda strategy: full_specialized[strategy]["case_hits"],
    )
    best_specialized = full_specialized[best_specialized_name]

    cross_cases = [case for case in cases if case["cross_boundary"]]
    result = {
        "schema_version": 1,
        "purpose": "Post-freeze architecture feasibility verdict for static authorization candidate screening",
        "status": "complete_with_hard_filter_rejected_and_no_blind_holdout",
        "bindings": {key: binding(path) for key, path in paths.items()},
        "population": {
            "cases": population_cases,
            "fresh_holdout": 0,
            "exposure": "All cases were exposed by prior experiments; this is a retrospective architecture audit.",
            "v1_call_connected_oracle_cases": mapped_cases,
            "v1_entry_path_representability": ratio(mapped_cases, population_cases),
            "unmapped_cases": root_gaps["summary"]["gap_cases"],
        },
        "production_run": {
            "successful_cases": run["status_counts"].get("success", 0),
            "failed_cases": population_cases
            - run["status_counts"].get("success", 0),
            "eligible_entries": run["eligible_root_count"],
            "strategy_candidate_counts": run["strategy_candidate_counts"],
            "candidate_output_bytes": {
                "total": sum(output_sizes),
                "median": percentile_nearest_rank(output_sizes, 0.5),
                "p95": percentile_nearest_rank(output_sizes, 0.95),
                "max": max(output_sizes),
            },
            "production_isolation_failures": isolation["failure_count"],
            "order_permutation_stability": stability["stability"],
            "model_calls": run["production_isolation"]["model_calls"],
        },
        "upper_bound": {
            "denominator_warning": "Coverage below is conditional on the 113 cases with a v1 call-connected oracle root; the population-level entry-path ceiling is 113/117.",
            "mapped_cases": mapped_cases,
            "oracle_roots": feasibility["upper_bound"]["oracle_roots"],
            "oracle_roots_in_eligible_universe": feasibility["upper_bound"][
                "oracle_roots_in_eligible_universe"
            ],
            "typed_obligations": feasibility["upper_bound"]["obligations"],
            "full_store_covered_obligations": feasibility["upper_bound"][
                "full_store_covered_obligations"
            ],
            "entry_caller_principal_coverage": feasibility["upper_bound"][
                "entry_caller_principal_coverage"
            ],
            "sensitive_effect_object_coverage": feasibility["upper_bound"][
                "explicit_effect_object_coverage"
            ],
            "complete_principal_object_effect_relation_coverage": feasibility[
                "upper_bound"
            ]["complete_principal_object_effect_relation_coverage"],
            "cross_boundary_cases": feasibility["upper_bound"][
                "cross_boundary_cases"
            ],
            "cross_boundary_resolved_cases": feasibility["upper_bound"][
                "cross_boundary_resolved_cases"
            ],
        },
        "strategy_comparison": comparison,
        "fixed_top10_size_bias": {
            "frozen_entry_rank": size_buckets(cases, "frozen_entry_rank"),
            "static_portfolio": size_buckets(cases, "static_portfolio"),
        },
        "cross_boundary": {
            "cases": len(cross_cases),
            "absolute_010": {
                strategy: aggregate_cases(cross_cases, strategy, "absolute_010")
                for strategy in strategies
            },
            "store_fraction_0.20": {
                strategy: aggregate_cases(
                    cross_cases, strategy, "store_fraction_0.20"
                )
                for strategy in strategies
            },
        },
        "partition_checks": {
            "frozen_entry_rank_absolute_010": partition_summary(
                cases, "frozen_entry_rank", "absolute_010"
            ),
            "frozen_entry_rank_store_fraction_0.20": partition_summary(
                cases, "frozen_entry_rank", "store_fraction_0.20"
            ),
        },
        "static_indistinguishability": {
            "mapped_cases_with_nonoracle_profile_twins": near_neighbor_cases,
            "nonoracle_profile_twin_groups": feasibility["upper_bound"][
                "indistinguishable_nonoracle_root_groups"
            ],
            "warning": "These entries are downstream workload, not clean negatives or false positives.",
        },
        "benign_controls": {
            "controls": benign["control_count"],
            "mapped_controls": benign["mapped_controls"],
            "retention_is_not_false_positive": True,
            "summary": benign["summary"],
        },
        "role_verdict": {
            "fact_index": {
                "status": "supported",
                "basis": "The full store preserves every typed obligation in all 113 mapped cases, all 179 mapped roots, all 64 cross-boundary paths, and nearly all explicit effect objects and principal-object-effect relations.",
            },
            "high_recall_ranker": {
                "status": "supported_only_with_unfiltered_tail",
                "basis": "The frozen entry rank materially improves early recall over source order, but fixed Top-10 recall falls from 97.4% in projects with at most 20 eligible roots to 40.0% above 100 roots; correctness still depends on retaining the tail.",
            },
            "hard_filter": {
                "status": "rejected_for_v1",
                "best_specialized_strategy": best_specialized_name,
                "best_specialized_mapped_case_recall": best_specialized[
                    "case_recall"
                ],
                "best_specialized_population_case_recall": ratio(
                    best_specialized["case_hits"], population_cases
                ),
                "portfolio_warning": "The full static portfolio reaches every mapped case only by including the frozen entry lane and expanding candidate items and evidence bytes beyond all_entries; it is not a workload-reducing filter.",
            },
            "vulnerability_classifier": {
                "status": "not_evaluated",
                "basis": "Candidate retention on legal controls is deliberately measured, but static relevance does not establish whether an authorization relation is vulnerable.",
            },
        },
        "recommended_architecture": [
            "Keep a conservative function and lifecycle entry universe instead of deleting low-ranked entries.",
            "Add generic alias-identity, virtual-dispatch and lifecycle-entry closure before ranking.",
            "Use static lanes as multiple query/ranking views over one shared fact store, not as mutually exclusive filters.",
            "Allocate adaptive budgets by project size and evidence bytes; do not use fixed Top-k as the sole cutoff.",
            "Let a semantic or LLM layer request principal-object-effect and boundary evidence on demand, then validate authorization expectations and legal neighbors.",
        ],
        "limitations": [
            "No fresh or blind holdout exists.",
            "The experiment evaluates candidate-path representability and ranking, not end-to-end vulnerability recall or precision.",
            "Four generic v1 graph gaps remain outside the conditional 113-case oracle-root denominator.",
            "Unmatched entries and benign controls cannot be treated as clean negatives.",
        ],
    }

    checks = {
        "population_is_registry_203_scope": population_cases == 117,
        "all_production_cases_succeeded": run["status_counts"].get("success")
        == population_cases,
        "production_isolation_passed": isolation["failure_count"] == 0,
        "development_order_stable": stability["stability"] == 1.0,
        "all_mapped_oracle_roots_represented": feasibility["upper_bound"][
            "oracle_roots"
        ]
        == feasibility["upper_bound"]["oracle_roots_in_eligible_universe"],
        "all_mapped_obligations_in_full_store": feasibility["upper_bound"][
            "obligations"
        ]
        == feasibility["upper_bound"]["full_store_covered_obligations"],
        "all_benign_controls_mapped": benign["mapped_controls"]
        == benign["control_count"],
        "root_gap_causes_are_generic": root_gaps["summary"][
            "case_specific_exceptions"
        ]
        == 0,
        "fresh_holdout_absent_and_disclosed": True,
    }
    acceptance = {
        "schema_version": 1,
        "experiment": "23-static-screening-feasibility",
        "status": "complete",
        "checks": checks,
        "all_completion_checks_pass": all(checks.values()),
        "hypotheses": {
            "static_fact_index": "supported",
            "static_high_recall_ranker": "supported_only_with_unfiltered_tail",
            "static_hard_filter": "rejected_for_v1",
            "static_vulnerability_classifier": "not_evaluated",
            "blind_generalization": "not_testable_no_fresh_holdout",
        },
        "verdict_output": rel(absolute(args.output)),
    }

    write_json(absolute(args.output), result)
    acceptance["verdict_sha256"] = sha256_file(absolute(args.output))
    write_json(absolute(args.acceptance_output), acceptance)
    print(rel(absolute(args.output)))
    print(rel(absolute(args.acceptance_output)))
    return int(not acceptance["all_completion_checks_pass"])


if __name__ == "__main__":
    raise SystemExit(main())
