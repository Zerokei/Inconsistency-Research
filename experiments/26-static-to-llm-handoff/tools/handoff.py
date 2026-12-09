#!/usr/bin/env python3
"""Model-agnostic static handoff adapter for experiment 26.

Production functions in this module only consume the bound focus-free queue and
buggy-source fact stores.  Evaluation-only target functions are supplied by the
separate evaluator after queues have been materialized.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
import heapq
import importlib.util
from pathlib import Path
import sys
from typing import Any, Iterable

from common import (
    EXP_DIR,
    REPO_ROOT,
    canonical_bytes,
    load_json,
    rel,
    repo_path,
    sha256_bytes,
    sha256_file,
    sha256_value,
    stable_id,
    verify_binding,
)


_GRAPH_MODULE: Any | None = None


def load_config(path: Path | None = None) -> dict[str, Any]:
    config_path = path or EXP_DIR / "config/handoff-v1.json"
    config = load_json(config_path)
    manifest = config["dataset_manifest"]
    if sha256_file(repo_path(manifest["path"])) != manifest["sha256"]:
        raise RuntimeError("dataset manifest changed")
    for binding in config["production_inputs"].values():
        verify_binding(binding)
    return config


def graph_module(config: dict[str, Any]) -> Any:
    global _GRAPH_MODULE
    if _GRAPH_MODULE is not None:
        return _GRAPH_MODULE
    binding = config["production_inputs"]["graph_implementation"]
    path = verify_binding(binding)
    spec = importlib.util.spec_from_file_location("exp26_bound_graph", path)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise RuntimeError("cannot load bound graph implementation")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    _GRAPH_MODULE = module
    return module


def source_key(record: dict[str, Any]) -> tuple[Any, ...]:
    source_ref = record.get("source_ref") or {}
    return (
        source_ref.get("source_id") or "",
        int(source_ref.get("start", -1)),
        int(source_ref.get("length", -1)),
        record.get("id") or "",
    )


def address_like(value: str | None) -> bool:
    lowered = (value or "").lower()
    return "address" in lowered or "contract " in lowered


@dataclass
class StaticContext:
    sample_id: str
    case_id: str
    sample_row: dict[str, Any]
    config: dict[str, Any]
    graph_config: dict[str, Any]
    project: Any
    graph: Any
    entries: list[dict[str, Any]]
    entry_by_ref: dict[str, dict[str, Any]]
    entry_by_function: dict[str, dict[str, Any]]
    functions: dict[str, dict[str, Any]]
    variables: dict[str, dict[str, Any]]
    calls: dict[str, dict[str, Any]]
    effects: dict[str, dict[str, Any]]
    guards_by_function: dict[str, list[dict[str, Any]]]
    effects_by_function: dict[str, list[dict[str, Any]]]
    data_by_function: dict[str, list[dict[str, Any]]]
    lifecycle_by_function: dict[str, list[dict[str, Any]]]
    unresolved_by_function: dict[str, list[dict[str, Any]]]
    state_by_variable: dict[str, dict[str, Any]]
    snapshot_sha256: str
    _entry_effect_cache: dict[str, list[dict[str, Any]]] = field(default_factory=dict)


def load_registry(config: dict[str, Any]) -> dict[str, Any]:
    return load_json(verify_binding(config["production_inputs"]["sample_registry"]))


def load_soft_index(config: dict[str, Any]) -> dict[str, Any]:
    return load_json(verify_binding(config["production_inputs"]["soft_candidate_queue"]))


def load_context(
    sample_row: dict[str, Any],
    config: dict[str, Any],
    *,
    reverse_input: bool = False,
) -> StaticContext:
    catalog_binding = sample_row["catalog"]
    catalog_path = repo_path(catalog_binding["path"])
    if sha256_file(catalog_path) != catalog_binding["sha256"]:
        raise RuntimeError(f"catalog changed: {sample_row['sample_id']}")
    module = graph_module(config)
    graph_config = load_json(
        verify_binding(config["production_inputs"]["graph_config"])
    )
    project = module.load_project(catalog_path, reverse_input=reverse_input)
    graph = module.build_graph(project, graph_config)
    entries = module.root_groups(project, graph, graph_config)
    entries.sort(key=lambda item: item["entry_ref"])
    entry_by_ref = {item["entry_ref"]: item for item in entries}
    entry_by_function = {
        function_ref: entry
        for entry in entries
        for function_ref in entry["function_refs"]
    }
    guards_by_function: dict[str, list[dict[str, Any]]] = defaultdict(list)
    effects_by_function: dict[str, list[dict[str, Any]]] = defaultdict(list)
    data_by_function: dict[str, list[dict[str, Any]]] = defaultdict(list)
    lifecycle_by_function: dict[str, list[dict[str, Any]]] = defaultdict(list)
    unresolved_by_function: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in project.guards:
        guards_by_function[record["function_ref"]].append(record)
    for record in project.effects:
        effects_by_function[record["function_ref"]].append(record)
    for record in project.data_edges:
        data_by_function[record["function_ref"]].append(record)
    for record in project.lifecycle_facts:
        lifecycle_by_function[record["function_ref"]].append(record)
    call_to_function = {
        record["id"]: record["source_function_ref"] for record in project.call_edges
    }
    for record in project.unresolved:
        function_ref = record.get("function_ref")
        if not function_ref and record.get("call_edge_ref"):
            function_ref = call_to_function.get(record["call_edge_ref"])
        if function_ref:
            unresolved_by_function[function_ref].append(record)
    snapshot = {
        "sample_id": sample_row["sample_id"],
        "catalog_sha256": catalog_binding["sha256"],
        "graph_implementation_sha256": config["production_inputs"][
            "graph_implementation"
        ]["sha256"],
        "graph_config_sha256": config["production_inputs"]["graph_config"][
            "sha256"
        ],
    }
    return StaticContext(
        sample_id=sample_row["sample_id"],
        case_id=sample_row["case_id"],
        sample_row=sample_row,
        config=config,
        graph_config=graph_config,
        project=project,
        graph=graph,
        entries=entries,
        entry_by_ref=entry_by_ref,
        entry_by_function=entry_by_function,
        functions=project.functions,
        variables={item["id"]: item for item in project.variables},
        calls={item["id"]: item for item in project.call_edges},
        effects={item["id"]: item for item in project.effects},
        guards_by_function={
            key: sorted(value, key=source_key)
            for key, value in guards_by_function.items()
        },
        effects_by_function={
            key: sorted(value, key=source_key)
            for key, value in effects_by_function.items()
        },
        data_by_function={
            key: sorted(value, key=source_key)
            for key, value in data_by_function.items()
        },
        lifecycle_by_function={
            key: sorted(value, key=source_key)
            for key, value in lifecycle_by_function.items()
        },
        unresolved_by_function={
            key: sorted(value, key=source_key)
            for key, value in unresolved_by_function.items()
        },
        state_by_variable={
            item["variable_ref"]: item for item in project.state_relations
        },
        snapshot_sha256=sha256_value(snapshot),
    )


def _source_descriptor(ctx: StaticContext, source_ref: dict[str, Any]) -> dict[str, Any]:
    source = ctx.project.source_records[source_ref["source_id"]]
    return {
        **source_ref,
        "path": source["path"],
        "sha256": source["sha256"],
    }


def validate_source_ref(ctx: StaticContext, source_ref: dict[str, Any] | None) -> bool:
    if not source_ref:
        return False
    source_id = source_ref.get("source_id")
    if source_id not in ctx.project.source_bytes:
        return False
    start = source_ref.get("start")
    length = source_ref.get("length")
    if not isinstance(start, int) or not isinstance(length, int):
        return False
    payload = ctx.project.source_bytes[source_id]
    return start >= 0 and length >= 0 and start + length <= len(payload)


def _old_candidate_map(
    ctx: StaticContext, soft_row: dict[str, Any]
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    path = repo_path(soft_row["path"])
    if sha256_file(path) != soft_row["sha256"]:
        raise RuntimeError(f"soft queue changed: {ctx.sample_id}")
    payload = load_json(path)
    mapped: dict[str, dict[str, Any]] = {}
    unmapped: list[str] = []
    duplicate_entries = 0
    for candidate in sorted(payload["candidates"], key=lambda item: item["rank"]):
        matched = {
            ctx.entry_by_function[ref]["entry_ref"]
            for ref in candidate.get("function_refs", [])
            if ref in ctx.entry_by_function
        }
        if not matched:
            unmapped.append(candidate["candidate_id"])
            continue
        for entry_ref in sorted(matched):
            if entry_ref in mapped:
                duplicate_entries += 1
                continue
            mapped[entry_ref] = candidate
    return mapped, {
        "source_candidates": len(payload["candidates"]),
        "mapped_entries": len(mapped),
        "unmapped_candidate_ids": unmapped,
        "deduplicated_alias_candidates": duplicate_entries,
        "queue_sha256": soft_row["sha256"],
    }


def build_candidate_queue(
    ctx: StaticContext, soft_row: dict[str, Any]
) -> dict[str, Any]:
    old_by_entry, mapping = _old_candidate_map(ctx, soft_row)
    ranked_entries = [
        (ctx.entry_by_ref[entry_ref], candidate)
        for entry_ref, candidate in old_by_entry.items()
    ]
    ranked_entries.sort(key=lambda pair: (pair[1]["rank"], pair[0]["entry_ref"]))
    ranked_refs = {entry["entry_ref"] for entry, _ in ranked_entries}
    tail = [entry for entry in ctx.entries if entry["entry_ref"] not in ranked_refs]
    tail.sort(
        key=lambda item: (
            item["source_ref"]["source_id"],
            item["source_ref"]["start"],
            item["entry_ref"],
        )
    )
    ordered: list[tuple[dict[str, Any], dict[str, Any] | None]] = [
        *ranked_entries,
        *((entry, None) for entry in tail),
    ]
    candidates = []
    for rank, (entry, old) in enumerate(ordered, start=1):
        functions = [ctx.functions[ref] for ref in entry["function_refs"]]
        direct_unresolved = sorted(
            {
                item["id"]
                for ref in entry["function_refs"]
                for item in ctx.unresolved_by_function.get(ref, [])
            }
        )
        candidates.append(
            {
                "candidate_id": stable_id(
                    "candidate26", ctx.sample_id, entry["entry_ref"]
                ),
                "rank": rank,
                "rank_origin": (
                    "experiment_20_soft_rank" if old else "complete_entry_tail"
                ),
                "soft_rank": old.get("rank") if old else None,
                "soft_score": old.get("score") if old else None,
                "soft_lane_memberships": old.get("lane_memberships", []) if old else [],
                "prior_candidate_id": old.get("candidate_id") if old else None,
                "entry_ref": entry["entry_ref"],
                "canonical_implementation_ref": entry[
                    "canonical_implementation_ref"
                ],
                "function_refs": entry["function_refs"],
                "canonical_name": entry["canonical_name"],
                "contract": entry["contract"],
                "signature": entry["signature"],
                "function_kind": entry["function_kind"],
                "caller_principal_refs": entry["caller_principal_refs"],
                "address_parameter_refs": entry["address_parameter_refs"],
                "source_ref": _source_descriptor(ctx, entry["source_ref"]),
                "direct_summary_counts": {
                    key: sum(
                        int(item.get("summary_counts", {}).get(key, 0))
                        for item in functions
                    )
                    for key in sorted(
                        {
                            key
                            for item in functions
                            for key in item.get("summary_counts", {})
                        }
                    )
                },
                "uncertainty": {
                    "direct_unresolved_refs": direct_unresolved,
                    "exact_alias_member_count": len(entry["function_refs"]),
                    "conservative_dispatch_source": bool(
                        set(entry["function_refs"])
                        & ctx.graph.ambiguous_function_refs
                    ),
                },
                "query_handles": {
                    "expand_entry": entry["entry_ref"],
                    "list_effects": entry["entry_ref"],
                    "comparison_neighbors": entry["entry_ref"],
                },
                "hard_filtered": False,
            }
        )
    output = {
        "schema_version": "static-candidate-queue-v1",
        "sample_id": ctx.sample_id,
        "case_id": ctx.case_id,
        "evidence_semantics": "focus_free_soft_order_with_complete_entry_tail",
        "bindings": {
            "catalog": ctx.sample_row["catalog"],
            "static_snapshot_sha256": ctx.snapshot_sha256,
            "soft_queue": {
                "path": soft_row["path"],
                "sha256": soft_row["sha256"],
            },
        },
        "policy": {
            "hard_filtering": False,
            "fixed_top_k_is_terminal": False,
            "all_canonical_entries_queryable": True,
        },
        "candidates": candidates,
        "metrics": {
            "canonical_entries": len(ctx.entries),
            "candidates": len(candidates),
            "soft_ranked_entries": len(ranked_entries),
            "complete_tail_entries": len(tail),
            "lifecycle_entries": sum(
                item["function_kind"] in {"constructor", "fallback", "receive"}
                for item in candidates
            ),
            "candidate_caller_bindings": sum(
                bool(item["caller_principal_refs"]) for item in candidates
            ),
            "mapping": mapping,
            "serialized_bytes": 0,
        },
    }
    for _ in range(8):
        size = len(canonical_bytes(output))
        if output["metrics"]["serialized_bytes"] == size:
            break
        output["metrics"]["serialized_bytes"] = size
    return output


def reachable(
    adjacency: dict[str, set[str]], roots: Iterable[str]
) -> set[str]:
    queue = deque(sorted(set(roots)))
    visited: set[str] = set()
    while queue:
        current = queue.popleft()
        if current in visited:
            continue
        visited.add(current)
        queue.extend(sorted(adjacency.get(current, set()) - visited))
    return visited


def shortest_path(
    adjacency: dict[str, set[str]], roots: Iterable[str], target: str
) -> list[str]:
    root_refs = sorted(set(roots))
    if target in root_refs:
        return [target]
    parents: dict[str, str | None] = {root: None for root in root_refs}
    queue = deque(root_refs)
    while queue:
        current = queue.popleft()
        for neighbor in sorted(adjacency.get(current, set())):
            if neighbor in parents:
                continue
            parents[neighbor] = current
            if neighbor == target:
                path = [neighbor]
                while parents[path[-1]] is not None:
                    path.append(parents[path[-1]])  # type: ignore[arg-type]
                return list(reversed(path))
            queue.append(neighbor)
    return []


def effect_object(ctx: StaticContext, effect: dict[str, Any]) -> dict[str, Any]:
    variable_ref = effect.get("target_variable_ref")
    if variable_ref:
        variable = ctx.variables.get(variable_ref, {})
        return {
            "object_ref": stable_id("object", "state", variable_ref),
            "kind": "state_variable",
            "variable_ref": variable_ref,
            "name": variable.get("name"),
            "type": variable.get("type"),
            "expression": effect.get("target_expression"),
        }
    expression = effect.get("target_expression")
    if expression:
        return {
            "object_ref": stable_id(
                "object", effect["kind"], expression
            ),
            "kind": "effect_target_expression",
            "variable_ref": None,
            "expression": expression,
        }
    return {
        "object_ref": stable_id("object", "effect", effect["kind"]),
        "kind": "effect_kind_fallback",
        "variable_ref": None,
        "expression": None,
        "effect_kind": effect["kind"],
    }


def entry_effects(ctx: StaticContext, entry_ref: str) -> list[dict[str, Any]]:
    if entry_ref in ctx._entry_effect_cache:
        return ctx._entry_effect_cache[entry_ref]
    entry = ctx.entry_by_ref[entry_ref]
    distances: dict[str, int] = {ref: 0 for ref in entry["function_refs"]}
    queue = deque(sorted(entry["function_refs"]))
    while queue:
        current = queue.popleft()
        for target in sorted(ctx.graph.adjacency.get(current, set())):
            if target in distances:
                continue
            distances[target] = distances[current] + 1
            queue.append(target)
    sensitive = set(ctx.config["sensitive_effect_kinds"])
    items = []
    for function_ref, distance in sorted(distances.items(), key=lambda item: (item[1], item[0])):
        for effect in ctx.effects_by_function.get(function_ref, []):
            if effect["kind"] not in sensitive:
                continue
            items.append(
                {
                    "effect_ref": effect["id"],
                    "function_ref": function_ref,
                    "distance": distance,
                    "kind": effect["kind"],
                    "protected_object": effect_object(ctx, effect),
                    "source_ref": _source_descriptor(ctx, effect["source_ref"]),
                }
            )
    items.sort(
        key=lambda item: (
            item["distance"],
            item["source_ref"]["path"],
            item["source_ref"]["start"],
            item["effect_ref"],
        )
    )
    ctx._entry_effect_cache[entry_ref] = items
    return items


def list_effects(
    ctx: StaticContext,
    entry_ref: str,
    *,
    offset: int = 0,
    page_size: int | None = None,
) -> dict[str, Any]:
    if entry_ref not in ctx.entry_by_ref:
        raise KeyError(f"unknown entry: {entry_ref}")
    effects = entry_effects(ctx, entry_ref)
    limit = page_size or int(ctx.config["query"]["max_effects_per_page"])
    page = effects[offset : offset + limit]
    next_offset = offset + len(page)
    return {
        "schema_version": "static-effect-index-v1",
        "sample_id": ctx.sample_id,
        "case_id": ctx.case_id,
        "entry_ref": entry_ref,
        "semantics": "call_graph_may_reach_sensitive_effects",
        "effects": page,
        "continuation": {
            "status": "closed" if next_offset >= len(effects) else "more",
            "next_offset": None if next_offset >= len(effects) else next_offset,
            "remaining": max(0, len(effects) - next_offset),
            "snapshot_sha256": ctx.snapshot_sha256,
        },
        "metrics": {"total_effects": len(effects), "page_effects": len(page)},
    }


def _edge_cost(ctx: StaticContext, source: str, target: str) -> tuple[int, str]:
    records = ctx.graph.edge_records.get((source, target), [])
    kinds = sorted({record["edge_kind"] for record in records}) or ["call"]
    costs = ctx.config["query"]["relation_costs"]
    cost = min(int(costs.get(kind, costs["call"])) for kind in kinds)
    return cost, "+".join(kinds)


def _state_neighbors(ctx: StaticContext, function_ref: str) -> list[tuple[str, str, str]]:
    function = ctx.functions[function_ref]
    output: set[tuple[str, str, str]] = set()
    for variable_ref in function.get("state_read_refs", []):
        relation = ctx.state_by_variable.get(variable_ref)
        if relation:
            output.update(
                (target, "state_writer", variable_ref)
                for target in relation["writer_function_refs"]
                if target in ctx.functions and target != function_ref
            )
    for variable_ref in function.get("state_write_refs", []):
        relation = ctx.state_by_variable.get(variable_ref)
        if relation:
            output.update(
                (target, "state_reader", variable_ref)
                for target in relation["reader_function_refs"]
                if target in ctx.functions and target != function_ref
            )
    return sorted(output)


def initial_expansion_state(ctx: StaticContext, entry_ref: str) -> dict[str, Any]:
    entry = ctx.entry_by_ref[entry_ref]
    roots = sorted(entry["function_refs"])
    frontier = [
        {
            "function_ref": ref,
            "cost": 0,
            "depth": 0,
            "parent_function_ref": None,
            "relation": "entry",
            "via_ref": None,
        }
        for ref in roots
    ]
    return {
        "schema_version": "static-expansion-state-v1",
        "snapshot_sha256": ctx.snapshot_sha256,
        "entry_ref": entry_ref,
        "selected": [],
        "best_cost": {ref: 0 for ref in roots},
        "frontier": frontier,
    }


def _expand_state(
    ctx: StaticContext,
    entry_ref: str,
    state: dict[str, Any] | None,
    page_size: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    current = initial_expansion_state(ctx, entry_ref) if state is None else state
    if current["snapshot_sha256"] != ctx.snapshot_sha256:
        raise ValueError("continuation belongs to another static snapshot")
    if current["entry_ref"] != entry_ref:
        raise ValueError("continuation belongs to another entry")
    selected = {item["function_ref"] for item in current["selected"]}
    best_cost = {key: int(value) for key, value in current["best_cost"].items()}
    heap: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    for item in current["frontier"]:
        key = (
            int(item["cost"]),
            int(item["depth"]),
            item["function_ref"],
            item.get("relation") or "",
            item.get("parent_function_ref") or "",
        )
        heapq.heappush(heap, (key, item))
    page: list[dict[str, Any]] = []

    def enqueue(item: dict[str, Any]) -> None:
        ref = item["function_ref"]
        if ref in selected or ref not in ctx.functions:
            return
        prior = best_cost.get(ref)
        if prior is not None and prior <= int(item["cost"]):
            return
        best_cost[ref] = int(item["cost"])
        key = (
            int(item["cost"]),
            int(item["depth"]),
            ref,
            item.get("relation") or "",
            item.get("parent_function_ref") or "",
        )
        heapq.heappush(heap, (key, item))

    while heap and len(page) < page_size:
        _, item = heapq.heappop(heap)
        ref = item["function_ref"]
        if ref in selected or best_cost.get(ref) != int(item["cost"]):
            continue
        selected.add(ref)
        enriched = {**item, "selection_order": len(current["selected"]) + len(page)}
        page.append(enriched)
        for target in sorted(ctx.graph.adjacency.get(ref, set())):
            edge_cost, relation = _edge_cost(ctx, ref, target)
            enqueue(
                {
                    "function_ref": target,
                    "cost": int(item["cost"]) + edge_cost,
                    "depth": int(item["depth"]) + 1,
                    "parent_function_ref": ref,
                    "relation": relation,
                    "via_ref": None,
                }
            )
        for target, relation, variable_ref in _state_neighbors(ctx, ref):
            enqueue(
                {
                    "function_ref": target,
                    "cost": int(item["cost"])
                    + int(ctx.config["query"]["relation_costs"][relation]),
                    "depth": int(item["depth"]) + 1,
                    "parent_function_ref": ref,
                    "relation": relation,
                    "via_ref": variable_ref,
                }
            )

    remaining = [item for _, item in sorted(heap, key=lambda pair: pair[0])]
    next_state = {
        **current,
        "selected": [*current["selected"], *page],
        "best_cost": dict(sorted(best_cost.items())),
        "frontier": remaining,
    }
    return page, next_state


def _edge_group(ctx: StaticContext, source: str, target: str) -> dict[str, Any]:
    observed = []
    for record in ctx.graph.edge_records.get((source, target), []):
        call = ctx.calls.get(record.get("call_edge_ref"))
        value = dict(record)
        if call:
            value["call"] = {
                "id": call["id"],
                "kind": call.get("kind"),
                "caller_context": call.get("caller_context"),
                "destination_expression": call.get("destination_expression"),
                "destination_variable_refs": call.get(
                    "destination_variable_refs", []
                ),
                "argument_bindings": call.get("argument_bindings", []),
                "source_ref": (
                    _source_descriptor(ctx, call["source_ref"])
                    if call.get("source_ref")
                    else None
                ),
            }
        observed.append(value)
    source_function = ctx.functions[source]
    target_function = ctx.functions[target]
    return {
        "source_function_ref": source,
        "target_function_ref": target,
        "cross_contract": source_function["contract"] != target_function["contract"],
        "cross_file": (
            source_function["source_ref"]["source_id"]
            != target_function["source_ref"]["source_id"]
        ),
        "observed_edges": observed,
    }


def _frame(ctx: StaticContext, function_ref: str, meta: dict[str, Any]) -> dict[str, Any]:
    function = ctx.functions[function_ref]
    return {
        "function_ref": function_ref,
        "order": meta["selection_order"],
        "depth": meta["depth"],
        "path_cost": meta["cost"],
        "parent_function_ref": meta.get("parent_function_ref"),
        "via_relation": meta.get("relation"),
        "via_ref": meta.get("via_ref"),
        "contract": function["contract"],
        "canonical_name": function["canonical_name"],
        "signature": function["signature"],
        "function_kind": function["function_kind"],
        "caller_principal_ref": function.get("caller_principal_ref"),
        "parameters": function.get("parameters", []),
        "modifiers": function.get("modifiers", []),
        "source_ref": _source_descriptor(ctx, function["source_ref"]),
    }


def _principal_candidates(
    ctx: StaticContext,
    function_refs: Iterable[str],
    calls: Iterable[dict[str, Any]],
    effects: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    roles: dict[str, set[str]] = defaultdict(set)
    for function_ref in function_refs:
        function = ctx.functions[function_ref]
        if function.get("caller_principal_ref"):
            roles[function["caller_principal_ref"]].add("frame_caller")
        for parameter in function.get("parameters", []):
            variable = ctx.variables.get(parameter["variable_ref"])
            if variable and address_like(variable.get("type")):
                roles[variable["id"]].add("address_parameter")
    for call in calls:
        for ref in call.get("destination_variable_refs", []):
            roles[ref].add("call_destination")
        for binding in call.get("argument_bindings", []):
            for ref in binding.get("actual_variable_refs", []):
                variable = ctx.variables.get(ref)
                if variable and address_like(variable.get("type")):
                    roles[ref].add("address_argument")
    for effect in effects:
        for ref in effect.get("variable_refs", []):
            variable = ctx.variables.get(ref)
            if variable and address_like(variable.get("type")):
                roles[ref].add("effect_address")
    output = []
    for ref, observed_roles in sorted(roles.items()):
        variable = ctx.variables.get(ref)
        output.append(
            {
                "variable_ref": ref,
                "name": variable.get("name") if variable else None,
                "expression": variable.get("expression") if variable else None,
                "type": variable.get("type") if variable else None,
                "origin": variable.get("origin") if variable else None,
                "observed_roles": sorted(observed_roles),
                "semantic_role": "unresolved",
                "source_ref": (
                    _source_descriptor(ctx, variable["source_ref"])
                    if variable and variable.get("source_ref")
                    else None
                ),
            }
        )
    return output


def _path_profile(ctx: StaticContext, path: list[str]) -> dict[str, Any]:
    guards = [
        item for ref in path for item in ctx.guards_by_function.get(ref, [])
    ]
    modifiers = sorted(
        {
            modifier["name"]
            for ref in path
            for modifier in ctx.functions[ref].get("modifiers", [])
        }
    )
    caller_contexts = sorted(
        {
            edge.get("call", {}).get("caller_context")
            for source, target in zip(path, path[1:])
            for edge in _edge_group(ctx, source, target)["observed_edges"]
            if edge.get("call", {}).get("caller_context")
        }
    )
    caller_bound = any(
        "msg.sender" in (item.get("expression") or "")
        or "_msgSender" in (item.get("expression") or "")
        for item in guards
    )
    return {
        "guard_refs": [item["id"] for item in guards],
        "guard_expression_hashes": sorted(
            sha256_bytes((item.get("expression") or "").encode("utf-8"))[:16]
            for item in guards
        ),
        "modifier_names": modifiers,
        "caller_contexts": caller_contexts,
        "caller_bound_guard_observed": caller_bound,
    }


def comparison_neighbors(
    ctx: StaticContext,
    entry_ref: str,
    *,
    object_refs: set[str] | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    source_effects = entry_effects(ctx, entry_ref)
    source_by_object = {
        item["protected_object"]["object_ref"]: item for item in source_effects
    }
    selected_objects = (
        set(source_by_object)
        if object_refs is None
        else set(object_refs).intersection(source_by_object)
    )
    if not selected_objects:
        return []
    source_entry = ctx.entry_by_ref[entry_ref]
    output = []
    for neighbor in ctx.entries:
        if neighbor["entry_ref"] == entry_ref:
            continue
        neighbor_effects = entry_effects(ctx, neighbor["entry_ref"])
        shared = sorted(
            selected_objects
            & {
                item["protected_object"]["object_ref"]
                for item in neighbor_effects
            }
        )
        if not shared:
            continue
        source_target = min(
            (source_by_object[item] for item in shared),
            key=lambda item: (item["distance"], item["effect_ref"]),
        )
        neighbor_target = min(
            (
                item
                for item in neighbor_effects
                if item["protected_object"]["object_ref"] in set(shared)
            ),
            key=lambda item: (item["distance"], item["effect_ref"]),
        )
        source_path = shortest_path(
            ctx.graph.adjacency,
            source_entry["function_refs"],
            source_target["function_ref"],
        )
        neighbor_path = shortest_path(
            ctx.graph.adjacency,
            neighbor["function_refs"],
            neighbor_target["function_ref"],
        )
        source_profile = _path_profile(ctx, source_path)
        neighbor_profile = _path_profile(ctx, neighbor_path)
        differences = {
            key: {
                "entry_value": source_profile[key],
                "neighbor_value": neighbor_profile[key],
            }
            for key in source_profile
            if source_profile[key] != neighbor_profile[key]
        }
        output.append(
            {
                "entry_ref": neighbor["entry_ref"],
                "canonical_name": neighbor["canonical_name"],
                "function_refs": neighbor["function_refs"],
                "shared_object_refs": shared,
                "shared_effect_kinds": sorted(
                    {
                        item["kind"]
                        for item in neighbor_effects
                        if item["protected_object"]["object_ref"] in set(shared)
                    }
                ),
                "observed_authorization_profile": neighbor_profile,
                "observable_differences": differences,
                "source_ref": _source_descriptor(ctx, neighbor["source_ref"]),
                "semantic_interpretation": "unresolved",
            }
        )
    output.sort(
        key=lambda item: (
            -len(item["shared_object_refs"]),
            item["source_ref"]["path"],
            item["source_ref"]["start"],
            item["entry_ref"],
        )
    )
    return output[: limit or int(ctx.config["query"]["max_comparison_neighbors"])]


def _handoff_from_page(
    ctx: StaticContext,
    entry_ref: str,
    page: list[dict[str, Any]],
    next_state: dict[str, Any],
    *,
    semantics: str,
    target: dict[str, Any] | None = None,
    include_comparisons: bool = True,
) -> dict[str, Any]:
    entry = ctx.entry_by_ref[entry_ref]
    refs = [item["function_ref"] for item in page]
    frames = [_frame(ctx, ref, meta) for ref, meta in zip(refs, page)]
    edge_groups = [
        _edge_group(ctx, item["parent_function_ref"], item["function_ref"])
        for item in page
        if item.get("parent_function_ref")
        and item["relation"] not in {"state_reader", "state_writer"}
    ]
    state_edges = [
        {
            "source_function_ref": item["parent_function_ref"],
            "target_function_ref": item["function_ref"],
            "relation": item["relation"],
            "variable_ref": item["via_ref"],
            "transaction_semantics": "cross_transaction_or_state_coupled",
        }
        for item in page
        if item.get("parent_function_ref")
        and item["relation"] in {"state_reader", "state_writer"}
    ]
    guards = [item for ref in refs for item in ctx.guards_by_function.get(ref, [])]
    effects = [item for ref in refs for item in ctx.effects_by_function.get(ref, [])]
    data_edges = [item for ref in refs for item in ctx.data_by_function.get(ref, [])]
    lifecycle = [
        item for ref in refs for item in ctx.lifecycle_by_function.get(ref, [])
    ]
    unresolved = [
        item for ref in refs for item in ctx.unresolved_by_function.get(ref, [])
    ]
    path_calls = [
        observed["call"]
        for edge in edge_groups
        for observed in edge["observed_edges"]
        if observed.get("call")
    ]
    calls = sorted(
        (
            item
            for item in ctx.project.call_edges
            if item["source_function_ref"] in set(refs)
        ),
        key=source_key,
    )
    protected = [effect_object(ctx, item) for item in effects]
    object_refs = {item["object_ref"] for item in protected}
    variable_refs: set[str] = set()
    for function_ref in refs:
        function = ctx.functions[function_ref]
        if function.get("caller_principal_ref"):
            variable_refs.add(function["caller_principal_ref"])
        variable_refs.update(
            parameter["variable_ref"]
            for parameter in function.get("parameters", [])
        )
        variable_refs.update(
            parameter["variable_ref"]
            for parameter in function.get("returns", [])
        )
        variable_refs.update(function.get("state_read_refs", []))
        variable_refs.update(function.get("state_write_refs", []))
        variable_refs.update(function.get("variable_read_refs", []))
    for guard in guards:
        variable_refs.update(guard.get("variable_refs", []))
    for effect in effects:
        variable_refs.update(effect.get("variable_refs", []))
        if effect.get("target_variable_ref"):
            variable_refs.add(effect["target_variable_ref"])
    for call in calls:
        variable_refs.update(call.get("destination_variable_refs", []))
        for binding in call.get("argument_bindings", []):
            variable_refs.update(binding.get("actual_variable_refs", []))
            if binding.get("formal_ref"):
                variable_refs.add(binding["formal_ref"])
    for edge in data_edges:
        variable_refs.update(
            ref for ref in edge.get("source_refs", []) if ref.startswith("var-")
        )
        target_ref = edge.get("target_ref")
        if target_ref and target_ref.startswith("var-"):
            variable_refs.add(target_ref)
    variables = sorted(
        (ctx.variables[ref] for ref in variable_refs if ref in ctx.variables),
        key=source_key,
    )
    caller_contexts = sorted(
        {
            call.get("caller_context")
            for call in calls
            if call.get("caller_context")
        }
    )
    modifiers = sorted(
        {
            modifier["name"]
            for ref in refs
            for modifier in ctx.functions[ref].get("modifiers", [])
        }
    )
    source_refs: dict[tuple[str, int, int], dict[str, Any]] = {}
    record_groups = [
        frames,
        calls,
        guards,
        effects,
        data_edges,
        lifecycle,
        unresolved,
        variables,
    ]
    for records in record_groups:
        for record in records:
            source_ref = record.get("source_ref")
            if not source_ref:
                continue
            descriptor = (
                source_ref
                if "path" in source_ref
                else _source_descriptor(ctx, source_ref)
            )
            key = (
                descriptor["source_id"],
                descriptor["start"],
                descriptor["length"],
            )
            source_refs[key] = descriptor
    assumptions = sorted(
        {
            observed["edge_kind"]
            for edge in edge_groups
            for observed in edge["observed_edges"]
            if observed["edge_kind"] != "call"
        }
    )
    gaps = sorted(
        {
            *(f"unresolved:{item.get('kind', 'unknown')}" for item in unresolved),
            *(
                ["continuation_frontier_remaining"]
                if next_state["frontier"]
                else []
            ),
        }
    )
    neighbors = (
        comparison_neighbors(ctx, entry_ref, object_refs=object_refs)
        if include_comparisons
        else []
    )
    handoff = {
        "schema_version": "static-to-llm-handoff-v1",
        "sample_id": ctx.sample_id,
        "case_id": ctx.case_id,
        "evidence_semantics": "observed_static_may_reach_facts_only",
        "entry": {
            **entry,
            "source_ref": _source_descriptor(ctx, entry["source_ref"]),
        },
        "target": target,
        "principals": _principal_candidates(ctx, refs, calls, effects),
        "actual_authorization_facts": {
            "guards": guards,
            "modifiers": modifiers,
            "caller_contexts": caller_contexts,
            "interpretation": "not_inferred",
        },
        "execution": {
            "semantics": semantics,
            "frames": frames,
            "edges": edge_groups,
            "call_facts": calls,
            "path_call_refs": sorted(
                {item["id"] for item in path_calls}
            ),
            "state_edges": state_edges,
        },
        "protected_object_candidates": protected,
        "effects": effects,
        "data_edges": data_edges,
        "variables": variables,
        "state_relations": [
            ctx.state_by_variable[ref]
            for ref in sorted(
                {
                    variable_ref
                    for function_ref in refs
                    for variable_ref in (
                        ctx.functions[function_ref].get("state_read_refs", [])
                        + ctx.functions[function_ref].get("state_write_refs", [])
                    )
                    if variable_ref in ctx.state_by_variable
                }
            )
        ],
        "lifecycle_facts": lifecycle,
        "comparison_neighbors": neighbors,
        "unresolved": unresolved,
        "continuation": {
            "status": "closed" if not next_state["frontier"] else "more",
            "token": (
                None if not next_state["frontier"] else sha256_value(next_state)
            ),
            "remaining_frontier_count": len(next_state["frontier"]),
            "selected_function_count": len(next_state["selected"]),
        },
        "evidence": {
            "catalog_sha256": ctx.sample_row["catalog"]["sha256"],
            "config_sha256": sha256_file(EXP_DIR / "config/handoff-v1.json"),
            "static_snapshot_sha256": ctx.snapshot_sha256,
            "source_refs": [source_refs[key] for key in sorted(source_refs)],
            "assumptions": assumptions,
            "gaps": gaps,
        },
        "metrics": {
            "frames": len(frames),
            "edges": len(edge_groups),
            "call_facts": len(calls),
            "state_edges": len(state_edges),
            "principals": 0,
            "guards": len(guards),
            "effects": len(effects),
            "protected_objects": len(protected),
            "comparison_neighbors": 0,
            "unresolved": len(unresolved),
            "variables": len(variables),
            "cross_contract_edges": sum(item["cross_contract"] for item in edge_groups),
            "cross_file_edges": sum(item["cross_file"] for item in edge_groups),
            "serialized_bytes": 0,
        },
    }
    handoff["metrics"]["principals"] = len(handoff["principals"])
    handoff["metrics"]["comparison_neighbors"] = len(
        handoff["comparison_neighbors"]
    )
    for _ in range(8):
        size = len(canonical_bytes(handoff))
        if handoff["metrics"]["serialized_bytes"] == size:
            break
        handoff["metrics"]["serialized_bytes"] = size
    return handoff


def expand_entry(
    ctx: StaticContext,
    entry_ref: str,
    *,
    state: dict[str, Any] | None = None,
    page_size: int | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if entry_ref not in ctx.entry_by_ref:
        raise KeyError(f"unknown entry: {entry_ref}")
    limit = page_size or int(ctx.config["query"]["max_functions_per_page"])
    page, next_state = _expand_state(ctx, entry_ref, state, limit)
    handoff = _handoff_from_page(
        ctx,
        entry_ref,
        page,
        next_state,
        semantics="cost_ordered_call_and_state_may_reach_page",
    )
    return handoff, next_state


def trace_to_target(
    ctx: StaticContext,
    entry_ref: str,
    *,
    target_function_ref: str | None = None,
    effect_ref: str | None = None,
    include_comparisons: bool = True,
) -> dict[str, Any]:
    if entry_ref not in ctx.entry_by_ref:
        raise KeyError(f"unknown entry: {entry_ref}")
    effect = None
    if effect_ref is not None:
        effect = ctx.effects.get(effect_ref)
        if effect is None:
            raise KeyError(f"unknown effect: {effect_ref}")
        target_function_ref = effect["function_ref"]
    if target_function_ref not in ctx.functions:
        raise KeyError(f"unknown target function: {target_function_ref}")
    entry = ctx.entry_by_ref[entry_ref]
    path = shortest_path(
        ctx.graph.adjacency, entry["function_refs"], target_function_ref
    )
    if not path:
        raise ValueError("target is not call-graph reachable from entry")
    page = []
    for order, function_ref in enumerate(path):
        if order == 0:
            parent = None
            relation = "entry"
        else:
            parent = path[order - 1]
            _, relation = _edge_cost(ctx, parent, function_ref)
        page.append(
            {
                "function_ref": function_ref,
                "cost": order,
                "depth": order,
                "parent_function_ref": parent,
                "relation": relation,
                "via_ref": None,
                "selection_order": order,
            }
        )
    reached = reachable(ctx.graph.adjacency, entry["function_refs"])
    remaining = sorted(reached - set(path))
    next_state = {
        "schema_version": "static-expansion-state-v1",
        "snapshot_sha256": ctx.snapshot_sha256,
        "entry_ref": entry_ref,
        "selected": page,
        "best_cost": {ref: index for index, ref in enumerate(path)},
        "frontier": [
            {
                "function_ref": ref,
                "cost": len(path),
                "depth": len(path),
                "parent_function_ref": None,
                "relation": "unexpanded_call_reachable",
                "via_ref": None,
            }
            for ref in remaining
        ],
    }
    target = {
        "kind": "effect" if effect else "function",
        "function_ref": target_function_ref,
        "effect_ref": effect_ref,
        "source_ref": _source_descriptor(
            ctx, (effect or ctx.functions[target_function_ref])["source_ref"]
        ),
    }
    handoff = _handoff_from_page(
        ctx,
        entry_ref,
        page,
        next_state,
        semantics="ordered_shortest_call_trace_to_requested_static_handle",
        target=target,
        include_comparisons=include_comparisons,
    )
    if effect and effect["id"] not in {item["id"] for item in handoff["effects"]}:
        handoff["effects"].append(effect)
        handoff["protected_object_candidates"].append(effect_object(ctx, effect))
    handoff["continuation"]["status"] = (
        "target_trace_complete_entry_open" if remaining else "closed"
    )
    return handoff


def forbidden_output_violations(
    value: Any,
    config: dict[str, Any],
    *,
    path: str = "$",
) -> list[str]:
    forbidden_fields = set(config["production_forbidden_fields"])
    forbidden_fragments = config["production_forbidden_source_fragments"]
    violations: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key in forbidden_fields:
                violations.append(f"{path}.{key}:forbidden_field")
            violations.extend(
                forbidden_output_violations(child, config, path=f"{path}.{key}")
            )
    elif isinstance(value, list):
        for index, child in enumerate(value):
            violations.extend(
                forbidden_output_violations(
                    child, config, path=f"{path}[{index}]"
                )
            )
    elif isinstance(value, str):
        for fragment in forbidden_fragments:
            if fragment in value:
                violations.append(f"{path}:forbidden_source:{fragment}")
    return violations


def semantic_projection(queue: dict[str, Any]) -> dict[str, Any]:
    """Projection used for reverse-shard determinism checks."""
    return {
        "schema_version": queue["schema_version"],
        "sample_id": queue["sample_id"],
        "case_id": queue["case_id"],
        "policy": queue["policy"],
        "candidates": queue["candidates"],
        "metrics": {
            key: value
            for key, value in queue["metrics"].items()
            if key != "serialized_bytes"
        },
    }
