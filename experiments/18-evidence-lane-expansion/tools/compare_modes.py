#!/usr/bin/env python3
"""Compare frozen v2, lane-only, and monotone portfolio coverage and size."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean, median
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP17 = REPO_ROOT / "experiments/17-generic-expansion-validation"
EXP18 = REPO_ROOT / "experiments/18-evidence-lane-expansion"
COLLECTIONS = (
    "functions",
    "guards",
    "effects",
    "call_edges",
    "data_edges",
    "lifecycle_facts",
    "variables",
    "unresolved",
)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def spans(payload: dict[str, Any]) -> list[tuple[str, int, int]]:
    sources = {item["id"]: item["path"] for item in payload.get("sources", [])}
    result: list[tuple[str, int, int]] = []
    for collection in COLLECTIONS:
        for record in payload.get(collection, []):
            ref = record.get("source_ref")
            if not ref or not ref.get("line_start") or not ref.get("line_end"):
                continue
            path = sources.get(ref.get("source_id"))
            if path:
                result.append((path, int(ref["line_start"]), int(ref["line_end"])))
    return result


def covered(anchor: dict[str, Any], records: list[tuple[str, int, int]]) -> bool:
    return any(
        path == anchor["source_path"]
        and int(anchor["line_start"]) <= end
        and start <= int(anchor["line_end"])
        for path, start, end in records
    )


def distribution(values: list[int]) -> dict[str, int | float | None]:
    if not values:
        return {"count": 0, "total": 0, "mean": None, "median": None, "p95": None, "max": None}
    ordered = sorted(values)
    p95_index = max(0, min(len(ordered) - 1, (95 * len(ordered) + 99) // 100 - 1))
    return {
        "count": len(values),
        "total": sum(values),
        "mean": round(mean(values), 2),
        "median": int(median(values)),
        "p95": ordered[p95_index],
        "max": ordered[-1],
    }


def percent_change(before: int | float | None, after: int | float | None) -> float | None:
    if before in {None, 0} or after is None:
        return None
    return round((float(after) - float(before)) * 100 / float(before), 2)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-index", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    run_path = args.run_index if args.run_index.is_absolute() else REPO_ROOT / args.run_index
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    current = load_json(run_path)
    baseline_run = load_json(EXP17 / "results/registry-remainder-v2/run-index.json")
    baseline_by_sample = {item["sample_id"]: item for item in baseline_run["samples"]}
    oracle = load_json(EXP17 / "oracle/registered-source-anchors-v1.json")
    oracle_by_sample = {item["sample_id"]: item for item in oracle["samples"]}
    adjudication = load_json(EXP17 / "evaluation/gap-adjudication-v1.json")
    invalid = {
        (item["case_id"], item["anchor_id"])
        for item in adjudication["decisions"]
        if item["decision"] != "required_witness_gap"
    }
    required_gaps = {
        (item["case_id"], item["anchor_id"])
        for item in adjudication["decisions"]
        if item["decision"] == "required_witness_gap"
    }

    modes = ("baseline", "lane", "portfolio")
    totals = {
        mode: {
            "effective_anchors": 0,
            "covered_anchors": 0,
            "complete_cases": 0,
            "extracted_cases": 0,
            "required_gap_anchors_covered": 0,
        }
        for mode in modes
    }
    size_values = {
        mode: {"capsule_sum": [], "max_single_capsule": [], "capsule_count": []}
        for mode in modes
    }
    baseline_facts_sizes: list[int] = []
    portfolio_facts_sizes: list[int] = []
    metric_names = (
        "emitted_functions",
        "emitted_guards",
        "emitted_effects",
        "emitted_call_edges",
        "emitted_data_edges",
        "emitted_variables",
    )
    baseline_metrics = {name: [] for name in metric_names}
    portfolio_metrics = {name: [] for name in metric_names}
    cases: list[dict[str, Any]] = []

    for run in current["samples"]:
        sample_id = run["sample_id"]
        case_id = run["case_id"]
        anchors = [
            item
            for item in oracle_by_sample[sample_id]["anchors"]
            if (case_id, item["id"]) not in invalid
        ]
        base = baseline_by_sample[sample_id]
        mode_capsules: dict[str, list[dict[str, Any]]] = {mode: [] for mode in modes}
        if base["status"] == "success":
            mode_capsules["baseline"] = base["capsules"]
        if run["status"] == "success":
            mode_capsules["lane"] = [item for item in run["capsules"] if item["kind"] == "lane"]
            mode_capsules["portfolio"] = mode_capsules["baseline"] + mode_capsules["lane"]

        coverage: dict[str, dict[str, Any]] = {}
        for mode in modes:
            records: list[tuple[str, int, int]] = []
            for capsule in mode_capsules[mode]:
                records.extend(spans(load_json(REPO_ROOT / capsule["path"])))
            covered_ids = [item["id"] for item in anchors if covered(item, records)]
            missing_ids = [item["id"] for item in anchors if item["id"] not in covered_ids]
            complete = bool(anchors) and not missing_ids
            required_covered = sum(
                (case_id, anchor_id) in required_gaps for anchor_id in covered_ids
            )
            totals[mode]["effective_anchors"] += len(anchors)
            totals[mode]["covered_anchors"] += len(covered_ids)
            totals[mode]["complete_cases"] += complete
            totals[mode]["extracted_cases"] += bool(mode_capsules[mode])
            totals[mode]["required_gap_anchors_covered"] += required_covered
            sizes = [int(item["bytes"]) for item in mode_capsules[mode]]
            if sizes:
                size_values[mode]["capsule_sum"].append(sum(sizes))
                size_values[mode]["max_single_capsule"].append(max(sizes))
                size_values[mode]["capsule_count"].append(len(sizes))
            coverage[mode] = {
                "covered": len(covered_ids),
                "total": len(anchors),
                "complete": complete,
                "missing_anchor_ids": missing_ids,
                "required_gap_anchor_ids_covered": [
                    item for item in covered_ids if (case_id, item) in required_gaps
                ],
                "capsule_bytes": sum(sizes),
                "max_single_capsule_bytes": max(sizes, default=0),
                "capsule_count": len(sizes),
            }

        if base["status"] == "success":
            baseline_facts_sizes.append(int(base["facts"]["bytes"]))
            for name in metric_names:
                baseline_metrics[name].append(int(base["facts"]["metrics"][name]))
        if run["status"] == "success":
            portfolio_facts_sizes.append(int(run["facts"]["bytes"]))
            for name in metric_names:
                portfolio_metrics[name].append(int(run["facts"]["metrics"][name]))
        cases.append(
            {
                "sample_id": sample_id,
                "case_id": case_id,
                "status": run["status"],
                "coverage": coverage,
                "lane_regressed_anchor_ids": sorted(
                    set(coverage["lane"]["missing_anchor_ids"])
                    - set(coverage["baseline"]["missing_anchor_ids"])
                ),
            }
        )

    sizes = {
        mode: {key: distribution(values) for key, values in fields.items()}
        for mode, fields in size_values.items()
    }
    sizes["facts"] = {
        "baseline": distribution(baseline_facts_sizes),
        "portfolio": distribution(portfolio_facts_sizes),
    }
    metric_summary = {
        name: {
            "baseline": distribution(baseline_metrics[name]),
            "portfolio": distribution(portfolio_metrics[name]),
        }
        for name in metric_names
    }
    deltas = {
        "lane_vs_baseline_capsule_median_bytes_pct": percent_change(
            sizes["baseline"]["capsule_sum"]["median"], sizes["lane"]["capsule_sum"]["median"]
        ),
        "portfolio_vs_baseline_capsule_median_bytes_pct": percent_change(
            sizes["baseline"]["capsule_sum"]["median"], sizes["portfolio"]["capsule_sum"]["median"]
        ),
        "portfolio_vs_baseline_facts_median_bytes_pct": percent_change(
            sizes["facts"]["baseline"]["median"], sizes["facts"]["portfolio"]["median"]
        ),
        "lane_complete_cases": totals["lane"]["complete_cases"] - totals["baseline"]["complete_cases"],
        "portfolio_complete_cases": totals["portfolio"]["complete_cases"]
        - totals["baseline"]["complete_cases"],
        "lane_covered_anchors": totals["lane"]["covered_anchors"]
        - totals["baseline"]["covered_anchors"],
        "portfolio_covered_anchors": totals["portfolio"]["covered_anchors"]
        - totals["baseline"]["covered_anchors"],
    }
    output = {
        "schema_version": 1,
        "scope": str(run_path.relative_to(REPO_ROOT)),
        "measurement": "effective registered source-span overlap; evidence retention, not detector recall",
        "case_count": len(cases),
        "totals": totals,
        "sizes": sizes,
        "fact_metrics": metric_summary,
        "deltas": deltas,
        "lane_regression_cases": sum(bool(item["lane_regressed_anchor_ids"]) for item in cases),
        "portfolio_regression_cases": sum(
            not item["coverage"]["portfolio"]["complete"]
            and item["coverage"]["baseline"]["complete"]
            for item in cases
        ),
        "cases": cases,
    }
    write_json(output_path, output)
    print(
        json.dumps(
            {
                "cases": len(cases),
                "baseline_complete": totals["baseline"]["complete_cases"],
                "lane_complete": totals["lane"]["complete_cases"],
                "portfolio_complete": totals["portfolio"]["complete_cases"],
                "baseline_anchors": totals["baseline"]["covered_anchors"],
                "lane_anchors": totals["lane"]["covered_anchors"],
                "portfolio_anchors": totals["portfolio"]["covered_anchors"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
