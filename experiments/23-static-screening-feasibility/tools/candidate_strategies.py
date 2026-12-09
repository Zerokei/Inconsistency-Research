#!/usr/bin/env python3
"""Generate focus-free static candidate paradigms from a project fact store."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from common import canonical_bytes, load_json, repo_path, stable_id


@dataclass
class ProjectFacts:
    catalog_path: Path
    catalog: dict[str, Any]
    functions: dict[str, dict[str, Any]]
    call_edges: list[dict[str, Any]]
    effects: list[dict[str, Any]]
    guards: list[dict[str, Any]]
    data_edges: list[dict[str, Any]]
    lifecycle_facts: list[dict[str, Any]]
    unresolved: list[dict[str, Any]]
    variables: list[dict[str, Any]]
    state_relations: list[dict[str, Any]]
    function_shard_bytes: dict[str, int]


def eligible(function: dict[str, Any]) -> bool:
    return (
        function.get("external_entry") is True
        and function.get("implemented") is True
        and function.get("target_scope") == "target"
        and function.get("function_kind") in {"function", "fallback", "receive"}
        and function.get("source_ref") is not None
    )


def load_project(catalog_path: Path, *, reverse_input: bool = False) -> ProjectFacts:
    catalog = load_json(catalog_path)
    store_dir = catalog_path.parent
    collections: dict[str, list[dict[str, Any]]] = defaultdict(list)
    functions: dict[str, dict[str, Any]] = {}
    function_shard_bytes: dict[str, int] = {}
    function_bindings = list(catalog["shards"]["functions"])
    if reverse_input:
        function_bindings.reverse()
    for binding in function_bindings:
        shard = load_json(store_dir / binding["path"])
        for key, records in shard["records"].items():
            collections[key].extend(records)
        for function in shard["records"]["functions"]:
            functions[function["id"]] = function
            function_shard_bytes[function["id"]] = binding["bytes"]

    state_relations: list[dict[str, Any]] = []
    state_bindings = list(catalog["shards"]["state_relations"])
    if reverse_input:
        state_bindings.reverse()
    for binding in state_bindings:
        state_relations.extend(
            load_json(store_dir / binding["path"])["records"]
        )

    variables: list[dict[str, Any]] = []
    variable_bindings = list(catalog["shards"]["variables"])
    if reverse_input:
        variable_bindings.reverse()
    for binding in variable_bindings:
        variables.extend(load_json(store_dir / binding["path"])["records"])

    def ordered(name: str) -> list[dict[str, Any]]:
        return sorted(collections.get(name, []), key=lambda item: item["id"])

    return ProjectFacts(
        catalog_path=catalog_path,
        catalog=catalog,
        functions=dict(sorted(functions.items())),
        call_edges=ordered("call_edges"),
        effects=ordered("effects"),
        guards=ordered("guards"),
        data_edges=ordered("data_edges"),
        lifecycle_facts=ordered("lifecycle_facts"),
        unresolved=ordered("unresolved"),
        variables=sorted(variables, key=lambda item: item["id"]),
        state_relations=sorted(
            state_relations, key=lambda item: item["variable_ref"]
        ),
        function_shard_bytes=function_shard_bytes,
    )


def adjacency(project: ProjectFacts) -> dict[str, set[str]]:
    result: dict[str, set[str]] = defaultdict(set)
    for call in project.call_edges:
        targets = set(call.get("dispatch_candidate_refs", []))
        if call.get("target_function_ref"):
            targets.add(call["target_function_ref"])
        result[call["source_function_ref"]].update(
            target for target in targets if target in project.functions
        )
    return result


def bfs(
    graph: dict[str, set[str]], roots: Iterable[str]
) -> tuple[dict[str, int], dict[str, str | None]]:
    root_list = sorted(set(roots))
    distance = {root: 0 for root in root_list}
    parent: dict[str, str | None] = {root: None for root in root_list}
    queue = deque(root_list)
    while queue:
        current = queue.popleft()
        for target in sorted(graph.get(current, set())):
            if target in distance:
                continue
            distance[target] = distance[current] + 1
            parent[target] = current
            queue.append(target)
    return distance, parent


def path_to(parent: dict[str, str | None], target: str) -> list[str]:
    if target not in parent:
        return []
    output = [target]
    while parent[output[-1]] is not None:
        output.append(parent[output[-1]])  # type: ignore[arg-type]
    output.reverse()
    return output


def root_groups(project: ProjectFacts) -> list[dict[str, Any]]:
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for function in project.functions.values():
        if not eligible(function):
            continue
        source_ref = function["source_ref"]
        identity = (
            source_ref["source_id"],
            source_ref["start"],
            source_ref["length"],
            function["contract"],
            function["signature"],
        )
        grouped[identity].append(function)
    output: list[dict[str, Any]] = []
    for identity, functions in sorted(grouped.items(), key=lambda item: item[0]):
        functions.sort(key=lambda item: item["id"])
        representative = functions[0]
        output.append(
            {
                "root_id": stable_id("root", *identity),
                "function_refs": [item["id"] for item in functions],
                "canonical_name": representative["canonical_name"],
                "contract": representative["contract"],
                "signature": representative["signature"],
                "source_ref": representative["source_ref"],
                "caller_principal_refs": sorted(
                    {
                        item["caller_principal_ref"]
                        for item in functions
                        if item.get("caller_principal_ref")
                    }
                ),
                "address_parameter_refs": sorted(
                    {
                        parameter["variable_ref"]
                        for item in functions
                        for parameter in item.get("parameters", [])
                        if "address" in (parameter.get("type") or "").lower()
                    }
                ),
            }
        )
    return output


def effect_object(effect: dict[str, Any]) -> str:
    if effect.get("target_variable_ref"):
        return f"variable:{effect['target_variable_ref']}"
    expression = effect.get("target_expression")
    if expression:
        return f"expression:{expression}"
    return f"kind:{effect['kind']}"


def auth_profile(
    project: ProjectFacts,
    reachable: set[str],
    caller_refs: set[str],
    caller_literals: set[str],
) -> dict[str, Any]:
    functions = [project.functions[ref] for ref in sorted(reachable)]
    guards = [guard for guard in project.guards if guard["function_ref"] in reachable]
    caller_bound = any(
        caller_refs.intersection(guard.get("variable_refs", []))
        or any(literal in guard.get("expression", "") for literal in caller_literals)
        for guard in guards
    )
    modifier_count = sum(len(function.get("modifiers", [])) for function in functions)
    caller_contexts = sorted(
        {
            call.get("caller_context", "unknown")
            for call in project.call_edges
            if call["source_function_ref"] in reachable
            and call.get("target_function_ref") in reachable
        }
    )
    return {
        "caller_bound_guard": caller_bound,
        "modifier_count": modifier_count,
        "guard_count": len(guards),
        "caller_contexts": caller_contexts,
    }


def profile_key(profile: dict[str, Any]) -> tuple[Any, ...]:
    return (
        profile["caller_bound_guard"],
        bool(profile["modifier_count"]),
        tuple(profile["caller_contexts"]),
    )


def evidence_bytes(project: ProjectFacts, refs: Iterable[str]) -> int:
    return sum(project.function_shard_bytes.get(ref, 0) for ref in set(refs))


def make_item(
    project: ProjectFacts,
    strategy: str,
    unit_type: str,
    roots: Iterable[str],
    evidence_refs: Iterable[str],
    *,
    object_refs: Iterable[str] = (),
    effect_kinds: Iterable[str] = (),
    principal_refs: Iterable[str] = (),
    profiles: Iterable[dict[str, Any]] = (),
    relation_keys: Iterable[str] = (),
    score: tuple[Any, ...],
) -> dict[str, Any]:
    root_refs = sorted(set(roots))
    evidence = sorted(set(evidence_refs))
    objects = sorted(set(object_refs))
    effects = sorted(set(effect_kinds))
    principals = sorted(set(principal_refs))
    relations = sorted(set(relation_keys))
    item_id = stable_id(
        "screen",
        strategy,
        unit_type,
        root_refs,
        objects,
        effects,
        relations,
    )
    return {
        "candidate_id": item_id,
        "strategy": strategy,
        "unit_type": unit_type,
        "root_refs": root_refs,
        "evidence_function_refs": evidence,
        "object_refs": objects,
        "effect_kinds": effects,
        "principal_refs": principals,
        "authorization_profiles": sorted(
            profiles, key=lambda item: canonical_bytes(item)
        ),
        "relation_keys": relations,
        "evidence_bytes": evidence_bytes(project, evidence),
        "_score": score,
    }


def generate(
    project: ProjectFacts,
    config: dict[str, Any],
    frozen_entry_rank: dict[str, int],
) -> dict[str, Any]:
    graph = adjacency(project)
    groups = root_groups(project)
    effects_by_function: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for effect in project.effects:
        if effect["kind"] in config["sensitive_effect_kinds"]:
            effects_by_function[effect["function_ref"]].append(effect)
    relations_by_object = {
        item["variable_ref"]: item for item in project.state_relations
    }
    caller_literals = set(
        config["authority_anchor"]["caller_expression_literals"]
    )
    priority = config["effect_priority"]

    root_info: list[dict[str, Any]] = []
    for group in groups:
        distance, parent = bfs(graph, group["function_refs"])
        reachable = set(distance)
        profile = auth_profile(
            project,
            reachable,
            set(group["caller_principal_refs"]),
            caller_literals,
        )
        effect_relations: list[dict[str, Any]] = []
        for function_ref in sorted(reachable):
            for effect in effects_by_function.get(function_ref, []):
                obj = effect_object(effect)
                relation_key = f"{effect['kind']}|{obj}"
                effect_relations.append(
                    {
                        "function_ref": function_ref,
                        "effect_id": effect["id"],
                        "kind": effect["kind"],
                        "object": obj,
                        "relation_key": relation_key,
                        "path": path_to(parent, function_ref),
                        "distance": distance[function_ref],
                    }
                )
        state_objects: list[dict[str, Any]] = []
        for variable_ref, relation in sorted(relations_by_object.items()):
            reachable_writers = sorted(
                reachable.intersection(relation["writer_function_refs"])
            )
            if not reachable_writers:
                continue
            nearest = min(reachable_writers, key=lambda ref: (distance[ref], ref))
            state_objects.append(
                {
                    "variable_ref": variable_ref,
                    "nearest_writer": nearest,
                    "path": path_to(parent, nearest),
                    "writers": relation["writer_function_refs"],
                    "readers": relation["reader_function_refs"],
                    "distance": distance[nearest],
                    "relation_key": f"state_write|variable:{variable_ref}",
                }
            )
        signature = {
            "effect_kinds": sorted({item["kind"] for item in effect_relations}),
            "relation_keys": sorted(
                {item["relation_key"] for item in effect_relations}
                | {item["relation_key"] for item in state_objects}
            ),
            "caller_bound_guard": profile["caller_bound_guard"],
            "has_modifier": bool(profile["modifier_count"]),
            "caller_contexts": profile["caller_contexts"],
        }
        root_info.append(
            {
                **group,
                "reachable": sorted(reachable),
                "distance": distance,
                "parent": parent,
                "profile": profile,
                "static_profile": signature,
                "effect_relations": effect_relations,
                "state_objects": state_objects,
            }
        )

    items: dict[str, list[dict[str, Any]]] = {
        name: [] for name in config["strategies"] if name != "static_portfolio"
    }
    for info in root_info:
        root_refs = info["function_refs"]
        stable_order = (
            info["source_ref"]["source_id"],
            info["source_ref"]["start"],
            info["canonical_name"],
            info["root_id"],
        )
        items["all_entries"].append(
            make_item(
                project,
                "all_entries",
                "function",
                root_refs,
                root_refs,
                principal_refs=info["caller_principal_refs"]
                + info["address_parameter_refs"],
                profiles=[info["profile"]],
                score=stable_order,
            )
        )
        baseline_rank = min(
            (frozen_entry_rank[ref] for ref in root_refs if ref in frozen_entry_rank),
            default=10**9,
        )
        items["frozen_entry_rank"].append(
            make_item(
                project,
                "frozen_entry_rank",
                "function",
                root_refs,
                root_refs,
                principal_refs=info["caller_principal_refs"]
                + info["address_parameter_refs"],
                profiles=[info["profile"]],
                score=(baseline_rank, *stable_order),
            )
        )
        for relation in info["effect_relations"]:
            rank = priority[relation["kind"]]
            common = {
                "roots": root_refs,
                "evidence_refs": relation["path"],
                "object_refs": [relation["object"]],
                "effect_kinds": [relation["kind"]],
                "principal_refs": info["caller_principal_refs"]
                + info["address_parameter_refs"],
                "profiles": [info["profile"]],
                "relation_keys": [relation["relation_key"]],
                "score": (
                    -rank,
                    0 if not relation["object"].startswith("kind:") else 1,
                    relation["distance"],
                    info["root_id"],
                    relation["effect_id"],
                ),
            }
            items["effect_backward"].append(
                make_item(project, "effect_backward", "effect_path", **common)
            )
            items["poe_relation"].append(
                make_item(
                    project,
                    "poe_relation",
                    "principal_object_effect",
                    **common,
                )
            )
        for relation in info["state_objects"]:
            peer_refs = set(relation["writers"]) | set(relation["readers"])
            evidence = set(relation["path"]) | peer_refs
            items["state_object"].append(
                make_item(
                    project,
                    "state_object",
                    "state_object_path",
                    root_refs,
                    evidence,
                    object_refs=[f"variable:{relation['variable_ref']}"],
                    effect_kinds=["state_write"],
                    principal_refs=info["caller_principal_refs"]
                    + info["address_parameter_refs"],
                    profiles=[info["profile"]],
                    relation_keys=[relation["relation_key"]],
                    score=(
                        -(len(relation["writers"]) + len(relation["readers"])),
                        relation["distance"],
                        info["root_id"],
                        relation["variable_ref"],
                    ),
                )
            )

    by_relation: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for info in root_info:
        targets: dict[str, list[str]] = defaultdict(list)
        for relation in info["effect_relations"]:
            targets[relation["relation_key"]].extend(relation["path"])
        for relation in info["state_objects"]:
            targets[relation["relation_key"]].extend(relation["path"])
        for relation_key, path in targets.items():
            by_relation[relation_key].append(
                {"root": info, "path": sorted(set(path))}
            )

    for relation_key, members in sorted(by_relation.items()):
        anchored = [
            member
            for member in members
            if member["root"]["profile"]["caller_bound_guard"]
            or member["root"]["profile"]["modifier_count"]
        ]
        profiles = {profile_key(member["root"]["profile"]) for member in members}
        kind, object_ref = relation_key.split("|", 1)
        roots = sorted(
            {
                ref
                for member in members
                for ref in member["root"]["function_refs"]
            }
        )
        evidence = sorted(
            {
                ref
                for member in members
                for ref in member["path"]
            }
        )
        principal_refs = sorted(
            {
                ref
                for member in members
                for ref in (
                    member["root"]["caller_principal_refs"]
                    + member["root"]["address_parameter_refs"]
                )
            }
        )
        member_profiles = [member["root"]["profile"] for member in members]
        relation_score = (
            -len(profiles),
            -priority.get(kind, 0),
            -len(members),
            relation_key,
        )
        if anchored:
            items["authority_propagation"].append(
                make_item(
                    project,
                    "authority_propagation",
                    "authority_relation_group",
                    roots,
                    evidence,
                    object_refs=[object_ref],
                    effect_kinds=[kind],
                    principal_refs=principal_refs,
                    profiles=member_profiles,
                    relation_keys=[relation_key],
                    score=(0 if len(profiles) > 1 else 1, *relation_score),
                )
            )
        if len(members) >= 2 and len(profiles) >= 2:
            items["relation_discrepancy"].append(
                make_item(
                    project,
                    "relation_discrepancy",
                    "principal_object_effect_relation",
                    roots,
                    evidence,
                    object_refs=[object_ref],
                    effect_kinds=[kind],
                    principal_refs=principal_refs,
                    profiles=member_profiles,
                    relation_keys=[relation_key],
                    score=relation_score,
                )
            )

    for strategy, values in items.items():
        values.sort(key=lambda item: (*item["_score"], item["candidate_id"]))
        seen: set[str] = set()
        unique: list[dict[str, Any]] = []
        for item in values:
            if item["candidate_id"] in seen:
                continue
            seen.add(item["candidate_id"])
            unique.append(item)
        for rank, item in enumerate(unique, start=1):
            item["rank"] = rank
            item.pop("_score")
        items[strategy] = unique

    lane_order = config["portfolio_lane_order"]
    portfolio: list[dict[str, Any]] = []
    emitted: set[str] = set()
    positions = {lane: 0 for lane in lane_order}
    while True:
        progress = False
        for lane in lane_order:
            lane_items = items[lane]
            while positions[lane] < len(lane_items):
                source = lane_items[positions[lane]]
                positions[lane] += 1
                semantic_key = stable_id(
                    "portfolio-key",
                    source["root_refs"],
                    source["object_refs"],
                    source["effect_kinds"],
                    source["relation_keys"],
                )
                if semantic_key in emitted:
                    continue
                emitted.add(semantic_key)
                item = {**source}
                item["candidate_id"] = stable_id(
                    "screen", "static_portfolio", source["candidate_id"]
                )
                item["strategy"] = "static_portfolio"
                item["selected_from_lane"] = lane
                portfolio.append(item)
                progress = True
                break
        if not progress:
            break
    for rank, item in enumerate(portfolio, start=1):
        item["rank"] = rank
    items["static_portfolio"] = portfolio

    serialized_roots = []
    for info in root_info:
        serialized_roots.append(
            {
                key: info[key]
                for key in (
                    "root_id",
                    "function_refs",
                    "canonical_name",
                    "contract",
                    "signature",
                    "source_ref",
                    "caller_principal_refs",
                    "address_parameter_refs",
                    "profile",
                    "static_profile",
                )
            }
        )
    return {
        "schema_version": 1,
        "case_id": project.catalog["case_id"],
        "project_store": {
            "path": str(project.catalog_path),
            "bytes": project.catalog["metrics"]["store_bytes"],
            "functions": project.catalog["metrics"]["functions"],
        },
        "eligible_roots": serialized_roots,
        "function_shard_bytes": dict(sorted(project.function_shard_bytes.items())),
        "strategies": {
            strategy: {
                "candidate_count": len(values),
                "unit_types": sorted({item["unit_type"] for item in values}),
                "candidates": values,
            }
            for strategy, values in items.items()
        },
    }


def frozen_rank_map(candidate_output: dict[str, Any]) -> dict[str, int]:
    result: dict[str, int] = {}
    for candidate in candidate_output["candidates"]:
        for ref in candidate["function_refs"]:
            result[ref] = min(result.get(ref, 10**9), candidate["rank"])
    return result

