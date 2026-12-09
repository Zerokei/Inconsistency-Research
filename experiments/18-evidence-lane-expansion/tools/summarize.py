#!/usr/bin/env python3
"""Build the final compact comparison summary."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP = REPO_ROOT / "experiments/18-evidence-lane-expansion"
EXP17 = REPO_ROOT / "experiments/17-generic-expansion-validation"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def rate(numerator: int, denominator: int) -> float:
    return round(numerator * 100 / denominator, 2) if denominator else 0.0


def change(before: int | float, after: int | float) -> float:
    return round((after - before) * 100 / before, 2) if before else 0.0


def mode_metrics(
    comparison: dict[str, Any], mode: str, successful_effective: int
) -> dict[str, Any]:
    totals = comparison["totals"][mode]
    return {
        **totals,
        "overall_anchor_rate_pct": rate(totals["covered_anchors"], totals["effective_anchors"]),
        "successful_anchor_rate_pct": rate(totals["covered_anchors"], successful_effective),
        "overall_complete_case_rate_pct": rate(
            totals["complete_cases"], comparison["case_count"]
        ),
        "extracted_complete_case_rate_pct": rate(
            totals["complete_cases"], totals["extracted_cases"]
        ),
    }


def main() -> int:
    development = load_json(EXP / "evaluation/development-comparison-v3.json")
    frozen_v1 = load_json(EXP / "evaluation/full-comparison-v1.json")
    final_v3 = load_json(EXP / "evaluation/full-comparison-v3.json")
    generality = load_json(EXP / "evaluation/generality-audit-v1.json")
    exp17_summary = load_json(EXP17 / "evaluation/summary-v1.json")
    sizes = final_v3["sizes"]

    baseline_capsule = sizes["baseline"]["capsule_sum"]
    lane_capsule = sizes["lane"]["capsule_sum"]
    portfolio_capsule = sizes["portfolio"]["capsule_sum"]
    baseline_single = sizes["baseline"]["max_single_capsule"]
    lane_single = sizes["lane"]["max_single_capsule"]
    portfolio_single = sizes["portfolio"]["max_single_capsule"]
    baseline_facts = sizes["facts"]["baseline"]
    portfolio_facts = sizes["facts"]["portfolio"]

    summary = {
        "schema_version": 1,
        "status": "complete",
        "scope": "91-case complete registry remainder; known focus; 320 effective anchors",
        "generality_audit": generality["status"],
        "development": {
            "known_gap_cases": 9,
            "baseline": mode_metrics(development, "baseline", 41),
            "lane_v3": mode_metrics(development, "lane", 41),
            "portfolio_v3": mode_metrics(development, "portfolio", 41),
            "interpretation": "development only; not generalization evidence",
        },
        "frozen_v1_complete_replay": {
            "baseline": mode_metrics(frozen_v1, "baseline", 303),
            "lane": mode_metrics(frozen_v1, "lane", 303),
            "portfolio": mode_metrics(frozen_v1, "portfolio", 303),
            "lane_regression_cases": frozen_v1["lane_regression_cases"],
            "note": "first complete replay after freezing lane rules",
        },
        "focus_identity_v3_replay": {
            "baseline": mode_metrics(final_v3, "baseline", 303),
            "lane": mode_metrics(final_v3, "lane", 303),
            "portfolio": mode_metrics(final_v3, "portfolio", 303),
            "lane_regression_cases": final_v3["lane_regression_cases"],
            "portfolio_regression_cases": final_v3["portfolio_regression_cases"],
            "note": "post-v1 generic focus-identity fix; confirmatory, not blind",
        },
        "data_volume_v3": {
            "capsule_sum_per_case": {
                "baseline": baseline_capsule,
                "lane": lane_capsule,
                "portfolio": portfolio_capsule,
                "lane_median_change_pct": change(
                    baseline_capsule["median"], lane_capsule["median"]
                ),
                "lane_total_change_pct": change(baseline_capsule["total"], lane_capsule["total"]),
                "portfolio_median_change_pct": change(
                    baseline_capsule["median"], portfolio_capsule["median"]
                ),
                "portfolio_total_change_pct": change(
                    baseline_capsule["total"], portfolio_capsule["total"]
                ),
            },
            "largest_single_capsule_per_case": {
                "baseline": baseline_single,
                "lane": lane_single,
                "portfolio": portfolio_single,
                "lane_median_change_pct": change(baseline_single["median"], lane_single["median"]),
                "portfolio_median_change_pct": change(
                    baseline_single["median"], portfolio_single["median"]
                ),
            },
            "facts_union": {
                "baseline": baseline_facts,
                "portfolio": portfolio_facts,
                "median_change_pct": change(baseline_facts["median"], portfolio_facts["median"]),
                "total_change_pct": change(baseline_facts["total"], portfolio_facts["total"]),
            },
            "note": "lane-only facts union is not separately serialized; capsule bytes are the consumer-input comparison",
        },
        "extraction": exp17_summary["extraction"],
        "conclusion": {
            "lane_only": (
                "Higher evidence density: +11 net effective anchors and +8 complete cases, "
                "with one old external-effect anchor regressed and about 12% higher median capsule bytes."
            ),
            "portfolio": (
                "Monotone coverage: all 303 effective anchors in all 87 extracted cases, "
                "but aggregate capsule bytes roughly double; largest single capsule grows only about 13%."
            ),
            "detector_recall": "not measured",
            "semantic_recovery": "not run",
        },
        "artifacts": {
            "full_v1_run_sha256": sha256_file(EXP / "results/full-replay-v1/run-index.json"),
            "full_v3_run_sha256": sha256_file(EXP / "results/full-replay-v3/run-index.json"),
            "comparison_v1_sha256": sha256_file(EXP / "evaluation/full-comparison-v1.json"),
            "comparison_v3_sha256": sha256_file(EXP / "evaluation/full-comparison-v3.json"),
            "generality_audit_sha256": sha256_file(EXP / "evaluation/generality-audit-v1.json"),
        },
        "limitations": [
            "The nine original gap cases are development, not validation.",
            "V1 is the frozen complete replay; V3 was produced after inspecting V1's one regression case.",
            "The remaining cases are a regression population, not a strictly unseen corpus.",
            "Four exact compilation/context failures remain in the denominator.",
            "Coverage is source-span evidence retention after a known focus, not vulnerability detection recall.",
        ],
    }
    output_path = EXP / "evaluation/summary-v1.json"
    output_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "baseline": summary["focus_identity_v3_replay"]["baseline"]["covered_anchors"],
                "lane": summary["focus_identity_v3_replay"]["lane"]["covered_anchors"],
                "portfolio": summary["focus_identity_v3_replay"]["portfolio"]["covered_anchors"],
                "lane_median_bytes_change_pct": summary["data_volume_v3"]["capsule_sum_per_case"]["lane_median_change_pct"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
