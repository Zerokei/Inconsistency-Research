#!/usr/bin/env python3
"""Measure current-source anchor retention for the four-case infrastructure retest."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
from statistics import median
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/17-generic-expansion-validation"
BASE_PATH = EXP_DIR / "tools/audit_coverage.py"
RUN_INDEX = EXP_DIR / "results/infrastructure-retest-v2/run-index.json"
ORACLE = EXP_DIR / "oracle/infrastructure-retest-anchors-v1.json"
OUTPUT = EXP_DIR / "evaluation/infrastructure-retest-coverage-v2.json"


def load_module() -> Any:
    spec = importlib.util.spec_from_file_location("exp17_frozen_coverage", BASE_PATH)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise RuntimeError(f"cannot import {BASE_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BASE = load_module()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-index", type=Path, default=RUN_INDEX)
    parser.add_argument("--oracle", type=Path, default=ORACLE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    return parser.parse_args()


def absolute(path: Path) -> Path:
    return path if path.is_absolute() else REPO_ROOT / path


def main() -> int:
    args = parse_args()
    run_path = absolute(args.run_index)
    oracle_path = absolute(args.oracle)
    output_path = absolute(args.output)
    run_index = BASE.load_json(run_path)
    oracle = BASE.load_json(oracle_path)
    oracle_by_sample = {item["sample_id"]: item for item in oracle["samples"]}

    cases: list[dict[str, Any]] = []
    facts_sizes: list[int] = []
    capsule_sizes: list[int] = []
    totals = {
        "anchors": 0,
        "source_present": 0,
        "function_index": 0,
        "facts_detail": 0,
        "baseline_best": 0,
        "lane_best": 0,
        "portfolio_union": 0,
        "complete_cases": 0,
    }

    for run in run_index["samples"]:
        oracle_sample = oracle_by_sample[run["sample_id"]]
        anchors = oracle_sample["anchors"]
        totals["anchors"] += len(anchors)
        if run["status"] != "success":
            cases.append(
                {
                    "sample_id": run["sample_id"],
                    "case_id": run["case_id"],
                    "status": "not_extracted",
                    "anchors": len(anchors),
                    "missing_anchor_ids": [item["id"] for item in anchors],
                }
            )
            continue

        facts_path = REPO_ROOT / run["facts"]["path"]
        facts = BASE.load_json(facts_path)
        facts_sizes.append(facts_path.stat().st_size)
        source_paths = set(BASE.source_map(facts).values())
        index_spans = BASE.records_with_spans(facts, ("function_index",))
        detail_spans = BASE.records_with_spans(facts, BASE.COLLECTIONS)
        capsule_groups: dict[str, list[list[dict[str, Any]]]] = {"baseline": [], "lane": []}
        all_capsules: list[list[dict[str, Any]]] = []
        for record in run["capsules"]:
            capsule_path = REPO_ROOT / record["path"]
            capsule_sizes.append(capsule_path.stat().st_size)
            spans = BASE.records_with_spans(BASE.load_json(capsule_path), BASE.COLLECTIONS)
            capsule_groups[record["kind"]].append(spans)
            all_capsules.append(spans)

        anchor_results: list[dict[str, Any]] = []
        for anchor in anchors:
            by_kind = {
                kind: [BASE.cover(anchor, spans) for spans in groups]
                for kind, groups in capsule_groups.items()
            }
            portfolio_hits = [
                hit for spans in all_capsules for hit in BASE.cover(anchor, spans)
            ]
            anchor_results.append(
                {
                    "anchor_id": anchor["id"],
                    "source_path": anchor["source_path"],
                    "line_start": anchor["line_start"],
                    "line_end": anchor["line_end"],
                    "supports": anchor["supports"],
                    "source_present": anchor["source_path"] in source_paths,
                    "function_index_hits": BASE.cover(anchor, index_spans),
                    "facts_detail_hits": BASE.cover(anchor, detail_spans),
                    "baseline_hit_counts": [len(item) for item in by_kind["baseline"]],
                    "lane_hit_counts": [len(item) for item in by_kind["lane"]],
                    "portfolio_union_hits": portfolio_hits,
                }
            )

        def best(kind: str) -> int:
            groups = capsule_groups[kind]
            return max(
                (
                    sum(
                        bool(
                            item[
                                "baseline_hit_counts" if kind == "baseline" else "lane_hit_counts"
                            ][index]
                        )
                        for item in anchor_results
                    )
                    for index in range(len(groups))
                ),
                default=0,
            )

        covered = {
            "source_present": sum(item["source_present"] for item in anchor_results),
            "function_index": sum(bool(item["function_index_hits"]) for item in anchor_results),
            "facts_detail": sum(bool(item["facts_detail_hits"]) for item in anchor_results),
            "baseline_best": best("baseline"),
            "lane_best": best("lane"),
            "portfolio_union": sum(
                bool(item["portfolio_union_hits"]) for item in anchor_results
            ),
        }
        for key, value in covered.items():
            totals[key] += value
        complete = covered["portfolio_union"] == len(anchors)
        totals["complete_cases"] += complete
        cases.append(
            {
                "sample_id": run["sample_id"],
                "case_id": run["case_id"],
                "status": "evaluated",
                "anchors": len(anchors),
                "covered": covered,
                "portfolio_complete": complete,
                "missing_anchor_ids": [
                    item["anchor_id"] for item in anchor_results if not item["portfolio_union_hits"]
                ],
                "anchor_results": anchor_results,
                "facts_bytes": facts_path.stat().st_size,
                "capsule_count": len(all_capsules),
            }
        )

    output = {
        "schema_version": 1,
        "run_index": str(run_path.relative_to(REPO_ROOT)),
        "run_index_sha256": BASE.sha256_file(run_path),
        "oracle": str(oracle_path.relative_to(REPO_ROOT)),
        "oracle_sha256": BASE.sha256_file(oracle_path),
        "measurement": (
            "source-span overlap in static facts and frozen evidence-lane capsules; this measures "
            "evidence retention, not semantic correctness or detector recall"
        ),
        "sample_count": len(cases),
        "extraction_success": sum(item["status"] == "evaluated" for item in cases),
        "extraction_failure": sum(item["status"] != "evaluated" for item in cases),
        "totals": totals,
        "sizes": {
            "facts_median_bytes": int(median(facts_sizes)) if facts_sizes else None,
            "capsule_median_bytes": int(median(capsule_sizes)) if capsule_sizes else None,
            "facts_max_bytes": max(facts_sizes, default=None),
            "capsule_max_bytes": max(capsule_sizes, default=None),
        },
        "cases": cases,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "success": output["extraction_success"],
                "anchors": totals["anchors"],
                "portfolio_union": totals["portfolio_union"],
                "complete_cases": totals["complete_cases"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
