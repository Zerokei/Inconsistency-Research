#!/usr/bin/env python3
"""Evaluate typed source-fact retention with GT used only as a separate oracle."""

from __future__ import annotations

import argparse
import math
from collections import Counter, defaultdict, deque
from pathlib import Path
from statistics import mean, median
from typing import Any, Iterable

from common import EXP_DIR, REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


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
TIERS = ("direct", "authorization", "boundary", "adaptive")
TOP_KS = (1, 5, 10)


def distribution(values: list[int | float]) -> dict[str, Any]:
    if not values:
        return {"count": 0, "total": 0, "mean": None, "median": None, "p95": None, "max": None}
    ordered = sorted(values)
    return {
        "count": len(values),
        "total": round(sum(values), 6),
        "mean": round(mean(values), 6),
        "median": round(median(values), 6),
        "p95": round(ordered[math.ceil(0.95 * len(ordered)) - 1], 6),
        "max": round(ordered[-1], 6),
    }


def source_maps(payload: dict[str, Any]) -> dict[str, str]:
    return {item["id"]: item["path"] for item in payload.get("sources", [])}


def span_for(record: dict[str, Any], sources: dict[str, str]) -> tuple[str, int, int] | None:
    ref = record.get("source_ref")
    if not ref or not ref.get("line_start") or not ref.get("line_end"):
        return None
    path = sources.get(ref.get("source_id"))
    if path is None:
        return None
    return path, int(ref["line_start"]), int(ref["line_end"])


def overlaps(anchor: dict[str, Any], span: tuple[str, int, int]) -> bool:
    path, start, end = span
    return (
        path == anchor["source_path"]
        and anchor["line_start"] <= end
        and start <= anchor["line_end"]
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
    invalid = {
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
            if (sample["case_id"], anchor["id"]) not in invalid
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


def reachable_function_refs(
    facts: dict[str, Any], roots: set[str]
) -> set[str]:
    adjacency: dict[str, set[str]] = defaultdict(set)
    for call in facts.get("call_edges", []):
        targets = set(call.get("dispatch_candidate_refs", []))
        if call.get("target_function_ref"):
            targets.add(call["target_function_ref"])
        adjacency[call["source_function_ref"]].update(targets)
    queue = deque(sorted(roots))
    reachable: set[str] = set()
    while queue:
        current = queue.popleft()
        if current in reachable:
            continue
        reachable.add(current)
        queue.extend(sorted(adjacency.get(current, set()) - reachable))
    return reachable


def record_function_ref(category: str, record: dict[str, Any]) -> str | None:
    if category == "function":
        return record.get("id")
    if category == "call_edge":
        return record.get("source_function_ref")
    return record.get("function_ref")


def typed_obligations(
    facts: dict[str, Any],
    anchors: list[dict[str, Any]],
    reachable_refs: set[str],
) -> tuple[list[dict[str, Any]], list[str]]:
    sources = source_maps(facts)
    collections = {
        "function": facts.get("functions", []),
        "guard": facts.get("guards", []),
        "effect": facts.get("effects", []),
        "call_edge": facts.get("call_edges", []),
        "data_edge": facts.get("data_edges", []),
        "lifecycle_fact": facts.get("lifecycle_facts", []),
        "unresolved": facts.get("unresolved", []),
        "variable": facts.get("variables", []),
    }
    obligations: list[dict[str, Any]] = []
    excluded_anchor_ids: list[str] = []
    for anchor in anchors:
        category_functions: dict[str, set[str]] = defaultdict(set)
        binding = False
        for category, records in collections.items():
            for record in records:
                function_ref = record_function_ref(category, record)
                if function_ref not in reachable_refs:
                    continue
                span = span_for(record, sources)
                if span and overlaps(anchor, span):
                    category_functions[category].add(function_ref)
                    if category == "call_edge" and record.get("argument_bindings"):
                        binding = True
        if binding:
            category_functions["argument_binding"].update(
                category_functions["call_edge"]
            )
        if not category_functions:
            excluded_anchor_ids.append(anchor["id"])
            continue
        for category in sorted(category_functions):
            obligations.append(
                {
                    "id": f"{anchor['id']}:{category}",
                    "anchor_id": anchor["id"],
                    "category": category,
                    "source_path": anchor["source_path"],
                    "line_start": anchor["line_start"],
                    "line_end": anchor["line_end"],
                    "oracle_function_refs": sorted(category_functions[category]),
                }
            )
    return obligations, excluded_anchor_ids


def view_spans(view: dict[str, Any]) -> dict[str, list[tuple[str, int, int]]]:
    sources = source_maps(view)
    result: dict[str, list[tuple[str, int, int]]] = defaultdict(list)

    def add(category: str, records: Iterable[dict[str, Any]]) -> None:
        for record in records:
            span = span_for(record, sources)
            if span:
                result[category].append(span)
                result["source_span"].append(span)

    frames = view["execution_graph"]["frames"]
    add("function", frames)
    add("guard", view["guards"])
    add("effect", view["effects"])
    calls = view["execution_graph"]["call_edges"]
    add("call_edge", calls)
    add("argument_binding", [item for item in calls if item.get("argument_bindings")])
    add("data_edge", view["data_edges"])
    add("lifecycle_fact", view["lifecycle_facts"])
    add("unresolved", view["unresolved"])
    add("variable", view["variables"])
    return result


def obligation_covered(
    obligation: dict[str, Any], spans: dict[str, list[tuple[str, int, int]]]
) -> bool:
    anchor = {
        "source_path": obligation["source_path"],
        "line_start": obligation["line_start"],
        "line_end": obligation["line_end"],
    }
    return any(overlaps(anchor, span) for span in spans.get(obligation["category"], []))


def merge_spans(views: list[dict[str, Any]]) -> dict[str, list[tuple[str, int, int]]]:
    merged: dict[str, list[tuple[str, int, int]]] = defaultdict(list)
    for view in views:
        for category, values in view_spans(view).items():
            merged[category].extend(values)
    return merged


def entry_caller_complete(view: dict[str, Any]) -> bool:
    caller_ref = view["entrypoint"]["caller_principal_ref"]
    return any(
        item["variable_ref"] == caller_ref
        and item["expression"] == "msg.sender"
        and "entry_caller" in item["observed_roles"]
        for item in view["principal_candidates"]
    )


def cross_boundary_case(
    facts: dict[str, Any],
    roots: set[str],
    obligations: list[dict[str, Any]],
) -> bool:
    functions = {item["id"]: item for item in facts.get("functions", [])}
    root_locations = {
        (
            functions[item]["contract"],
            (functions[item].get("source_ref") or {}).get("source_id"),
        )
        for item in roots
        if item in functions
    }
    obligation_refs = {
        function_ref
        for obligation in obligations
        for function_ref in obligation["oracle_function_refs"]
    }
    obligation_locations = {
        (
            functions[item]["contract"],
            (functions[item].get("source_ref") or {}).get("source_id"),
        )
        for item in obligation_refs
        if item in functions
    }
    if obligation_locations - root_locations:
        return True
    call_anchor_spans = [
        obligation
        for obligation in obligations
        if obligation["category"] == "call_edge"
    ]
    sources = source_maps(facts)
    for call in facts.get("call_edges", []):
        span = span_for(call, sources)
        if span is None or call.get("caller_context") == "preserved":
            continue
        if any(
            overlaps(
                {
                    "source_path": obligation["source_path"],
                    "line_start": obligation["line_start"],
                    "line_end": obligation["line_end"],
                },
                span,
            )
            for obligation in call_anchor_spans
        ):
            return True
    return False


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
    run_path = args.run_index if args.run_index.is_absolute() else REPO_ROOT / args.run_index
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    run = load_json(run_path)
    candidate_index = load_json(CANDIDATE_INDEX)
    known_run = load_json(KNOWN_FOCUS_RUN)
    lineage = load_json(LINEAGE)
    anchors_by_sample = oracle_anchors()
    candidate_by_sample = {item["sample_id"]: item for item in candidate_index["samples"]}
    known_by_sample = {item["sample_id"]: item for item in known_run["samples"]}
    lineage_by_sample = {item["sample_id"]: item for item in lineage["samples"]}

    tier_topk: dict[str, dict[int, Counter[str]]] = {
        tier: {k: Counter() for k in TOP_KS} for tier in TIERS
    }
    tier_sizes: dict[str, list[int]] = {tier: [] for tier in TIERS}
    tier_ratios: dict[str, list[float]] = {tier: [] for tier in TIERS}
    cumulative_sizes: dict[str, dict[int, list[int]]] = {
        tier: {k: [] for k in TOP_KS} for tier in TIERS
    }
    cases: list[dict[str, Any]] = []
    selected_samples = [
        item
        for item in run["samples"]
        if item["status"] == "success"
        and (args.partition is None or item["evaluation_partition"] == args.partition)
    ]
    for sample in selected_samples:
        sample_id = sample["sample_id"]
        anchors = anchors_by_sample[sample_id]
        candidate_record = candidate_by_sample[sample_id]
        candidate_output = load_json(repo_path(candidate_record["path"]))
        aliases = {
            item["candidate_id"]: set(item["function_refs"])
            for item in candidate_output["candidates"]
        }
        known_facts = load_json(repo_path(known_by_sample[sample_id]["facts"]["path"]))
        candidate_refs = set().union(*aliases.values())
        oracle_refs = oracle_entrypoints(known_facts, candidate_refs)
        matched_ranks = [
            item["rank"]
            for item in sample["candidates"]
            if aliases[item["candidate_id"]] & oracle_refs
        ]
        reachable_refs = reachable_function_refs(known_facts, oracle_refs)
        obligations, excluded_anchor_ids = typed_obligations(
            known_facts, anchors, reachable_refs
        )
        cross_boundary = cross_boundary_case(
            known_facts, oracle_refs, obligations
        )
        case_tiers: dict[str, Any] = {}
        for tier in TIERS:
            views_by_rank: dict[int, dict[str, Any]] = {}
            for candidate in sample["candidates"]:
                selected_tier = candidate["adaptive_tier"] if tier == "adaptive" else tier
                view_record = candidate["tiers"][selected_tier]
                tier_sizes[tier].append(view_record["bytes"])
                tier_ratios[tier].append(view_record["bytes"] / candidate["source_capsule_bytes"])
                views_by_rank[candidate["rank"]] = load_json(repo_path(view_record["path"]))
            tier_results: dict[str, Any] = {}
            for k in TOP_KS:
                present = [rank for rank in views_by_rank if rank <= k]
                cumulative_sizes[tier][k].append(
                    sum(
                        sample["candidates"][rank - 1]["tiers"][
                            sample["candidates"][rank - 1]["adaptive_tier"]
                            if tier == "adaptive"
                            else tier
                        ]["bytes"]
                        for rank in present
                    )
                )
                matched_present = [rank for rank in matched_ranks if rank <= k]
                matched_views = [views_by_rank[rank] for rank in matched_present]
                spans = merge_spans(matched_views)
                covered_ids = [
                    obligation["id"]
                    for obligation in obligations
                    if obligation_covered(obligation, spans)
                ]
                recovered = bool(matched_present)
                caller_complete = recovered and all(entry_caller_complete(view) for view in matched_views)
                complete = recovered and len(covered_ids) == len(obligations)
                counts = tier_topk[tier][k]
                counts["cases"] += 1
                counts["candidate_recovered_cases"] += int(recovered)
                counts["entry_caller_complete_cases"] += int(caller_complete)
                counts["complete_cases"] += int(complete)
                counts["obligations"] += len(obligations) if recovered else 0
                counts["covered_obligations"] += len(covered_ids) if recovered else 0
                if cross_boundary and recovered:
                    counts["cross_boundary_cases"] += 1
                    counts["cross_boundary_obligations"] += len(obligations)
                    counts["cross_boundary_covered_obligations"] += len(covered_ids)
                tier_results[f"top_{k}"] = {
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
            case_tiers[tier] = tier_results
        cases.append(
            {
                "sample_id": sample_id,
                "case_id": sample["case_id"],
                "evaluation_partition": lineage_by_sample[sample_id]["evaluation_partition"],
                "candidate_count": sample["candidate_count"],
                "matched_candidate_ranks": matched_ranks,
                "cross_boundary": cross_boundary,
                "anchor_count": len(anchors),
                "path_relevant_anchor_count": len(anchors) - len(excluded_anchor_ids),
                "excluded_non_path_anchor_ids": excluded_anchor_ids,
                "typed_obligation_count": len(obligations),
                "obligations": obligations,
                "tiers": case_tiers,
            }
        )

    summary: dict[str, Any] = {}
    for tier in TIERS:
        summary[tier] = {}
        for k in TOP_KS:
            values = dict(tier_topk[tier][k])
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
            values["cumulative_bytes_per_case"] = distribution(cumulative_sizes[tier][k])
            summary[tier][f"top_{k}"] = values

    output = {
        "schema_version": 1,
        "purpose": "typed candidate-path fact retention; not authorization policy or vulnerability recall",
        "selected_partition": args.partition,
        "run_index": rel(run_path),
        "run_index_sha256": sha256_file(run_path),
        "candidate_index": rel(CANDIDATE_INDEX),
        "candidate_index_sha256": sha256_file(CANDIDATE_INDEX),
        "known_focus_oracle_run": rel(KNOWN_FOCUS_RUN),
        "known_focus_oracle_run_sha256": sha256_file(KNOWN_FOCUS_RUN),
        "sample_count": len(cases),
        "protocol": {
            "oracle_separation": "GT and known focus are read only by this evaluator",
            "typed_obligation": "one required source anchor crossed with each static fact category observed at that anchor on the oracle entrypoint's forward-reachable path",
            "non_path_anchor_rule": "required GT anchors with no fact owned by an oracle-entrypoint-reachable function are excluded because layer 2 does not recover sibling policy or benign-neighbor context",
            "candidate_recovered": "a GT-linked external entrypoint is within the selected top-k",
            "warning": "fact retention does not establish expected authorization or a vulnerability verdict"
        },
        "summary": summary,
        "view_sizes": {
            tier: {
                "bytes": distribution(tier_sizes[tier]),
                "source_capsule_ratio": distribution(tier_ratios[tier]),
            }
            for tier in TIERS
        },
        "cases": cases,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print({"sample_count": len(cases), "summary": summary})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

