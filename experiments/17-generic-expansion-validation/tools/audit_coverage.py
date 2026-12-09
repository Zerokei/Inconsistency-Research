#!/usr/bin/env python3
"""Audit registered source-span coverage without interpreting vulnerability semantics."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/17-generic-expansion-validation"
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


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_map(payload: dict[str, Any]) -> dict[str, str]:
    return {item["id"]: item["path"] for item in payload.get("sources", [])}


def records_with_spans(payload: dict[str, Any], collections: tuple[str, ...]) -> list[dict[str, Any]]:
    sources = source_map(payload)
    spans: list[dict[str, Any]] = []
    for collection in collections:
        for record in payload.get(collection, []):
            ref = record.get("source_ref")
            if not ref or not ref.get("line_start") or not ref.get("line_end"):
                continue
            path = sources.get(ref.get("source_id"))
            if not path:
                continue
            spans.append(
                {
                    "collection": collection,
                    "id": record.get("id"),
                    "source_path": path,
                    "line_start": int(ref["line_start"]),
                    "line_end": int(ref["line_end"]),
                }
            )
    return spans


def overlaps(anchor: dict[str, Any], span: dict[str, Any]) -> bool:
    return (
        anchor["source_path"] == span["source_path"]
        and int(anchor["line_start"]) <= span["line_end"]
        and span["line_start"] <= int(anchor["line_end"])
    )


def cover(anchor: dict[str, Any], spans: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [span for span in spans if overlaps(anchor, span)]


def failure_kind(record: dict[str, Any]) -> str:
    text = (record.get("stderr") or "") + "\n" + (record.get("error") or "")
    if "compiler mismatch" in text:
        return "exact_compiler_unavailable"
    if "Source not found" in text or "not found:" in text:
        return "frozen_context_missing_import"
    if "TypeError: string indices must be integers" in text:
        return "legacy_standard_json_incompatibility"
    if "location" in text or "compiled identity" in text:
        return "navigation_resolution"
    return "other_extraction_failure"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--run-index",
        type=Path,
        default=EXP_DIR / "results/registry-remainder-v2/run-index.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=EXP_DIR / "evaluation/coverage-v1.json",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    run_index_path = args.run_index if args.run_index.is_absolute() else REPO_ROOT / args.run_index
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    run_index = load_json(run_index_path)
    oracle = load_json(EXP_DIR / "oracle/registered-source-anchors-v1.json")
    oracle_by_sample = {item["sample_id"]: item for item in oracle["samples"]}

    cases: list[dict[str, Any]] = []
    totals = {
        "anchors": 0,
        "source_present": 0,
        "function_index": 0,
        "facts_detail": 0,
        "capsule_union": 0,
        "best_single_capsule": 0,
        "source_complete_cases": 0,
        "index_complete_cases": 0,
        "facts_complete_cases": 0,
        "capsule_union_complete_cases": 0,
        "single_capsule_complete_cases": 0,
    }
    failure_counts: dict[str, int] = {}
    facts_sizes: list[int] = []
    capsule_sizes: list[int] = []

    for run in run_index["samples"]:
        oracle_sample = oracle_by_sample[run["sample_id"]]
        anchors = oracle_sample["anchors"]
        totals["anchors"] += len(anchors)
        if run["status"] != "success":
            kind = failure_kind(run)
            failure_counts[kind] = failure_counts.get(kind, 0) + 1
            cases.append(
                {
                    "sample_id": run["sample_id"],
                    "case_id": run["case_id"],
                    "status": "not_extracted",
                    "failure_kind": kind,
                    "anchors": len(anchors),
                    "covered": {
                        "source_present": 0,
                        "function_index": 0,
                        "facts_detail": 0,
                        "capsule_union": 0,
                        "best_single_capsule": 0,
                    },
                    "missing_anchor_ids": [item["id"] for item in anchors],
                }
            )
            continue

        facts_path = REPO_ROOT / run["facts"]["path"]
        facts = load_json(facts_path)
        facts_sizes.append(facts_path.stat().st_size)
        source_paths = set(source_map(facts).values())
        index_spans = records_with_spans(facts, ("function_index",))
        detail_spans = records_with_spans(facts, COLLECTIONS)
        capsule_spans: list[list[dict[str, Any]]] = []
        for capsule_record in run["capsules"]:
            capsule_path = REPO_ROOT / capsule_record["path"]
            capsule_sizes.append(capsule_path.stat().st_size)
            capsule_spans.append(records_with_spans(load_json(capsule_path), COLLECTIONS))
        union_spans = [span for group in capsule_spans for span in group]

        anchor_results: list[dict[str, Any]] = []
        for anchor in anchors:
            index_hits = cover(anchor, index_spans)
            detail_hits = cover(anchor, detail_spans)
            per_capsule_hits = [cover(anchor, spans) for spans in capsule_spans]
            union_hits = [hit for hits in per_capsule_hits for hit in hits]
            anchor_results.append(
                {
                    "anchor_id": anchor["id"],
                    "source_path": anchor["source_path"],
                    "line_start": anchor["line_start"],
                    "line_end": anchor["line_end"],
                    "supports": anchor["supports"],
                    "source_present": anchor["source_path"] in source_paths,
                    "function_index_hits": index_hits,
                    "facts_detail_hits": detail_hits,
                    "capsule_union_hits": union_hits,
                    "capsule_hit_counts": [len(item) for item in per_capsule_hits],
                }
            )

        counts = {
            "source_present": sum(item["source_present"] for item in anchor_results),
            "function_index": sum(bool(item["function_index_hits"]) for item in anchor_results),
            "facts_detail": sum(bool(item["facts_detail_hits"]) for item in anchor_results),
            "capsule_union": sum(bool(item["capsule_union_hits"]) for item in anchor_results),
        }
        best_capsule = 0
        if capsule_spans:
            best_capsule = max(
                sum(bool(item["capsule_hit_counts"][index]) for item in anchor_results)
                for index in range(len(capsule_spans))
            )
        counts["best_single_capsule"] = best_capsule
        for key, value in counts.items():
            totals[key] += value
        complete = {
            "source": counts["source_present"] == len(anchors),
            "index": counts["function_index"] == len(anchors),
            "facts": counts["facts_detail"] == len(anchors),
            "capsule_union": counts["capsule_union"] == len(anchors),
            "single_capsule": counts["best_single_capsule"] == len(anchors),
        }
        totals["source_complete_cases"] += complete["source"]
        totals["index_complete_cases"] += complete["index"]
        totals["facts_complete_cases"] += complete["facts"]
        totals["capsule_union_complete_cases"] += complete["capsule_union"]
        totals["single_capsule_complete_cases"] += complete["single_capsule"]
        cases.append(
            {
                "sample_id": run["sample_id"],
                "case_id": run["case_id"],
                "status": "evaluated",
                "anchors": len(anchors),
                "covered": counts,
                "complete": complete,
                "missing_anchor_ids": [
                    item["anchor_id"] for item in anchor_results if not item["capsule_union_hits"]
                ],
                "anchor_results": anchor_results,
                "facts_bytes": facts_path.stat().st_size,
                "capsule_count": len(capsule_spans),
            }
        )

    output = {
        "schema_version": 1,
        "run_index": str(run_index_path.relative_to(REPO_ROOT)),
        "run_index_sha256": sha256_file(run_index_path),
        "oracle": "experiments/17-generic-expansion-validation/oracle/registered-source-anchors-v1.json",
        "measurement": (
            "source-span overlap with detailed static records; this measures evidence retention, "
            "not semantic correctness or vulnerability detection"
        ),
        "sample_count": len(cases),
        "extraction_success": sum(item["status"] == "evaluated" for item in cases),
        "extraction_failure": sum(item["status"] != "evaluated" for item in cases),
        "failure_counts": dict(sorted(failure_counts.items())),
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
                "extraction_success": output["extraction_success"],
                "anchors": totals["anchors"],
                "facts_detail": totals["facts_detail"],
                "capsule_union": totals["capsule_union"],
                "capsule_complete_cases": totals["capsule_union_complete_cases"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
