#!/usr/bin/env python3
"""Generic graph repair, authorization influence closure and lazy relation stubs."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any, Iterable

from common import canonical_bytes, load_json, repo_path, sha256_bytes, sha256_file, stable_id


CONTRACT_RE = re.compile(
    r"\b(?:abstract\s+)?(?:contract|interface|library)\s+"
    r"([A-Za-z_]\w*)(?:\s+is\s+([^\{]+))?\s*\{",
    re.MULTILINE,
)
BASE_RE = re.compile(r"\s*([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)")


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
    source_bytes: dict[str, bytes]
    source_records: dict[str, dict[str, Any]]


@dataclass
class GraphBuild:
    adjacency: dict[str, set[str]]
    reverse: dict[str, set[str]]
    edge_records: dict[tuple[str, str], list[dict[str, Any]]]
    canonical_by_function: dict[str, str]
    alias_groups: list[dict[str, Any]]
    virtual_dispatch_edges: list[dict[str, Any]]
    lifecycle_entry_refs: set[str]
    ambiguous_function_refs: set[str]


def load_project(catalog_path: Path, *, reverse_input: bool = False) -> ProjectFacts:
    catalog = load_json(catalog_path)
    store_dir = catalog_path.parent
    collections: dict[str, list[dict[str, Any]]] = defaultdict(list)
    functions: dict[str, dict[str, Any]] = {}
    function_shard_bytes: dict[str, int] = {}

    bindings = list(catalog["shards"]["functions"])
    if reverse_input:
        bindings.reverse()
    for binding in bindings:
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
        state_relations.extend(load_json(store_dir / binding["path"])["records"])

    variables: list[dict[str, Any]] = []
    variable_bindings = list(catalog["shards"]["variables"])
    if reverse_input:
        variable_bindings.reverse()
    for binding in variable_bindings:
        variables.extend(load_json(store_dir / binding["path"])["records"])

    source_records = {item["id"]: item for item in catalog["sources"]}
    source_bytes: dict[str, bytes] = {}
    for source_id, source in sorted(source_records.items()):
        path = repo_path(source["path"])
        payload = path.read_bytes()
        if sha256_bytes(payload) != source["sha256"]:
            raise RuntimeError(f"source hash mismatch: {source['path']}")
        source_bytes[source_id] = payload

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
        source_bytes=source_bytes,
        source_records=source_records,
    )


def span_bytes(project: ProjectFacts, record: dict[str, Any]) -> bytes:
    source_ref = record.get("source_ref")
    if not source_ref:
        return b""
    payload = project.source_bytes.get(source_ref["source_id"], b"")
    start = source_ref["start"]
    return payload[start : start + source_ref["length"]]


def span_text(project: ProjectFacts, record: dict[str, Any]) -> str:
    return span_bytes(project, record).decode("utf-8", errors="replace")


def _inheritance_by_unit(project: ProjectFacts) -> dict[str, dict[str, set[str]]]:
    source_ids_by_unit: dict[str, set[str]] = defaultdict(set)
    for function in project.functions.values():
        source_ref = function.get("source_ref")
        if source_ref:
            source_ids_by_unit[function["unit_id"]].add(source_ref["source_id"])
    output: dict[str, dict[str, set[str]]] = {}
    for unit_id, source_ids in sorted(source_ids_by_unit.items()):
        inheritance: dict[str, set[str]] = defaultdict(set)
        for source_id in sorted(source_ids):
            text = project.source_bytes[source_id].decode("utf-8", errors="replace")
            for match in CONTRACT_RE.finditer(text):
                contract = match.group(1)
                raw_bases = match.group(2) or ""
                for raw_base in raw_bases.split(","):
                    base_match = BASE_RE.match(raw_base)
                    if base_match:
                        inheritance[contract].add(
                            base_match.group(1).split(".")[-1]
                        )
                inheritance.setdefault(contract, set())
        output[unit_id] = {key: set(value) for key, value in inheritance.items()}
    return output


def _is_descendant(
    inheritance: dict[str, set[str]], derived: str, base: str
) -> bool:
    queue = deque([derived])
    seen: set[str] = set()
    while queue:
        current = queue.popleft()
        if current in seen:
            continue
        seen.add(current)
        parents = inheritance.get(current, set())
        if base in parents:
            return True
        queue.extend(sorted(parents - seen))
    return False


def _record_edge(
    adjacency: dict[str, set[str]],
    edge_records: dict[tuple[str, str], list[dict[str, Any]]],
    source: str,
    target: str,
    record: dict[str, Any],
) -> None:
    adjacency[source].add(target)
    edge_records[(source, target)].append(record)


def build_graph(project: ProjectFacts, config: dict[str, Any]) -> GraphBuild:
    adjacency: dict[str, set[str]] = defaultdict(set)
    edge_records: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)

    for call in project.call_edges:
        targets = set(call.get("dispatch_candidate_refs", []))
        if call.get("target_function_ref"):
            targets.add(call["target_function_ref"])
        for target in sorted(targets):
            if target not in project.functions:
                continue
            _record_edge(
                adjacency,
                edge_records,
                call["source_function_ref"],
                target,
                {
                    "edge_kind": "call",
                    "call_edge_ref": call["id"],
                    "call_kind": call.get("kind"),
                    "caller_context": call.get("caller_context"),
                },
            )

    alias_members: dict[tuple[str, str, str, str], list[str]] = defaultdict(list)
    canonical_by_function: dict[str, str] = {}
    for function in project.functions.values():
        if not function.get("implemented") or not function.get("source_ref"):
            canonical_by_function[function["id"]] = stable_id(
                "impl", function["id"]
            )
            continue
        body_hash = sha256_bytes(span_bytes(project, function))
        key = (
            function["canonical_name"],
            function["function_kind"],
            function["signature"],
            body_hash,
        )
        alias_members[key].append(function["id"])

    alias_groups: list[dict[str, Any]] = []
    for key, refs in sorted(alias_members.items()):
        ordered_refs = sorted(
            refs,
            key=lambda ref: (
                0 if project.functions[ref].get("target_scope") == "target" else 1,
                ref,
            ),
        )
        canonical_ref = stable_id("impl", *key)
        representative = ordered_refs[0]
        for ref in ordered_refs:
            canonical_by_function[ref] = canonical_ref
        if len(ordered_refs) < 2:
            continue
        alias_groups.append(
            {
                "canonical_implementation_ref": canonical_ref,
                "representative_function_ref": representative,
                "function_refs": ordered_refs,
                "canonical_name": key[0],
                "function_kind": key[1],
                "signature": key[2],
                "span_sha256": key[3],
            }
        )
        for ref in ordered_refs[1:]:
            _record_edge(
                adjacency,
                edge_records,
                representative,
                ref,
                {"edge_kind": "exact_alias", "canonical_ref": canonical_ref},
            )
            _record_edge(
                adjacency,
                edge_records,
                ref,
                representative,
                {"edge_kind": "exact_alias", "canonical_ref": canonical_ref},
            )

    inheritance_by_unit = _inheritance_by_unit(project)
    by_unit_signature: dict[tuple[str, str], list[str]] = defaultdict(list)
    for function in project.functions.values():
        by_unit_signature[(function["unit_id"], function["signature"])].append(
            function["id"]
        )

    virtual_dispatch_edges: list[dict[str, Any]] = []
    ambiguous_function_refs: set[str] = set()
    for call in project.call_edges:
        target_ref = call.get("target_function_ref")
        if not target_ref or target_ref not in project.functions:
            continue
        target = project.functions[target_ref]
        if "virtual" not in span_text(project, target):
            continue
        call_text = span_text(project, call)
        if "super." in call_text:
            continue
        inheritance = inheritance_by_unit.get(target["unit_id"], {})
        for candidate_ref in sorted(
            by_unit_signature[(target["unit_id"], target["signature"])]
        ):
            if candidate_ref == target_ref:
                continue
            candidate = project.functions[candidate_ref]
            if "override" not in span_text(project, candidate):
                continue
            if not _is_descendant(
                inheritance, candidate["contract"], target["contract"]
            ):
                continue
            record = {
                "edge_kind": "conservative_virtual_dispatch",
                "call_edge_ref": call["id"],
                "source_function_ref": call["source_function_ref"],
                "base_target_function_ref": target_ref,
                "override_target_function_ref": candidate_ref,
                "signature": target["signature"],
            }
            _record_edge(
                adjacency,
                edge_records,
                call["source_function_ref"],
                candidate_ref,
                record,
            )
            virtual_dispatch_edges.append(record)
            ambiguous_function_refs.add(call["source_function_ref"])

    reverse: dict[str, set[str]] = defaultdict(set)
    for source, targets in adjacency.items():
        for target in targets:
            reverse[target].add(source)

    lifecycle_entry_refs = {
        ref
        for ref, function in project.functions.items()
        if function.get("external_entry") is True
        and function.get("implemented") is True
        and function.get("target_scope") == "target"
        and function.get("function_kind") in {"constructor", "fallback", "receive"}
    }
    lifecycle_entry_refs.update(
        fact["function_ref"]
        for fact in project.lifecycle_facts
        if fact.get("function_ref") in project.functions
    )
    return GraphBuild(
        adjacency={key: set(value) for key, value in adjacency.items()},
        reverse={key: set(value) for key, value in reverse.items()},
        edge_records={
            key: sorted(value, key=lambda item: canonical_bytes(item))
            for key, value in edge_records.items()
        },
        canonical_by_function=canonical_by_function,
        alias_groups=alias_groups,
        virtual_dispatch_edges=sorted(
            virtual_dispatch_edges,
            key=lambda item: (
                item["source_function_ref"],
                item["base_target_function_ref"],
                item["override_target_function_ref"],
            ),
        ),
        lifecycle_entry_refs=lifecycle_entry_refs,
        ambiguous_function_refs=ambiguous_function_refs,
    )


def eligible_entry(function: dict[str, Any], config: dict[str, Any]) -> bool:
    return (
        function.get("external_entry") is True
        and function.get("implemented") is True
        and function.get("target_scope") == "target"
        and function.get("function_kind") in set(config["entry_function_kinds"])
        and function.get("source_ref") is not None
    )


def root_groups(
    project: ProjectFacts, graph: GraphBuild, config: dict[str, Any]
) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for function in project.functions.values():
        if eligible_entry(function, config):
            grouped[graph.canonical_by_function[function["id"]]].append(function)
    output: list[dict[str, Any]] = []
    for canonical_ref, members in sorted(grouped.items()):
        members.sort(key=lambda item: item["id"])
        representative = members[0]
        caller_refs = sorted(
            {
                item["caller_principal_ref"]
                for item in members
                if item.get("caller_principal_ref")
            }
        )
        address_parameters = sorted(
            {
                parameter["variable_ref"]
                for item in members
                for parameter in item.get("parameters", [])
                if "address" in (parameter.get("type") or "").lower()
            }
        )
        output.append(
            {
                "entry_ref": stable_id("entry", canonical_ref),
                "canonical_implementation_ref": canonical_ref,
                "function_refs": [item["id"] for item in members],
                "canonical_name": representative["canonical_name"],
                "contract": representative["contract"],
                "signature": representative["signature"],
                "function_kind": representative["function_kind"],
                "source_ref": representative["source_ref"],
                "caller_principal_refs": caller_refs,
                "address_parameter_refs": address_parameters,
            }
        )
    return output


def reachable(graph: dict[str, set[str]], roots: Iterable[str]) -> set[str]:
    queue = deque(sorted(set(roots)))
    visited: set[str] = set()
    while queue:
        current = queue.popleft()
        if current in visited:
            continue
        visited.add(current)
        queue.extend(sorted(graph.get(current, set()) - visited))
    return visited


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
    return list(reversed(output))


def influence_closure(
    project: ProjectFacts, graph: GraphBuild, config: dict[str, Any]
) -> tuple[set[str], dict[str, list[str]], dict[str, Any]]:
    sensitive = set(config["sensitive_effect_kinds"])
    reasons: dict[str, set[str]] = defaultdict(set)
    for effect in project.effects:
        if effect["kind"] in sensitive:
            reasons[effect["function_ref"]].add(f"effect:{effect['kind']}")
    if config["closure"]["guard_functions_are_seeds"]:
        for guard in project.guards:
            reasons[guard["function_ref"]].add("authorization_guard")
    if config["closure"]["modifier_functions_are_seeds"]:
        for function in project.functions.values():
            if function.get("modifiers"):
                reasons[function["id"]].add("modifier_application")
    if config["closure"]["lifecycle_functions_are_seeds"]:
        for ref in graph.lifecycle_entry_refs:
            reasons[ref].add("lifecycle")

    seeds = set(reasons)
    state_iterations = 0
    added_state_writers: set[str] = set()
    while True:
        state_iterations += 1
        influential = reachable(graph.reverse, seeds)
        newly_added: set[str] = set()
        if config["closure"]["state_writer_reader_fixed_point"]:
            for relation in project.state_relations:
                if influential.intersection(relation["reader_function_refs"]):
                    for writer in relation["writer_function_refs"]:
                        if writer not in seeds:
                            newly_added.add(writer)
                        reasons[writer].add(
                            f"state_writer_for_reader:{relation['variable_ref']}"
                        )
        if not newly_added:
            break
        seeds.update(newly_added)
        added_state_writers.update(newly_added)
    influential = reachable(graph.reverse, seeds)
    return (
        influential,
        {key: sorted(value) for key, value in sorted(reasons.items())},
        {
            "seed_functions": len(seeds),
            "influential_functions": len(influential),
            "state_fixed_point_iterations": state_iterations,
            "state_writer_functions_added": len(added_state_writers),
        },
    )


def _effect_object(
    effect: dict[str, Any], variables: dict[str, dict[str, Any]]
) -> tuple[str, dict[str, Any]]:
    variable_ref = effect.get("target_variable_ref")
    if variable_ref:
        variable = variables.get(variable_ref, {})
        object_ref = stable_id("object", "variable", variable_ref)
        return object_ref, {
            "object_ref": object_ref,
            "kind": "state_variable",
            "variable_ref": variable_ref,
            "name": variable.get("name"),
            "type": variable.get("type"),
            "origin": variable.get("origin"),
        }
    expression = effect.get("target_expression")
    if expression:
        object_ref = stable_id("object", "expression", expression)
        return object_ref, {
            "object_ref": object_ref,
            "kind": "expression",
            "expression": expression,
        }
    object_ref = stable_id("object", "effect_kind", effect["kind"])
    return object_ref, {
        "object_ref": object_ref,
        "kind": "effect_kind",
        "effect_kind": effect["kind"],
    }


def _authorization_profile(
    project: ProjectFacts,
    graph: GraphBuild,
    path: list[str],
    caller_refs: set[str],
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    path_set = set(path)
    guards = [guard for guard in project.guards if guard["function_ref"] in path_set]
    modifier_names = sorted(
        {
            modifier["name"]
            for ref in path
            for modifier in project.functions[ref].get("modifiers", [])
        }
    )
    guard_hashes = sorted(
        sha256_bytes(guard.get("expression", "").encode("utf-8"))[:16]
        for guard in guards
    )
    caller_bound = any(
        caller_refs.intersection(guard.get("variable_refs", []))
        or "msg.sender" in guard.get("expression", "")
        or "_msgSender" in guard.get("expression", "")
        for guard in guards
    )
    caller_contexts: set[str] = set()
    call_kinds: set[str] = set()
    cross_contract_edges = 0
    synthetic_edge_kinds: set[str] = set()
    for source, target in zip(path, path[1:]):
        if project.functions[source]["contract"] != project.functions[target]["contract"]:
            cross_contract_edges += 1
        for record in graph.edge_records.get((source, target), []):
            if record.get("caller_context"):
                caller_contexts.add(record["caller_context"])
            if record.get("call_kind"):
                call_kinds.add(record["call_kind"])
            if record["edge_kind"] != "call":
                synthetic_edge_kinds.add(record["edge_kind"])
    profile_value = {
        "caller_bound_guard": caller_bound,
        "guard_count": len(guards),
        "guard_expression_hashes": guard_hashes,
        "modifier_names": modifier_names,
        "caller_contexts": sorted(caller_contexts),
        "call_kinds": sorted(call_kinds),
    }
    profile_ref = stable_id("auth-profile", profile_value)
    boundary = {
        "cross_contract_edges": cross_contract_edges,
        "caller_contexts": sorted(caller_contexts),
        "call_kinds": sorted(call_kinds),
        "synthetic_edge_kinds": sorted(synthetic_edge_kinds),
    }
    return profile_ref, {"profile_ref": profile_ref, **profile_value}, boundary


def _pseudo_object(kind: str, entry_ref: str) -> tuple[str, dict[str, Any]]:
    object_ref = stable_id("object", kind, entry_ref)
    return object_ref, {
        "object_ref": object_ref,
        "kind": kind,
        "entry_ref": entry_ref,
    }


def build_analysis(
    project: ProjectFacts, config: dict[str, Any]
) -> tuple[dict[str, Any], GraphBuild]:
    graph = build_graph(project, config)
    entries = root_groups(project, graph, config)
    influential, seed_reasons, closure_metrics = influence_closure(
        project, graph, config
    )
    unresolved_functions = {
        item["function_ref"]
        for item in project.unresolved
        if item.get("function_ref") in project.functions
    }
    effects_by_function: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for effect in project.effects:
        if effect["kind"] in set(config["sensitive_effect_kinds"]):
            effects_by_function[effect["function_ref"]].append(effect)
    guards_by_function: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for guard in project.guards:
        guards_by_function[guard["function_ref"]].append(guard)
    variables = {item["id"]: item for item in project.variables}

    closure_entries: list[dict[str, Any]] = []
    retained: list[tuple[dict[str, Any], set[str], bool]] = []
    for entry in entries:
        distance, _ = bfs(graph.adjacency, entry["function_refs"])
        entry_reachable = set(distance)
        is_relevant = bool(set(entry["function_refs"]) & influential)
        uncertainty_refs = sorted(
            entry_reachable.intersection(
                unresolved_functions | graph.ambiguous_function_refs
            )
        )
        if is_relevant:
            status = "relevant"
            certificate = None
        elif uncertainty_refs:
            status = "uncertain"
            certificate = None
        else:
            status = "certified_filtered"
            certificate = {
                "certificate_kind": "no_authorization_influence_path",
                "entry_ref": entry["entry_ref"],
                "reachable_functions_checked": len(entry_reachable),
                "sensitive_effect_kinds_checked": sorted(
                    config["sensitive_effect_kinds"]
                ),
                "unresolved_or_dispatch_ambiguity_refs": [],
            }
        record = {
            **entry,
            "closure_status": status,
            "reachable_function_count": len(entry_reachable),
            "uncertainty_function_refs": uncertainty_refs,
            "certificate": certificate,
        }
        closure_entries.append(record)
        if status != "certified_filtered":
            retained.append((record, entry_reachable, bool(uncertainty_refs)))

    object_dictionary: dict[str, dict[str, Any]] = {}
    profile_dictionary: dict[str, dict[str, Any]] = {}
    family_dictionary: dict[str, dict[str, Any]] = {}
    stubs: list[dict[str, Any]] = []

    for entry, entry_reachable, entry_uncertain in retained:
        distance, parent = bfs(graph.adjacency, entry["function_refs"])
        relation_effects: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for function_ref in sorted(entry_reachable):
            for effect in effects_by_function.get(function_ref, []):
                object_ref, descriptor = _effect_object(effect, variables)
                object_dictionary[object_ref] = descriptor
                relation_effects[(effect["kind"], object_ref)].append(effect)

        if not relation_effects:
            reachable_seed_refs = sorted(entry_reachable.intersection(seed_reasons))
            if entry["function_kind"] in {"constructor", "fallback", "receive"}:
                pseudo_kind = "lifecycle_transition"
            elif reachable_seed_refs:
                pseudo_kind = "authorization_decision"
            else:
                pseudo_kind = "unresolved_behavior"
            object_ref, descriptor = _pseudo_object(pseudo_kind, entry["entry_ref"])
            object_dictionary[object_ref] = descriptor
            sink = reachable_seed_refs[0] if reachable_seed_refs else entry["function_refs"][0]
            relation_effects[(pseudo_kind, object_ref)] = [
                {
                    "id": stable_id("pseudo-effect", entry["entry_ref"], pseudo_kind),
                    "kind": pseudo_kind,
                    "function_ref": sink,
                }
            ]

        caller_refs = set(entry["caller_principal_refs"])
        principal_refs = sorted(
            caller_refs | set(entry["address_parameter_refs"])
        )
        for (effect_kind, object_ref), effect_records in sorted(
            relation_effects.items()
        ):
            sink_refs = sorted(
                {item["function_ref"] for item in effect_records if item["function_ref"] in distance}
            )
            if not sink_refs:
                continue
            nearest_sink = min(sink_refs, key=lambda ref: (distance[ref], ref))
            path = path_to(parent, nearest_sink)
            profile_ref, profile, boundary = _authorization_profile(
                project, graph, path, caller_refs
            )
            profile_dictionary[profile_ref] = profile
            family_ref = stable_id("relation-family", effect_kind, object_ref)
            family_dictionary[family_ref] = {
                "family_ref": family_ref,
                "effect_kind": effect_kind,
                "object_ref": object_ref,
            }
            effect_refs = sorted(item["id"] for item in effect_records)
            path_uncertain = bool(
                set(path).intersection(
                    unresolved_functions | graph.ambiguous_function_refs
                )
                or boundary["synthetic_edge_kinds"]
            )
            stub_ref = stable_id(
                "relation", entry["entry_ref"], family_ref, nearest_sink
            )
            stubs.append(
                {
                    "stub_ref": stub_ref,
                    "entry_ref": entry["entry_ref"],
                    "family_ref": family_ref,
                    "authorization_profile_ref": profile_ref,
                    "principal_refs": principal_refs,
                    "effect_count": len(effect_records),
                    "nearest_sink_function_ref": nearest_sink,
                    "sink_function_refs": sink_refs,
                    "shortest_distance": distance[nearest_sink],
                    "boundary": boundary,
                    "lifecycle_phase": entry["function_kind"],
                    "uncertain": entry_uncertain or path_uncertain,
                    "evidence_handle": {
                        "entry_function_refs": entry["function_refs"],
                        "sink_function_refs": sink_refs,
                        "effect_refs": effect_refs,
                    },
                }
            )

    closure_entries.sort(key=lambda item: item["entry_ref"])
    stubs.sort(key=lambda item: item["stub_ref"])
    total_sink_refs = sum(len(item["sink_function_refs"]) for item in stubs)
    unique_sink_refs = {
        ref for item in stubs for ref in item["sink_function_refs"]
    }
    stub_payload = {
        "entries": closure_entries,
        "objects": [object_dictionary[key] for key in sorted(object_dictionary)],
        "authorization_profiles": [
            profile_dictionary[key] for key in sorted(profile_dictionary)
        ],
        "relation_families": [
            family_dictionary[key] for key in sorted(family_dictionary)
        ],
        "relation_stubs": stubs,
    }
    status_counts: dict[str, int] = defaultdict(int)
    for entry in closure_entries:
        status_counts[entry["closure_status"]] += 1
    analysis = {
            "schema_version": 1,
            "case_id": project.catalog["case_id"],
            "project_store": {
                "path": str(project.catalog_path),
                "store_bytes": project.catalog["metrics"]["store_bytes"],
                "functions": project.catalog["metrics"]["functions"],
                "target_functions": project.catalog["metrics"]["target_functions"],
            },
            "graph_repairs": {
                "exact_alias_groups": graph.alias_groups,
                "virtual_dispatch_edges": graph.virtual_dispatch_edges,
                "lifecycle_entry_refs": sorted(graph.lifecycle_entry_refs),
            },
            "closure": {
                "metrics": closure_metrics,
                "entry_status_counts": dict(sorted(status_counts.items())),
                "seed_reasons": seed_reasons,
                "entries": closure_entries,
            },
            "relation_index": {
                "objects": stub_payload["objects"],
                "authorization_profiles": stub_payload["authorization_profiles"],
                "relation_families": stub_payload["relation_families"],
                "relation_stubs": stubs,
                "metrics": {
                    "retained_entries": len(retained),
                    "relation_stubs": len(stubs),
                    "objects": len(object_dictionary),
                    "authorization_profiles": len(profile_dictionary),
                    "relation_families": len(family_dictionary),
                    "stub_payload_bytes": len(canonical_bytes(stub_payload)),
                    "total_sink_references": total_sink_refs,
                    "unique_sink_functions": len(unique_sink_refs),
                    "sink_reference_reuse_ratio": (
                        total_sink_refs / len(unique_sink_refs)
                        if unique_sink_refs
                        else 0.0
                    ),
                },
            },
        }
    if config.get("relation_stub", {}).get("encoding_version") == 2:
        analysis = _factor_relation_index_v2(analysis)
    return analysis, graph


def _factor_relation_index_v2(analysis: dict[str, Any]) -> dict[str, Any]:
    """Factor repeated evidence and boundary records without changing relations."""
    original = analysis["relation_index"]
    evidence_sets: dict[str, dict[str, Any]] = {}
    boundary_profiles: dict[str, dict[str, Any]] = {}
    compact_stubs: list[dict[str, Any]] = []
    for stub in original["relation_stubs"]:
        evidence_value = {
            "sink_function_refs": stub["evidence_handle"]["sink_function_refs"],
            "effect_refs": stub["evidence_handle"]["effect_refs"],
        }
        evidence_set_ref = stable_id("evidence-set", evidence_value)
        evidence_sets[evidence_set_ref] = {
            "evidence_set_ref": evidence_set_ref,
            **evidence_value,
        }
        boundary_profile_ref = stable_id("boundary-profile", stub["boundary"])
        boundary_profiles[boundary_profile_ref] = {
            "boundary_profile_ref": boundary_profile_ref,
            **stub["boundary"],
        }
        compact_stubs.append(
            {
                key: stub[key]
                for key in (
                    "stub_ref",
                    "entry_ref",
                    "family_ref",
                    "authorization_profile_ref",
                    "nearest_sink_function_ref",
                    "shortest_distance",
                    "uncertain",
                )
            }
            | {
                "boundary_profile_ref": boundary_profile_ref,
                "evidence_set_ref": evidence_set_ref,
            }
        )
    compact_stubs.sort(key=lambda item: item["stub_ref"])
    relation_payload = {
        "objects": original["objects"],
        "authorization_profiles": original["authorization_profiles"],
        "relation_families": original["relation_families"],
        "boundary_profiles": [
            boundary_profiles[key] for key in sorted(boundary_profiles)
        ],
        "evidence_sets": [evidence_sets[key] for key in sorted(evidence_sets)],
        "relation_stubs": compact_stubs,
    }
    candidate_payload = {
        "entries": analysis["closure"]["entries"],
        **relation_payload,
    }
    metrics = {
        **original["metrics"],
        "encoding_version": 2,
        "boundary_profiles": len(boundary_profiles),
        "evidence_sets": len(evidence_sets),
        "logical_relation_stubs": len(compact_stubs),
        "closure_entry_payload_bytes": len(
            canonical_bytes(analysis["closure"]["entries"])
        ),
        "relation_index_payload_bytes": len(canonical_bytes(relation_payload)),
        "candidate_payload_bytes": len(canonical_bytes(candidate_payload)),
        "stub_payload_bytes": len(canonical_bytes(candidate_payload)),
    }
    analysis["schema_version"] = 2
    analysis["relation_index"] = {**relation_payload, "metrics": metrics}
    return analysis


def stub_sink_function_refs(
    analysis: dict[str, Any], stub: dict[str, Any]
) -> list[str]:
    if "sink_function_refs" in stub:
        return stub["sink_function_refs"]
    lookup = {
        item["evidence_set_ref"]: item
        for item in analysis["relation_index"].get("evidence_sets", [])
    }
    return lookup[stub["evidence_set_ref"]]["sink_function_refs"]


def stub_effect_refs(analysis: dict[str, Any], stub: dict[str, Any]) -> list[str]:
    if "evidence_handle" in stub:
        return stub["evidence_handle"]["effect_refs"]
    lookup = {
        item["evidence_set_ref"]: item
        for item in analysis["relation_index"].get("evidence_sets", [])
    }
    return lookup[stub["evidence_set_ref"]]["effect_refs"]


def _path_via(
    graph: dict[str, set[str]],
    roots: Iterable[str],
    sink: str,
    via: str | None,
) -> list[str]:
    if via is None:
        _, parent = bfs(graph, roots)
        return path_to(parent, sink)
    _, first_parent = bfs(graph, roots)
    first = path_to(first_parent, via)
    if not first:
        return []
    _, second_parent = bfs(graph, {via})
    second = path_to(second_parent, sink)
    if not second:
        return []
    return first + second[1:]


def expand_stub(
    project: ProjectFacts,
    graph: GraphBuild,
    analysis: dict[str, Any],
    stub_ref: str,
    *,
    via_function_ref: str | None = None,
) -> dict[str, Any]:
    stubs = {
        item["stub_ref"]: item
        for item in analysis["relation_index"]["relation_stubs"]
    }
    entries = {
        item["entry_ref"]: item for item in analysis["closure"]["entries"]
    }
    stub = stubs[stub_ref]
    entry = entries[stub["entry_ref"]]
    sink = stub["nearest_sink_function_ref"]
    path = _path_via(
        graph.adjacency,
        entry["function_refs"],
        sink,
        via_function_ref,
    )
    if not path:
        raise RuntimeError(
            f"no expandable path for {stub_ref} via {via_function_ref}"
        )
    path_set = set(path)
    call_frames = []
    for source, target in zip(path, path[1:]):
        call_frames.append(
            {
                "source_function_ref": source,
                "target_function_ref": target,
                "edges": graph.edge_records.get((source, target), []),
            }
        )
    effect_refs = set(stub_effect_refs(analysis, stub))
    object_lookup = {
        item["object_ref"]: item
        for item in analysis["relation_index"]["objects"]
    }
    family_lookup = {
        item["family_ref"]: item
        for item in analysis["relation_index"]["relation_families"]
    }
    family = family_lookup[stub["family_ref"]]
    obj = object_lookup[family["object_ref"]]
    state_relations = []
    if obj.get("variable_ref"):
        state_relations = [
            item
            for item in project.state_relations
            if item["variable_ref"] == obj["variable_ref"]
        ]
    return {
        "schema_version": 1,
        "stub_ref": stub_ref,
        "via_function_ref": via_function_ref,
        "entry_ref": entry["entry_ref"],
        "path_function_refs": path,
        "functions": [
            {
                key: project.functions[ref].get(key)
                for key in (
                    "id",
                    "canonical_name",
                    "contract",
                    "signature",
                    "function_kind",
                    "visibility",
                    "source_ref",
                )
            }
            for ref in path
        ],
        "call_frames": call_frames,
        "guards": [
            item for item in project.guards if item["function_ref"] in path_set
        ],
        "effects": [item for item in project.effects if item["id"] in effect_refs],
        "state_relations": state_relations,
        "evidence_function_bytes": sum(
            project.function_shard_bytes.get(ref, 0) for ref in path_set
        ),
    }


def production_semantic_projection(analysis: dict[str, Any]) -> dict[str, Any]:
    """Projection used for stability comparison; excludes bindings and run metadata."""
    return {
        "schema_version": analysis["schema_version"],
        "case_id": analysis["case_id"],
        "graph_repairs": analysis["graph_repairs"],
        "closure": analysis["closure"],
        "relation_index": analysis["relation_index"],
    }
