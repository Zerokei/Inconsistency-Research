#!/usr/bin/env python3
"""Build the machine-readable experiment-21 acceptance summary."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from common import EXP_DIR, load_json, rel, repo_path, sha256_file, write_json


FULL_RUN = EXP_DIR / "results/full-v1/run-index.json"
FREEZE = EXP_DIR / "config/validation-freeze-v1.json"
DEVELOPMENT = EXP_DIR / "evaluation/development-fact-recovery-v1.json"
DEVELOPMENT_TYPED = EXP_DIR / "evaluation/development-typed-obligations-v1.json"
STABILITY = EXP_DIR / "evaluation/development-byte-stability-v1.json"
STRUCTURE = EXP_DIR / "evaluation/full-structure-audit-v1.json"
VALIDATION = EXP_DIR / "evaluation/context-neutral-validation-v1.json"
SUPPLEMENT = EXP_DIR / "evaluation/context-conditioned-supplement-v1.json"
GAP_AUDIT = EXP_DIR / "evaluation/validation-gap-audit-v1.json"
BOUNDARY_DIAGNOSIS = EXP_DIR / "evaluation/boundary-gap-diagnosis-v1.json"
OUTPUT = EXP_DIR / "evaluation/acceptance-v1.json"


def binding(path: Path) -> dict[str, Any]:
    return {
        "path": rel(path),
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
    }


def main() -> int:
    full_run = load_json(FULL_RUN)
    freeze = load_json(FREEZE)
    development = load_json(DEVELOPMENT)
    development_typed = load_json(DEVELOPMENT_TYPED)
    stability = load_json(STABILITY)
    structure = load_json(STRUCTURE)
    validation = load_json(VALIDATION)
    supplement = load_json(SUPPLEMENT)
    gap_audit = load_json(GAP_AUDIT)
    boundary_diagnosis = load_json(BOUNDARY_DIAGNOSIS)

    caller_total = 0
    caller_complete = 0
    source_capsule_bytes = 0
    adaptive_bytes = 0
    for sample in full_run["samples"]:
        for candidate in sample["candidates"]:
            caller_total += 1
            source_capsule_bytes += candidate["source_capsule_bytes"]
            adaptive_record = candidate["tiers"][candidate["adaptive_tier"]]
            adaptive_bytes += adaptive_record["bytes"]
            direct = load_json(repo_path(candidate["tiers"]["direct"]["path"]))
            caller_ref = direct["entrypoint"]["caller_principal_ref"]
            principal = next(
                (
                    item
                    for item in direct["principal_candidates"]
                    if item["variable_ref"] == caller_ref
                ),
                None,
            )
            caller_complete += int(
                bool(
                    principal
                    and principal["expression"] == "msg.sender"
                    and "entry_caller" in principal["observed_roles"]
                    and principal["semantic_role"] == "unresolved"
                )
            )

    development_counts = development["tier_summary"]["adaptive"]
    development_eligible = (
        development_counts["passed"] + development_counts["fact_missing"]
    )
    development_coverage = development_counts["passed"] / development_eligible
    development_typed_top10 = development_typed["summary"]["adaptive"]["top_10"]
    validation_top10 = validation["summary"]["adaptive"]["top_10"]
    boundary_top10 = validation["summary"]["boundary"]["top_10"]
    adaptive_ratio = validation["view_sizes"]["adaptive"]["source_capsule_ratio"]
    supplement_top10 = supplement["summary"]["adaptive"]["top_10"]

    checks = {
        "all_cases_success": full_run["status_counts"] == {"success": 117},
        "all_top10_candidate_views": (
            full_run["candidate_count"] == 1143
            and structure["checked_views"] == 3429
            and structure["failure_count"] == 0
        ),
        "entrypoint_and_entry_caller_100_percent": caller_complete == caller_total,
        "development_adaptive_fact_coverage_at_least_90_percent": (
            development_coverage >= 0.9
        ),
        "validation_top10_recovered_typed_obligation_coverage_at_least_90_percent": (
            validation_top10["typed_obligation_coverage"] >= 0.9
        ),
        "cross_boundary_typed_obligation_coverage_at_least_85_percent": (
            validation_top10["cross_boundary_typed_obligation_coverage"] >= 0.85
        ),
        "adaptive_median_byte_ratio_at_most_25_percent": (
            adaptive_ratio["median"] <= 0.25
        ),
        "development_byte_stability_100_percent": (
            stability["view_match_rate"] == 1.0
            and stability["adaptive_tier_match_rate"] == 1.0
        ),
    }
    output = {
        "schema_version": 1,
        "experiment": "21-on-demand-path-facts",
        "status": "complete_with_failed_primary_acceptance",
        "frozen_v1_accepted": all(checks.values()),
        "model_calls": 0,
        "checks": checks,
        "population": {
            "cases": full_run["sample_count"],
            "candidates": full_run["candidate_count"],
            "views": structure["checked_views"],
            "development_cases": 26,
            "context_neutral_validation_cases": validation["sample_count"],
            "context_conditioned_cases": supplement["sample_count"],
        },
        "development": {
            "ranking_gap_checks": development_counts["candidate_ranking_gap"],
            "eligible_fact_checks": development_eligible,
            "passed_fact_checks": development_counts["passed"],
            "fact_coverage": development_coverage,
            "typed_top10_obligations": development_typed_top10["obligations"],
            "typed_top10_covered": development_typed_top10["covered_obligations"],
            "typed_top10_coverage": development_typed_top10[
                "typed_obligation_coverage"
            ],
            "stable_views": stability["matching_views"],
            "compared_views": stability["compared_views"],
        },
        "context_neutral_validation": {
            "candidate_recovered_top_1": validation["summary"]["adaptive"]["top_1"][
                "candidate_recovered_cases"
            ],
            "candidate_recovered_top_5": validation["summary"]["adaptive"]["top_5"][
                "candidate_recovered_cases"
            ],
            "candidate_recovered_top_10": validation_top10[
                "candidate_recovered_cases"
            ],
            "adaptive_top10_complete_cases": validation_top10["complete_cases"],
            "adaptive_top10_obligations": validation_top10["obligations"],
            "adaptive_top10_covered": validation_top10["covered_obligations"],
            "adaptive_top10_coverage": validation_top10[
                "typed_obligation_coverage"
            ],
            "adaptive_cross_boundary_obligations": validation_top10[
                "cross_boundary_obligations"
            ],
            "adaptive_cross_boundary_covered": validation_top10[
                "cross_boundary_covered_obligations"
            ],
            "adaptive_cross_boundary_coverage": validation_top10[
                "cross_boundary_typed_obligation_coverage"
            ],
            "boundary_top10_coverage": boundary_top10[
                "typed_obligation_coverage"
            ],
            "entry_caller_complete_recovered_cases": validation_top10[
                "entry_caller_complete_cases"
            ],
        },
        "context_conditioned_supplement": {
            "candidate_recovered_top_10": supplement_top10[
                "candidate_recovered_cases"
            ],
            "adaptive_top10_obligations": supplement_top10["obligations"],
            "adaptive_top10_covered": supplement_top10["covered_obligations"],
            "adaptive_top10_coverage": supplement_top10[
                "typed_obligation_coverage"
            ],
        },
        "size": {
            "source_capsule_bytes": source_capsule_bytes,
            "adaptive_view_bytes": adaptive_bytes,
            "adaptive_total_ratio": adaptive_bytes / source_capsule_bytes,
            "adaptive_total_reduction": 1 - adaptive_bytes / source_capsule_bytes,
            "validation_per_candidate_ratio": adaptive_ratio,
            "validation_top10_cumulative_bytes_per_case": validation_top10[
                "cumulative_bytes_per_case"
            ],
        },
        "entry_callers": {
            "complete": caller_complete,
            "total": caller_total,
        },
        "gap_attribution": gap_audit["top_10"],
        "boundary_gap_diagnosis": {
            "missing_obligations": boundary_diagnosis["missing_obligations"],
            "reason_counts": boundary_diagnosis["reason_counts"],
        },
        "bindings": [
            binding(path)
            for path in (
                FREEZE,
                FULL_RUN,
                DEVELOPMENT,
                DEVELOPMENT_TYPED,
                STABILITY,
                STRUCTURE,
                VALIDATION,
                SUPPLEMENT,
                GAP_AUDIT,
                BOUNDARY_DIAGNOSIS,
            )
        ],
        "interpretation": {
            "fact_coverage_not_vulnerability_recall": True,
            "ranking_gaps_belong_to_experiment_20": True,
            "expected_authorization_recovered": False,
            "vulnerability_verdicts_emitted": False,
            "post_validation_tuning": False,
        },
        "freeze_acceptance": freeze["acceptance"],
    }
    write_json(OUTPUT, output)
    print(rel(OUTPUT))
    print(
        {
            "frozen_v1_accepted": output["frozen_v1_accepted"],
            "checks": checks,
            "validation_coverage": validation_top10[
                "typed_obligation_coverage"
            ],
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
