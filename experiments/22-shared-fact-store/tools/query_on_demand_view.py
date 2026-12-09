#!/usr/bin/env python3
"""Query one deterministic authorization-path view from a shared fact store.

The query is deliberately policy-free.  It follows resolved program relations and
records where the source evidence stops; it never reconstructs an expected
authorization rule or decides whether the candidate is vulnerable.
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import heapq
from pathlib import Path
from typing import Any, Iterable

from common import canonical_bytes, load_json, sha256_file, sha256_value, write_json


def shard_key(identifier: str | None) -> str:
    if not identifier or "-" not in identifier:
        return "global"
    value = identifier.split("-", 1)[1]
    return value[:1] if value else "global"


def function_shard_key(identifier: str | None) -> str:
    if not identifier or not identifier.startswith("fn-"):
        return "global"
    return identifier[3:]


def record_sort_key(record: dict[str, Any]) -> tuple[Any, ...]:
    ref = record.get("source_ref") or {}
    return (
        ref.get("source_id") or "",
        ref.get("start", -1),
        ref.get("length", -1),
        record.get("id", ""),
    )


def source_offset(record: dict[str, Any]) -> int:
    return int((record.get("source_ref") or {}).get("start", 10**30))


def is_address_like(variable: dict[str, Any]) -> bool:
    value = (variable.get("type") or "").lower()
    return "address" in value or "contract " in value


class StoreReader:
    """Hash-verifying lazy reader over deterministic store shards."""

    def __init__(self, catalog_path: Path):
        self.catalog_path = catalog_path.resolve()
        self.store_dir = self.catalog_path.parent
        self.catalog = load_json(self.catalog_path)
        self.catalog_sha256 = sha256_file(self.catalog_path)
        self.functions = {
            item["id"]: item for item in self.catalog["function_index"]
        }
        self.sources = {item["id"]: item for item in self.catalog["sources"]}
        self._shard_records: dict[tuple[str, str], dict[str, Any]] = {}
        for collection, records in self.catalog["shards"].items():
            for record in records:
                self._shard_records[(collection, record["shard"])] = record
        self._cache: dict[tuple[str, str], Any] = {}
        self.loaded_shards: dict[tuple[str, str], dict[str, Any]] = {}

    def _load(self, collection: str, key: str) -> Any:
        cache_key = (collection, key)
        if cache_key in self._cache:
            return self._cache[cache_key]
        record = self._shard_records.get(cache_key)
        if record is None:
            value: Any = [] if collection != "functions" else {
                "functions": [],
                "guards": [],
                "effects": [],
                "call_edges": [],
                "data_edges": [],
                "lifecycle_facts": [],
                "unresolved": [],
            }
            self._cache[cache_key] = value
            return value
        path = self.store_dir / record["path"]
        if sha256_file(path) != record["sha256"]:
            raise ValueError(f"fact-store shard changed: {path}")
        payload = load_json(path)
        value = payload["records"]
        self._cache[cache_key] = value
        self.loaded_shards[cache_key] = record
        return value

    def function_bundle(self, function_ref: str) -> dict[str, Any]:
        records = self._load("functions", function_shard_key(function_ref))
        functions = [item for item in records["functions"] if item["id"] == function_ref]
        if not functions:
            raise KeyError(f"function absent from store: {function_ref}")
        call_ids = {
            item["id"]
            for item in records["call_edges"]
            if item["source_function_ref"] == function_ref
        }
        return {
            "function": functions[0],
            "guards": [
                item for item in records["guards"] if item["function_ref"] == function_ref
            ],
            "effects": [
                item for item in records["effects"] if item["function_ref"] == function_ref
            ],
            "call_edges": [
                item
                for item in records["call_edges"]
                if item["source_function_ref"] == function_ref
            ],
            "data_edges": [
                item
                for item in records["data_edges"]
                if item["function_ref"] == function_ref
            ],
            "lifecycle_facts": [
                item
                for item in records["lifecycle_facts"]
                if item["function_ref"] == function_ref
            ],
            "unresolved": [
                item
                for item in records["unresolved"]
                if item.get("function_ref") == function_ref
                or item.get("call_edge_ref") in call_ids
            ],
        }

    def variable(self, variable_ref: str) -> dict[str, Any] | None:
        records = self._load("variables", shard_key(variable_ref))
        return next((item for item in records if item["id"] == variable_ref), None)

    def state_relation(self, variable_ref: str) -> dict[str, Any] | None:
        records = self._load("state_relations", shard_key(variable_ref))
        return next(
            (item for item in records if item["variable_ref"] == variable_ref), None
        )

    def incoming_calls(self, function_ref: str) -> list[dict[str, Any]]:
        records = self._load("reverse_calls", function_shard_key(function_ref))
        item = next(
            (value for value in records if value["target_function_ref"] == function_ref),
            None,
        )
        return [] if item is None else item["incoming"]

    @property
    def loaded_shard_bytes(self) -> int:
        return sum(item["bytes"] for item in self.loaded_shards.values())

    def loaded_shard_evidence(self) -> list[dict[str, Any]]:
        return [
            {
                "collection": collection,
                "shard": key,
                "path": record["path"],
                "sha256": record["sha256"],
                "bytes": record["bytes"],
            }
            for (collection, key), record in sorted(self.loaded_shards.items())
        ]


def function_order(reader: StoreReader, function_ref: str) -> tuple[Any, ...]:
    record = reader.functions.get(function_ref, {})
    return (*record_sort_key(record), function_ref)


def frontier_item(
    reader: StoreReader,
    *,
    function_ref: str,
    cost: int,
    depth: int,
    parent_function_ref: str | None,
    relation: str,
    via_ref: str | None,
    reason: str,
) -> dict[str, Any]:
    return {
        "function_ref": function_ref,
        "cost": cost,
        "depth": depth,
        "parent_function_ref": parent_function_ref,
        "relation": relation,
        "via_ref": via_ref,
        "reason": reason,
        "order_key": list(function_order(reader, function_ref)),
    }


def frontier_heap_key(item: dict[str, Any]) -> tuple[Any, ...]:
    return (
        item["cost"],
        item["depth"],
        tuple(item["order_key"]),
        item["relation"],
        item.get("parent_function_ref") or "",
        item.get("via_ref") or "",
        item["function_ref"],
    )


def rank_state_neighbors(
    reader: StoreReader, candidates: Iterable[str]
) -> list[str]:
    unique = {
        item
        for item in candidates
        if item in reader.functions and reader.functions[item].get("implemented")
    }

    def key(function_ref: str) -> tuple[Any, ...]:
        item = reader.functions[function_ref]
        counts = item.get("summary_counts", {})
        return (
            0 if item.get("target_scope") == "target" else 1,
            0 if item.get("external_entry") else 1,
            -int(counts.get("guards", 0)),
            -int(counts.get("effects", 0)),
            function_order(reader, function_ref),
        )

    return sorted(unique, key=key)


def expand_functions(
    reader: StoreReader,
    focus_ref: str,
    config: dict[str, Any],
    resume_state: dict[str, Any] | None = None,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Cost-prioritized expansion with a serializable continuation frontier."""

    max_functions = int(config["max_functions"])
    max_frontier = int(config["max_continuation_frontier"])
    relation_costs = config["relation_costs"]
    if resume_state is None:
        selected: dict[str, dict[str, Any]] = {}
        initial = frontier_item(
            reader,
            function_ref=focus_ref,
            cost=0,
            depth=0,
            parent_function_ref=None,
            relation="entry",
            via_ref=None,
            reason="candidate_entrypoint",
        )
        raw_frontier = [initial]
        best_cost = {focus_ref: 0}
        state_neighbor_functions = 0
        selection_limit = max_functions
    else:
        if resume_state["catalog_sha256"] != reader.catalog_sha256:
            raise ValueError("continuation belongs to a different fact store")
        if resume_state["focus_function_ref"] != focus_ref:
            raise ValueError("continuation belongs to a different candidate")
        selected = {
            item["function_ref"]: item for item in resume_state["selected_functions"]
        }
        raw_frontier = list(resume_state["frontier"])
        best_cost = {key: int(value) for key, value in resume_state["best_cost"].items()}
        state_neighbor_functions = int(resume_state["state_neighbor_functions"])
        selection_limit = len(selected) + max_functions

    heap: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    for item in raw_frontier:
        heapq.heappush(heap, (frontier_heap_key(item), item))
    frontier_truncated = bool(
        resume_state and resume_state.get("frontier_truncated", False)
    )
    missing_function_refs: set[str] = set()

    def enqueue(item: dict[str, Any]) -> None:
        nonlocal frontier_truncated
        ref = item["function_ref"]
        if ref in selected or ref not in reader.functions:
            if ref not in reader.functions:
                missing_function_refs.add(ref)
            return
        prior = best_cost.get(ref)
        if prior is not None and prior <= item["cost"]:
            return
        best_cost[ref] = item["cost"]
        heapq.heappush(heap, (frontier_heap_key(item), item))
        if len(heap) > max_frontier:
            kept = sorted((value for _, value in heap), key=frontier_heap_key)[:max_frontier]
            heap[:] = [(frontier_heap_key(value), value) for value in kept]
            heapq.heapify(heap)
            frontier_truncated = True

    while heap and len(selected) < selection_limit:
        _, current = heapq.heappop(heap)
        function_ref = current["function_ref"]
        if function_ref in selected:
            continue
        if best_cost.get(function_ref) != current["cost"]:
            continue
        current = dict(current)
        current["selection_order"] = len(selected)
        selected[function_ref] = current
        bundle = reader.function_bundle(function_ref)

        for call in sorted(bundle["call_edges"], key=record_sort_key):
            targets: set[str] = set(call.get("dispatch_candidate_refs", []))
            if call.get("target_function_ref"):
                targets.add(call["target_function_ref"])
            kind = call.get("kind") or "other"
            edge_cost = int(relation_costs.get(kind, relation_costs.get("other", 4)))
            reason = "resolved_call_target"
            if kind == "modifier":
                reason = "modifier_guard_path"
            if call.get("caller_context") != "preserved":
                edge_cost = max(1, edge_cost - 1)
                reason = "caller_context_boundary"
            for target in sorted(targets, key=lambda ref: function_order(reader, ref)):
                enqueue(
                    frontier_item(
                        reader,
                        function_ref=target,
                        cost=current["cost"] + edge_cost,
                        depth=current["depth"] + 1,
                        parent_function_ref=function_ref,
                        relation=f"call:{kind}",
                        via_ref=call["id"],
                        reason=reason,
                    )
                )

        function = bundle["function"]
        state_specs = (
            (
                function.get("state_read_refs", []),
                "writer_function_refs",
                "state_writer",
                "state_read_requires_origin",
            ),
            (
                function.get("state_write_refs", []),
                "reader_function_refs",
                "state_reader",
                "state_write_requires_consumers",
            ),
        )
        for variable_refs, neighbor_key, relation, reason in state_specs:
            if state_neighbor_functions >= int(config["max_state_neighbor_functions"]):
                break
            for variable_ref in sorted(set(variable_refs)):
                relation_record = reader.state_relation(variable_ref)
                if relation_record is None:
                    continue
                neighbors = rank_state_neighbors(reader, relation_record[neighbor_key])
                neighbors = [item for item in neighbors if item != function_ref]
                neighbors = neighbors[: int(config["max_state_neighbors_per_variable"])]
                for target in neighbors:
                    if state_neighbor_functions >= int(
                        config["max_state_neighbor_functions"]
                    ):
                        break
                    state_neighbor_functions += 1
                    enqueue(
                        frontier_item(
                            reader,
                            function_ref=target,
                            cost=current["cost"] + int(relation_costs[relation]),
                            depth=current["depth"] + 1,
                            parent_function_ref=function_ref,
                            relation=relation,
                            via_ref=variable_ref,
                            reason=reason,
                        )
                    )

    remaining = sorted((item for _, item in heap), key=frontier_heap_key)
    state = {
        "schema_version": "authorization-path-continuation-v1",
        "catalog_sha256": reader.catalog_sha256,
        "focus_function_ref": focus_ref,
        "selected_functions": sorted(
            selected.values(), key=lambda item: item["selection_order"]
        ),
        "frontier": remaining,
        "best_cost": dict(sorted(best_cost.items())),
        "state_neighbor_functions": state_neighbor_functions,
        "frontier_truncated": frontier_truncated,
        "missing_function_refs": sorted(missing_function_refs),
    }
    return selected, remaining, state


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


def source_ids_from(records: Iterable[dict[str, Any]]) -> set[str]:
    return {
        item["source_ref"]["source_id"]
        for item in records
        if item.get("source_ref") and item["source_ref"].get("source_id")
    }


def build_view(
    reader: StoreReader,
    metadata: dict[str, Any],
    config: dict[str, Any],
    resume_state: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    focus_ref = metadata["function_ref"]
    if focus_ref not in reader.functions:
        raise ValueError(f"candidate function absent from store: {focus_ref}")
    selected_meta, frontier, continuation_state = expand_functions(
        reader, focus_ref, config, resume_state
    )
    selected_refs = set(selected_meta)
    ordered_refs = [
        item["function_ref"]
        for item in sorted(
            selected_meta.values(), key=lambda value: value["selection_order"]
        )
    ]
    bundles = {ref: reader.function_bundle(ref) for ref in ordered_refs}
    functions = {ref: bundles[ref]["function"] for ref in ordered_refs}

    all_calls = [item for ref in ordered_refs for item in bundles[ref]["call_edges"]]
    selected_target_refs = set(selected_refs)
    effect_call_refs = {
        item["call_edge_ref"]
        for ref in ordered_refs
        for item in bundles[ref]["effects"]
        if item.get("call_edge_ref")
    }

    def call_priority(call: dict[str, Any]) -> tuple[Any, ...]:
        targets = set(call.get("dispatch_candidate_refs", []))
        if call.get("target_function_ref"):
            targets.add(call["target_function_ref"])
        return (
            0 if targets & selected_target_refs else 1,
            0 if call["id"] in effect_call_refs else 1,
            0 if call.get("caller_context") != "preserved" else 1,
            selected_meta[call["source_function_ref"]]["selection_order"],
            record_sort_key(call),
        )

    all_calls = sorted(all_calls, key=call_priority)
    call_truncated = len(all_calls) > int(config["max_call_edges"])
    calls = all_calls[: int(config["max_call_edges"])]
    calls.sort(
        key=lambda item: (
            selected_meta[item["source_function_ref"]]["selection_order"],
            record_sort_key(item),
        )
    )
    call_ids = {item["id"] for item in calls}
    guards = sorted(
        [item for ref in ordered_refs for item in bundles[ref]["guards"]],
        key=record_sort_key,
    )
    effects = sorted(
        [item for ref in ordered_refs for item in bundles[ref]["effects"]],
        key=record_sort_key,
    )
    guard_ids = {item["id"] for item in guards}
    effect_ids = {item["id"] for item in effects}

    direct_variable_refs: set[str] = set()
    for function in functions.values():
        direct_variable_refs.add(function["caller_principal_ref"])
        direct_variable_refs.update(
            item["variable_ref"] for item in function.get("parameters", [])
        )
        direct_variable_refs.update(
            item["variable_ref"] for item in function.get("returns", [])
        )
        direct_variable_refs.update(function.get("state_read_refs", []))
        direct_variable_refs.update(function.get("state_write_refs", []))
        direct_variable_refs.update(function.get("variable_read_refs", []))
    for guard in guards:
        direct_variable_refs.update(guard.get("variable_refs", []))
    for effect in effects:
        direct_variable_refs.update(effect.get("variable_refs", []))
        if effect.get("target_variable_ref"):
            direct_variable_refs.add(effect["target_variable_ref"])
    for call in calls:
        direct_variable_refs.update(call.get("destination_variable_refs", []))
        for binding in call.get("argument_bindings", []):
            direct_variable_refs.update(binding.get("actual_variable_refs", []))
            if binding.get("formal_ref"):
                direct_variable_refs.add(binding["formal_ref"])

    eligible_data_edges = [
        item for ref in ordered_refs for item in bundles[ref]["data_edges"]
    ]
    data_edges, data_nodes, data_truncated = backward_data_closure(
        eligible_data_edges,
        guard_ids | effect_ids | call_ids | direct_variable_refs,
        int(config["max_data_edges"]),
    )
    variable_refs = direct_variable_refs | {
        ref
        for edge in data_edges
        for ref in edge.get("source_refs", []) + [edge.get("target_ref")]
        if ref and ref.startswith("var-")
    }
    focus_caller = functions[focus_ref]["caller_principal_ref"]
    selected_state_refs = {
        ref
        for function in functions.values()
        for ref in function.get("state_read_refs", [])
        + function.get("state_write_refs", [])
    }
    ordered_variable_refs = sorted(
        variable_refs,
        key=lambda ref: (
            0 if ref == focus_caller else 1 if ref in selected_state_refs else 2,
            ref,
        ),
    )
    variable_truncated = len(ordered_variable_refs) > int(config["max_variables"])
    ordered_variable_refs = ordered_variable_refs[: int(config["max_variables"])]
    variables = [
        item
        for ref in ordered_variable_refs
        if (item := reader.variable(ref)) is not None
    ]
    variables.sort(key=record_sort_key)
    variables_by_id = {item["id"]: item for item in variables}

    lifecycle = sorted(
        [item for ref in ordered_refs for item in bundles[ref]["lifecycle_facts"]],
        key=lambda item: item["id"],
    )
    unresolved = sorted(
        [item for ref in ordered_refs for item in bundles[ref]["unresolved"]],
        key=record_sort_key,
    )

    incoming: dict[str, list[str]] = defaultdict(list)
    outgoing: dict[str, list[str]] = defaultdict(list)
    for call in calls:
        source = call["source_function_ref"]
        outgoing[source].append(call["id"])
        targets = set(call.get("dispatch_candidate_refs", []))
        if call.get("target_function_ref"):
            targets.add(call["target_function_ref"])
        for target in targets & selected_refs:
            incoming[target].append(call["id"])
    frames: list[dict[str, Any]] = []
    for ref in ordered_refs:
        function = functions[ref]
        meta = selected_meta[ref]
        frames.append(
            {
                "frame_id": f"frame-{ref}",
                "order": meta["selection_order"],
                "depth": meta["depth"],
                "path_cost": meta["cost"],
                "function_ref": ref,
                "contract": function["contract"],
                "canonical_name": function["canonical_name"],
                "caller_principal_ref": function["caller_principal_ref"],
                "parent_function_ref": meta.get("parent_function_ref"),
                "via_relation": meta["relation"],
                "via_ref": meta.get("via_ref"),
                "retrieval_reason": meta["reason"],
                "incoming_call_refs": sorted(set(incoming[ref])),
                "guard_refs": sorted(set(function["guard_refs"]) & guard_ids),
                "effect_refs": sorted(set(function["effect_refs"]) & effect_ids),
                "outgoing_call_refs": sorted(set(outgoing[ref])),
                "source_ref": function["source_ref"],
            }
        )

    roles: dict[str, set[str]] = defaultdict(set)
    roles[focus_caller].add("entry_caller")
    for function in functions.values():
        roles[function["caller_principal_ref"]].add("frame_caller")
        for parameter in function.get("parameters", []):
            variable = variables_by_id.get(parameter["variable_ref"])
            if variable and is_address_like(variable):
                roles[parameter["variable_ref"]].add("address_parameter")
    fragments = tuple(config["principal_formal_name_fragments"])
    for call in calls:
        for ref in call.get("destination_variable_refs", []):
            roles[ref].add("call_destination")
        for binding in call.get("argument_bindings", []):
            formal = (binding.get("formal_name") or "").lower()
            if any(fragment in formal for fragment in fragments):
                for ref in binding.get("actual_variable_refs", []):
                    roles[ref].add("relationship_argument")
    for effect in effects:
        for ref in effect.get("variable_refs", []):
            variable = variables_by_id.get(ref)
            if variable and is_address_like(variable):
                roles[ref].add("effect_address_candidate")
    principal_candidates = [
        {
            "variable_ref": ref,
            "name": variables_by_id[ref]["name"],
            "expression": variables_by_id[ref]["expression"],
            "type": variables_by_id[ref]["type"],
            "origin": variables_by_id[ref]["origin"],
            "observed_roles": sorted(role_set),
            "semantic_role": "unresolved",
            "source_ref": variables_by_id[ref]["source_ref"],
        }
        for ref, role_set in sorted(roles.items())
        if ref in variables_by_id
    ]

    protected_objects: list[dict[str, Any]] = []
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

    state_relations: list[dict[str, Any]] = []
    state_variable_refs = sorted(selected_state_refs)
    for variable_ref in state_variable_refs:
        relation = reader.state_relation(variable_ref)
        if relation is None:
            continue
        readers = relation["reader_function_refs"]
        writers = relation["writer_function_refs"]
        state_relations.append(
            {
                "variable_ref": variable_ref,
                "selected_reader_function_refs": sorted(set(readers) & selected_refs),
                "selected_writer_function_refs": sorted(set(writers) & selected_refs),
                "available_reader_count": len(readers),
                "available_writer_count": len(writers),
            }
        )

    evidence_gaps: list[str] = []
    if frontier:
        evidence_gaps.append("continuation_frontier_remaining")
    if continuation_state["frontier_truncated"]:
        evidence_gaps.append("continuation_frontier_truncated")
    if continuation_state["missing_function_refs"]:
        evidence_gaps.append("resolved_target_missing_from_store")
    if call_truncated:
        evidence_gaps.append("call_edge_budget_exhausted")
    if data_truncated:
        evidence_gaps.append("data_edge_budget_exhausted")
    if variable_truncated:
        evidence_gaps.append("variable_budget_exhausted")
    evidence_gaps.extend(f"unresolved:{item['kind']}" for item in unresolved)
    for call in calls:
        if call.get("target_function_ref") is None and call["kind"] != "builtin":
            evidence_gaps.append("unresolved_call_target")

    focus = functions[focus_ref]
    token = sha256_value(continuation_state) if frontier else None
    continuation = {
        "status": "budget_exhausted" if frontier else "closed",
        "token": token,
        "frontier_count": len(frontier),
        "frontier_truncated": continuation_state["frontier_truncated"],
        "frontier_preview": [
            {
                key: item.get(key)
                for key in (
                    "function_ref",
                    "cost",
                    "depth",
                    "parent_function_ref",
                    "relation",
                    "via_ref",
                    "reason",
                )
            }
            for item in frontier[:10]
        ],
    }

    record_groups: list[Iterable[dict[str, Any]]] = [
        [focus],
        frames,
        calls,
        guards,
        effects,
        data_edges,
        lifecycle,
        variables,
        unresolved,
        protected_objects,
        principal_candidates,
    ]
    used_source_ids: set[str] = set()
    for records in record_groups:
        used_source_ids.update(source_ids_from(records))
    sources = [reader.sources[item] for item in sorted(used_source_ids)]

    output: dict[str, Any] = {
        "schema_version": "authorization-path-facts-v2",
        "sample_id": metadata["sample_id"],
        "case_id": metadata["case_id"],
        "candidate": {
            "rank": metadata["rank"],
            "candidate_id": metadata["candidate_id"],
            "function_ref": focus_ref,
            "canonical_name": metadata["canonical_name"],
            "source_ref": focus["source_ref"],
            "candidate_queue_sha256": metadata["candidate_queue_sha256"],
            "store_catalog_sha256": reader.catalog_sha256,
        },
        "tier": "on_demand",
        "evidence_semantics": "static_may_reach_overapproximation",
        "sources": sources,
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
        "state_relations": state_relations,
        "lifecycle_facts": lifecycle,
        "variables": variables,
        "unresolved": unresolved,
        "continuation": continuation,
        "retrieval_evidence": {
            "strategy": "cost_prioritized_relation_closure",
            "config_sha256": metadata["config_sha256"],
            "loaded_shards": reader.loaded_shard_evidence(),
            "catalog_bytes": reader.catalog_path.stat().st_size,
            "loaded_shard_bytes": reader.loaded_shard_bytes,
            "loaded_fact_store_bytes": reader.catalog_path.stat().st_size
            + reader.loaded_shard_bytes,
            "complete_store_bytes": reader.catalog["metrics"]["store_bytes"],
        },
        "evidence_gaps": sorted(set(evidence_gaps)),
        "metrics": {
            "functions": len(frames),
            "frames": len(frames),
            "guards": len(guards),
            "effects": len(effects),
            "call_edges": len(calls),
            "data_edges": len(data_edges),
            "state_relations": len(state_relations),
            "variables": len(variables),
            "principal_candidates": len(principal_candidates),
            "protected_object_candidates": len(protected_objects),
            "lifecycle_facts": len(lifecycle),
            "unresolved": len(unresolved),
            "sensitive_effects": sum(item["kind"] in sensitive for item in effects),
            "cross_contract_calls": sum(
                bool(item.get("target_function_ref"))
                and item["target_function_ref"] in reader.functions
                and reader.functions[item["target_function_ref"]]["contract"]
                != reader.functions[item["source_function_ref"]]["contract"]
                for item in calls
            ),
            "frontier_functions": len(frontier),
            "serialized_bytes": 0,
        },
    }
    for _ in range(8):
        size = len(canonical_bytes(output))
        if output["metrics"]["serialized_bytes"] == size:
            break
        output["metrics"]["serialized_bytes"] = size
    return output, continuation_state


def forbidden_fields(value: Any, forbidden: set[str], path: str = "$") -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key in forbidden:
                found.append(f"{path}.{key}")
            found.extend(forbidden_fields(child, forbidden, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(forbidden_fields(child, forbidden, f"{path}[{index}]"))
    return found


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", required=True, type=Path)
    parser.add_argument("--metadata", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--resume-state", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--state-output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    reader = StoreReader(args.catalog)
    metadata = load_json(args.metadata)
    config = load_json(args.config)
    resume = load_json(args.resume_state) if args.resume_state else None
    view, state = build_view(reader, metadata, config, resume)
    leaks = forbidden_fields(view, set(config["forbidden_semantic_fields"]))
    if leaks:
        raise ValueError(f"forbidden semantic fields: {leaks}")
    write_json(args.output, view)
    write_json(args.state_output, state)
    if args.output.stat().st_size != view["metrics"]["serialized_bytes"]:
        raise ValueError("serialized byte metric is not stable")
    print({"continuation": view["continuation"]["status"], **view["metrics"]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
