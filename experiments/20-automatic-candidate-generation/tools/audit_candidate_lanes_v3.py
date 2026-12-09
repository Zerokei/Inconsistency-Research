#!/usr/bin/env python3
"""Audit automatic top-k lane cost, integrity, and GT evidence retention."""

from __future__ import annotations

import argparse
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median
from typing import Any

from common import EXP_DIR, REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


RUN_INDEX = EXP_DIR / "results/candidate-lanes-v3/run-index.json"
STATIC_RUN_INDEX = EXP_DIR / "results/static-index-v2/run-index.json"
CANDIDATE_INDEX = EXP_DIR / "results/authorization-lanes-v3/candidate-index.json"
KNOWN_FOCUS_RUN = (
    REPO_ROOT
    / "experiments/19-lane-only-unified-replay/results/lane-only-v1/run-index.json"
)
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
OUTPUT = EXP_DIR / "evaluation/candidate-lanes-v3-audit.json"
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


def distribution(values: list[int]) -> dict[str, int | float | None]:
    if not values:
        return {"count": 0, "total": 0, "mean": None, "median": None, "p95": None, "max": None}
    ordered = sorted(values)
    return {
        "count": len(values),
        "total": sum(values),
        "mean": round(mean(values), 2),
        "median": int(median(values)),
        "p95": ordered[math.ceil(0.95 * len(ordered)) - 1],
        "max": ordered[-1],
    }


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


def oracle_anchors() -> dict[str, list[dict[str, Any]]]:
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


def oracle_entrypoints(facts: dict[str, Any], candidate_refs: set[str]) -> set[str]:
    functions = {item["id"]: item for item in facts["function_index"]}
    grouped: dict[str, set[str]] = defaultdict(set)
    for capsule in facts["capsules"]:
        grouped[capsule["focus_function_ref"]].update(capsule["entrypoint_refs"])
    result: set[str] = set()
    for focus_ref, entrypoints in grouped.items():
        focus = functions[focus_ref]
        if (
            focus["external_entry"]
            and focus["implemented"]
            and focus["target_scope"] == "target"
            and focus_ref in candidate_refs
        ):
            result.add(focus_ref)
        else:
            result.update(entrypoints & candidate_refs)
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-index", type=Path, default=RUN_INDEX)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    run_path = args.run_index if args.run_index.is_absolute() else REPO_ROOT / args.run_index
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    run = load_json(run_path)
    static_run = load_json(STATIC_RUN_INDEX)
    candidate_index = load_json(CANDIDATE_INDEX)
    known_run = load_json(KNOWN_FOCUS_RUN)
    known_by_sample = {item["sample_id"]: item for item in known_run["samples"]}
    anchors_by_sample = oracle_anchors()
    static_by_sample = {item["sample_id"]: item for item in static_run["samples"]}
    candidate_by_sample = {item["sample_id"]: item for item in candidate_index["samples"]}

    totals = {
        "cases": len(run["samples"]),
        "success": 0,
        "planned_capsules": 0,
        "materialized_capsules": 0,
        "effective_anchors": 0,
    }
    topk = {
        k: {
            "candidate_recovered_cases": 0,
            "union_covered_anchors": 0,
            "union_complete_cases": 0,
            "matched_covered_anchors": 0,
            "matched_complete_cases": 0,
            "matched_complete_among_recovered": 0,
        }
        for k in (1, 5, 10)
    }
    partition_topk: dict[str, dict[int, Counter[str]]] = defaultdict(
        lambda: {k: Counter() for k in (1, 5, 10)}
    )
    partition_cases: Counter[str] = Counter()
    capsule_sizes: list[int] = []
    facts_sizes: list[int] = []
    static_sizes: list[int] = []
    candidate_sizes: list[int] = []
    cumulative_sizes: dict[int, list[int]] = {1: [], 5: [], 10: []}
    cases: list[dict[str, Any]] = []

    for sample in run["samples"]:
        sample_id = sample["sample_id"]
        anchors = anchors_by_sample[sample_id]
        totals["effective_anchors"] += len(anchors)
        partition = sample["evaluation_partition"]
        partition_cases[partition] += 1
        planned = min(10, candidate_by_sample[sample_id]["candidate_count"])
        totals["planned_capsules"] += planned
        if sample["status"] != "success":
            cases.append(
                {
                    "sample_id": sample_id,
                    "case_id": sample["case_id"],
                    "evaluation_partition": partition,
                    "status": sample["status"],
                }
            )
            continue
        totals["success"] += 1
        if len(sample["capsules"]) != planned:
            raise ValueError(f"capsule count mismatch: {sample_id}")
        ranks = [item["rank"] for item in sample["capsules"]]
        if ranks != list(range(1, planned + 1)):
            raise ValueError(f"non-contiguous candidate ranks: {sample_id}")
        totals["materialized_capsules"] += len(sample["capsules"])
        facts_path = repo_path(sample["facts"]["path"])
        if sha256_file(facts_path) != sample["facts"]["sha256"]:
            raise ValueError(f"facts hash mismatch: {sample_id}")
        facts_sizes.append(sample["facts"]["bytes"])
        static_sizes.append(static_by_sample[sample_id]["static_index"]["bytes"])
        candidate_sizes.append(candidate_by_sample[sample_id]["bytes"])

        candidate_output = load_json(repo_path(candidate_by_sample[sample_id]["path"]))
        candidate_aliases = {
            item["candidate_id"]: set(item["function_refs"])
            for item in candidate_output["candidates"]
        }
        candidate_refs = set().union(*candidate_aliases.values())
        known_facts = load_json(repo_path(known_by_sample[sample_id]["facts"]["path"]))
        oracle_refs = oracle_entrypoints(known_facts, candidate_refs)
        capsule_records: dict[int, list[tuple[str, int, int]]] = {}
        matched_ranks: list[int] = []
        for capsule in sample["capsules"]:
            capsule_path = repo_path(capsule["path"])
            if sha256_file(capsule_path) != capsule["sha256"]:
                raise ValueError(f"capsule hash mismatch: {sample_id} rank {capsule['rank']}")
            if capsule_path.stat().st_size != capsule["bytes"]:
                raise ValueError(f"capsule byte mismatch: {sample_id} rank {capsule['rank']}")
            capsule_sizes.append(capsule["bytes"])
            capsule_records[capsule["rank"]] = spans(load_json(capsule_path))
            if candidate_aliases[capsule["candidate_id"]] & oracle_refs:
                matched_ranks.append(capsule["rank"])
        best_rank = min(matched_ranks) if matched_ranks else None
        case_results: dict[str, Any] = {}
        for k in (1, 5, 10):
            present_ranks = [rank for rank in ranks if rank <= k]
            cumulative_sizes[k].append(
                sum(sample["capsules"][rank - 1]["bytes"] for rank in present_ranks)
            )
            union_records = [
                record for rank in present_ranks for record in capsule_records[rank]
            ]
            matched_present = [rank for rank in matched_ranks if rank <= k]
            matched_records = [
                record for rank in matched_present for record in capsule_records[rank]
            ]
            union_covered = [anchor["id"] for anchor in anchors if covered(anchor, union_records)]
            matched_covered = [anchor["id"] for anchor in anchors if covered(anchor, matched_records)]
            recovered = bool(matched_present)
            union_complete = len(union_covered) == len(anchors)
            matched_complete = recovered and len(matched_covered) == len(anchors)
            topk[k]["candidate_recovered_cases"] += int(recovered)
            topk[k]["union_covered_anchors"] += len(union_covered)
            topk[k]["union_complete_cases"] += int(union_complete)
            topk[k]["matched_covered_anchors"] += len(matched_covered)
            topk[k]["matched_complete_cases"] += int(matched_complete)
            topk[k]["matched_complete_among_recovered"] += int(matched_complete)
            partition_topk[partition][k].update(
                {
                    "candidate_recovered_cases": int(recovered),
                    "union_complete_cases": int(union_complete),
                    "matched_complete_cases": int(matched_complete),
                }
            )
            case_results[f"top_{k}"] = {
                "candidate_recovered": recovered,
                "union_covered_anchors": len(union_covered),
                "union_complete": union_complete,
                "matched_covered_anchors": len(matched_covered),
                "matched_complete": matched_complete,
                "missing_from_matched": [
                    anchor["id"] for anchor in anchors if anchor["id"] not in matched_covered
                ],
            }
        cases.append(
            {
                "sample_id": sample_id,
                "case_id": sample["case_id"],
                "evaluation_partition": partition,
                "status": "success",
                "candidate_count": candidate_by_sample[sample_id]["candidate_count"],
                "materialized_capsules": len(sample["capsules"]),
                "effective_anchors": len(anchors),
                "best_gt_entrypoint_rank": best_rank,
                **case_results,
            }
        )

    if totals["cases"] != 117 or totals["effective_anchors"] != 419:
        raise ValueError(f"unexpected population: {totals}")
    if totals["planned_capsules"] != 1143:
        raise ValueError(f"unexpected planned capsule count: {totals}")

    output = {
        "schema_version": 1,
        "measurement": (
            "automatic candidate lane integrity, data burden, and source-span retention; "
            "not detector recall"
        ),
        "run_index": rel(run_path),
        "run_index_sha256": sha256_file(run_path),
        "static_run_index": rel(STATIC_RUN_INDEX),
        "static_run_index_sha256": sha256_file(STATIC_RUN_INDEX),
        "candidate_index": rel(CANDIDATE_INDEX),
        "candidate_index_sha256": sha256_file(CANDIDATE_INDEX),
        "known_focus_oracle_run": rel(KNOWN_FOCUS_RUN),
        "known_focus_oracle_run_sha256": sha256_file(KNOWN_FOCUS_RUN),
        "protocol": {
            "candidate_recovered": "at least one GT-linked external entrypoint is within top-k",
            "matched_evidence": "only the recovered GT-linked candidate lane capsules",
            "union_evidence": "all automatically selected lane capsules within top-k",
            "warning": (
                "source-span retention is evidence availability, not proof that a downstream "
                "model recognizes the authorization defect"
            ),
        },
        "totals": totals,
        "top_k": {
            f"top_{k}": {
                **topk[k],
                "case_denominator": totals["cases"],
                "anchor_denominator": totals["effective_anchors"],
                "matched_recovered_denominator": topk[k]["candidate_recovered_cases"],
                "cumulative_capsule_bytes_per_case": distribution(cumulative_sizes[k]),
            }
            for k in (1, 5, 10)
        },
        "evaluation_partitions": {
            partition: {
                "cases": count,
                **{
                    f"top_{k}": dict(partition_topk[partition][k])
                    for k in (1, 5, 10)
                },
            }
            for partition, count in sorted(partition_cases.items())
        },
        "sizes": {
            "focus_free_static_index_per_case": distribution(static_sizes),
            "candidate_catalog_per_case": distribution(candidate_sizes),
            "top10_union_facts_per_case": distribution(facts_sizes),
            "individual_lane_capsule": distribution(capsule_sizes),
        },
        "cases": cases,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print({"totals": totals, "top_k": output["top_k"], "sizes": output["sizes"]})


if __name__ == "__main__":
    main()
