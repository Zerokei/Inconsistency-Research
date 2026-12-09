#!/usr/bin/env python3
"""Verify semantic-free smoke invariants and deterministic artifact hashes."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def by_id(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {item["id"]: item for item in items}


def function_id(facts: dict[str, Any], canonical_name: str) -> str:
    matches = [item["id"] for item in facts["function_index"] if item["canonical_name"] == canonical_name]
    if len(matches) != 1:
        raise AssertionError(f"{canonical_name}: expected one function, found {matches}")
    return matches[0]


def verify_capsule_accounting(facts: dict[str, Any]) -> list[dict[str, Any]]:
    """Accept bounded capsules only when every truncation is explicit."""
    result: list[dict[str, Any]] = []
    for capsule in facts["capsules"]:
        status = capsule["status"]
        omissions = capsule["omissions"]
        assert status in {"complete", "truncated"}
        if status == "complete":
            assert not omissions
        else:
            assert omissions
            assert all("limited: kept " in omission for omission in omissions)
        result.append({"status": status, "omissions": omissions})
    return result


def verify_approve(facts: dict[str, Any]) -> dict[str, Any]:
    functions = by_id(facts["functions"])
    variables = by_id(facts["variables"])
    focus = function_id(facts, "CurveSwap.approveToken(address,address,uint256)")
    assert functions[focus]["visibility"] == "public"
    assert not functions[focus]["guard_refs"]

    direct_callers = [
        edge
        for edge in facts["call_edges"]
        if edge["kind"] == "internal" and edge["target_function_ref"] == focus
    ]
    caller_bindings = {
        tuple(binding["actual_expression"] for binding in edge["argument_bindings"])
        for edge in direct_callers
    }
    assert ("USDT_ADDRESS", "Registry", "_amount") in caller_bindings
    assert ("USDC_ADDRESS", "Registry", "_amount") in caller_bindings

    library_calls = [
        edge
        for edge in facts["call_edges"]
        if edge["source_function_ref"] == focus and edge["kind"] == "library"
    ]
    assert len(library_calls) == 1
    assert library_calls[0]["target_signature"] == "safeApprove(IERC20,address,uint256)"
    assert [item["actual_expression"] for item in library_calls[0]["argument_bindings"]] == [
        "TMP_869",
        "spender",
        "_amount",
    ]
    parameter_names = {variables[item["variable_ref"]]["name"] for item in functions[focus]["parameters"]}
    assert parameter_names == {"token", "spender", "_amount"}
    effect_kinds = {item["kind"] for item in facts["effects"]}
    assert {"external_call", "low_level_call"} <= effect_kinds
    capsule_accounting = verify_capsule_accounting(facts)
    return {
        "focus": focus,
        "direct_caller_bindings": sorted([list(item) for item in caller_bindings]),
        "effect_kinds": sorted(effect_kinds),
        "capsule_accounting": capsule_accounting,
    }


def verify_unlock(facts: dict[str, Any]) -> dict[str, Any]:
    functions = by_id(facts["functions"])
    variables = by_id(facts["variables"])
    data_edges = facts["data_edges"]
    setter = function_id(facts, "Unlock.setLockTemplate(address)")
    initializer = function_id(
        facts, "PublicLock.initialize(address,uint256,address,uint256,uint256,string)"
    )
    only_owner = function_id(facts, "UnlockOwnable.onlyOwner()")
    initializer_modifier = next(
        item["function_ref"]
        for item in functions[initializer]["modifiers"]
        if item["name"] == "initializer()"
    )

    assert any(item["function_ref"] == only_owner for item in functions[setter]["modifiers"])
    assert any(item["function_ref"] == initializer_modifier for item in functions[initializer]["modifiers"])
    owner_guards = [item for item in facts["guards"] if item["function_ref"] == only_owner]
    assert any("isOwner()" in item["expression"] for item in owner_guards)
    init_guards = [item for item in facts["guards"] if item["function_ref"] == initializer_modifier]
    assert any("_initialized" in item["expression"] for item in init_guards)

    init_calls = [
        edge
        for edge in facts["call_edges"]
        if edge["source_function_ref"] == setter
        and edge["target_signature"] == "initialize(address,uint256,address,uint256,uint256,string)"
    ]
    assert len(init_calls) == 1
    init_call = init_calls[0]
    assert initializer in init_call["dispatch_candidate_refs"]
    unresolved = by_id(facts["unresolved"])[init_call["unresolved_ref"]]
    assert unresolved["kind"] == "deployment_binding"

    destination_ref = init_call["destination_variable_refs"][0]
    destination_sources = {
        source
        for edge in data_edges
        if edge["kind"] == "value_definition" and edge["target_ref"] == destination_ref
        for source in edge["source_refs"]
    }
    assert any(variables[source]["name"] == "_publicLockAddress" for source in destination_sources)
    first_argument_ref = init_call["argument_bindings"][0]["actual_variable_refs"][0]
    first_argument_sources = {
        source
        for edge in data_edges
        if edge["kind"] == "value_definition" and edge["target_ref"] == first_argument_ref
        for source in edge["source_refs"]
    }
    assert any(variables[source]["expression"] == "this" for source in first_argument_sources)
    lifecycle_names = {
        variables[item["state_variable_ref"]]["name"] for item in facts["lifecycle_facts"]
    }
    assert "_initialized" in lifecycle_names
    assert all(item["relation"] == "guard_read_then_write_in_same_function" for item in facts["lifecycle_facts"])
    capsule_accounting = verify_capsule_accounting(facts)
    return {
        "setter": setter,
        "initializer": initializer,
        "deployment_binding_unresolved": init_call["unresolved_ref"],
        "lifecycle_state_names": sorted(lifecycle_names),
        "capsule_accounting": capsule_accounting,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--approve", required=True, type=Path)
    parser.add_argument("--unlock", required=True, type=Path)
    parser.add_argument("--schema", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    schema = load(args.schema)
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    approve = load(args.approve)
    unlock = load(args.unlock)
    validator.validate(approve)
    validator.validate(unlock)
    result = {
        "schema_version": 1,
        "status": "passed",
        "artifacts": {
            "approve": {"path": str(args.approve), "sha256": sha256(args.approve)},
            "unlock": {"path": str(args.unlock), "sha256": sha256(args.unlock)},
        },
        "checks": {"approve": verify_approve(approve), "unlock": verify_unlock(unlock)},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "approve": result["artifacts"]["approve"]["sha256"], "unlock": result["artifacts"]["unlock"]["sha256"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
