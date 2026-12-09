#!/usr/bin/env python3
"""Build the final experiment-22 acceptance and comparison summary."""

from __future__ import annotations

import argparse
import math
from pathlib import Path
from statistics import mean, median
from typing import Any

from common import EXP_DIR, REPO_ROOT, load_json, rel, sha256_file, write_json


STORE_RUNS = [
    EXP_DIR / "results/development-stores-v1/run-index.json",
    EXP_DIR / "results/validation-stores-v1/run-index.json",
    EXP_DIR / "results/conditioned-stores-v1/run-index.json",
]
VIEW_RUNS = [
    EXP_DIR / "results/development-views-v2/run-index.json",
    EXP_DIR / "results/validation-views-v1/run-index.json",
    EXP_DIR / "results/conditioned-views-v1/run-index.json",
]
STRUCTURE = [
    EXP_DIR / "evaluation/development-structure-v2.json",
    EXP_DIR / "evaluation/validation-structure-v1.json",
    EXP_DIR / "evaluation/conditioned-structure-v1.json",
]
DEV_STABILITY = EXP_DIR / "evaluation/development-stability-v2.json"
DEV_TYPED = EXP_DIR / "evaluation/development-typed-v2.json"
VALIDATION_RAW = EXP_DIR / "evaluation/validation-typed-v1.json"
VALIDATION_GAPS = EXP_DIR / "evaluation/validation-gap-diagnosis-v1.json"
VALIDATION_CORRECTED = EXP_DIR / "evaluation/validation-recovered-root-sensitivity-v1.json"
EXP21_CORRECTED = EXP_DIR / "evaluation/experiment21-recovered-root-baseline-v1.json"
PAGE3 = EXP_DIR / "evaluation/validation-continuation-page3-recovered-root-v1.json"
PAGE4 = EXP_DIR / "evaluation/validation-continuation-page4-recovered-root-v1.json"
CONDITIONED = EXP_DIR / "evaluation/conditioned-recovered-root-v1.json"
FREEZE = EXP_DIR / "config/regression-freeze-v1.json"
EXP20_LANES = (
    REPO_ROOT
    / "experiments/20-automatic-candidate-generation/results/candidate-lanes-v3/run-index.json"
)
EXP21_RUN = REPO_ROOT / "experiments/21-on-demand-path-facts/results/full-v1/run-index.json"


def distribution(values: list[float | int]) -> dict[str, Any]:
    ordered = sorted(values)
    return {
        "count": len(ordered),
        "total": sum(ordered),
        "mean": mean(ordered),
        "median": median(ordered),
        "p95": ordered[math.ceil(0.95 * len(ordered)) - 1],
        "max": ordered[-1],
    }


def artifact(path: Path) -> dict[str, Any]:
    return {"path": rel(path), "sha256": sha256_file(path), "bytes": path.stat().st_size}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    store_runs = [load_json(path) for path in STORE_RUNS]
    view_runs = [load_json(path) for path in VIEW_RUNS]
    structures = [load_json(path) for path in STRUCTURE]
    store_bytes = sum(item["store_bytes"] for item in store_runs)
    samples = sum(item["sample_count"] for item in store_runs)
    candidates = [
        (sample, candidate)
        for run in view_runs
        for sample in run["samples"]
        if sample["status"] == "success"
        for candidate in sample["candidates"]
    ]
    payload_bytes = [candidate["view"]["bytes"] for _, candidate in candidates]
    payload_ratios = [
        candidate["view"]["bytes"] / sample["project_store"]["metrics"]["store_bytes"]
        for sample, candidate in candidates
    ]
    read_ratios = [
        candidate["retrieval"]["loaded_fact_store_bytes"]
        / candidate["retrieval"]["complete_store_bytes"]
        for _, candidate in candidates
    ]
    valid_views = sum(item["valid_views"] for item in structures)
    caller_views = sum(item["entry_caller_complete_views"] for item in structures)
    closed_views = sum(item["reference_closed_views"] for item in structures)
    dev = load_json(DEV_TYPED)
    raw = load_json(VALIDATION_RAW)
    gaps = load_json(VALIDATION_GAPS)
    corrected = load_json(VALIDATION_CORRECTED)
    exp21 = load_json(EXP21_CORRECTED)
    page3 = load_json(PAGE3)
    page4 = load_json(PAGE4)
    conditioned = load_json(CONDITIONED)
    stability = load_json(DEV_STABILITY)
    freeze = load_json(FREEZE)

    exp20 = load_json(EXP20_LANES)
    exp20_facts = sum(
        sample["facts"]["bytes"] for sample in exp20["samples"] if sample["status"] == "success"
    )
    exp20_capsules = sum(
        capsule["bytes"]
        for sample in exp20["samples"]
        if sample["status"] == "success"
        for capsule in sample["capsules"]
    )
    exp21_run = load_json(EXP21_RUN)
    exp21_adaptive = sum(
        candidate["tiers"][candidate["adaptive_tier"]]["bytes"]
        for sample in exp21_run["samples"]
        if sample["status"] == "success"
        for candidate in sample["candidates"]
    )
    initial_view_bytes = sum(payload_bytes)
    validation_payload_median = raw["view_sizes"][
        "payload_to_complete_store_ratio"
    ]["median"]
    raw_top10 = raw["summary"]["top_10"]
    corrected_top10 = corrected["summary"]["top_10"]
    exp21_top10 = exp21["summary"]["top_10"]
    acceptance = {
        "all_project_stores_generated": {
            "threshold": "117/117",
            "observed": f"{samples}/117",
            "passed": samples == 117,
        },
        "all_initial_views_valid": {
            "threshold": "1143/1143",
            "observed": f"{valid_views}/1143",
            "passed": valid_views == 1143,
        },
        "entry_caller_complete": {
            "threshold": 1.0,
            "observed": caller_views / len(candidates),
            "passed": caller_views == len(candidates),
        },
        "reference_closed": {
            "threshold": 1.0,
            "observed": closed_views / len(candidates),
            "passed": closed_views == len(candidates),
        },
        "development_byte_stability": {
            "threshold": 1.0,
            "observed": stability["stability_ratio"],
            "passed": stability["stability_ratio"] == 1.0,
        },
        "frozen_primary_validation_coverage": {
            "threshold": 0.95,
            "observed": raw_top10["typed_obligation_coverage"],
            "passed": raw_top10["typed_obligation_coverage"] >= 0.95,
            "warning": "denominator contains older-lane truncation artifacts and obligations from unrecovered sibling roots",
        },
        "frozen_primary_cross_boundary_coverage": {
            "threshold": 0.90,
            "observed": raw_top10["cross_boundary_typed_obligation_coverage"],
            "passed": raw_top10["cross_boundary_typed_obligation_coverage"] >= 0.90,
        },
        "post_hoc_recovered_root_source_fact_coverage": {
            "threshold": 0.95,
            "observed": corrected_top10["typed_source_obligation_coverage"],
            "passed": corrected_top10["typed_source_obligation_coverage"] >= 0.95,
            "status": "post_hoc sensitivity; does not replace frozen primary",
        },
        "post_hoc_cross_boundary_source_fact_coverage": {
            "threshold": 0.90,
            "observed": corrected_top10[
                "cross_boundary_typed_source_obligation_coverage"
            ],
            "passed": corrected_top10[
                "cross_boundary_typed_source_obligation_coverage"
            ] >= 0.90,
            "status": "post_hoc sensitivity; does not replace frozen primary",
        },
        "all_population_median_payload_ratio": {
            "threshold": 0.15,
            "observed": median(payload_ratios),
            "passed": median(payload_ratios) <= 0.15,
        },
        "validation_only_median_payload_ratio": {
            "threshold": 0.15,
            "observed": validation_payload_median,
            "passed": validation_payload_median <= 0.15,
            "status": "robustness slice",
        },
        "fresh_holdout_coverage": {
            "threshold": 0.90,
            "observed": None,
            "passed": None,
            "status": freeze["exposure_audit"]["holdout_status"],
        },
    }
    output = {
        "schema_version": 1,
        "experiment": "22-shared-fact-store",
        "status": "complete_with_failed_frozen_primary_and_unavailable_holdout",
        "acceptance": acceptance,
        "headline": {
            "project_stores": f"{samples}/117",
            "initial_views": f"{valid_views}/1143",
            "development_typed_coverage": dev["summary"]["top_10"]["typed_obligation_coverage"],
            "frozen_primary_validation_coverage": raw_top10["typed_obligation_coverage"],
            "frozen_primary_cross_boundary_coverage": raw_top10[
                "cross_boundary_typed_obligation_coverage"
            ],
            "corrected_first_page_source_fact_coverage": corrected_top10[
                "typed_source_obligation_coverage"
            ],
            "corrected_first_page_cross_boundary_coverage": corrected_top10[
                "cross_boundary_typed_source_obligation_coverage"
            ],
            "all_population_median_payload_ratio": median(payload_ratios),
            "validation_only_median_payload_ratio": validation_payload_median,
            "fresh_holdout": "unavailable",
        },
        "evaluator_adjudication": {
            "frozen_primary_missing_obligations": gaps["missing_obligations"],
            "older_lane_truncation_artifacts": gaps["upstream_truncation_artifacts"],
            "frozen_primary_substantive_missing": gaps[
                "substantive_missing_obligations"
            ],
            "corrected_oracle_roots": corrected_top10["oracle_roots"],
            "corrected_recovered_roots": corrected_top10["recovered_roots"],
            "corrected_root_recovery": corrected_top10["oracle_root_recovery"],
            "interpretation": "the frozen evaluator mixed layer-1 ranking gaps and old truncation markers into layer-2 obligations; corrected results are reported only as post-hoc sensitivity",
        },
        "comparison_with_experiment_21": {
            "same_corrected_denominator": corrected_top10["obligations"]
            == exp21_top10["obligations"],
            "experiment_21_covered": exp21_top10["covered_obligations"],
            "experiment_22_covered": corrected_top10["covered_obligations"],
            "obligations": corrected_top10["obligations"],
            "experiment_21_coverage": exp21_top10[
                "typed_source_obligation_coverage"
            ],
            "experiment_22_coverage": corrected_top10[
                "typed_source_obligation_coverage"
            ],
            "additional_obligations_recovered": corrected_top10[
                "covered_obligations"
            ] - exp21_top10["covered_obligations"],
        },
        "continuation_sensitivity": {
            "first_page": corrected_top10["typed_source_obligation_coverage"],
            "third_page": page3["summary"]["top_10"][
                "typed_source_obligation_coverage"
            ],
            "fourth_page": page4["summary"]["top_10"][
                "typed_source_obligation_coverage"
            ],
            "fourth_page_covered": page4["summary"]["top_10"][
                "covered_obligations"
            ],
            "obligations": page4["summary"]["top_10"]["obligations"],
            "warning": "later pages are cumulative and do not replace first-page payload or coverage metrics",
        },
        "conditioned_supplement": conditioned["summary"]["top_10"],
        "data_volume": {
            "shared_fact_store_bytes": store_bytes,
            "initial_view_bytes": initial_view_bytes,
            "combined_store_and_initial_views_bytes": store_bytes + initial_view_bytes,
            "payload_ratio_distribution": distribution(payload_ratios),
            "read_ratio_distribution": distribution(read_ratios),
            "experiment_20_combined_facts_bytes": exp20_facts,
            "experiment_20_candidate_capsule_bytes": exp20_capsules,
            "experiment_20_combined_bytes": exp20_facts + exp20_capsules,
            "experiment_21_adaptive_view_bytes": exp21_adaptive,
            "view_bytes_vs_candidate_capsules_ratio": initial_view_bytes / exp20_capsules,
            "combined_exp22_vs_combined_exp20_ratio": (store_bytes + initial_view_bytes)
            / (exp20_facts + exp20_capsules),
            "initial_views_vs_exp21_adaptive_ratio": initial_view_bytes / exp21_adaptive,
        },
        "artifacts": [
            artifact(path)
            for path in [
                FREEZE,
                DEV_TYPED,
                VALIDATION_RAW,
                VALIDATION_GAPS,
                VALIDATION_CORRECTED,
                EXP21_CORRECTED,
                PAGE3,
                PAGE4,
                CONDITIONED,
                DEV_STABILITY,
                *STRUCTURE,
            ]
        ],
    }
    write_json(output_path, output)
    print(rel(output_path))
    print(output["headline"])
    print({"status": output["status"], "data_volume": output["data_volume"]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
