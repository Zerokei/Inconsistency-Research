#!/usr/bin/env python3
"""Post-freeze sensitivity using call-connected entries and source facts only."""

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
CANDIDATE_INDEX = (
    REPO_ROOT
    / "experiments/20-automatic-candidate-generation/results/authorization-lanes-v3/candidate-index.json"
)
KNOWN_RUN = (
    REPO_ROOT
    / "experiments/19-lane-only-unified-replay/results/lane-only-v1/run-index.json"
)
TOP_KS = (1, 5, 10)


def load_parent() -> Any:
    if sha256_file(PARENT) != PARENT_SHA256:
        raise RuntimeError("frozen experiment-21 evaluator changed")
    spec = importlib.util.spec_from_file_location("exp22_connected_parent", PARENT)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise RuntimeError(f"cannot import {PARENT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def call_connected_entrypoints(
    facts: dict[str, Any], candidate_refs: set[str]
) -> tuple[set[str], list[dict[str, Any]]]:
    functions = {item["id"]: item for item in facts["function_index"]}
    reverse: dict[str, set[str]] = defaultdict(set)
    for call in facts.get("call_edges", []):
        targets = set(call.get("dispatch_candidate_refs", []))
        if call.get("target_function_ref"):
            targets.add(call["target_function_ref"])
        for target in targets:
            reverse[target].add(call["source_function_ref"])
    result: set[str] = set()
    traces: list[dict[str, Any]] = []
    grouped: dict[str, set[str]] = defaultdict(set)
    for capsule in facts["capsules"]:
        grouped[capsule["focus_function_ref"]].update(capsule["entrypoint_refs"])
    for focus_ref, declared_entries in sorted(grouped.items()):
        focus = functions[focus_ref]
        if (
            focus["external_entry"]
            and focus["implemented"]
            and focus["target_scope"] == "target"
        ):
            connected = {focus_ref} if focus_ref in candidate_refs else set()
        else:
            queue = deque([focus_ref])
            ancestors: set[str] = set()
            while queue:
                current = queue.popleft()
                for caller in sorted(reverse.get(current, set())):
                    if caller not in ancestors:
                        ancestors.add(caller)
                        queue.append(caller)
            connected = {
                ref
                for ref in ancestors & declared_entries & candidate_refs
                if functions[ref]["external_entry"]
                and functions[ref]["implemented"]
                and functions[ref]["target_scope"] == "target"
            }
        result.update(connected)
        traces.append(
            {
                "focus_function_ref": focus_ref,
                "focus_canonical_name": focus["canonical_name"],
                "declared_candidate_entry_refs": sorted(declared_entries & candidate_refs),
                "call_connected_candidate_entry_refs": sorted(connected),
            }
        )
    return result, traces


def exclude_truncation_obligations(
    parent: Any,
    facts: dict[str, Any],
    obligations: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    sources = parent.source_maps(facts)
    kept: list[dict[str, Any]] = []
    excluded: list[str] = []
    for obligation in obligations:
        if obligation["category"] != "unresolved":
            kept.append(obligation)
            continue
        anchor = {
            "source_path": obligation["source_path"],
            "line_start": obligation["line_start"],
            "line_end": obligation["line_end"],
        }
        oracle_refs = set(obligation["oracle_function_refs"])
        kinds = {
            item["kind"]
            for item in facts.get("unresolved", [])
            if item.get("function_ref") in oracle_refs
            and (span := parent.span_for(item, sources)) is not None
            and parent.overlaps(anchor, span)
        }
        if kinds and kinds == {"truncation"}:
            excluded.append(obligation["id"])
        else:
            kept.append(obligation)
    return kept, excluded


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
    cases: list[dict[str, Any]] = []
    all_excluded: list[str] = []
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
        oracle_refs, traces = call_connected_entrypoints(facts, candidate_refs)
        reachable = parent.reachable_function_refs(facts, oracle_refs)
        obligations, non_path = parent.typed_obligations(
            facts, anchors[sample_id], reachable
        )
        obligations, excluded_truncation = exclude_truncation_obligations(
            parent, facts, obligations
        )
        all_excluded.extend(f"{sample_id}:{item}" for item in excluded_truncation)
        cross_boundary = parent.cross_boundary_case(facts, oracle_refs, obligations)
        matched_ranks = [
            item["rank"]
            for item in sample["candidates"]
            if aliases[item["candidate_id"]] & oracle_refs
        ]
        views = {
            item["rank"]: load_json(repo_path(item["view"]["path"]))
            for item in sample["candidates"]
        }
        topk: dict[str, Any] = {}
        for k in TOP_KS:
            ranks = [rank for rank in matched_ranks if rank <= k]
            spans = parent.merge_spans([views[rank] for rank in ranks])
            covered = [
                item["id"]
                for item in obligations
                if parent.obligation_covered(item, spans)
            ]
            recovered = bool(ranks)
            caller_complete = recovered and all(
                parent.entry_caller_complete(views[rank]) for rank in ranks
            )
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
            topk[f"top_{k}"] = {
                "candidate_recovered": recovered,
                "matched_ranks": ranks,
                "entry_caller_complete": caller_complete,
                "obligations": len(obligations),
                "covered_obligations": len(covered),
                "missing_obligation_ids": [
                    item["id"] for item in obligations if item["id"] not in covered
                ],
            }
        cases.append(
            {
                "sample_id": sample_id,
                "case_id": sample["case_id"],
                "oracle_entrypoint_traces": traces,
                "call_connected_candidate_refs": sorted(oracle_refs),
                "matched_candidate_ranks": matched_ranks,
                "cross_boundary": cross_boundary,
                "typed_source_obligations": len(obligations),
                "excluded_non_path_anchor_ids": non_path,
                "excluded_truncation_obligation_ids": excluded_truncation,
                "results": topk,
            }
        )
    summary: dict[str, Any] = {}
    for k in TOP_KS:
        values = dict(counts[k])
        denominator = values.get("obligations", 0)
        cross_denominator = values.get("cross_boundary_obligations", 0)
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
        "purpose": "post-freeze call-connected/source-fact sensitivity; not frozen primary",
        "run_index": rel(run_path),
        "run_index_sha256": sha256_file(run_path),
        "candidate_index": rel(CANDIDATE_INDEX),
        "candidate_index_sha256": sha256_file(CANDIDATE_INDEX),
        "protocol": {
            "entrypoint_rule": "an internal known focus is linked only to declared external candidate entries with a resolved forward call path to that focus",
            "source_fact_rule": "unresolved:truncation records injected by an older bounded lane are excluded",
            "status": "post_hoc sensitivity; frozen v1 primary remains unchanged"
        },
        "sample_count": len(cases),
        "excluded_truncation_obligations": len(all_excluded),
        "summary": summary,
        "cases": cases,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print(
        {
            "samples": len(cases),
            "excluded_truncation_obligations": len(all_excluded),
            "top_10": summary["top_10"],
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
