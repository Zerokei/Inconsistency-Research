#!/usr/bin/env python3
"""Evaluate path-fact retention with GT confined to the evaluation side."""

from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
from pathlib import Path
from typing import Any

from common import REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


PARENT = (
    REPO_ROOT
    / "experiments/21-on-demand-path-facts/tools/evaluate_typed_obligations.py"
)
PARENT_SHA256 = "e9cfe0a4686ecabb473ea0fac252a294b8e4927de607d97a3bcd1b845abdb07f"
CANDIDATE_INDEX = (
    REPO_ROOT
    / "experiments/20-automatic-candidate-generation/results/authorization-lanes-v3/candidate-index.json"
)
KNOWN_FOCUS_RUN = (
    REPO_ROOT
    / "experiments/19-lane-only-unified-replay/results/lane-only-v1/run-index.json"
)
LINEAGE = (
    REPO_ROOT
    / "experiments/20-automatic-candidate-generation/evaluation/input-lineage-audit-v1.json"
)
TOP_KS = (1, 5, 10)


def load_parent() -> Any:
    if sha256_file(PARENT) != PARENT_SHA256:
        raise RuntimeError("frozen experiment-21 evaluator changed")
    spec = importlib.util.spec_from_file_location("exp22_frozen_typed_evaluator", PARENT)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise RuntimeError(f"cannot import {PARENT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-index", required=True, type=Path)
    parser.add_argument(
        "--partition",
        choices=("development", "context_neutral_validation", "context_conditioned"),
    )
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    parent = load_parent()
    run_path = args.run_index if args.run_index.is_absolute() else REPO_ROOT / args.run_index
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    run = load_json(run_path)
    candidate_index = load_json(CANDIDATE_INDEX)
    known_run = load_json(KNOWN_FOCUS_RUN)
    lineage = load_json(LINEAGE)
    anchors_by_sample = parent.oracle_anchors()
    candidate_by_sample = {
        item["sample_id"]: item for item in candidate_index["samples"]
    }
    known_by_sample = {item["sample_id"]: item for item in known_run["samples"]}
    lineage_by_sample = {item["sample_id"]: item for item in lineage["samples"]}

    topk_counts = {k: Counter() for k in TOP_KS}
    payload_sizes: list[int] = []
    payload_ratios: list[float] = []
    read_ratios: list[float] = []
    cumulative_sizes = {k: [] for k in TOP_KS}
    cases: list[dict[str, Any]] = []
    selected_samples = [
        item
        for item in run["samples"]
        if item["status"] == "success"
        and (args.partition is None or item["evaluation_partition"] == args.partition)
    ]
    for sample in selected_samples:
        sample_id = sample["sample_id"]
        candidate_record = candidate_by_sample[sample_id]
        candidate_output = load_json(repo_path(candidate_record["path"]))
        aliases = {
            item["candidate_id"]: set(item["function_refs"])
            for item in candidate_output["candidates"]
        }
        known_facts = load_json(repo_path(known_by_sample[sample_id]["facts"]["path"]))
        candidate_refs = set().union(*aliases.values())
        oracle_refs = parent.oracle_entrypoints(known_facts, candidate_refs)
        matched_ranks = [
            item["rank"]
            for item in sample["candidates"]
            if aliases[item["candidate_id"]] & oracle_refs
        ]
        reachable_refs = parent.reachable_function_refs(known_facts, oracle_refs)
        obligations, excluded_anchor_ids = parent.typed_obligations(
            known_facts, anchors_by_sample[sample_id], reachable_refs
        )
        cross_boundary = parent.cross_boundary_case(
            known_facts, oracle_refs, obligations
        )
        views_by_rank: dict[int, dict[str, Any]] = {}
        bytes_by_rank: dict[int, int] = {}
        for candidate in sample["candidates"]:
            record = candidate["view"]
            view = load_json(repo_path(record["path"]))
            views_by_rank[candidate["rank"]] = view
            bytes_by_rank[candidate["rank"]] = record["bytes"]
            payload_sizes.append(record["bytes"])
            store_bytes = int(sample["project_store"]["metrics"]["store_bytes"])
            payload_ratios.append(record["bytes"] / store_bytes)
            retrieval = candidate["retrieval"]
            read_ratios.append(
                retrieval["loaded_fact_store_bytes"]
                / retrieval["complete_store_bytes"]
            )

        topk_results: dict[str, Any] = {}
        for k in TOP_KS:
            present = sorted(rank for rank in views_by_rank if rank <= k)
            cumulative_sizes[k].append(sum(bytes_by_rank[rank] for rank in present))
            matched_present = [rank for rank in matched_ranks if rank <= k]
            matched_views = [views_by_rank[rank] for rank in matched_present]
            spans = parent.merge_spans(matched_views)
            covered_ids = [
                obligation["id"]
                for obligation in obligations
                if parent.obligation_covered(obligation, spans)
            ]
            recovered = bool(matched_present)
            caller_complete = recovered and all(
                parent.entry_caller_complete(view) for view in matched_views
            )
            complete = recovered and len(covered_ids) == len(obligations)
            counts = topk_counts[k]
            counts["cases"] += 1
            counts["candidate_recovered_cases"] += int(recovered)
            counts["entry_caller_complete_cases"] += int(caller_complete)
            counts["complete_cases"] += int(complete)
            if recovered:
                counts["obligations"] += len(obligations)
                counts["covered_obligations"] += len(covered_ids)
            if cross_boundary and recovered:
                counts["cross_boundary_cases"] += 1
                counts["cross_boundary_obligations"] += len(obligations)
                counts["cross_boundary_covered_obligations"] += len(covered_ids)
            topk_results[f"top_{k}"] = {
                "candidate_recovered": recovered,
                "matched_ranks": matched_present,
                "entry_caller_complete": caller_complete,
                "obligations": len(obligations),
                "covered_obligations": len(covered_ids),
                "complete": complete,
                "missing_obligation_ids": [
                    item["id"] for item in obligations if item["id"] not in covered_ids
                ],
            }
        cases.append(
            {
                "sample_id": sample_id,
                "case_id": sample["case_id"],
                "evaluation_partition": lineage_by_sample[sample_id][
                    "evaluation_partition"
                ],
                "candidate_count": sample["candidate_count"],
                "matched_candidate_ranks": matched_ranks,
                "cross_boundary": cross_boundary,
                "anchor_count": len(anchors_by_sample[sample_id]),
                "path_relevant_anchor_count": len(anchors_by_sample[sample_id])
                - len(excluded_anchor_ids),
                "excluded_non_path_anchor_ids": excluded_anchor_ids,
                "typed_obligation_count": len(obligations),
                "obligations": obligations,
                "results": topk_results,
            }
        )

    summary: dict[str, Any] = {}
    for k in TOP_KS:
        values = dict(topk_counts[k])
        obligation_denominator = values.get("obligations", 0)
        cross_denominator = values.get("cross_boundary_obligations", 0)
        values["typed_obligation_coverage"] = (
            values.get("covered_obligations", 0) / obligation_denominator
            if obligation_denominator
            else None
        )
        values["cross_boundary_typed_obligation_coverage"] = (
            values.get("cross_boundary_covered_obligations", 0) / cross_denominator
            if cross_denominator
            else None
        )
        values["cumulative_bytes_per_case"] = parent.distribution(
            cumulative_sizes[k]
        )
        summary[f"top_{k}"] = values

    output = {
        "schema_version": 1,
        "purpose": "exposed-regression path-fact retention; not policy recovery or vulnerability recall",
        "selected_partition": args.partition,
        "run_index": rel(run_path),
        "run_index_sha256": sha256_file(run_path),
        "parent_evaluator": rel(PARENT),
        "parent_evaluator_sha256": PARENT_SHA256,
        "candidate_index": rel(CANDIDATE_INDEX),
        "candidate_index_sha256": sha256_file(CANDIDATE_INDEX),
        "known_focus_oracle_run": rel(KNOWN_FOCUS_RUN),
        "known_focus_oracle_run_sha256": sha256_file(KNOWN_FOCUS_RUN),
        "sample_count": len(cases),
        "protocol": {
            "oracle_separation": "GT anchors and known focus are read only by this evaluator",
            "regression_status": "all current samples were exposed before experiment 22; this is not a blind holdout",
            "coverage_denominator": "typed obligations only for cases whose GT-linked entrypoint is present in the selected top-k",
            "warning": "fact retention does not establish expected authorization or a vulnerability verdict"
        },
        "summary": summary,
        "view_sizes": {
            "payload_bytes": parent.distribution(payload_sizes),
            "payload_to_complete_store_ratio": parent.distribution(payload_ratios),
            "read_to_complete_store_ratio": parent.distribution(read_ratios),
        },
        "cases": cases,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print({"samples": len(cases), "top_10": summary.get("top_10")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
