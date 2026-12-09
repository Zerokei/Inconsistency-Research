#!/usr/bin/env python3
"""Create a compact, deterministic authorization-path fact view for one candidate."""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Iterable

from common import canonical_bytes, load_json, sha256_file, write_json


RECORD_COLLECTIONS = (
    "functions",
    "guards",
    "effects",
    "call_edges",
    "data_edges",
    "lifecycle_facts",
    "variables",
    "unresolved",
)


def record_sort_key(record: dict[str, Any]) -> tuple[Any, ...]:
    ref = record.get("source_ref") or {}
    return (
        ref.get("source_id") or "",
        ref.get("start", -1),
        ref.get("length", -1),
        record.get("id", ""),
    )


def is_address_like(variable: dict[str, Any]) -> bool:
    value = (variable.get("type") or "").lower()
    return "address" in value or "contract " in value


def source_offset(record: dict[str, Any]) -> int:
    return int((record.get("source_ref") or {}).get("start", 10**30))


def select_functions(
    focus_ref: str,
    functions: dict[str, dict[str, Any]],
    calls: list[dict[str, Any]],
    allowed_kinds: set[str],
    max_depth: int,
    max_functions: int,
) -> tuple[set[str], dict[str, int], list[str]]:
    outgoing: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for call in calls:
        outgoing[call["source_function_ref"]].append(call)
    for values in outgoing.values():
        values.sort(key=lambda item: (source_offset(item), item["id"]))
    selected = {focus_ref}
    depth = {focus_ref: 0}
    queue = deque([focus_ref])
    gaps: list[str] = []
    while queue:
        current = queue.popleft()
        current_depth = depth[current]
        if current_depth >= max_depth:
            continue
        for call in outgoing.get(current, []):
            if call["kind"] not in allowed_kinds:
                continue
            targets = []
            if call.get("target_function_ref"):
                targets.append(call["target_function_ref"])
            targets.extend(call.get("dispatch_candidate_refs", []))
            for target in sorted(set(targets)):
                if target not in functions or target in selected:
                    continue
                if len(selected) >= max_functions:
                    gaps.append("function_budget_exhausted")
                    continue
                selected.add(target)
                depth[target] = current_depth + 1
                queue.append(target)
    return selected, depth, sorted(set(gaps))


def backward_data_closure(
    edges: list[dict[str, Any]], seeds: Iterable[str], max_edges: int
) -> tuple[list[dict[str, Any]], set[str], bool]:
    by_target: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for edge in edges:
        by_target[edge["target_ref"]].append(edge)
    for values in by_target.values():
        values.sort(key=record_sort_key)
    queue = deque(sorted(set(seeds)))
    seen_nodes: set[str] = set(queue)
    selected: dict[str, dict[str, Any]] = {}
    truncated = False
    while queue:
        target = queue.popleft()
        for edge in by_target.get(target, []):
            if edge["id"] in selected:
                continue
            if len(selected) >= max_edges:
                truncated = True
                continue
            selected[edge["id"]] = edge
            for source in edge["source_refs"]:
                if source not in seen_nodes:
                    seen_nodes.add(source)
                    queue.append(source)
    return sorted(selected.values(), key=record_sort_key), seen_nodes, truncated


def adaptive_tier(
    focus_ref: str,
    functions: dict[str, dict[str, Any]],
    calls: list[dict[str, Any]],
    config: dict[str, Any],
) -> tuple[str, list[str]]:
    focus = functions[focus_ref]
    direct_calls = [item for item in calls if item["source_function_ref"] == focus_ref]
    auth_kinds = set(config["authorization_call_kinds"])
    auth_reasons: list[str] = []
    if any(item.get("function_ref") for item in focus.get("modifiers", [])):
        auth_reasons.append("modifier_details_required")
    if any(item["kind"] in auth_kinds and item.get("target_function_ref") for item in direct_calls):
        auth_reasons.append("resolved_internal_or_modifier_callee")
    if not focus.get("effect_refs") and direct_calls:
        auth_reasons.append("effect_only_visible_in_callee")
    if not auth_reasons:
        return "direct", []

    auth_functions, _, _ = select_functions(
        focus_ref,
        functions,
        calls,
        auth_kinds,
        config["authorization_max_depth"],
        config["max_functions"],
    )
    boundary_kinds = set(config["boundary_call_kinds"]) - auth_kinds
    boundary_reasons: list[str] = []
    for call in calls:
        if call["source_function_ref"] not in auth_functions:
            continue
        if call["kind"] in boundary_kinds and (
            call.get("target_function_ref")
            or call.get("dispatch_candidate_refs")
            or call.get("caller_context") != "preserved"
        ):
            boundary_reasons.append("resolved_or_identity_changing_boundary")
        if call.get("destination_variable_refs"):
            boundary_reasons.append("dynamic_call_destination")
    if boundary_reasons:
        return "boundary", sorted(set(auth_reasons + boundary_reasons))
    return "authorization", sorted(set(auth_reasons))


def build_view(
    capsule: dict[str, Any],
    metadata: dict[str, Any],
    config: dict[str, Any],
    tier: str,
) -> dict[str, Any]:
    functions = {item["id"]: item for item in capsule["functions"]}
    calls_all = sorted(capsule["call_edges"], key=record_sort_key)
    focus_ref = metadata["function_ref"]
    if focus_ref not in functions:
        raise ValueError(f"candidate function absent from capsule: {focus_ref}")
    if tier == "direct":
        function_refs = {focus_ref}
        depths = {focus_ref: 0}
        traversal_gaps: list[str] = []
    elif tier == "authorization":
        function_refs, depths, traversal_gaps = select_functions(
            focus_ref,
            functions,
            calls_all,
            set(config["authorization_call_kinds"]),
            config["authorization_max_depth"],
            config["max_functions"],
        )
    elif tier == "boundary":
        function_refs, depths, traversal_gaps = select_functions(
            focus_ref,
            functions,
            calls_all,
            set(config["boundary_call_kinds"]),
            config["boundary_max_depth"],
            config["max_functions"],
        )
    else:
        raise ValueError(f"unknown tier: {tier}")

    selected_functions = sorted(
        (functions[ref] for ref in function_refs),
        key=lambda item: (depths[item["id"]], record_sort_key(item)),
    )
    calls = [item for item in calls_all if item["source_function_ref"] in function_refs]
    call_truncated = len(calls) > config["max_call_edges"]
    calls = calls[: config["max_call_edges"]]
    call_ids = {item["id"] for item in calls}
    guards = sorted(
        (item for item in capsule["guards"] if item["function_ref"] in function_refs),
        key=record_sort_key,
    )
    effects = sorted(
        (item for item in capsule["effects"] if item["function_ref"] in function_refs),
        key=record_sort_key,
    )
    guard_ids = {item["id"] for item in guards}
    effect_ids = {item["id"] for item in effects}

    direct_variable_refs: set[str] = set()
    for function in selected_functions:
        direct_variable_refs.add(function["caller_principal_ref"])
        direct_variable_refs.update(item["variable_ref"] for item in function["parameters"])
        direct_variable_refs.update(item["variable_ref"] for item in function["returns"])
        direct_variable_refs.update(function["state_read_refs"])
        direct_variable_refs.update(function["state_write_refs"])
    for guard in guards:
        direct_variable_refs.update(guard["variable_refs"])
    for effect in effects:
        direct_variable_refs.update(effect["variable_refs"])
        if effect.get("target_variable_ref"):
            direct_variable_refs.add(effect["target_variable_ref"])
    for call in calls:
        direct_variable_refs.update(call["destination_variable_refs"])
        for binding in call["argument_bindings"]:
            direct_variable_refs.update(binding["actual_variable_refs"])
            if binding.get("formal_ref"):
                direct_variable_refs.add(binding["formal_ref"])

    eligible_data_edges = [
        item for item in capsule["data_edges"] if item["function_ref"] in function_refs
    ]
    data_edges, data_nodes, data_truncated = backward_data_closure(
        eligible_data_edges,
        guard_ids | effect_ids | call_ids | direct_variable_refs,
        config["max_data_edges"],
    )
    variable_refs = direct_variable_refs | {
        ref
        for edge in data_edges
        for ref in edge["source_refs"] + [edge["target_ref"]]
        if ref.startswith("var-")
    }
    variables_by_id = {item["id"]: item for item in capsule["variables"]}
    variables = sorted(
        (variables_by_id[ref] for ref in variable_refs if ref in variables_by_id),
        key=record_sort_key,
    )

    lifecycle = sorted(
        (
            item
            for item in capsule["lifecycle_facts"]
            if item["function_ref"] in function_refs
        ),
        key=lambda item: item["id"],
    )
    unresolved = sorted(
        (
            item
            for item in capsule["unresolved"]
            if item.get("function_ref") in function_refs
            or item.get("call_edge_ref") in call_ids
        ),
        key=record_sort_key,
    )

    incoming: dict[str, list[str]] = defaultdict(list)
    outgoing: dict[str, list[str]] = defaultdict(list)
    for call in calls:
        outgoing[call["source_function_ref"]].append(call["id"])
        target = call.get("target_function_ref")
        if target in function_refs:
            incoming[target].append(call["id"])
        for target in call.get("dispatch_candidate_refs", []):
            if target in function_refs:
                incoming[target].append(call["id"])
    frames = []
    for order, function in enumerate(selected_functions):
        frames.append(
            {
                "frame_id": f"frame-{function['id']}",
                "order": order,
                "depth": depths[function["id"]],
                "function_ref": function["id"],
                "contract": function["contract"],
                "canonical_name": function["canonical_name"],
                "caller_principal_ref": function["caller_principal_ref"],
                "incoming_call_refs": sorted(set(incoming[function["id"]])),
                "guard_refs": sorted(set(function["guard_refs"]) & guard_ids),
                "effect_refs": sorted(set(function["effect_refs"]) & effect_ids),
                "outgoing_call_refs": sorted(set(outgoing[function["id"]])),
                "source_ref": function["source_ref"],
            }
        )

    roles: dict[str, set[str]] = defaultdict(set)
    roles[functions[focus_ref]["caller_principal_ref"]].add("entry_caller")
    for function in selected_functions:
        roles[function["caller_principal_ref"]].add("frame_caller")
        for parameter in function["parameters"]:
            variable = variables_by_id.get(parameter["variable_ref"])
            if variable and is_address_like(variable):
                roles[parameter["variable_ref"]].add("address_parameter")
    fragments = tuple(config["principal_formal_name_fragments"])
    for call in calls:
        for ref in call["destination_variable_refs"]:
            roles[ref].add("call_destination")
        for binding in call["argument_bindings"]:
            formal = (binding.get("formal_name") or "").lower()
            if any(fragment in formal for fragment in fragments):
                for ref in binding["actual_variable_refs"]:
                    roles[ref].add("relationship_argument")
    for effect in effects:
        for ref in effect["variable_refs"]:
            variable = variables_by_id.get(ref)
            if variable and is_address_like(variable):
                roles[ref].add("effect_address_candidate")
    principal_candidates = []
    for ref in sorted(roles):
        variable = variables_by_id.get(ref)
        if not variable:
            continue
        principal_candidates.append(
            {
                "variable_ref": ref,
                "name": variable["name"],
                "expression": variable["expression"],
                "type": variable["type"],
                "origin": variable["origin"],
                "observed_roles": sorted(roles[ref]),
                "semantic_role": "unresolved",
                "source_ref": variable["source_ref"],
            }
        )

    protected_objects = []
    sensitive = set(config["sensitive_effect_kinds"])
    for effect in effects:
        if effect["kind"] == "state_write":
            protected_objects.append(
                {
                    "kind": "state_variable",
                    "effect_ref": effect["id"],
                    "variable_ref": effect.get("target_variable_ref"),
                    "expression": effect.get("target_expression"),
                    "source_ref": effect["source_ref"],
                }
            )
        elif effect["kind"] in sensitive:
            protected_objects.append(
                {
                    "kind": "effect_target",
                    "effect_ref": effect["id"],
                    "variable_ref": effect.get("target_variable_ref"),
                    "expression": effect.get("target_expression"),
                    "source_ref": effect["source_ref"],
                }
            )
            for expression in effect.get("argument_expressions", []):
                protected_objects.append(
                    {
                        "kind": "asset_or_call_argument",
                        "effect_ref": effect["id"],
                        "variable_ref": None,
                        "expression": expression,
                        "source_ref": effect["source_ref"],
                    }
                )

    evidence_gaps = list(traversal_gaps)
    if call_truncated:
        evidence_gaps.append("call_edge_budget_exhausted")
    if data_truncated:
        evidence_gaps.append("data_edge_budget_exhausted")
    for function in selected_functions:
        if any(function.get("omitted_fact_counts", {}).values()):
            evidence_gaps.append("upstream_capsule_omission")
    evidence_gaps.extend(f"unresolved:{item['kind']}" for item in unresolved)
    for call in calls:
        if call.get("target_function_ref") is None and call["kind"] not in {"builtin"}:
            evidence_gaps.append("unresolved_call_target")

    focus = functions[focus_ref]
    output = {
        "schema_version": "authorization-path-facts-v1",
        "sample_id": metadata["sample_id"],
        "case_id": metadata["case_id"],
        "candidate": {
            "rank": metadata["rank"],
            "candidate_id": metadata["candidate_id"],
            "function_ref": focus_ref,
            "canonical_name": metadata["canonical_name"],
            "source_ref": focus["source_ref"],
            "source_capsule_sha256": metadata["source_capsule_sha256"],
        },
        "tier": tier,
        "evidence_semantics": "static_may_reach_overapproximation",
        "sources": sorted(capsule["sources"], key=lambda item: item["id"]),
        "entrypoint": {
            "function_ref": focus_ref,
            "contract": focus["contract"],
            "canonical_name": focus["canonical_name"],
            "signature": focus["signature"],
            "caller_principal_ref": focus["caller_principal_ref"],
            "parameters": focus["parameters"],
            "modifiers": focus["modifiers"],
            "source_ref": focus["source_ref"],
        },
        "principal_candidates": principal_candidates,
        "protected_object_candidates": sorted(
            protected_objects,
            key=lambda item: (
                source_offset(item),
                item["effect_ref"],
                item["kind"],
                item.get("expression") or "",
            ),
        ),
        "guards": guards,
        "effects": effects,
        "execution_graph": {
            "graph_semantics": "ordered_static_may_reach_frames",
            "frames": frames,
            "call_edges": calls,
        },
        "data_edges": data_edges,
        "lifecycle_facts": lifecycle,
        "variables": variables,
        "unresolved": unresolved,
        "evidence_gaps": sorted(set(evidence_gaps)),
        "metrics": {
            "functions": len(selected_functions),
            "frames": len(frames),
            "guards": len(guards),
            "effects": len(effects),
            "call_edges": len(calls),
            "data_edges": len(data_edges),
            "variables": len(variables),
            "principal_candidates": len(principal_candidates),
            "protected_object_candidates": len(protected_objects),
            "lifecycle_facts": len(lifecycle),
            "unresolved": len(unresolved),
            "sensitive_effects": sum(item["kind"] in sensitive for item in effects),
            "cross_contract_calls": sum(
                bool(item.get("target_function_ref"))
                and item["target_function_ref"] in functions
                and functions[item["target_function_ref"]]["contract"]
                != functions[item["source_function_ref"]]["contract"]
                for item in calls
            ),
            "serialized_bytes": 0,
        },
    }
    for _ in range(8):
        size = len(canonical_bytes(output))
        if output["metrics"]["serialized_bytes"] == size:
            break
        output["metrics"]["serialized_bytes"] = size
    return output


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--capsule", required=True, type=Path)
    parser.add_argument("--metadata", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--tier", choices=("direct", "authorization", "boundary"), required=True)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    capsule = load_json(args.capsule)
    metadata = load_json(args.metadata)
    config = load_json(args.config)
    view = build_view(capsule, metadata, config, args.tier)
    write_json(args.output, view)
    print({"tier": args.tier, **view["metrics"]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

