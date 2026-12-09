#!/usr/bin/env python3
"""Materialize one bounded capsule without the full project index."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )


def sorted_unique(values: Iterable[str]) -> list[str]:
    return sorted(set(values))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--facts", required=True, type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--capsule-id")
    group.add_argument("--capsule-index", type=int)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    facts_bytes = args.facts.read_bytes()
    facts = json.loads(facts_bytes)
    if args.capsule_id:
        matches = [item for item in facts["capsules"] if item["id"] == args.capsule_id]
        if len(matches) != 1:
            raise ValueError(f"capsule {args.capsule_id!r} resolved to {len(matches)} items")
        capsule = matches[0]
    else:
        capsule = facts["capsules"][args.capsule_index]

    function_ids = set(capsule["function_refs"] + capsule["entrypoint_refs"])
    call_ids = set(capsule["call_edge_refs"] + capsule["neighbor_call_edge_refs"])
    guard_ids = set(capsule["guard_refs"])
    effect_ids = set(capsule["effect_refs"])
    data_ids = set(capsule["data_edge_refs"])
    lifecycle_ids = set(capsule["lifecycle_fact_refs"])
    unresolved_ids = set(capsule["unresolved_refs"])

    calls = [item for item in facts["call_edges"] if item["id"] in call_ids]
    for edge in calls:
        function_ids.add(edge["source_function_ref"])
        if edge["target_function_ref"]:
            function_ids.add(edge["target_function_ref"])
        function_ids.update(edge["dispatch_candidate_refs"])

    raw_functions = [item for item in facts["functions"] if item["id"] in function_ids]
    guards = [item for item in facts["guards"] if item["id"] in guard_ids]
    effects = [item for item in facts["effects"] if item["id"] in effect_ids]
    data_edges = [item for item in facts["data_edges"] if item["id"] in data_ids]
    lifecycle_facts = [
        item for item in facts["lifecycle_facts"] if item["id"] in lifecycle_ids
    ]
    variable_ids = set(capsule["variable_refs"])
    for function in raw_functions:
        variable_ids.add(function["caller_principal_ref"])
        variable_ids.update(item["variable_ref"] for item in function["parameters"] + function["returns"])
    for edge in calls:
        variable_ids.update(edge["destination_variable_refs"])
        for binding in edge["argument_bindings"]:
            variable_ids.update(binding["actual_variable_refs"])
            if binding["formal_ref"]:
                variable_ids.add(binding["formal_ref"])
    for edge in data_edges:
        variable_ids.update(reference for reference in edge["source_refs"] if reference.startswith("var-"))
        if edge["target_ref"].startswith("var-"):
            variable_ids.add(edge["target_ref"])
    for guard in guards:
        variable_ids.update(guard["variable_refs"])
    for effect in effects:
        variable_ids.update(effect["variable_refs"])
        if effect["target_variable_ref"]:
            variable_ids.add(effect["target_variable_ref"])
    for fact in lifecycle_facts:
        variable_ids.add(fact["state_variable_ref"])

    functions: list[dict[str, Any]] = []
    omitted_function_variable_refs = 0
    for raw_function in raw_functions:
        function = copy.deepcopy(raw_function)
        materialized_omissions: dict[str, int] = {}
        for key in ("variable_read_refs", "state_read_refs", "state_write_refs"):
            original = function[key]
            function[key] = [reference for reference in original if reference in variable_ids]
            removed = len(original) - len(function[key])
            if removed:
                materialized_omissions[key] = removed
                omitted_function_variable_refs += removed
                if key == "variable_read_refs":
                    function["omitted_fact_counts"][key] += removed
        if materialized_omissions:
            function["materialized_omissions"] = materialized_omissions
        functions.append(function)

    payload = {
        "schema_version": "control-path-capsule-v1",
        "case_id": facts["case_id"],
        "facts_sha256": hashlib.sha256(facts_bytes).hexdigest(),
        "provenance": {
            "materializer_sha256": sha256_file(Path(__file__)),
            "facts_schema_version": facts["schema_version"],
        },
        "capsule": capsule,
        "sources": facts["sources"],
        "function_index": [
            item for item in facts["function_index"] if item["id"] in function_ids
        ],
        "functions": functions,
        "variables": [item for item in facts["variables"] if item["id"] in variable_ids],
        "guards": guards,
        "effects": effects,
        "call_edges": calls,
        "data_edges": data_edges,
        "lifecycle_facts": lifecycle_facts,
        "unresolved": [item for item in facts["unresolved"] if item["id"] in unresolved_ids],
    }
    payload["metrics"] = {
        "sources": len(payload["sources"]),
        "functions": len(payload["functions"]),
        "variables": len(payload["variables"]),
        "guards": len(payload["guards"]),
        "effects": len(payload["effects"]),
        "call_edges": len(payload["call_edges"]),
        "data_edges": len(payload["data_edges"]),
        "omitted_function_variable_refs": omitted_function_variable_refs,
        "serialized_bytes": 0,
    }
    for _ in range(8):
        size = len(canonical_bytes(payload))
        if payload["metrics"]["serialized_bytes"] == size:
            break
        payload["metrics"]["serialized_bytes"] = size
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(canonical_bytes(payload))
    print(json.dumps(payload["metrics"], ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
