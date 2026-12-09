#!/usr/bin/env python3
"""Diagnose frozen boundary-tier misses against saved candidate capsules."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import Any

from common import REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


ALLOWED_KINDS = {
    "internal",
    "library",
    "modifier",
    "external",
    "low_level",
    "delegate",
    "send",
    "transfer",
    "create",
}
MAX_DEPTH = 4


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evaluation", required=True, type=Path)
    parser.add_argument("--run-index", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def resolve(path: Path) -> Path:
    return path if path.is_absolute() else REPO_ROOT / path


def adjacency(
    calls: list[dict[str, Any]], allowed: set[str] | None
) -> dict[str, set[str]]:
    result: dict[str, set[str]] = defaultdict(set)
    for call in calls:
        if allowed is not None and call["kind"] not in allowed:
            continue
        targets = set(call.get("dispatch_candidate_refs", []))
        if call.get("target_function_ref"):
            targets.add(call["target_function_ref"])
        result[call["source_function_ref"]].update(targets)
    return result


def shortest_depth(graph: dict[str, set[str]], root: str, target: str) -> int | None:
    queue = deque([(root, 0)])
    seen: set[str] = set()
    while queue:
        current, depth = queue.popleft()
        if current == target:
            return depth
        if current in seen:
            continue
        seen.add(current)
        queue.extend((item, depth + 1) for item in sorted(graph.get(current, set()) - seen))
    return None


def classify_target(
    target_ref: str,
    candidate: dict[str, Any],
    capsule: dict[str, Any],
    boundary_view: dict[str, Any],
    category: str,
) -> dict[str, Any]:
    selected = {
        frame["function_ref"] for frame in boundary_view["execution_graph"]["frames"]
    }
    if target_ref in selected:
        if category == "data_edge" and "data_edge_budget_exhausted" in boundary_view["evidence_gaps"]:
            reason = "data_edge_budget"
        elif category == "call_edge" and "call_edge_budget_exhausted" in boundary_view["evidence_gaps"]:
            reason = "call_edge_budget"
        else:
            reason = "selected_function_record_gap"
        return {"reason": reason, "candidate_rank": candidate["rank"], "depth": None}
    functions = {item["id"] for item in capsule["functions"]}
    if target_ref not in functions:
        return {
            "reason": "upstream_candidate_capsule_absent",
            "candidate_rank": candidate["rank"],
            "depth": None,
        }
    root = candidate["function_ref"]
    all_depth = shortest_depth(adjacency(capsule["call_edges"], None), root, target_ref)
    if all_depth is None:
        return {
            "reason": "upstream_candidate_capsule_disconnected",
            "candidate_rank": candidate["rank"],
            "depth": None,
        }
    allowed_depth = shortest_depth(
        adjacency(capsule["call_edges"], ALLOWED_KINDS), root, target_ref
    )
    if allowed_depth is None:
        reason = "excluded_call_kind"
        depth = all_depth
    elif allowed_depth > MAX_DEPTH:
        reason = "depth_limit"
        depth = allowed_depth
    elif "function_budget_exhausted" in boundary_view["evidence_gaps"]:
        reason = "function_budget"
        depth = allowed_depth
    else:
        reason = "unexplained_selection_gap"
        depth = allowed_depth
    return {"reason": reason, "candidate_rank": candidate["rank"], "depth": depth}


def main() -> int:
    args = parse_args()
    evaluation_path = resolve(args.evaluation)
    run_path = resolve(args.run_index)
    output_path = resolve(args.output)
    evaluation = load_json(evaluation_path)
    run = load_json(run_path)
    run_samples = {item["sample_id"]: item for item in run["samples"]}
    reason_priority = {
        "selected_function_record_gap": 0,
        "data_edge_budget": 0,
        "call_edge_budget": 0,
        "function_budget": 1,
        "depth_limit": 2,
        "excluded_call_kind": 3,
        "unexplained_selection_gap": 4,
        "upstream_candidate_capsule_disconnected": 5,
        "upstream_candidate_capsule_absent": 6,
    }
    reason_counts: Counter[str] = Counter()
    category_reason_counts: Counter[str] = Counter()
    cases: list[dict[str, Any]] = []
    for case in evaluation["cases"]:
        boundary = case["tiers"]["boundary"]["top_10"]
        if not boundary["candidate_recovered"] or boundary["complete"]:
            continue
        sample_run = run_samples[case["sample_id"]]
        candidates = {
            item["rank"]: item
            for item in sample_run["candidates"]
            if item["rank"] in boundary["matched_ranks"]
        }
        loaded: dict[int, tuple[dict[str, Any], dict[str, Any]]] = {}
        for rank, candidate in candidates.items():
            loaded[rank] = (
                load_json(repo_path(candidate["source_capsule"])),
                load_json(repo_path(candidate["tiers"]["boundary"]["path"])),
            )
        obligations = {item["id"]: item for item in case["obligations"]}
        missing_records: list[dict[str, Any]] = []
        case_reasons: Counter[str] = Counter()
        for obligation_id in boundary["missing_obligation_ids"]:
            obligation = obligations[obligation_id]
            attempts: list[dict[str, Any]] = []
            for target_ref in obligation["oracle_function_refs"]:
                for rank, candidate in candidates.items():
                    capsule, view = loaded[rank]
                    attempt = classify_target(
                        target_ref, candidate, capsule, view, obligation["category"]
                    )
                    attempt["oracle_function_ref"] = target_ref
                    attempts.append(attempt)
            best = min(
                attempts,
                key=lambda item: (
                    reason_priority[item["reason"]],
                    item["depth"] if item["depth"] is not None else 10**9,
                    item["candidate_rank"],
                ),
            )
            reason_counts[best["reason"]] += 1
            category_reason_counts[f"{obligation['category']}:{best['reason']}"] += 1
            case_reasons[best["reason"]] += 1
            missing_records.append(
                {
                    "obligation_id": obligation_id,
                    "category": obligation["category"],
                    "reason": best["reason"],
                    "best_candidate_rank": best["candidate_rank"],
                    "best_depth": best["depth"],
                    "oracle_function_ref": best["oracle_function_ref"],
                }
            )
        cases.append(
            {
                "sample_id": case["sample_id"],
                "case_id": case["case_id"],
                "matched_candidate_ranks": boundary["matched_ranks"],
                "missing_count": len(missing_records),
                "reason_counts": dict(case_reasons.most_common()),
                "missing": missing_records,
            }
        )
    cases.sort(key=lambda item: (-item["missing_count"], item["sample_id"]))
    output = {
        "schema_version": 1,
        "purpose": "post-freeze boundary-tier miss diagnosis; heuristic and non-causal",
        "evaluation": rel(evaluation_path),
        "evaluation_sha256": sha256_file(evaluation_path),
        "run_index": rel(run_path),
        "run_index_sha256": sha256_file(run_path),
        "boundary_max_depth": MAX_DEPTH,
        "allowed_call_kinds": sorted(ALLOWED_KINDS),
        "missing_obligations": sum(reason_counts.values()),
        "reason_counts": dict(reason_counts.most_common()),
        "category_reason_counts": dict(category_reason_counts.most_common()),
        "cases": cases,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print(
        {
            "missing_obligations": output["missing_obligations"],
            "reason_counts": output["reason_counts"],
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
