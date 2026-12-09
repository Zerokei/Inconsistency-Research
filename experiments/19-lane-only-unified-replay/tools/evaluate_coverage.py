#!/usr/bin/env python3
"""Evaluate source-span retention for the unified lane-only replay."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean, median
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP19 = REPO_ROOT / "experiments/19-lane-only-unified-replay"
ORACLE16 = (
    REPO_ROOT
    / "experiments/16-gt-evidence-sufficiency-audit/oracle/gt-witnesses-v1.json"
)
ORACLE17 = (
    REPO_ROOT
    / "experiments/17-generic-expansion-validation/oracle/registered-source-anchors-v1.json"
)
ADJUDICATION17 = (
    REPO_ROOT
    / "experiments/17-generic-expansion-validation/evaluation/gap-adjudication-v1.json"
)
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
        and anchor["line_start"] <= end
        and start <= anchor["line_end"]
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


def oracle() -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = {}
    for sample in load_json(ORACLE16)["samples"]:
        result[sample["sample_id"]] = [
            {
                "id": anchor["id"],
                "source_path": anchor["path"],
                "line_start": int(anchor["line_start"]),
                "line_end": int(anchor["line_end"]),
            }
            for anchor in sample["anchors"]
            if anchor.get("required", True)
        ]
    invalid17 = {
        (item["case_id"], item["anchor_id"])
        for item in load_json(ADJUDICATION17)["decisions"]
        if item["decision"] != "required_witness_gap"
    }
    for sample in load_json(ORACLE17)["samples"]:
        result[sample["sample_id"]] = [
            {
                "id": anchor["id"],
                "source_path": anchor["source_path"],
                "line_start": int(anchor["line_start"]),
                "line_end": int(anchor["line_end"]),
            }
            for anchor in sample["anchors"]
            if (sample["case_id"], anchor["id"]) not in invalid17
        ]
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--run-index", type=Path, default=EXP19 / "results/lane-only-v1/run-index.json"
    )
    parser.add_argument(
        "--output", type=Path, default=EXP19 / "evaluation/coverage-v1.json"
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    run_path = args.run_index if args.run_index.is_absolute() else REPO_ROOT / args.run_index
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    run = load_json(run_path)
    anchors_by_sample = oracle()
    totals = {
        "cases": 0,
        "extraction_success": 0,
        "effective_anchors": 0,
        "covered_anchors": 0,
        "complete_cases": 0,
    }
    by_cohort: dict[str, dict[str, int]] = {}
    capsule_sums: list[int] = []
    capsule_maxima: list[int] = []
    facts_sizes: list[int] = []
    unresolved_totals: dict[str, int] = {}
    cases: list[dict[str, Any]] = []
    for sample in run["samples"]:
        sample_anchors = anchors_by_sample[sample["sample_id"]]
        cohort = by_cohort.setdefault(
            sample["source_cohort"],
            {"cases": 0, "extraction_success": 0, "effective_anchors": 0, "covered_anchors": 0, "complete_cases": 0},
        )
        totals["cases"] += 1
        totals["effective_anchors"] += len(sample_anchors)
        cohort["cases"] += 1
        cohort["effective_anchors"] += len(sample_anchors)
        records: list[tuple[str, int, int]] = []
        if sample["status"] == "success":
            totals["extraction_success"] += 1
            cohort["extraction_success"] += 1
            sizes = [int(item["bytes"]) for item in sample["capsules"]]
            capsule_sums.append(sum(sizes))
            capsule_maxima.append(max(sizes))
            facts_sizes.append(int(sample["facts"]["bytes"]))
            for capsule in sample["capsules"]:
                records.extend(spans(load_json(REPO_ROOT / capsule["path"])))
            for kind, count in sample.get("unresolved_by_kind", {}).items():
                unresolved_totals[kind] = unresolved_totals.get(kind, 0) + int(count)
        covered_ids = [anchor["id"] for anchor in sample_anchors if covered(anchor, records)]
        missing_ids = [anchor["id"] for anchor in sample_anchors if anchor["id"] not in covered_ids]
        complete = sample["status"] == "success" and not missing_ids
        totals["covered_anchors"] += len(covered_ids)
        totals["complete_cases"] += int(complete)
        cohort["covered_anchors"] += len(covered_ids)
        cohort["complete_cases"] += int(complete)
        cases.append(
            {
                "sample_id": sample["sample_id"],
                "case_id": sample["case_id"],
                "finding_id": sample["finding_id"],
                "source_cohort": sample["source_cohort"],
                "status": sample["status"],
                "effective_anchors": len(sample_anchors),
                "covered_anchors": len(covered_ids),
                "complete": complete,
                "missing_anchor_ids": missing_ids,
            }
        )
    if totals["cases"] != 117 or totals["effective_anchors"] != 419:
        raise ValueError(f"unexpected evaluation population: {totals}")
    output = {
        "schema_version": 1,
        "scope": str(run_path.relative_to(REPO_ROOT)),
        "measurement": "known-focus registered source-span retention; not detector recall",
        "totals": totals,
        "by_cohort": by_cohort,
        "sizes": {
            "lane_capsule_sum_per_case": distribution(capsule_sums),
            "largest_single_lane_capsule_per_case": distribution(capsule_maxima),
            "facts_per_case": distribution(facts_sizes),
        },
        "unresolved_by_kind": dict(sorted(unresolved_totals.items())),
        "cases": cases,
    }
    write_json(output_path, output)
    print(json.dumps(totals, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

