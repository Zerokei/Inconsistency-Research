#!/usr/bin/env python3
"""Verify evaluation-only factual anchors in the 13 development capsules."""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import json
from pathlib import Path
from typing import Any, Iterable


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=False) + "\n").encode()


def contains(value: Any, fragment: str) -> bool:
    return fragment in str(value or "")


def variable_matches(variable: dict[str, Any], fragment: str) -> bool:
    return contains(variable.get("name"), fragment) or contains(variable.get("expression"), fragment)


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


def matching_calls(facts: dict[str, Any], check: dict[str, Any]) -> list[dict[str, Any]]:
    result = []
    for call in facts["call_edges"]:
        if check.get("target_contains") and not contains(call.get("target_signature"), check["target_contains"]):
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
    functions = {item["id"]: item for item in facts["functions"]}
    guards = {item["id"]: item for item in facts["guards"]}
    effects = {item["id"]: item for item in facts["effects"]}
    focus_ids = {item["focus_function_ref"] for item in facts["capsules"]}

    if kind == "focus_function":
        passed = any(functions.get(item, {}).get("canonical_name") == check["value"] for item in focus_ids)
        return passed, f"focus function {check['value']}"
    if kind == "function":
        passed = any(item["canonical_name"] == check["value"] for item in facts["functions"])
        return passed, f"function {check['value']}"
    if kind == "guard_contains":
        passed = any(contains(item["expression"], check["value"]) for item in facts["guards"])
        return passed, f"guard contains {check['value']}"
    if kind == "effect_kind":
        passed = any(item["kind"] == check["value"] for item in facts["effects"])
        return passed, f"effect kind {check['value']}"
    if kind == "return_contains":
        passed = any(
            item["kind"] == "return_value"
            and any(contains(value, check["value"]) for value in item["argument_expressions"])
            for item in facts["effects"]
        )
        return passed, f"return contains {check['value']}"
    if kind == "variable_contains":
        passed = any(variable_matches(item, check["value"]) for item in facts["variables"])
        return passed, f"variable contains {check['value']}"
    if kind == "state_write_contains":
        passed = any(
            item["kind"] == "state_write"
            and item["target_variable_ref"] in variables
            and variable_matches(variables[item["target_variable_ref"]], check["value"])
            for item in facts["effects"]
        )
        return passed, f"state write contains {check['value']}"
    if kind == "lifecycle_state_contains":
        passed = any(
            item["state_variable_ref"] in variables
            and variable_matches(variables[item["state_variable_ref"]], check["value"])
            for item in facts["lifecycle_facts"]
        )
        return passed, f"lifecycle state contains {check['value']}"
    if kind == "unresolved_kind":
        passed = any(item["kind"] == check["value"] for item in facts["unresolved"])
        return passed, f"unresolved kind {check['value']}"
    if kind == "call_target":
        passed = bool(matching_calls(facts, check))
        return passed, f"call target contains {check['target_contains']}"
    if kind == "call_binding":
        for call in matching_calls(facts, check):
            for binding in call["argument_bindings"]:
                if check.get("formal_name") and binding.get("formal_name") != check["formal_name"]:
                    continue
                if contains(binding.get("actual_expression"), check["actual_contains"]):
                    return True, f"call binding {check.get('formal_name')} <- {check['actual_contains']}"
        return False, f"call binding {check.get('formal_name')} <- {check['actual_contains']}"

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
            elif check["role"] == "formal":
                for binding in call["argument_bindings"]:
                    if binding.get("formal_name") == check["formal_name"]:
                        targets.update(binding["actual_variable_refs"])
            else:
                raise ValueError(f"unsupported call dataflow role {check['role']!r}")
        passed = bool(starts and targets and reachable(adjacency, starts, targets))
        return passed, f"dataflow {check['source_contains']} -> call {check['target_contains']} {check['role']}"
    if kind == "dataflow_to_guard":
        targets = {
            guard_id
            for guard_id, guard in guards.items()
            if contains(guard["expression"], check["guard_contains"])
        }
        passed = bool(starts and targets and reachable(adjacency, starts, targets))
        return passed, f"dataflow {check['source_contains']} -> guard {check['guard_contains']}"
    if kind == "dataflow_to_effect":
        targets = {
            effect_id
            for effect_id, effect in effects.items()
            if effect["kind"] == check["effect_kind"]
        }
        passed = bool(starts and targets and reachable(adjacency, starts, targets))
        return passed, f"dataflow {check['source_contains']} -> effect {check['effect_kind']}"
    if kind == "dataflow_to_state_write":
        targets = {
            effect_id
            for effect_id, effect in effects.items()
            if effect["kind"] == "state_write"
            and effect["target_variable_ref"] in variables
            and variable_matches(variables[effect["target_variable_ref"]], check["state_contains"])
        }
        passed = bool(starts and targets and reachable(adjacency, starts, targets))
        return passed, f"dataflow {check['source_contains']} -> state write {check['state_contains']}"
    raise ValueError(f"unsupported check kind {kind!r}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-index", required=True, type=Path)
    parser.add_argument("--expectations", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[3]
    run_index = load_json(args.run_index)
    expectations = load_json(args.expectations)
    result_by_sample = {item["sample_id"]: item for item in run_index["samples"]}
    sample_results: list[dict[str, Any]] = []
    total_checks = 0
    passed_checks = 0
    for expected in expectations["samples"]:
        sample_id = expected["sample_id"]
        run_result = result_by_sample[sample_id]
        if run_result["status"] != "success":
            sample_results.append(
                {"sample_id": sample_id, "passed": False, "checks": [], "failure": run_result["status"]}
            )
            continue
        facts_path = Path(run_result["facts"]["path"])
        if not facts_path.is_absolute():
            facts_path = repo_root / facts_path
        facts = load_json(facts_path)
        checks: list[dict[str, Any]] = []
        for check in expected["checks"]:
            passed, description = evaluate_check(facts, check)
            checks.append({"passed": passed, "description": description, "check": check})
            total_checks += 1
            passed_checks += int(passed)

        principal_checks: list[dict[str, Any]] = []
        variables = {item["id"]: item for item in facts["variables"]}
        functions = {item["id"]: item for item in facts["functions"]}
        for capsule in facts["capsules"]:
            function = functions[capsule["focus_function_ref"]]
            principal = variables.get(function["caller_principal_ref"])
            passed = bool(
                function["external_entry"]
                and principal
                and principal["expression"] == "msg.sender"
                and principal["origin"] == "context"
            )
            description = f"external focus caller principal for {function['canonical_name']}"
            principal_checks.append({"passed": passed, "description": description})
            total_checks += 1
            passed_checks += int(passed)
        all_checks = checks + principal_checks
        sample_results.append(
            {
                "sample_id": sample_id,
                "case_id": run_result["case_id"],
                "passed": all(item["passed"] for item in all_checks),
                "checks": all_checks,
            }
        )

    report = {
        "schema_version": 1,
        "sample_count": len(sample_results),
        "fully_passed_samples": sum(item["passed"] for item in sample_results),
        "total_checks": total_checks,
        "passed_checks": passed_checks,
        "samples": sample_results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(canonical_bytes(report))
    print(json.dumps({key: report[key] for key in ("sample_count", "fully_passed_samples", "total_checks", "passed_checks")}, sort_keys=True))
    return 0 if report["fully_passed_samples"] == report["sample_count"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
