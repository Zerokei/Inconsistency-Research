#!/usr/bin/env python3
"""Create compact final metrics and a per-case matrix."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/17-generic-expansion-validation"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    coverage = load_json(EXP_DIR / "evaluation/coverage-v1.json")
    selection = load_json(EXP_DIR / "navigation/registry-remainder-v1.json")
    adjudication = load_json(EXP_DIR / "evaluation/gap-adjudication-v1.json")
    generality = load_json(EXP_DIR / "evaluation/generality-audit-v1.json")
    invariance = load_json(EXP_DIR / "evaluation/case-id-invariance-v1.json")
    navigation = load_json(EXP_DIR / "evaluation/navigation-resolution-v2.json")
    run = load_json(EXP_DIR / "results/registry-remainder-v2/run-index.json")

    metadata = {item["sample_id"]: item for item in selection["samples"]}
    decisions = {
        (item["case_id"], item["anchor_id"]): item for item in adjudication["decisions"]
    }
    run_by_sample = {item["sample_id"]: item for item in run["samples"]}
    matrix: list[dict[str, Any]] = []
    by_dataset: dict[str, dict[str, int]] = {}
    required_gap_cases = 0
    required_gap_anchors = 0
    required_gap_cases_with_truncation = 0

    for case in coverage["cases"]:
        meta = metadata[case["sample_id"]]
        dataset = meta["dataset"]
        dataset_counts = by_dataset.setdefault(
            dataset,
            {"cases": 0, "extracted": 0, "raw_complete": 0, "adjudicated_complete": 0},
        )
        dataset_counts["cases"] += 1
        evaluated = case["status"] == "evaluated"
        raw_complete = evaluated and case["complete"]["capsule_union"]
        required_missing: list[str] = []
        nonrequired_missing: list[str] = []
        for anchor_id in case.get("missing_anchor_ids", []):
            decision = decisions.get((case["case_id"], anchor_id))
            if decision and decision["decision"] == "required_witness_gap":
                required_missing.append(anchor_id)
            elif evaluated:
                nonrequired_missing.append(anchor_id)
        adjusted_complete = evaluated and not required_missing
        omissions: list[str] = []
        if evaluated:
            dataset_counts["extracted"] += 1
            facts = load_json(REPO_ROOT / run_by_sample[case["sample_id"]]["facts"]["path"])
            omissions = sorted(
                {value for capsule in facts["capsules"] for value in capsule.get("omissions", [])}
            )
        if raw_complete:
            dataset_counts["raw_complete"] += 1
        if adjusted_complete:
            dataset_counts["adjudicated_complete"] += 1
        if required_missing:
            required_gap_cases += 1
            required_gap_anchors += len(required_missing)
            required_gap_cases_with_truncation += bool(omissions)
        matrix.append(
            {
                "sample_id": case["sample_id"],
                "case_id": case["case_id"],
                "dataset": dataset,
                "audit": meta["audit"],
                "ref": meta["ref"],
                "status": case["status"],
                "failure_kind": case.get("failure_kind"),
                "anchors": case["anchors"],
                "raw_capsule_covered": case["covered"]["capsule_union"],
                "raw_complete": raw_complete,
                "adjudicated_complete": adjusted_complete,
                "required_missing_anchor_ids": required_missing,
                "invalid_or_redundant_missing_anchor_ids": nonrequired_missing,
                "has_explicit_truncation": bool(omissions),
            }
        )

    invalid_or_redundant = adjudication["invalid_or_redundant_context_count"]
    effective_anchor_denominator = coverage["totals"]["anchors"] - invalid_or_redundant
    failed_anchors = sum(item["anchors"] for item in coverage["cases"] if item["status"] != "evaluated")
    successful_effective_anchors = effective_anchor_denominator - failed_anchors
    adjudicated_complete_cases = sum(item["adjudicated_complete"] for item in matrix)
    summary = {
        "schema_version": 1,
        "status": "complete",
        "scope": "complete 91-case registry remainder; frozen experiment-16 expansion",
        "generality": {
            "static_rule_audit": generality["status"],
            "case_id_metamorphic_invariance": invariance["status"],
            "uniform_limit_profiles": 1,
            "case_specific_expansion_branches": 0,
        },
        "population": {
            "registry_included": 117,
            "experiment_16": 26,
            "registry_remainder": len(matrix),
            "code_frozen_before_remainder_run": True,
            "strict_epistemic_blind_holdout": False,
        },
        "extraction": {
            "success": coverage["extraction_success"],
            "failure": coverage["extraction_failure"],
            "failure_counts": coverage["failure_counts"],
        },
        "raw_source_span_coverage": {
            "anchors_covered": coverage["totals"]["capsule_union"],
            "anchors_total": coverage["totals"]["anchors"],
            "complete_cases": coverage["totals"]["capsule_union_complete_cases"],
            "cases_total": len(matrix),
        },
        "adjudicated_coverage": {
            "anchors_covered": coverage["totals"]["capsule_union"],
            "effective_anchors_total": effective_anchor_denominator,
            "successful_effective_anchors": successful_effective_anchors,
            "complete_cases": adjudicated_complete_cases,
            "cases_total": len(matrix),
            "complete_among_extracted": adjudicated_complete_cases,
            "extracted_cases": coverage["extraction_success"],
            "required_gap_cases": required_gap_cases,
            "required_gap_anchors": required_gap_anchors,
            "required_gap_cases_with_explicit_truncation": required_gap_cases_with_truncation,
            "invalid_or_redundant_uncovered_anchors": invalid_or_redundant,
        },
        "navigation": {
            "exact_only_cases": navigation["exact_only_cases"],
            "generic_identity_or_nearest_fallback_cases": navigation["fallback_cases"],
        },
        "sizes": coverage["sizes"],
        "by_dataset": by_dataset,
        "interpretation": {
            "rule_generality": "passed at code/configuration level",
            "evidence_sufficiency": "failed universal sufficiency; 12 required anchors in 9 extracted cases were not expanded",
            "detector_recall": "not measured",
            "semantic_recovery": "not run",
        },
        "limitations": [
            "Focus locations are evaluation navigation, so automatic candidate discovery is not tested.",
            "The 91-case remainder was code-frozen but not epistemically unseen to the broader research project.",
            "Only uncovered anchors received fresh semantic adjudication; covered source_checked anchors were byte-verified, not all re-reviewed.",
        ],
    }
    matrix_payload = {"schema_version": 1, "case_count": len(matrix), "cases": matrix}
    write_json(EXP_DIR / "evaluation/summary-v1.json", summary)
    write_json(EXP_DIR / "evaluation/case-matrix-v1.json", matrix_payload)
    print(
        json.dumps(
            {
                "cases": len(matrix),
                "extracted": coverage["extraction_success"],
                "adjudicated_complete": adjudicated_complete_cases,
                "required_gap_cases": required_gap_cases,
                "required_gap_anchors": required_gap_anchors,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
