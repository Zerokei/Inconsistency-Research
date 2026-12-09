#!/usr/bin/env python3
"""Build relation-domain atoms without Cartesian consumer/effect expansion."""

from __future__ import annotations

import argparse
from collections import defaultdict
import math
from pathlib import Path
import re
from typing import Any, Iterable

import build_atoms as v1
from common31 import EXP_DIR, canonical_bytes, closure30, load_json, rel, repo_path, sha256_file, stable_id, verify, write_json


CONFIG = EXP_DIR / "config/atomizer-v2.json"
ATOMS = EXP_DIR / "results/atoms-v2"
PACKETS = EXP_DIR / "results/packets-v2"
INPUTS = EXP_DIR / "inputs/packets-v2"


def load_config(path: Path = CONFIG) -> dict[str, Any]:
    config = load_json(path)
    verify(config["dataset_manifest"]["path"], config["dataset_manifest"]["sha256"])
    for binding in config["upstream"].values():
        verify(binding["path"], binding["sha256"])
    if config.get("model_calls") != 0:
        raise RuntimeError("experiment 31 is zero-model")
    return config


def domain_terms(function: dict[str, Any]) -> set[str]:
    """Small lexical namespace, used only to avoid cross-standard helper mixing."""
    value = f"{function.get('contract', '')} {function.get('canonical_name', '')}".lower()
    standards = set(re.findall(r"erc(?:20|721|1155|2771)", value))
    words = set(re.findall(r"[a-z]+", function.get("contract", "").lower()))
    stop = {"h", "i", "base", "upgradeable", "interface", "implementation", "proxy", "holograph"}
    return standards | {word for word in words - stop if len(word) >= 5}


def same_domain(left: dict[str, Any], right: dict[str, Any]) -> bool:
    left_terms = domain_terms(left)
    right_terms = domain_terms(right)
    return bool(left_terms & right_terms)


def create_atom(
    *,
    ctx: Any,
    task: dict[str, Any],
    family: str,
    relation_key: dict[str, Any],
    source_refs: Iterable[str],
    entries: Iterable[str],
    consumers: Iterable[str],
    effects: Iterable[str],
    question: str,
    basis: list[str],
    unit_by_ref: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    atom = v1.make_atom(
        sample_id=ctx.sample_id,
        snapshot_sha256=ctx.snapshot_sha256,
        task=task,
        family=family,
        relation_key=relation_key,
        source_refs=source_refs,
        entry_function_refs=entries,
        consumer_refs=consumers,
        effect_refs=effects,
        question=question,
        basis=basis,
        unit_by_ref=unit_by_ref,
    )
    atom["schema_version"] = "atomic-authorization-relation-v2"
    atom["atom_id"] = stable_id("atom31v2", ctx.snapshot_sha256, family, relation_key, atom["source_function_refs"])
    return atom


def grouped_consumer_atoms(
    ctx: Any,
    task: dict[str, Any],
    functions: dict[str, dict[str, Any]],
    unit_by_ref: dict[str, dict[str, Any]],
    config: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    kinds = set(config["effect_search"]["sensitive_kinds"])
    radius = int(config["effect_search"]["radius"])
    atoms: list[dict[str, Any]] = []
    ledger: list[dict[str, Any]] = []
    for consumer in task["observed_context"].get("reserved_consumer_endpoint_refs", []):
        distances = v1.forward_distances(ctx, consumer, radius)
        effects = sorted(ref for ref in distances if ref in unit_by_ref and v1.sensitive_effects(ctx, ref, kinds))
        if not effects:
            ledger.append({"family": "consumer_effect", "root": consumer, "status": "no_sensitive_effect"})
            continue
        paths = {ref for effect in effects for ref in v1.shortest_path(ctx, consumer, effect, radius)}
        anchors = {consumer, *effects}
        helpers = v1.helper_context(ctx, task, functions, anchors, config)
        names = ", ".join(functions[ref]["canonical_name"] for ref in effects)
        atom = create_atom(
            ctx=ctx,
            task=task,
            family="consumer_effect",
            relation_key={"consumer": consumer, "effect_domain": effects},
            source_refs=paths | anchors | helpers,
            entries=[consumer],
            consumers=[consumer],
            effects=effects,
            question=(
                f"Trace the effective principal consumed by {functions[consumer]['canonical_name']} through its bounded "
                f"forward slice to these concrete effect functions: {names}. Determine the caller, affected subject and "
                "beneficiary bindings visible in source; do not infer project policy."
            ),
            basis=["reserved_effective_sender_endpoint", "bounded_forward_effect_domain"],
            unit_by_ref=unit_by_ref,
        )
        atoms.append(atom)
        ledger.append({"family": atom["family"], "root": consumer, "effects": effects, "status": "atomized", "atom_id": atom["atom_id"]})
    return atoms, ledger


def ranked_domain_helpers(
    route: str,
    candidates: set[str],
    functions: dict[str, dict[str, Any]],
    limit: int,
) -> set[str]:
    compatible = [ref for ref in candidates if ref in functions and same_domain(functions[route], functions[ref])]
    compatible.sort(key=lambda ref: functions[ref]["canonical_name"])
    return set(compatible[:limit])


def grouped_route_atoms(
    ctx: Any,
    task: dict[str, Any],
    functions: dict[str, dict[str, Any]],
    unit_by_ref: dict[str, dict[str, Any]],
    config: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    producers = v1.role_refs(task, "identity_producer")
    parsers = v1.role_refs(task, "identity_parser")
    consumers = v1.role_refs(task, "authorization_consumer")
    limits = config["helper_limits"]
    atoms: list[dict[str, Any]] = []
    ledger: list[dict[str, Any]] = []
    for route in task["observed_context"].get("reserved_sibling_function_refs", []):
        if route not in unit_by_ref:
            ledger.append({"family": "route_consistency", "root": route, "status": "source_not_selected"})
            continue
        baseline = ranked_domain_helpers(route, producers, functions, int(limits["identity_producers"]))
        if not baseline:
            baseline = {
                ref for ref in producers
                if ref in functions and functions[ref].get("contract") == functions[route].get("contract")
            }
        route_parsers = ranked_domain_helpers(route, parsers, functions, int(limits["identity_parsers"]))
        route_consumers = ranked_domain_helpers(route, consumers, functions, int(limits["authorization_consumers"]))
        if not route_parsers:
            route_parsers = set(v1.ranked_helpers(ctx, functions, parsers, {route}, {route}, int(limits["identity_parsers"])))
        if not route_consumers:
            route_consumers = set(v1.ranked_helpers(ctx, functions, consumers, {route}, {route}, int(limits["authorization_consumers"])))
        if not baseline:
            baseline = set(v1.ranked_helpers(ctx, functions, producers, {route}, {route}, int(limits["identity_producers"])))
        source_refs = {route} | baseline | route_parsers | route_consumers
        atom = create_atom(
            ctx=ctx,
            task=task,
            family="route_consistency",
            relation_key={
                "route": route,
                "baseline_producers": sorted(baseline),
                "parsers": sorted(route_parsers),
                "authorization_consumers": sorted(route_consumers),
            },
            source_refs=source_refs,
            entries=[route, *baseline],
            consumers=route_consumers,
            effects=[route],
            question=(
                f"Compare caller-context production on the observed baseline route(s) with sibling route "
                f"{functions[route]['canonical_name']}. Follow the selected same-domain parser and authorization "
                "consumer, and determine whether their input bytes and caller identity remain equivalent; do not assume they should be."
            ),
            basis=["producer_contract_sibling_route", "normalized_contract_domain", "route_level_not_effect_cartesian"],
            unit_by_ref=unit_by_ref,
        )
        atoms.append(atom)
        ledger.append({"family": atom["family"], "root": route, "status": "atomized", "atom_id": atom["atom_id"]})
    return atoms, ledger


def storage_aliases(unit: dict[str, Any], config: dict[str, Any]) -> list[dict[str, Any]]:
    text = unit["source_text"]
    declared = set(re.findall(r"\b[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\s+storage\s+(?P<root>[A-Za-z_]\w*)\s*=", text))
    terms = tuple(item.lower() for item in config["stored_principal"]["field_terms"])
    assignment = re.compile(r"\b(?P<root>[A-Za-z_]\w*)\.(?P<field>[A-Za-z_]\w*)\s*(?<![=!<>])=(?!=)\s*(?P<rhs>[^;]+);")
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for match in assignment.finditer(text):
        root = match.group("root")
        field = match.group("field")
        if root not in declared or not any(term in field.lower() for term in terms):
            continue
        grouped[root].append({"field": field, "rhs": " ".join(match.group("rhs").split())})
    return [
        {"writer_ref": unit["function_ref"], "storage_alias": root, "records": records}
        for root, records in sorted(grouped.items())
    ]


def grouped_stored_principal_atoms(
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
    subject_pattern = re.compile("|".join(re.escape(item) for item in config["stored_principal"]["subject_terms"]), re.IGNORECASE)
    aliases = [alias for unit in task["source_units"] for alias in storage_aliases(unit, config)]
    atoms: list[dict[str, Any]] = []
    ledger: list[dict[str, Any]] = []
    for alias in aliases:
        writer = alias["writer_ref"]
        contract = functions[writer].get("contract")
        candidates = [
            ref for ref, unit in unit_by_ref.items()
            if ref != writer
            and functions.get(ref, {}).get("contract") == contract
            and alias["storage_alias"] in unit["source_text"]
            and re.search(rf"\bstorage\s+{re.escape(alias['storage_alias'])}\s*=", unit["source_text"])
            and effect_pattern.search(unit["source_text"])
            and subject_pattern.search(unit["source_text"])
        ]
        candidates.sort(key=lambda ref: functions[ref]["canonical_name"])
        candidates = candidates[: int(config["stored_principal"]["max_effect_functions_per_storage_alias"])]
        if not candidates:
            ledger.append({"family": "stored_principal_effect", "record": alias, "status": "no_effect_domain"})
            continue
        entries = sorted({entry for ref in candidates for entry in v1.nearest_entries(ctx, task, ref)})
        anchors = {writer, *candidates, *entries}
        helpers = v1.helper_context(ctx, task, functions, anchors, config)
        field_list = ", ".join(f"{alias['storage_alias']}.{record['field']}" for record in alias["records"])
        effect_list = ", ".join(functions[ref]["canonical_name"] for ref in candidates)
        atom = create_atom(
            ctx=ctx,
            task=task,
            family="stored_principal_effect",
            relation_key={**alias, "effect_domain": candidates},
            source_refs=anchors | helpers,
            entries=entries,
            consumers=[],
            effects=candidates,
            question=(
                f"Trace the persisted address-like field(s) {field_list}, written through a storage alias in "
                f"{functions[writer]['canonical_name']}, into the same-alias effect domain: {effect_list}. Compare the "
                "recorded authority/beneficiary with each affected subject; do not infer project policy."
            ),
            basis=["function_local_storage_alias", "address_like_field_write", "same_contract_same_alias_effect_domain"],
            unit_by_ref=unit_by_ref,
        )
        atoms.append(atom)
        ledger.append({"family": atom["family"], "record": alias, "effects": candidates, "status": "atomized", "atom_id": atom["atom_id"]})
    return atoms, ledger


def payload_atoms(ctx: Any, task: dict[str, Any], functions: dict[str, dict[str, Any]], unit_by_ref: dict[str, dict[str, Any]], config: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    atoms, ledger = v1.payload_atoms(ctx, task, functions, unit_by_ref, config)
    for atom in atoms:
        atom["schema_version"] = "atomic-authorization-relation-v2"
        atom["atom_id"] = stable_id("atom31v2", ctx.snapshot_sha256, atom["family"], atom["relation_key"], atom["source_function_refs"])
    return atoms, ledger


def packetize(ctx: Any, task: dict[str, Any], atoms: list[dict[str, Any]], unit_by_ref: dict[str, dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    packets = v1.pack_atoms(ctx, task, atoms, unit_by_ref, config)
    for packet in packets:
        packet["schema_version"] = "atomic-authorization-packet-v2"
        packet["packet_id"] = stable_id("packet31v2", ctx.snapshot_sha256, packet["packet_family"], packet["atom_ids"], packet["source_function_refs"])
    return packets


def build(config_path: Path = CONFIG) -> dict[str, Any]:
    config = load_config(config_path)
    closure_index = load_json(repo_path(config["upstream"]["closure_index"]["path"]))
    closure_config = closure30.load_config()
    contexts = {ctx.sample_id: ctx for ctx in closure30.load_contexts(closure_config)}
    rows: list[dict[str, Any]] = []
    all_violations: list[dict[str, str]] = []
    producers = (grouped_consumer_atoms, grouped_route_atoms, payload_atoms, grouped_stored_principal_atoms)
    for source_row in closure_index["tasks"]:
        sample_id = source_row["sample_id"]
        if sample_id not in config["development_samples"]:
            continue
        ctx = contexts[sample_id]
        task = load_json(repo_path(source_row["task"]["path"]))
        functions = closure30.unique_functions(ctx)
        unit_by_ref = {unit["function_ref"]: unit for unit in task["source_units"]}
        atoms: list[dict[str, Any]] = []
        ledger: list[dict[str, Any]] = []
        for producer in producers:
            produced, produced_ledger = producer(ctx, task, functions, unit_by_ref, config)
            atoms.extend(produced)
            ledger.extend(produced_ledger)
        atoms = v1.dedupe_atoms(atoms)
        project_atom_dir = ATOMS / task["opaque_project_id"]
        for atom in atoms:
            write_json(project_atom_dir / f"{atom['atom_id']}.json", atom)
        packets = packetize(ctx, task, atoms, unit_by_ref, config)
        packet_rows: list[dict[str, Any]] = []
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
            packet_path = PACKETS / task["opaque_project_id"] / f"{packet['packet_id']}.json"
            write_json(packet_path, serializable)
            rendered = v1.render_packet(packet, unit_by_ref).replace(
                "Solidity is ground truth;",
                "Solidity source is the primary evidence;",
            )
            violations = v1.isolation_violations(rendered, config)
            input_path = INPUTS / task["opaque_project_id"] / f"{packet['packet_id']}.txt"
            input_path.parent.mkdir(parents=True, exist_ok=True)
            input_path.write_text(rendered, encoding="utf-8")
            all_violations.extend({"sample_id": sample_id, "packet_id": packet["packet_id"], "fragment": item} for item in violations)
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
        families: dict[str, int] = defaultdict(int)
        for atom in atoms:
            families[atom["family"]] += 1
        rows.append(
            {
                "sample_id": sample_id,
                "opaque_project_id": task["opaque_project_id"],
                "protocol": task["protocol"],
                "upstream_task_id": task["task_id"],
                "atoms": len(atoms),
                "atom_families": dict(sorted(families.items())),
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
                        "path": rel(project_atom_dir / f"{atom['atom_id']}.json"),
                        "sha256": sha256_file(project_atom_dir / f"{atom['atom_id']}.json"),
                    }
                    for atom in atoms
                ],
                "packet_index": packet_rows,
                "coverage_ledger": ledger,
            }
        )
    index = {
        "schema_version": "atomic-authorization-run-index-v2",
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
    write_json(EXP_DIR / "results/index-v2.json", index)
    return index


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=CONFIG)
    args = parser.parse_args()
    result = build(args.config)
    summary = {
        "schema_version": result["schema_version"],
        "projects": [
            {
                "sample_id": row["sample_id"],
                "atoms": row["atoms"],
                "atom_families": row["atom_families"],
                "packets": row["packets"],
                "estimated_source_tokens_total": row["estimated_source_tokens_total"],
            }
            for row in result["projects"]
        ],
        "totals": result["totals"],
    }
    print(canonical_bytes(summary).decode("utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
