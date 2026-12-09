#!/usr/bin/env python3
"""Post-freeze diagnosis of missing validation obligations."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
import importlib.util
from pathlib import Path
from typing import Any

from common import REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


PARENT = (
    REPO_ROOT
    / "experiments/21-on-demand-path-facts/tools/evaluate_typed_obligations.py"
)
PARENT_SHA256 = "e9cfe0a4686ecabb473ea0fac252a294b8e4927de607d97a3bcd1b845abdb07f"
KNOWN_RUN = (
    REPO_ROOT
    / "experiments/19-lane-only-unified-replay/results/lane-only-v1/run-index.json"
)


def load_parent() -> Any:
    if sha256_file(PARENT) != PARENT_SHA256:
        raise RuntimeError("frozen experiment-21 evaluator changed")
    spec = importlib.util.spec_from_file_location("exp22_gap_parent", PARENT)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise RuntimeError(f"cannot import {PARENT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def shortest_depths(facts: dict[str, Any], roots: set[str]) -> dict[str, int]:
    adjacency: dict[str, set[str]] = defaultdict(set)
    for call in facts.get("call_edges", []):
        targets = set(call.get("dispatch_candidate_refs", []))
        if call.get("target_function_ref"):
            targets.add(call["target_function_ref"])
        adjacency[call["source_function_ref"]].update(targets)
    queue = deque((root, 0) for root in sorted(roots))
    result: dict[str, int] = {}
    while queue:
        current, depth = queue.popleft()
        if current in result:
            continue
        result[current] = depth
        queue.extend((target, depth + 1) for target in sorted(adjacency[current]))
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evaluation", required=True, type=Path)
    parser.add_argument("--run-index", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    parent = load_parent()
    evaluation_path = (
        args.evaluation if args.evaluation.is_absolute() else REPO_ROOT / args.evaluation
    )
    run_path = args.run_index if args.run_index.is_absolute() else REPO_ROOT / args.run_index
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    evaluation = load_json(evaluation_path)
    run = load_json(run_path)
    run_by_sample = {item["sample_id"]: item for item in run["samples"]}
    known_by_sample = {
        item["sample_id"]: item for item in load_json(KNOWN_RUN)["samples"]
    }
    reason_counts: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()
    unresolved_kind_counts: Counter[str] = Counter()
    cases: list[dict[str, Any]] = []
    excluded_truncation = 0
    substantive_missing = 0

    for case in evaluation["cases"]:
        result = case["results"]["top_10"]
        if not result["candidate_recovered"] or not result["missing_obligation_ids"]:
            continue
        sample = run_by_sample[case["sample_id"]]
        candidates = {item["rank"]: item for item in sample["candidates"]}
        matched = [candidates[rank] for rank in result["matched_ranks"]]
        views = [load_json(repo_path(item["view"]["path"])) for item in matched]
        states = [
            load_json(repo_path(item["continuation"]["path"])) for item in matched
        ]
        frame_refs = {
            frame["function_ref"]
            for view in views
            for frame in view["execution_graph"]["frames"]
        }
        frontier_refs = {
            item["function_ref"] for state in states for item in state["frontier"]
        }
        roots = {view["entrypoint"]["function_ref"] for view in views}
        facts = load_json(repo_path(known_by_sample[case["sample_id"]]["facts"]["path"]))
        depths = shortest_depths(facts, roots)
        source_map = parent.source_maps(facts)
        obligation_by_id = {item["id"]: item for item in case["obligations"]}
        missing_records: list[dict[str, Any]] = []
        for obligation_id in result["missing_obligation_ids"]:
            obligation = obligation_by_id[obligation_id]
            category = obligation["category"]
            oracle_refs = set(obligation["oracle_function_refs"])
            unresolved_kinds: list[str] = []
            if category == "unresolved":
                anchor = {
                    "source_path": obligation["source_path"],
                    "line_start": obligation["line_start"],
                    "line_end": obligation["line_end"],
                }
                unresolved_kinds = sorted(
                    {
                        item["kind"]
                        for item in facts.get("unresolved", [])
                        if item.get("function_ref") in oracle_refs
                        and (span := parent.span_for(item, source_map)) is not None
                        and parent.overlaps(anchor, span)
                    }
                )
                unresolved_kind_counts.update(unresolved_kinds)
            selected = bool(oracle_refs & frame_refs)
            on_frontier = bool(oracle_refs & frontier_refs)
            if unresolved_kinds and set(unresolved_kinds) == {"truncation"}:
                reason = "oracle_upstream_truncation_artifact"
                excluded_truncation += 1
            elif not selected and on_frontier:
                reason = "first_page_function_budget"
                substantive_missing += 1
            elif not selected:
                reason = "relation_not_enqueued"
                substantive_missing += 1
            elif category == "data_edge":
                reason = "data_edge_budget_or_closure"
                substantive_missing += 1
            elif category == "unresolved":
                reason = "source_fact_representation_gap"
                substantive_missing += 1
            else:
                reason = "selected_function_category_gap"
                substantive_missing += 1
            reason_counts[reason] += 1
            category_counts[category] += 1
            depth_values = [depths[ref] for ref in oracle_refs if ref in depths]
            missing_records.append(
                {
                    "obligation_id": obligation_id,
                    "category": category,
                    "oracle_function_refs": sorted(oracle_refs),
                    "function_selected": selected,
                    "function_on_continuation_frontier": on_frontier,
                    "known_call_depth": min(depth_values) if depth_values else None,
                    "unresolved_kinds": unresolved_kinds,
                    "reason": reason,
                }
            )
        cases.append(
            {
                "sample_id": case["sample_id"],
                "case_id": case["case_id"],
                "matched_ranks": result["matched_ranks"],
                "missing_count": len(missing_records),
                "reason_counts": dict(
                    sorted(Counter(item["reason"] for item in missing_records).items())
                ),
                "missing": missing_records,
            }
        )
    top10 = evaluation["summary"]["top_10"]
    adjusted_denominator = top10["obligations"] - excluded_truncation
    adjusted_coverage = (
        top10["covered_obligations"] / adjusted_denominator
        if adjusted_denominator
        else None
    )
    output = {
        "schema_version": 1,
        "purpose": "post-freeze diagnosis; does not modify frozen v1 scoring or production",
        "evaluation": rel(evaluation_path),
        "evaluation_sha256": sha256_file(evaluation_path),
        "run_index": rel(run_path),
        "run_index_sha256": sha256_file(run_path),
        "missing_obligations": sum(reason_counts.values()),
        "upstream_truncation_artifacts": excluded_truncation,
        "substantive_missing_obligations": substantive_missing,
        "reason_counts": dict(sorted(reason_counts.items())),
        "category_counts": dict(sorted(category_counts.items())),
        "unresolved_kind_counts": dict(sorted(unresolved_kind_counts.items())),
        "source_fact_sensitivity": {
            "covered_obligations": top10["covered_obligations"],
            "denominator_after_excluding_upstream_truncation_artifacts": adjusted_denominator,
            "coverage": adjusted_coverage,
            "status": "post_hoc_sensitivity_not_frozen_primary"
        },
        "cases": cases,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print(
        {
            "missing": output["missing_obligations"],
            "truncation_artifacts": excluded_truncation,
            "substantive_missing": substantive_missing,
            "reasons": output["reason_counts"],
            "source_fact_sensitivity": output["source_fact_sensitivity"],
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
