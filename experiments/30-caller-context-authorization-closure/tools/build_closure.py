#!/usr/bin/env python3
"""Build source-first caller-context authorization closures."""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
from pathlib import Path
import re
from typing import Any

from common30 import (
    EXP_DIR,
    canonical_bytes,
    handoff26,
    load_json,
    rel,
    repo_path,
    sha256_bytes,
    sha256_file,
    source_text,
    stable_id,
    verify,
    virtual_path,
    write_json,
)


CONFIG = EXP_DIR / "config/closure-v1.json"
RESULTS = EXP_DIR / "results/closures-v1"
INPUTS = EXP_DIR / "inputs/source-only-v1"


def load_config(path: Path = CONFIG) -> dict[str, Any]:
    config = load_json(path)
    verify(config["dataset_manifest"]["path"], config["dataset_manifest"]["sha256"])
    static = config["static_handoff"]
    verify(static["config_path"], static["config_sha256"])
    verify(static["sample_registry_path"], static["sample_registry_sha256"])
    return config


def load_contexts(config: dict[str, Any]) -> list[Any]:
    handoff_config = handoff26.load_config(
        repo_path(config["static_handoff"]["config_path"])
    )
    registry = handoff26.load_registry(handoff_config)
    by_sample = {item["sample_id"]: item for item in registry["samples"]}
    contexts = []
    for sample_id in config["development_samples"]:
        if sample_id not in by_sample:
            raise KeyError(f"unknown sample: {sample_id}")
        contexts.append(handoff26.load_context(by_sample[sample_id], handoff_config))
    return contexts


def source_key(function: dict[str, Any]) -> tuple[Any, ...]:
    source_ref = function["source_ref"]
    return (
        source_ref["source_id"],
        int(source_ref["start"]),
        int(source_ref["length"]),
    )


def unique_functions(ctx: Any) -> dict[str, dict[str, Any]]:
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for function in ctx.functions.values():
        if function.get("source_ref") and function.get("implemented", True):
            grouped[source_key(function)].append(function)
    chosen: dict[str, dict[str, Any]] = {}
    for records in grouped.values():
        records.sort(
            key=lambda item: (
                item.get("target_scope") != "target",
                not item.get("external_entry", False),
                item["id"],
            )
        )
        function = records[0]
        chosen[function["id"]] = function
    return chosen


def compile_patterns(config: dict[str, Any]) -> dict[str, Any]:
    flags = re.IGNORECASE | re.DOTALL
    trailing = config["protocols"]["trailing_identity"]
    bounded = config["protocols"]["bounded_payload"]
    return {
        "trailing_identity_write": [re.compile(item, flags) for item in trailing["producer_patterns"]],
        "trailing_identity_read": [re.compile(item, flags) for item in trailing["parser_patterns"]],
        "bounded_payload_read": [re.compile(item, flags) for item in bounded["reader_patterns"]],
        "bounded_payload_dispatch": [re.compile(item, flags) for item in bounded["dispatch_patterns"]],
        **{
            key: re.compile(value, flags)
            for key, value in config["generic_patterns"].items()
        },
    }


def classify(
    ctx: Any,
    function: dict[str, Any],
    text: str,
    patterns: dict[str, Any],
) -> set[str]:
    tags: set[str] = set()
    for name in (
        "trailing_identity_write",
        "trailing_identity_read",
        "bounded_payload_read",
        "bounded_payload_dispatch",
    ):
        if any(pattern.search(text) for pattern in patterns[name]):
            tags.add(name)
    for name in (
        "effective_sender_use",
        "dynamic_dispatch",
        "bytes_surface",
        "authorization_check",
        "fallback",
    ):
        if patterns[name].search(text):
            tags.add(name)
    if function.get("external_entry"):
        tags.add("external_entry")
    effects = ctx.effects_by_function.get(function["id"], [])
    if effects:
        tags.add("concrete_effect")
    if "effective_sender_use" in tags and "authorization_check" in tags:
        tags.add("authorization_consumer")
    if function.get("function_kind") == "modifier" and "effective_sender_use" in tags:
        tags.add("authorization_consumer")
    return tags


def reverse_graph(ctx: Any) -> dict[str, set[str]]:
    reverse: dict[str, set[str]] = defaultdict(set)
    for source, targets in ctx.graph.adjacency.items():
        for target in targets:
            reverse[target].add(source)
    return reverse


def graph_distances(
    ctx: Any,
    seeds: set[str],
    allowed: set[str],
    radius: int,
) -> dict[str, int]:
    reverse = reverse_graph(ctx)
    distances = {seed: 0 for seed in seeds}
    queue = deque(sorted(seeds))
    while queue:
        current = queue.popleft()
        distance = distances[current]
        if distance >= radius:
            continue
        neighbors = set(ctx.graph.adjacency.get(current, set())) | reverse.get(current, set())
        for neighbor in sorted(neighbors & allowed):
            if neighbor not in distances:
                distances[neighbor] = distance + 1
                queue.append(neighbor)
    return distances


def entry_score(
    function: dict[str, Any],
    tags: set[str],
    distance: int | None,
    seed_contracts: set[str],
    ctx: Any,
) -> int:
    weights = {
        "trailing_identity_write": 30,
        "trailing_identity_read": 30,
        "bounded_payload_read": 30,
        "bounded_payload_dispatch": 24,
        "dynamic_dispatch": 14,
        "effective_sender_use": 10,
        "authorization_consumer": 10,
        "bytes_surface": 7,
        "fallback": 10,
        "concrete_effect": 4,
    }
    score = sum(weights.get(tag, 0) for tag in tags)
    if distance is not None:
        score += max(0, 18 - distance * 6)
    if function.get("contract") in seed_contracts and "bytes_surface" in tags:
        score += 12
    score += min(8, len(ctx.guards_by_function.get(function["id"], [])))
    score += min(8, len(ctx.effects_by_function.get(function["id"], [])))
    return score


def function_payload(
    ctx: Any,
    function: dict[str, Any],
    tags: set[str],
    roles: set[str],
) -> dict[str, Any]:
    source_ref = function["source_ref"]
    text = source_text(ctx, function)
    unit_id = stable_id(
        "source30",
        ctx.sample_id,
        source_ref["source_id"],
        source_ref["start"],
        source_ref["length"],
    )
    return {
        "source_unit_ref": unit_id,
        "function_ref": function["id"],
        "canonical_name": function["canonical_name"],
        "contract": function["contract"],
        "signature": function["signature"],
        "function_kind": function["function_kind"],
        "visibility": function.get("visibility"),
        "external_entry": bool(function.get("external_entry")),
        "tags": sorted(tags),
        "roles": sorted(roles),
        "virtual_path": virtual_path(ctx, source_ref),
        "source_ref": {
            key: source_ref.get(key)
            for key in ("source_id", "start", "length", "line_start", "line_end")
        },
        "source_sha256": ctx.project.source_records[source_ref["source_id"]]["sha256"],
        "text_sha256": sha256_bytes(text.encode("utf-8")),
        "source_text": text,
    }


def protocol_seeds(
    protocol: str,
    tags_by_ref: dict[str, set[str]],
) -> tuple[set[str], dict[str, set[str]]]:
    roles: dict[str, set[str]] = defaultdict(set)
    if protocol == "trailing_identity":
        for ref, tags in tags_by_ref.items():
            if "trailing_identity_write" in tags:
                roles[ref].add("identity_producer")
            if "trailing_identity_read" in tags:
                roles[ref].add("identity_parser")
            if "authorization_consumer" in tags:
                roles[ref].add("authorization_consumer")
            if "dynamic_dispatch" in tags:
                roles[ref].add("context_transport")
        seeds = {
            ref
            for ref, role_set in roles.items()
            if role_set & {"identity_producer", "identity_parser"}
        }
    elif protocol == "bounded_payload":
        for ref, tags in tags_by_ref.items():
            if "bounded_payload_read" in tags:
                roles[ref].add("authorization_payload_reader")
            if "bounded_payload_dispatch" in tags or "dynamic_dispatch" in tags:
                roles[ref].add("payload_dispatch")
        seeds = {
            ref
            for ref, role_set in roles.items()
            if "authorization_payload_reader" in role_set
        }
    else:  # pragma: no cover
        raise AssertionError(protocol)
    return seeds, roles


def build_task(
    ctx: Any,
    protocol: str,
    functions: dict[str, dict[str, Any]],
    texts: dict[str, str],
    tags_by_ref: dict[str, set[str]],
    config: dict[str, Any],
) -> dict[str, Any] | None:
    seeds, roles = protocol_seeds(protocol, tags_by_ref)
    if not seeds:
        return None
    if protocol == "trailing_identity":
        has_writer = any("identity_producer" in roles[ref] for ref in seeds)
        has_reader = any("identity_parser" in roles[ref] for ref in seeds)
        if not has_writer or not has_reader:
            return None
    limits = config["limits"]
    allowed = set(functions)
    distances = graph_distances(ctx, seeds, allowed, int(limits["graph_radius"]))
    seed_contracts = {functions[ref]["contract"] for ref in seeds}

    scored_entries = []
    for ref, function in functions.items():
        if not function.get("external_entry"):
            continue
        tags = tags_by_ref[ref]
        relevant = ref in distances or bool(
            tags
            & {
                "trailing_identity_write",
                "trailing_identity_read",
                "bounded_payload_read",
                "bounded_payload_dispatch",
                "dynamic_dispatch",
                "effective_sender_use",
                "fallback",
            }
        )
        if function["contract"] in seed_contracts and (
            "bytes_surface" in tags or "concrete_effect" in tags
        ):
            relevant = True
        if not relevant:
            continue
        score = entry_score(function, tags, distances.get(ref), seed_contracts, ctx)
        scored_entries.append((score, function["canonical_name"], ref))
    scored_entries.sort(key=lambda item: (-item[0], item[1], item[2]))
    selected_entries = [item[2] for item in scored_entries[: int(limits["max_entries_per_task"])] ]
    if not selected_entries:
        return None

    selected_refs: set[str] = set(seeds) | set(selected_entries) | set(distances)
    for ref in selected_entries:
        roles[ref].add("external_context_entry")
    for ref, distance in distances.items():
        if distance > 0:
            roles[ref].add("context_graph_neighbor")
    for ref in selected_refs:
        if "concrete_effect" in tags_by_ref[ref]:
            roles[ref].add("effect_bearing_function")

    priority = sorted(
        selected_refs,
        key=lambda ref: (
            0 if ref in seeds else 1 if ref in selected_entries else 2,
            distances.get(ref, 99),
            functions[ref]["canonical_name"],
            ref,
        ),
    )
    units: list[dict[str, Any]] = []
    seen_source: set[tuple[Any, ...]] = set()
    source_bytes = 0
    for ref in priority:
        function = functions[ref]
        key = source_key(function)
        if key in seen_source:
            continue
        text_bytes = len(texts[ref].encode("utf-8"))
        if len(units) >= int(limits["max_source_units"]):
            break
        if units and source_bytes + text_bytes > int(limits["max_source_bytes"]):
            continue
        units.append(function_payload(ctx, function, tags_by_ref[ref], roles[ref]))
        seen_source.add(key)
        source_bytes += text_bytes

    entry_rows = []
    for score, _, ref in scored_entries:
        if ref not in selected_entries:
            continue
        entry = ctx.entry_by_function.get(ref)
        if not entry:
            continue
        entry_rows.append(
            {
                "entry_ref": entry["entry_ref"],
                "function_ref": ref,
                "canonical_name": functions[ref]["canonical_name"],
                "mechanical_score": score,
                "observed_tags": sorted(tags_by_ref[ref]),
            }
        )
    entry_rows.sort(key=lambda item: (-item["mechanical_score"], item["canonical_name"]))
    if not entry_rows:
        return None

    producer_refs = sorted(ref for ref in seeds if "identity_producer" in roles[ref])
    parser_refs = sorted(ref for ref in seeds if "identity_parser" in roles[ref])
    reader_refs = sorted(ref for ref in seeds if "authorization_payload_reader" in roles[ref])
    task_id = stable_id(
        "task30",
        ctx.snapshot_sha256,
        protocol,
        [item["entry_ref"] for item in entry_rows],
        [item["source_unit_ref"] for item in units],
    )
    unresolved = []
    for ref in selected_refs:
        for item in ctx.unresolved_by_function.get(ref, []):
            unresolved.append(
                {
                    "function_ref": ref,
                    "kind": item.get("kind"),
                    "reason": item.get("reason"),
                    "required_evidence": item.get("required_evidence"),
                }
            )
    return {
        "schema_version": "caller-context-authorization-closure-v1",
        "task_id": task_id,
        "opaque_project_id": stable_id("project30", ctx.sample_id, ctx.snapshot_sha256),
        "protocol": protocol,
        "objective": (
            "Track address identity and authorization-bearing bytes from production through "
            "transport, parsing, checks and effects. Compare observed routes; do not assume policy."
        ),
        "entrypoints": entry_rows,
        "observed_context": {
            "producer_function_refs": producer_refs,
            "parser_function_refs": parser_refs,
            "payload_reader_function_refs": reader_refs,
            "dynamic_dispatch_function_refs": sorted(
                ref for ref in selected_refs if "dynamic_dispatch" in tags_by_ref[ref]
            ),
            "route_profiles": [
                {
                    "entry_ref": item["entry_ref"],
                    "function_ref": item["function_ref"],
                    "tags": item["observed_tags"],
                }
                for item in entry_rows
            ],
        },
        "source_units": units,
        "uncertainty": {
            "expected_authorization_inferred": False,
            "open_facts": sorted(
                {
                    item["kind"]
                    for item in unresolved
                    if item.get("kind")
                }
            ),
            "unresolved": unresolved,
        },
        "metrics": {
            "source_units": len(units),
            "source_bytes": source_bytes,
            "entrypoints": len(entry_rows),
            "seed_functions": len(seeds),
            "selected_functions_before_source_dedupe": len(selected_refs),
        },
    }


def render_task(task: dict[str, Any]) -> str:
    lines = [
        f"TASK_ID: {task['task_id']}",
        "ARM: source_only",
        "BEGIN CALLER-CONTEXT AUTHORIZATION TASK",
        f"# Caller-context task {task['task_id']}",
        f"Project {task['opaque_project_id']} | protocol {task['protocol']}",
        task["objective"],
        "Solidity is ground truth. Structural tags only navigate source and do not state policy.",
        "",
        "## Externally reachable context entries",
    ]
    for entry in task["entrypoints"]:
        lines.append(
            f"- {entry['entry_ref']} | {entry['canonical_name']} | "
            f"tags={','.join(entry['observed_tags']) or 'none'}"
        )
    observed = task["observed_context"]
    lines += [
        "",
        "## Mechanically observed context roles",
        f"- producers={','.join(observed['producer_function_refs']) or 'none'}",
        f"- parsers={','.join(observed['parser_function_refs']) or 'none'}",
        f"- payload_readers={','.join(observed['payload_reader_function_refs']) or 'none'}",
        f"- dynamic_dispatch={','.join(observed['dynamic_dispatch_function_refs']) or 'none'}",
        "",
        "## Verbatim Solidity source",
    ]
    for unit in task["source_units"]:
        ref = unit["source_ref"]
        lines += [
            "",
            (
                f"### {unit['source_unit_ref']} | {unit['canonical_name']} | "
                f"{unit['virtual_path']}:{ref.get('line_start')} | "
                f"roles={','.join(unit['roles']) or 'context'} | "
                f"tags={','.join(unit['tags']) or 'none'}"
            ),
            "~~~~solidity",
            unit["source_text"].rstrip(),
            "~~~~",
        ]
    if task["uncertainty"]["open_facts"]:
        lines += [
            "",
            "## Open static facts",
            f"- {','.join(task['uncertainty']['open_facts'])}",
        ]
    lines += ["END CALLER-CONTEXT AUTHORIZATION TASK", ""]
    return "\n".join(lines)


def isolation_violations(text: str, config: dict[str, Any]) -> list[str]:
    lowered = text.lower()
    return [
        fragment
        for fragment in config["production_forbidden_fragments"]
        if fragment.lower() in lowered
    ]


def build(config_path: Path = CONFIG) -> dict[str, Any]:
    config = load_config(config_path)
    patterns = compile_patterns(config)
    rows = []
    all_violations = []
    RESULTS.mkdir(parents=True, exist_ok=True)
    INPUTS.mkdir(parents=True, exist_ok=True)
    for ctx in load_contexts(config):
        functions = unique_functions(ctx)
        texts = {ref: source_text(ctx, function) for ref, function in functions.items()}
        tags_by_ref = {
            ref: classify(ctx, function, texts[ref], patterns)
            for ref, function in functions.items()
        }
        tasks = []
        for protocol in ("trailing_identity", "bounded_payload"):
            task = build_task(ctx, protocol, functions, texts, tags_by_ref, config)
            if task:
                tasks.append(task)
        tasks.sort(
            key=lambda item: (
                -len(item["observed_context"]["producer_function_refs"]),
                -len(item["observed_context"]["parser_function_refs"]),
                -len(item["observed_context"]["payload_reader_function_refs"]),
                -item["metrics"]["entrypoints"],
                item["task_id"],
            )
        )
        tasks = tasks[: int(config["limits"]["max_tasks_per_project"])]
        project_dir = RESULTS / stable_id("project30", ctx.sample_id, ctx.snapshot_sha256)
        project_dir.mkdir(parents=True, exist_ok=True)
        for task in tasks:
            task_path = project_dir / f"{task['task_id']}.json"
            write_json(task_path, task)
            rendered = render_task(task)
            violations = isolation_violations(rendered, config)
            input_path = INPUTS / f"{task['task_id']}.txt"
            input_path.write_text(rendered, encoding="utf-8")
            all_violations.extend(
                {"task_id": task["task_id"], "fragment": item}
                for item in violations
            )
            rows.append(
                {
                    "sample_id": ctx.sample_id,
                    "opaque_project_id": task["opaque_project_id"],
                    "protocol": task["protocol"],
                    "task_id": task["task_id"],
                    "task": {
                        "path": rel(task_path),
                        "sha256": sha256_file(task_path),
                        "bytes": task_path.stat().st_size,
                    },
                    "model_input": {
                        "path": rel(input_path),
                        "sha256": sha256_file(input_path),
                        "bytes": input_path.stat().st_size,
                    },
                    "entry_refs": [item["entry_ref"] for item in task["entrypoints"]],
                    "metrics": task["metrics"],
                }
            )
    index = {
        "schema_version": "caller-context-closure-index-v1",
        "status": "materialized",
        "bindings": {
            "config": {"path": rel(config_path), "sha256": sha256_file(config_path)},
            "static_handoff": config["static_handoff"],
            "dataset_manifest": config["dataset_manifest"],
        },
        "tasks": sorted(rows, key=lambda item: (item["sample_id"], item["protocol"])),
        "production_isolation": {
            "violation_count": len(all_violations),
            "violations": all_violations,
        },
        "model_calls": 0,
    }
    write_json(RESULTS / "index.json", index)
    return index


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=CONFIG)
    args = parser.parse_args()
    index = build(args.config)
    print(canonical_bytes(index).decode("utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
