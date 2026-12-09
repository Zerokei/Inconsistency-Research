#!/usr/bin/env python3
"""Split experiment 30 caller-context closures into neutral atomic relations."""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import math
from pathlib import Path
import re
from typing import Any, Iterable

from common31 import (
    EXP_DIR,
    canonical_bytes,
    closure30,
    load_json,
    rel,
    repo_path,
    sha256_file,
    stable_id,
    verify,
    write_json,
)


CONFIG = EXP_DIR / "config/atomizer-v1.json"
ATOMS = EXP_DIR / "results/atoms-v1"
PACKETS = EXP_DIR / "results/packets-v1"
INPUTS = EXP_DIR / "inputs/packets-v1"


def load_config(path: Path = CONFIG) -> dict[str, Any]:
    config = load_json(path)
    verify(config["dataset_manifest"]["path"], config["dataset_manifest"]["sha256"])
    for binding in config["upstream"].values():
        verify(binding["path"], binding["sha256"])
    if config.get("model_calls") != 0:
        raise RuntimeError("experiment 31 is zero-model")
    return config


def reverse_graph(ctx: Any) -> dict[str, set[str]]:
    reverse: dict[str, set[str]] = defaultdict(set)
    for source, targets in ctx.graph.adjacency.items():
        for target in targets:
            reverse[target].add(source)
    return reverse


def forward_distances(ctx: Any, root: str, radius: int) -> dict[str, int]:
    distances = {root: 0}
    queue = deque([root])
    while queue:
        current = queue.popleft()
        if distances[current] >= radius:
            continue
        for target in sorted(ctx.graph.adjacency.get(current, set())):
            if target not in distances:
                distances[target] = distances[current] + 1
                queue.append(target)
    return distances


def shortest_path(ctx: Any, source: str, target: str, radius: int) -> list[str]:
    queue = deque([source])
    parent: dict[str, str | None] = {source: None}
    distance = {source: 0}
    while queue:
        current = queue.popleft()
        if current == target:
            break
        if distance[current] >= radius:
            continue
        for neighbor in sorted(ctx.graph.adjacency.get(current, set())):
            if neighbor not in parent:
                parent[neighbor] = current
                distance[neighbor] = distance[current] + 1
                queue.append(neighbor)
    if target not in parent:
        return []
    path = []
    current: str | None = target
    while current is not None:
        path.append(current)
        current = parent[current]
    return list(reversed(path))


def sensitive_effects(ctx: Any, ref: str, kinds: set[str]) -> list[dict[str, Any]]:
    return [item for item in ctx.effects_by_function.get(ref, []) if item.get("kind") in kinds]


def contract_terms(value: str) -> set[str]:
    lowered = value.lower()
    terms = set(re.findall(r"erc\d+|token|vault|pool|proxy|bridge|factory|operator|treasury|registry|liquidat|auction|forward", lowered))
    compact = re.sub(r"holograph|interface|upgradeable|implementation", "", lowered)
    compact = re.sub(r"[^a-z0-9]", "", compact).strip("h")
    if len(compact) >= 4:
        terms.add(compact)
    return terms


def affinity(left: dict[str, Any], right: dict[str, Any]) -> int:
    shared = contract_terms(left.get("contract", "")) & contract_terms(right.get("contract", ""))
    return len(shared) * 20 + (10 if left.get("contract") == right.get("contract") else 0)


def ranked_helpers(
    ctx: Any,
    functions: dict[str, dict[str, Any]],
    candidates: Iterable[str],
    anchors: set[str],
    reachable: set[str],
    limit: int,
) -> list[str]:
    rows = []
    for ref in set(candidates):
        if ref not in functions:
            continue
        score = 40 if ref in reachable else 0
        score += max((affinity(functions[ref], functions[item]) for item in anchors if item in functions), default=0)
        score += min(20, 2 * len(ctx.graph.adjacency.get(ref, set())))
        rows.append((score, functions[ref]["canonical_name"], ref))
    rows.sort(key=lambda item: (-item[0], item[1], item[2]))
    return [item[2] for item in rows[:limit]]


def entry_rows(task: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["function_ref"]: item for item in task["entrypoints"]}


def entry_handles(task: dict[str, Any], refs: Iterable[str]) -> list[str]:
    by_ref = entry_rows(task)
    return sorted({by_ref[ref]["entry_ref"] for ref in refs if ref in by_ref})


def nearest_entries(
    ctx: Any,
    task: dict[str, Any],
    target: str,
    radius: int = 3,
) -> list[str]:
    reverse = reverse_graph(ctx)
    entries = set(entry_rows(task))
    found = []
    queue = deque([(target, 0)])
    seen = {target}
    while queue:
        current, distance = queue.popleft()
        if current in entries:
            found.append((distance, current))
        if distance >= radius:
            continue
        for caller in sorted(reverse.get(current, set())):
            if caller not in seen:
                seen.add(caller)
                queue.append((caller, distance + 1))
    found.sort(key=lambda item: (item[0], item[1]))
    return [item[1] for item in found[:2]]


def role_refs(task: dict[str, Any], role: str) -> set[str]:
    return {
        unit["function_ref"]
        for unit in task["source_units"]
        if role in unit.get("roles", [])
    }


def make_atom(
    *,
    sample_id: str,
    snapshot_sha256: str,
    task: dict[str, Any],
    family: str,
    relation_key: dict[str, Any],
    source_refs: Iterable[str],
    entry_function_refs: Iterable[str],
    consumer_refs: Iterable[str],
    effect_refs: Iterable[str],
    question: str,
    basis: list[str],
    unit_by_ref: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    sources = sorted({ref for ref in source_refs if ref in unit_by_ref})
    atom_id = stable_id("atom31", snapshot_sha256, family, relation_key, sources)
    source_bytes = sum(len(unit_by_ref[ref]["source_text"].encode("utf-8")) for ref in sources)
    return {
        "schema_version": "atomic-authorization-relation-v1",
        "atom_id": atom_id,
        "sample_id": sample_id,
        "opaque_project_id": task["opaque_project_id"],
        "protocol": task["protocol"],
        "family": family,
        "packet_family": "identity_context" if family in {"consumer_effect", "route_consistency"} else family,
        "relation_key": relation_key,
        "entry_function_refs": sorted(set(entry_function_refs)),
        "entry_refs": entry_handles(task, entry_function_refs),
        "consumer_function_refs": sorted(set(consumer_refs)),
        "effect_function_refs": sorted(set(effect_refs)),
        "source_function_refs": sources,
        "source_unit_refs": [unit_by_ref[ref]["source_unit_ref"] for ref in sources],
        "source_bytes": source_bytes,
        "estimated_source_tokens": math.ceil(source_bytes / 4),
        "question": question,
        "mechanical_basis": basis,
        "expected_authorization_inferred": False,
    }


def helper_context(
    ctx: Any,
    task: dict[str, Any],
    functions: dict[str, dict[str, Any]],
    anchors: set[str],
    config: dict[str, Any],
) -> set[str]:
    limits = config["helper_limits"]
    reachable: set[str] = set()
    for anchor in anchors:
        reachable.update(forward_distances(ctx, anchor, 2))
    result: set[str] = set()
    for role, key in (
        ("identity_producer", "identity_producers"),
        ("identity_parser", "identity_parsers"),
        ("context_transport", "context_transports"),
    ):
        result.update(
            ranked_helpers(
                ctx,
                functions,
                role_refs(task, role),
                anchors,
                reachable,
                int(limits[key]),
            )
        )
    return result


def consumer_atoms(
    ctx: Any,
    task: dict[str, Any],
    functions: dict[str, dict[str, Any]],
    unit_by_ref: dict[str, dict[str, Any]],
    config: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    kinds = set(config["effect_search"]["sensitive_kinds"])
    radius = int(config["effect_search"]["radius"])
    atoms = []
    ledger = []
    for consumer in task["observed_context"].get("reserved_consumer_endpoint_refs", []):
        distances = forward_distances(ctx, consumer, radius)
        effects = sorted(
            ref
            for ref in distances
            if ref in unit_by_ref and sensitive_effects(ctx, ref, kinds)
        )
        if not effects:
            ledger.append({"family": "consumer_effect", "root": consumer, "status": "no_sensitive_effect"})
            continue
        for effect_ref in effects:
            path = shortest_path(ctx, consumer, effect_ref, radius)
            anchors = {consumer, effect_ref}
            helpers = helper_context(ctx, task, functions, anchors, config)
            source_refs = set(path) | anchors | helpers
            atom = make_atom(
                sample_id=ctx.sample_id,
                snapshot_sha256=ctx.snapshot_sha256,
                task=task,
                family="consumer_effect",
                relation_key={"consumer": consumer, "effect": effect_ref},
                source_refs=source_refs,
                entry_function_refs=[consumer],
                consumer_refs=[consumer],
                effect_refs=[effect_ref],
                question=(
                    f"Trace the effective principal consumed by {functions[consumer]['canonical_name']} "
                    f"to the concrete effects in {functions[effect_ref]['canonical_name']}. "
                    "Determine whether the observed source binds caller, affected subject and beneficiary; do not assume project policy."
                ),
                basis=["reserved_effective_sender_endpoint", "forward_reachable_sensitive_effect"],
                unit_by_ref=unit_by_ref,
            )
            atoms.append(atom)
            ledger.append({"family": atom["family"], "root": consumer, "effect": effect_ref, "status": "atomized", "atom_id": atom["atom_id"]})
    return atoms, ledger


def route_atoms(
    ctx: Any,
    task: dict[str, Any],
    functions: dict[str, dict[str, Any]],
    unit_by_ref: dict[str, dict[str, Any]],
    config: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    kinds = set(config["effect_search"]["sensitive_kinds"])
    radius = int(config["effect_search"]["radius"])
    producers = role_refs(task, "identity_producer")
    parsers = role_refs(task, "identity_parser")
    consumers = role_refs(task, "authorization_consumer")
    atoms = []
    ledger = []
    for route in task["observed_context"].get("reserved_sibling_function_refs", []):
        if route not in unit_by_ref:
            ledger.append({"family": "route_consistency", "root": route, "status": "source_not_selected"})
            continue
        distances = forward_distances(ctx, route, radius)
        effects = sorted(
            ref for ref in distances if ref in unit_by_ref and sensitive_effects(ctx, ref, kinds)
        )
        if not effects and sensitive_effects(ctx, route, kinds):
            effects = [route]
        if not effects:
            ledger.append({"family": "route_consistency", "root": route, "status": "no_sensitive_effect"})
            continue
        same_contract_producers = {
            ref for ref in producers if functions.get(ref, {}).get("contract") == functions[route]["contract"]
        }
        affinity_parsers = sorted(
            parsers,
            key=lambda ref: (-affinity(functions[route], functions[ref]), functions[ref]["canonical_name"]),
        )[: int(config["helper_limits"]["identity_parsers"])]
        affinity_consumers = sorted(
            consumers,
            key=lambda ref: (-affinity(functions[route], functions[ref]), functions[ref]["canonical_name"]),
        )[: int(config["helper_limits"]["authorization_consumers"])]
        baseline = same_contract_producers or set(
            ranked_helpers(
                ctx,
                functions,
                producers,
                {route},
                set(distances),
                int(config["helper_limits"]["identity_producers"]),
            )
        )
        for effect_ref in effects:
            path = shortest_path(ctx, route, effect_ref, radius)
            source_refs = set(path) | {route, effect_ref} | baseline | set(affinity_parsers) | set(affinity_consumers)
            atom = make_atom(
                sample_id=ctx.sample_id,
                snapshot_sha256=ctx.snapshot_sha256,
                task=task,
                family="route_consistency",
                relation_key={"route": route, "effect": effect_ref, "baseline_producers": sorted(baseline)},
                source_refs=source_refs,
                entry_function_refs=[route, *baseline],
                consumer_refs=affinity_consumers,
                effect_refs=[effect_ref],
                question=(
                    f"Compare the caller-context handling of sibling route {functions[route]['canonical_name']} "
                    "with the mechanically observed identity-producing route(s). Trace any parser/authorization consumer "
                    f"that can govern effects in {functions[effect_ref]['canonical_name']}; do not assume the routes should match."
                ),
                basis=["producer_contract_sibling_route", "identity_producer_baseline", "sensitive_effect"],
                unit_by_ref=unit_by_ref,
            )
            atoms.append(atom)
            ledger.append({"family": atom["family"], "root": route, "effect": effect_ref, "status": "atomized", "atom_id": atom["atom_id"]})
    return atoms, ledger


def payload_atoms(
    ctx: Any,
    task: dict[str, Any],
    functions: dict[str, dict[str, Any]],
    unit_by_ref: dict[str, dict[str, Any]],
    config: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    kinds = set(config["effect_search"]["sensitive_kinds"])
    readers = task["observed_context"].get("payload_reader_function_refs", [])
    atoms = []
    ledger = []
    for reader in readers:
        if reader not in unit_by_ref:
            ledger.append({"family": "payload_boundary", "root": reader, "status": "source_not_selected"})
            continue
        distances = forward_distances(ctx, reader, int(config["effect_search"]["radius"]))
        effects = sorted(ref for ref in distances if ref in unit_by_ref and sensitive_effects(ctx, ref, kinds))
        if not effects:
            effects = [reader]
        permission_writers = {
            ref
            for ref, unit in unit_by_ref.items()
            if functions.get(ref, {}).get("contract") == functions[reader]["contract"]
            and "permission" in unit["source_text"].lower()
            and "=" in unit["source_text"]
        }
        for effect_ref in effects:
            atom = make_atom(
                sample_id=ctx.sample_id,
                snapshot_sha256=ctx.snapshot_sha256,
                task=task,
                family="payload_boundary",
                relation_key={"reader": reader, "effect": effect_ref},
                source_refs={reader, effect_ref, *permission_writers},
                entry_function_refs=[reader, *permission_writers],
                consumer_refs=[reader],
                effect_refs=[effect_ref],
                question=(
                    f"Compare the exact bounded bytes read for authorization in {functions[reader]['canonical_name']} "
                    f"with the exact bytes dispatched to effects in {functions[effect_ref]['canonical_name']}. "
                    "Identify any length, offset, selector or target binding that source establishes or leaves unresolved."
                ),
                basis=["authorization_payload_reader", "payload_dispatch", "bounded_bytes_comparison"],
                unit_by_ref=unit_by_ref,
            )
            atoms.append(atom)
            ledger.append({"family": atom["family"], "root": reader, "effect": effect_ref, "status": "atomized", "atom_id": atom["atom_id"]})
    return atoms, ledger


def stored_principal_records(task: dict[str, Any], config: dict[str, Any]) -> list[dict[str, str]]:
    terms = tuple(item.lower() for item in config["stored_principal"]["field_terms"])
    assignment = re.compile(r"\b(?P<root>[A-Za-z_]\w*)\.(?P<field>[A-Za-z_]\w*)\s*=\s*(?P<rhs>[^;]+);")
    records = []
    for unit in task["source_units"]:
        for match in assignment.finditer(unit["source_text"]):
            field = match.group("field")
            if not any(term in field.lower() for term in terms):
                continue
            records.append(
                {
                    "writer_ref": unit["function_ref"],
                    "root": match.group("root"),
                    "field": field,
                    "rhs": " ".join(match.group("rhs").split()),
                }
            )
    unique = {(item["writer_ref"], item["root"], item["field"], item["rhs"]): item for item in records}
    return [unique[key] for key in sorted(unique)]


def stored_principal_atoms(
    ctx: Any,
    task: dict[str, Any],
    functions: dict[str, dict[str, Any]],
    unit_by_ref: dict[str, dict[str, Any]],
    config: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    effect_pattern = re.compile(
        r"\b(?:" + "|".join(re.escape(item) for item in config["stored_principal"]["effect_terms"]) + r")[A-Za-z_0-9]*\s*\(",
        re.IGNORECASE,
    )
    subject_pattern = re.compile(
        "|".join(re.escape(item) for item in config["stored_principal"]["subject_terms"]),
        re.IGNORECASE,
    )
    atoms = []
    ledger = []
    for record in stored_principal_records(task, config):
        candidates = []
        for ref, unit in unit_by_ref.items():
            if ref == record["writer_ref"]:
                continue
            text = unit["source_text"]
            if record["root"] not in text or not effect_pattern.search(text) or not subject_pattern.search(text):
                continue
            candidates.append(ref)
        candidates = sorted(candidates, key=lambda ref: functions[ref]["canonical_name"])[
            : int(config["stored_principal"]["max_pairs_per_record"])
        ]
        if not candidates:
            ledger.append({"family": "stored_principal_effect", "record": record, "status": "no_effect_pair"})
            continue
        for effect_ref in candidates:
            entries = nearest_entries(ctx, task, effect_ref)
            anchors = {record["writer_ref"], effect_ref, *entries}
            helpers = helper_context(ctx, task, functions, anchors, config)
            atom = make_atom(
                sample_id=ctx.sample_id,
                snapshot_sha256=ctx.snapshot_sha256,
                task=task,
                family="stored_principal_effect",
                relation_key={**record, "effect": effect_ref},
                source_refs=anchors | helpers,
                entry_function_refs=entries,
                consumer_refs=[],
                effect_refs=[effect_ref],
                question=(
                    f"Compare the recorded principal field {record['root']}.{record['field']} written in "
                    f"{functions[record['writer_ref']]['canonical_name']} with the affected subject or beneficiary of "
                    f"effects in {functions[effect_ref]['canonical_name']}. Determine whether source binds them, "
                    "allows an intentional difference, or leaves project semantics unresolved."
                ),
                basis=["address_like_state_record", "shared_record_root", "subject_bearing_effect"],
                unit_by_ref=unit_by_ref,
            )
            atoms.append(atom)
            ledger.append({"family": atom["family"], "record": record, "effect": effect_ref, "status": "atomized", "atom_id": atom["atom_id"]})
    return atoms, ledger


def dedupe_atoms(atoms: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_key = {}
    for atom in atoms:
        key = (
            atom["family"],
            tuple(atom["entry_function_refs"]),
            tuple(atom["consumer_function_refs"]),
            tuple(atom["effect_function_refs"]),
            canonical_bytes(atom["relation_key"]),
        )
        by_key[key] = atom
    return sorted(by_key.values(), key=lambda item: (item["packet_family"], item["family"], item["atom_id"]))


def union_source_bytes(atom_group: list[dict[str, Any]], unit_by_ref: dict[str, dict[str, Any]]) -> int:
    refs = {ref for atom in atom_group for ref in atom["source_function_refs"]}
    return sum(len(unit_by_ref[ref]["source_text"].encode("utf-8")) for ref in refs)


def jaccard(left: set[str], right: set[str]) -> float:
    union = left | right
    return len(left & right) / len(union) if union else 1.0


def pack_atoms(
    ctx: Any,
    task: dict[str, Any],
    atoms: list[dict[str, Any]],
    unit_by_ref: dict[str, dict[str, Any]],
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    packet_config = config["packet"]
    packets: list[dict[str, Any]] = []
    ordered = sorted(atoms, key=lambda item: (-item["source_bytes"], item["atom_id"]))
    for atom in ordered:
        atom_refs = set(atom["source_function_refs"])
        options = []
        for index, packet in enumerate(packets):
            if packet["packet_family"] != atom["packet_family"]:
                continue
            if len(packet["atoms"]) >= int(packet_config["max_atoms"]):
                continue
            refs = set(packet["source_function_refs"])
            candidate_atoms = packet["atoms"] + [atom]
            candidate_bytes = union_source_bytes(candidate_atoms, unit_by_ref)
            if candidate_bytes <= int(packet_config["target_source_bytes"]):
                options.append((jaccard(refs, atom_refs), -candidate_bytes, index))
        if options:
            _, _, index = max(options)
            packet = packets[index]
            packet["atoms"].append(atom)
            packet["source_function_refs"] = sorted(set(packet["source_function_refs"]) | atom_refs)
            packet["source_bytes"] = union_source_bytes(packet["atoms"], unit_by_ref)
        else:
            packets.append(
                {
                    "packet_family": atom["packet_family"],
                    "atoms": [atom],
                    "source_function_refs": sorted(atom_refs),
                    "source_bytes": atom["source_bytes"],
                }
            )
    for packet in packets:
        packet["atom_ids"] = sorted(item["atom_id"] for item in packet["atoms"])
        packet["packet_id"] = stable_id(
            "packet31", ctx.snapshot_sha256, packet["packet_family"], packet["atom_ids"], packet["source_function_refs"]
        )
        packet["schema_version"] = "atomic-authorization-packet-v1"
        packet["sample_id"] = ctx.sample_id
        packet["opaque_project_id"] = task["opaque_project_id"]
        packet["estimated_source_tokens"] = math.ceil(packet["source_bytes"] / 4)
        packet["oversized"] = packet["source_bytes"] > int(packet_config["hard_source_bytes"])
    return sorted(packets, key=lambda item: (item["packet_family"], item["packet_id"]))


def render_packet(packet: dict[str, Any], unit_by_ref: dict[str, dict[str, Any]]) -> str:
    lines = [
        f"PACKET_ID: {packet['packet_id']}",
        "BEGIN ATOMIC AUTHORIZATION RELATION PACKET",
        f"Project {packet['opaque_project_id']} | family {packet['packet_family']}",
        "Review every relation atom independently. Solidity is ground truth; questions identify comparison scope but do not state policy or vulnerability.",
        "",
        "## Relation atoms",
    ]
    for atom in sorted(packet["atoms"], key=lambda item: item["atom_id"]):
        lines.extend(
            [
                f"### {atom['atom_id']} | {atom['family']}",
                f"Entries: {', '.join(atom['entry_refs']) if atom['entry_refs'] else 'none'}",
                f"Question: {atom['question']}",
                "Evidence handles: " + ", ".join(atom["source_unit_refs"]),
                "",
            ]
        )
    lines.append("## Verbatim Solidity source")
    lines.append("")
    for ref in packet["source_function_refs"]:
        unit = unit_by_ref[ref]
        lines.extend(
            [
                f"### {unit['source_unit_ref']} | {unit['canonical_name']} | {unit['virtual_path']}:{unit['source_ref'].get('line_start')}",
                "~~~~solidity",
                unit["source_text"],
                "~~~~",
                "",
            ]
        )
    lines.append("END ATOMIC AUTHORIZATION RELATION PACKET")
    return "\n".join(lines) + "\n"


def isolation_violations(text: str, config: dict[str, Any]) -> list[str]:
    lowered = text.lower()
    return [item for item in config["model_input_forbidden_fragments"] if item.lower() in lowered]


def build(config_path: Path = CONFIG) -> dict[str, Any]:
    config = load_config(config_path)
    closure_index = load_json(repo_path(config["upstream"]["closure_index"]["path"]))
    closure_config = closure30.load_config()
    contexts = {ctx.sample_id: ctx for ctx in closure30.load_contexts(closure_config)}
    rows = []
    all_violations = []
    for source_row in closure_index["tasks"]:
        sample_id = source_row["sample_id"]
        if sample_id not in config["development_samples"]:
            continue
        ctx = contexts[sample_id]
        task = load_json(repo_path(source_row["task"]["path"]))
        functions = closure30.unique_functions(ctx)
        unit_by_ref = {unit["function_ref"]: unit for unit in task["source_units"]}
        atoms = []
        ledger = []
        for producer in (consumer_atoms, route_atoms, payload_atoms, stored_principal_atoms):
            produced, produced_ledger = producer(ctx, task, functions, unit_by_ref, config)
            atoms.extend(produced)
            ledger.extend(produced_ledger)
        atoms = dedupe_atoms(atoms)
        project_dir = ATOMS / task["opaque_project_id"]
        for atom in atoms:
            write_json(project_dir / f"{atom['atom_id']}.json", atom)
        packets = pack_atoms(ctx, task, atoms, unit_by_ref, config)
        packet_dir = PACKETS / task["opaque_project_id"]
        input_dir = INPUTS / task["opaque_project_id"]
        packet_rows = []
        for packet in packets:
            serializable = {key: value for key, value in packet.items() if key != "atoms"}
            serializable["atoms"] = [
                {
                    "atom_id": atom["atom_id"],
                    "family": atom["family"],
                    "entry_refs": atom["entry_refs"],
                    "source_unit_refs": atom["source_unit_refs"],
                    "question": atom["question"],
                }
                for atom in packet["atoms"]
            ]
            packet_path = packet_dir / f"{packet['packet_id']}.json"
            write_json(packet_path, serializable)
            rendered = render_packet(packet, unit_by_ref)
            violations = isolation_violations(rendered, config)
            input_path = input_dir / f"{packet['packet_id']}.txt"
            input_path.parent.mkdir(parents=True, exist_ok=True)
            input_path.write_text(rendered, encoding="utf-8")
            all_violations.extend(
                {"sample_id": sample_id, "packet_id": packet["packet_id"], "fragment": item}
                for item in violations
            )
            packet_rows.append(
                {
                    "packet_id": packet["packet_id"],
                    "packet_family": packet["packet_family"],
                    "atom_ids": packet["atom_ids"],
                    "source_function_refs": packet["source_function_refs"],
                    "source_bytes": packet["source_bytes"],
                    "estimated_source_tokens": packet["estimated_source_tokens"],
                    "oversized": packet["oversized"],
                    "packet": {"path": rel(packet_path), "sha256": sha256_file(packet_path), "bytes": packet_path.stat().st_size},
                    "model_input": {"path": rel(input_path), "sha256": sha256_file(input_path), "bytes": input_path.stat().st_size},
                }
            )
        atom_families = defaultdict(int)
        for atom in atoms:
            atom_families[atom["family"]] += 1
        rows.append(
            {
                "sample_id": sample_id,
                "opaque_project_id": task["opaque_project_id"],
                "protocol": task["protocol"],
                "upstream_task_id": task["task_id"],
                "atoms": len(atoms),
                "atom_families": dict(sorted(atom_families.items())),
                "packets": len(packets),
                "packet_source_bytes_total": sum(item["source_bytes"] for item in packets),
                "model_input_bytes_total": sum(item["model_input"]["bytes"] for item in packet_rows),
                "estimated_source_tokens_total": sum(item["estimated_source_tokens"] for item in packet_rows),
                "oversized_packets": sum(item["oversized"] for item in packet_rows),
                "atom_index": [
                    {
                        "atom_id": atom["atom_id"],
                        "family": atom["family"],
                        "entry_refs": atom["entry_refs"],
                        "source_function_refs": atom["source_function_refs"],
                        "source_unit_refs": atom["source_unit_refs"],
                        "source_bytes": atom["source_bytes"],
                        "question": atom["question"],
                        "path": rel(project_dir / f"{atom['atom_id']}.json"),
                        "sha256": sha256_file(project_dir / f"{atom['atom_id']}.json"),
                    }
                    for atom in atoms
                ],
                "packet_index": packet_rows,
                "coverage_ledger": ledger,
            }
        )
    index = {
        "schema_version": "atomic-authorization-run-index-v1",
        "status": "materialized_zero_model",
        "bindings": {
            "config": {"path": rel(config_path), "sha256": sha256_file(config_path)},
            "closure_index": config["upstream"]["closure_index"],
            "dataset_manifest": config["dataset_manifest"],
        },
        "projects": sorted(rows, key=lambda item: item["sample_id"]),
        "totals": {
            "projects": len(rows),
            "atoms": sum(item["atoms"] for item in rows),
            "packets": sum(item["packets"] for item in rows),
            "packet_source_bytes": sum(item["packet_source_bytes_total"] for item in rows),
            "model_input_bytes": sum(item["model_input_bytes_total"] for item in rows),
            "estimated_source_tokens": sum(item["estimated_source_tokens_total"] for item in rows),
            "oversized_packets": sum(item["oversized_packets"] for item in rows),
        },
        "production_isolation": {"violation_count": len(all_violations), "violations": all_violations},
        "model_calls": 0,
    }
    write_json(EXP_DIR / "results/index-v1.json", index)
    return index


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=CONFIG)
    args = parser.parse_args()
    result = build(args.config)
    print(canonical_bytes(result).decode("utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
