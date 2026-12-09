#!/usr/bin/env python3
"""Evaluate existing source-fact expectations against candidate-local views."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import Any, Iterable

from common import REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


EXPECTATIONS = (
    REPO_ROOT
    / "experiments/15-authorization-path-representation-v2/development/fact-expectations-v1.json"
)


def contains(value: Any, fragment: str) -> bool:
    return fragment in str(value or "")


def variable_matches(variable: dict[str, Any], fragment: str) -> bool:
    return contains(variable.get("name"), fragment) or contains(
        variable.get("expression"), fragment
    )


def reachable(adjacency: dict[str, set[str]], starts: Iterable[str], targets: set[str]) -> bool:
    queue = deque(starts)
    seen: set[str] = set()
    while queue:
        current = queue.popleft()
        if current in targets:
            return True
        if current in seen:
            continue
        seen.add(current)
        queue.extend(sorted(adjacency.get(current, set()) - seen))
    return False


def union_views(views: list[dict[str, Any]]) -> dict[str, Any]:
    collections = (
        "guards",
        "effects",
        "data_edges",
        "lifecycle_facts",
        "variables",
        "unresolved",
    )
    output: dict[str, Any] = {key: [] for key in collections}
    output["functions"] = []
    output["call_edges"] = []
    output["focus_names"] = []
    seen: dict[str, set[str]] = defaultdict(set)
    for view in views:
        output["focus_names"].append(view["entrypoint"]["canonical_name"])
        for frame in view["execution_graph"]["frames"]:
            if frame["function_ref"] not in seen["functions"]:
                seen["functions"].add(frame["function_ref"])
                output["functions"].append(
                    {"id": frame["function_ref"], "canonical_name": frame["canonical_name"]}
                )
        for call in view["execution_graph"]["call_edges"]:
            if call["id"] not in seen["call_edges"]:
                seen["call_edges"].add(call["id"])
                output["call_edges"].append(call)
        for collection in collections:
            for record in view[collection]:
                if record["id"] not in seen[collection]:
                    seen[collection].add(record["id"])
                    output[collection].append(record)
    return output


def matching_calls(facts: dict[str, Any], check: dict[str, Any]) -> list[dict[str, Any]]:
    result = []
    for call in facts["call_edges"]:
        if check.get("target_contains") and not contains(
            call.get("target_signature"), check["target_contains"]
        ):
            continue
        if check.get("call_kind") and call["kind"] != check["call_kind"]:
            continue
        if check.get("destination_contains") and not contains(
            call.get("destination_expression"), check["destination_contains"]
        ):
            continue
        result.append(call)
    return result


def evaluate_check(facts: dict[str, Any], check: dict[str, Any]) -> tuple[bool, str]:
    kind = check["kind"]
    variables = {item["id"]: item for item in facts["variables"]}
    guards = {item["id"]: item for item in facts["guards"]}
    effects = {item["id"]: item for item in facts["effects"]}
    if kind == "focus_function":
        return check["value"] in facts["focus_names"], f"focus function {check['value']}"
    if kind == "function":
        passed = any(item["canonical_name"] == check["value"] for item in facts["functions"])
        return passed, f"function {check['value']}"
    if kind == "guard_contains":
        passed = any(contains(item["expression"], check["value"]) for item in facts["guards"])
        return passed, f"guard contains {check['value']}"
    if kind == "effect_kind":
        return any(item["kind"] == check["value"] for item in facts["effects"]), f"effect {check['value']}"
    if kind == "return_contains":
        passed = any(
            item["kind"] == "return_value"
            and any(contains(value, check["value"]) for value in item["argument_expressions"])
            for item in facts["effects"]
        )
        return passed, f"return contains {check['value']}"
    if kind == "variable_contains":
        return any(variable_matches(item, check["value"]) for item in facts["variables"]), f"variable {check['value']}"
    if kind == "state_write_contains":
        passed = any(
            item["kind"] == "state_write"
            and item.get("target_variable_ref") in variables
            and variable_matches(variables[item["target_variable_ref"]], check["value"])
            for item in facts["effects"]
        )
        return passed, f"state write {check['value']}"
    if kind == "lifecycle_state_contains":
        passed = any(
            item["state_variable_ref"] in variables
            and variable_matches(variables[item["state_variable_ref"]], check["value"])
            for item in facts["lifecycle_facts"]
        )
        return passed, f"lifecycle {check['value']}"
    if kind == "unresolved_kind":
        return any(item["kind"] == check["value"] for item in facts["unresolved"]), f"unresolved {check['value']}"
    if kind == "call_target":
        return bool(matching_calls(facts, check)), f"call {check['target_contains']}"
    if kind == "call_binding":
        for call in matching_calls(facts, check):
            for binding in call["argument_bindings"]:
                if check.get("formal_name") and binding.get("formal_name") != check["formal_name"]:
                    continue
                if contains(binding.get("actual_expression"), check["actual_contains"]):
                    return True, f"binding {check.get('formal_name')} <- {check['actual_contains']}"
        return False, f"binding {check.get('formal_name')} <- {check['actual_contains']}"

    adjacency: dict[str, set[str]] = defaultdict(set)
    for edge in facts["data_edges"]:
        for source in edge["source_refs"]:
            adjacency[source].add(edge["target_ref"])
    starts = {
        variable_id
        for variable_id, variable in variables.items()
        if variable_matches(variable, check["source_contains"])
    }
    if kind == "dataflow_to_call":
        targets: set[str] = set()
        for call in matching_calls(facts, check):
            if check["role"] == "destination":
                targets.update(call["destination_variable_refs"])
            else:
                for binding in call["argument_bindings"]:
                    if binding.get("formal_name") == check["formal_name"]:
                        targets.update(binding["actual_variable_refs"])
        return bool(starts and targets and reachable(adjacency, starts, targets)), "dataflow to call"
    if kind == "dataflow_to_guard":
        targets = {
            guard_id
            for guard_id, guard in guards.items()
            if contains(guard["expression"], check["guard_contains"])
        }
        return bool(starts and targets and reachable(adjacency, starts, targets)), "dataflow to guard"
    if kind == "dataflow_to_effect":
        targets = {effect_id for effect_id, effect in effects.items() if effect["kind"] == check["effect_kind"]}
        return bool(starts and targets and reachable(adjacency, starts, targets)), "dataflow to effect"
    if kind == "dataflow_to_state_write":
        targets = {
            effect_id
            for effect_id, effect in effects.items()
            if effect["kind"] == "state_write"
            and effect.get("target_variable_ref") in variables
            and variable_matches(variables[effect["target_variable_ref"]], check["state_contains"])
        }
        return bool(starts and targets and reachable(adjacency, starts, targets)), "dataflow to state write"
    raise ValueError(f"unsupported check kind: {kind}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-index", required=True, type=Path)
    parser.add_argument("--expectations", type=Path, default=EXPECTATIONS)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    run_path = args.run_index if args.run_index.is_absolute() else REPO_ROOT / args.run_index
    expectations_path = args.expectations if args.expectations.is_absolute() else REPO_ROOT / args.expectations
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    run = load_json(run_path)
    expectations = load_json(expectations_path)
    by_sample = {item["sample_id"]: item for item in run["samples"]}
    tiers = ("direct", "authorization", "boundary", "adaptive")
    tier_counts = {tier: Counter() for tier in tiers}
    samples: list[dict[str, Any]] = []
    for expected in expectations["samples"]:
        sample = by_sample[expected["sample_id"]]
        candidate_names = {item["canonical_name"] for item in sample["candidates"]}
        wanted_names = {
            check["value"] for check in expected["checks"] if check["kind"] == "focus_function"
        }
        matched_candidates = [
            item for item in sample["candidates"] if item["canonical_name"] in wanted_names
        ]
        ranking_gaps = sorted(wanted_names - candidate_names)
        tier_results: dict[str, Any] = {}
        for tier in tiers:
            views = [
                load_json(
                    repo_path(
                        item["tiers"][
                            item["adaptive_tier"] if tier == "adaptive" else tier
                        ]["path"]
                    )
                )
                for item in matched_candidates
            ]
            facts = union_views(views)
            checks = []
            for check in expected["checks"]:
                passed, description = evaluate_check(facts, check)
                classification = "passed" if passed else (
                    "candidate_ranking_gap"
                    if not matched_candidates
                    or (check["kind"] == "focus_function" and check["value"] in ranking_gaps)
                    else "fact_missing"
                )
                tier_counts[tier][classification] += 1
                checks.append(
                    {
                        "passed": passed,
                        "classification": classification,
                        "description": description,
                        "check": check,
                    }
                )
            principal_checks = []
            for view in views:
                principal = next(
                    (
                        item
                        for item in view["principal_candidates"]
                        if "entry_caller" in item["observed_roles"]
                    ),
                    None,
                )
                passed = bool(principal and principal["expression"] == "msg.sender")
                classification = "passed" if passed else "fact_missing"
                tier_counts[tier][classification] += 1
                principal_checks.append(
                    {
                        "passed": passed,
                        "classification": classification,
                        "description": f"entry caller principal for {view['entrypoint']['canonical_name']}",
                    }
                )
            tier_results[tier] = {
                "matched_candidate_count": len(matched_candidates),
                "checks": checks + principal_checks,
                "passed": sum(item["passed"] for item in checks + principal_checks),
                "total": len(checks + principal_checks),
            }
        samples.append(
            {
                "sample_id": expected["sample_id"],
                "case_id": sample["case_id"],
                "wanted_focus_names": sorted(wanted_names),
                "matched_candidate_ranks": [item["rank"] for item in matched_candidates],
                "ranking_gaps": ranking_gaps,
                "tiers": tier_results,
            }
        )
    output = {
        "schema_version": 1,
        "purpose": "development-only factual recovery; not authorization policy or vulnerability evaluation",
        "run_index": rel(run_path),
        "run_index_sha256": sha256_file(run_path),
        "expectations": rel(expectations_path),
        "expectations_sha256": sha256_file(expectations_path),
        "sample_count": len(samples),
        "tier_summary": {tier: dict(sorted(counts.items())) for tier, counts in tier_counts.items()},
        "samples": samples,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print(output["tier_summary"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

