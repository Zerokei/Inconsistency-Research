#!/usr/bin/env python3
"""Condition layer-2 coverage on the exact oracle roots recovered at each Top-k."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from typing import Any

from common import REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json
from evaluate_call_connected_source_facts import (
    CANDIDATE_INDEX,
    KNOWN_RUN,
    call_connected_entrypoints,
    exclude_truncation_obligations,
    load_parent,
)


TOP_KS = (1, 5, 10)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-index", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    parent = load_parent()
    run_path = args.run_index if args.run_index.is_absolute() else REPO_ROOT / args.run_index
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    run = load_json(run_path)
    candidate_by_sample = {
        item["sample_id"]: item for item in load_json(CANDIDATE_INDEX)["samples"]
    }
    known_by_sample = {
        item["sample_id"]: item for item in load_json(KNOWN_RUN)["samples"]
    }
    anchors = parent.oracle_anchors()
    counts = {k: Counter() for k in TOP_KS}
    root_counts = {k: Counter() for k in TOP_KS}
    cases: list[dict[str, Any]] = []
    excluded_truncation_total = 0
    for sample in run["samples"]:
        if sample["status"] != "success":
            continue
        sample_id = sample["sample_id"]
        candidate_output = load_json(repo_path(candidate_by_sample[sample_id]["path"]))
        aliases = {
            item["candidate_id"]: set(item["function_refs"])
            for item in candidate_output["candidates"]
        }
        candidate_refs = set().union(*aliases.values())
        facts = load_json(repo_path(known_by_sample[sample_id]["facts"]["path"]))
        oracle_roots, traces = call_connected_entrypoints(facts, candidate_refs)
        views = {
            item["rank"]: load_json(repo_path(item["view"]["path"]))
            for item in sample["candidates"]
        }
        candidate_meta = {item["rank"]: item for item in sample["candidates"]}
        topk_results: dict[str, Any] = {}
        for k in TOP_KS:
            matched_ranks = [
                rank
                for rank, item in sorted(candidate_meta.items())
                if rank <= k and aliases[item["candidate_id"]] & oracle_roots
            ]
            recovered_roots = set().union(
                *(
                    aliases[candidate_meta[rank]["candidate_id"]] & oracle_roots
                    for rank in matched_ranks
                )
            ) if matched_ranks else set()
            reachable = parent.reachable_function_refs(facts, recovered_roots)
            obligations, non_path = parent.typed_obligations(
                facts, anchors[sample_id], reachable
            )
            obligations, excluded = exclude_truncation_obligations(
                parent, facts, obligations
            )
            excluded_truncation_total += len(excluded) if k == 10 else 0
            matched_views = [views[rank] for rank in matched_ranks]
            spans = parent.merge_spans(matched_views)
            covered = [
                item["id"]
                for item in obligations
                if parent.obligation_covered(item, spans)
            ]
            recovered = bool(recovered_roots)
            caller_complete = recovered and all(
                parent.entry_caller_complete(view) for view in matched_views
            )
            cross_boundary = parent.cross_boundary_case(
                facts, recovered_roots, obligations
            ) if recovered else False
            counter = counts[k]
            counter["cases"] += 1
            counter["candidate_recovered_cases"] += int(recovered)
            counter["entry_caller_complete_cases"] += int(caller_complete)
            if recovered:
                counter["obligations"] += len(obligations)
                counter["covered_obligations"] += len(covered)
            if cross_boundary and recovered:
                counter["cross_boundary_cases"] += 1
                counter["cross_boundary_obligations"] += len(obligations)
                counter["cross_boundary_covered_obligations"] += len(covered)
            roots = root_counts[k]
            roots["oracle_roots"] += len(oracle_roots)
            roots["recovered_roots"] += len(recovered_roots)
            topk_results[f"top_{k}"] = {
                "candidate_recovered": recovered,
                "matched_ranks": matched_ranks,
                "oracle_root_refs": sorted(oracle_roots),
                "recovered_root_refs": sorted(recovered_roots),
                "unrecovered_root_refs": sorted(oracle_roots - recovered_roots),
                "entry_caller_complete": caller_complete,
                "cross_boundary": cross_boundary,
                "obligations": len(obligations),
                "covered_obligations": len(covered),
                "missing_obligation_ids": [
                    item["id"] for item in obligations if item["id"] not in covered
                ],
                "excluded_non_path_anchor_ids": non_path,
                "excluded_truncation_obligation_ids": excluded,
            }
        cases.append(
            {
                "sample_id": sample_id,
                "case_id": sample["case_id"],
                "oracle_entrypoint_traces": traces,
                "results": topk_results,
            }
        )
    summary: dict[str, Any] = {}
    for k in TOP_KS:
        values = dict(counts[k])
        denominator = values.get("obligations", 0)
        cross_denominator = values.get("cross_boundary_obligations", 0)
        values.update(root_counts[k])
        values["oracle_root_recovery"] = (
            values.get("recovered_roots", 0) / values.get("oracle_roots", 1)
        )
        values["typed_source_obligation_coverage"] = (
            values.get("covered_obligations", 0) / denominator
            if denominator
            else None
        )
        values["cross_boundary_typed_source_obligation_coverage"] = (
            values.get("cross_boundary_covered_obligations", 0) / cross_denominator
            if cross_denominator
            else None
        )
        summary[f"top_{k}"] = values
    output = {
        "schema_version": 1,
        "purpose": "post-freeze recovered-root-conditioned source-fact sensitivity; not frozen primary",
        "run_index": rel(run_path),
        "run_index_sha256": sha256_file(run_path),
        "evaluator": rel(Path(__file__)),
        "evaluator_sha256": sha256_file(Path(__file__)),
        "protocol": {
            "entrypoint_rule": "resolved call-connected external entries only",
            "denominator_rule": "at each Top-k, layer-2 obligations are derived only from the exact oracle roots present in that Top-k",
            "source_fact_rule": "older-lane unresolved:truncation artifacts are excluded",
            "status": "post_hoc sensitivity; frozen v1 primary remains unchanged"
        },
        "sample_count": len(cases),
        "excluded_top10_truncation_obligations": excluded_truncation_total,
        "summary": summary,
        "cases": cases,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print(
        {
            "samples": len(cases),
            "excluded_top10_truncation_obligations": excluded_truncation_total,
            "top_10": summary["top_10"],
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
