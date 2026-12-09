#!/usr/bin/env python3
"""Audit whether reused compilation contexts can support focus-free research.

This audit deliberately separates three questions that are easy to conflate:

1. Does the plan cover every source registered for the case?
2. Was a compilation unit assembled from registered sources because a known
   navigation location was missing from the frozen contexts?
3. Is the candidate index itself independent of the focus projection?

The third property is established from the extractor control flow and checked
again by comparing candidate-index identities with the source aliases bound by
the plan.  It does not turn a focus-conditioned context into a blind context.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from common import EXP_DIR, REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


MANIFEST = REPO_ROOT / "datasets/manifest.json"
PLAN_INDEX = REPO_ROOT / "experiments/19-lane-only-unified-replay/config/plan-index-v1.json"
RUN_INDEX = (
    REPO_ROOT
    / "experiments/19-lane-only-unified-replay/results/lane-only-v1/run-index.json"
)
OUTPUT = EXP_DIR / "evaluation/input-lineage-audit-v1.json"


def source_paths(facts: dict[str, Any]) -> dict[str, str]:
    return {item["id"]: item["path"] for item in facts["sources"]}


def main() -> None:
    manifest = load_json(MANIFEST)
    cases = {item["case_id"]: item for item in manifest["cases"]}
    plan_index = load_json(PLAN_INDEX)
    run_index = load_json(RUN_INDEX)
    runs = {item["sample_id"]: item for item in run_index["samples"]}

    samples: list[dict[str, Any]] = []
    conditioning_counts: Counter[str] = Counter()
    source_coverage_counts: Counter[str] = Counter()
    basis_counts: Counter[str] = Counter()

    for item in plan_index["samples"]:
        sample_id = item["sample_id"]
        case = cases[item["case_id"]]
        plan_path = repo_path(item["plan"])
        plan = load_json(plan_path)
        run = runs[sample_id]
        facts_path = repo_path(run["facts"]["path"])
        facts = load_json(facts_path)

        registered = {source["path"] for source in case["source_files"]}
        public_reproductions = {
            source["path"]
            for source in case["source_files"]
            if "public-reproduction" in source.get("source_flags", [])
        }
        eligible_targets = registered - public_reproductions
        targets = {
            path
            for unit in plan["compilation_units"]
            for path in unit["target_source_paths"]
        }
        omitted = sorted(eligible_targets - targets)
        extras = sorted(targets - eligible_targets)
        coverage = "exact" if not omitted and not extras else "mismatch"
        source_coverage_counts[coverage] += 1

        bases = Counter(unit.get("source_tree_basis", "unspecified") for unit in plan["compilation_units"])
        basis_counts.update(bases)
        navigation_fallback_units = [
            unit["unit_id"]
            for unit in plan["compilation_units"]
            if unit.get("source_tree_basis") == "registered_sources"
            and item["source_cohort"] == "experiment_17"
            and not item.get("plan_replacement", False)
        ]

        if navigation_fallback_units:
            conditioning = "known_navigation_fallback"
        elif item.get("plan_replacement", False):
            conditioning = "versioned_infrastructure_repair"
        elif item["source_cohort"] == "experiment_16":
            conditioning = "all_registered_roots_after_development"
        else:
            conditioning = "registry_wide_frozen_contexts"
        conditioning_counts[conditioning] += 1

        if conditioning == "all_registered_roots_after_development":
            evaluation_partition = "development"
        elif conditioning == "known_navigation_fallback":
            evaluation_partition = "context_conditioned"
        else:
            evaluation_partition = "context_neutral_validation"

        source_by_id = source_paths(facts)
        indexed_target_paths = {
            source_by_id[record["source_ref"]["source_id"]]
            for record in facts["function_index"]
            if record["target_scope"] == "target" and record.get("source_ref")
        }
        indexed_registered_paths = sorted(indexed_target_paths & registered)
        indexed_nonregistered_paths = sorted(indexed_target_paths - registered)

        samples.append(
            {
                "sample_id": sample_id,
                "case_id": item["case_id"],
                "source_cohort": item["source_cohort"],
                "plan": rel(plan_path),
                "plan_sha256": sha256_file(plan_path),
                "facts": rel(facts_path),
                "facts_sha256": sha256_file(facts_path),
                "plan_replacement": bool(item.get("plan_replacement", False)),
                "context_conditioning": conditioning,
                "evaluation_partition": evaluation_partition,
                "source_coverage": coverage,
                "registered_source_count": len(registered),
                "eligible_target_source_count": len(eligible_targets),
                "excluded_public_reproduction_sources": sorted(public_reproductions),
                "target_source_count": len(targets),
                "omitted_registered_sources": omitted,
                "extra_target_sources": extras,
                "compilation_unit_count": len(plan["compilation_units"]),
                "source_tree_basis_counts": dict(sorted(bases.items())),
                "navigation_fallback_units": navigation_fallback_units,
                "indexed_function_count": len(facts["function_index"]),
                "indexed_target_function_count": sum(
                    record["target_scope"] == "target" for record in facts["function_index"]
                ),
                "indexed_registered_source_count": len(indexed_registered_paths),
                "indexed_registered_sources": indexed_registered_paths,
                "indexed_nonregistered_target_sources": indexed_nonregistered_paths,
            }
        )

    output = {
        "schema_version": 1,
        "purpose": "audit reused compilation contexts before focus-free candidate generation",
        "dataset_manifest": rel(MANIFEST),
        "dataset_manifest_sha256": sha256_file(MANIFEST),
        "plan_index": rel(PLAN_INDEX),
        "plan_index_sha256": sha256_file(PLAN_INDEX),
        "run_index": rel(RUN_INDEX),
        "run_index_sha256": sha256_file(RUN_INDEX),
        "method": {
            "candidate_view_allowlist": [
                "case_id",
                "compilation_units",
                "sources",
                "function_index",
            ],
            "excluded_focus_dependent_fields": [
                "capsules",
                "functions",
                "guards",
                "effects",
                "call_edges",
                "data_edges",
                "lifecycle_facts",
                "unresolved",
            ],
            "function_index_control_flow": (
                "all compilation units are compiled; all functions are indexed and analyzed; "
                "function_index is produced before focus capsules are projected"
            ),
            "caveat": (
                "focus-independent indexing does not neutralize a compilation root that was "
                "introduced because a known navigation location was missing"
            ),
        },
        "summary": {
            "sample_count": len(samples),
            "source_coverage_counts": dict(sorted(source_coverage_counts.items())),
            "context_conditioning_counts": dict(sorted(conditioning_counts.items())),
            "source_tree_basis_counts": dict(sorted(basis_counts.items())),
            "known_navigation_fallback_cases": sum(
                item["context_conditioning"] == "known_navigation_fallback" for item in samples
            ),
            "versioned_infrastructure_repair_cases": sum(
                item["context_conditioning"] == "versioned_infrastructure_repair" for item in samples
            ),
            "evaluation_partition_counts": dict(
                sorted(Counter(item["evaluation_partition"] for item in samples).items())
            ),
            "all_eligible_target_paths_covered_cases": sum(
                item["source_coverage"] == "exact" for item in samples
            ),
        },
        "samples": samples,
    }
    write_json(OUTPUT, output)
    print(rel(OUTPUT))
    print(output["summary"])


if __name__ == "__main__":
    main()
