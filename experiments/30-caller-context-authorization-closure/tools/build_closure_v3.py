#!/usr/bin/env python3
"""V3 global sibling competition and reachable-effect sender endpoints."""

from __future__ import annotations

import argparse
from collections import deque
from pathlib import Path
from typing import Any

import build_closure as v1
import build_closure_v2 as v2
from common30 import (
    EXP_DIR,
    canonical_bytes,
    load_json,
    rel,
    sha256_file,
    source_text,
    stable_id,
    verify,
    write_json,
)


CONFIG = EXP_DIR / "config/closure-v3.json"
RESULTS = EXP_DIR / "results/closures-v3"
INPUTS = EXP_DIR / "inputs/source-only-v3"


def load_config(path: Path = CONFIG) -> tuple[dict[str, Any], dict[str, Any]]:
    config = load_json(path)
    base_path = verify(config["base_config"]["path"], config["base_config"]["sha256"])
    verify(config["parent_config"]["path"], config["parent_config"]["sha256"])
    return config, v1.load_config(base_path)


def forward_reachable(ctx: Any, root: str, radius: int) -> set[str]:
    seen = {root}
    queue = deque([(root, 0)])
    while queue:
        ref, distance = queue.popleft()
        if distance >= radius:
            continue
        for target in sorted(ctx.graph.adjacency.get(ref, set())):
            if target not in seen:
                seen.add(target)
                queue.append((target, distance + 1))
    return seen


def concrete_effect_count(ctx: Any, refs: set[str]) -> int:
    return sum(len(ctx.effects_by_function.get(ref, [])) for ref in refs)


def sibling_score(ctx: Any, function: dict[str, Any], tags: set[str]) -> int:
    ref = function["id"]
    return (
        (20 if "bytes_surface" in tags else 0)
        + (14 if "dynamic_dispatch" in tags else 0)
        + (12 if "concrete_effect" in tags else 0)
        + min(30, 2 * len(ctx.graph.adjacency.get(ref, set())))
        + min(24, 3 * len(ctx.effects_by_function.get(ref, [])))
        + min(20, 2 * len(ctx.guards_by_function.get(ref, [])))
    )


def consumer_score(
    ctx: Any,
    function: dict[str, Any],
    tags: set[str],
    reachable_effects: int,
) -> int:
    return (
        30
        + (18 if "authorization_consumer" in tags else 0)
        + (16 if "concrete_effect" in tags else 0)
        + min(32, reachable_effects * 4)
        + min(24, 2 * len(ctx.graph.adjacency.get(function["id"], set())))
        + min(18, 2 * len(ctx.guards_by_function.get(function["id"], [])))
    )


def expand_task(
    ctx: Any,
    task: dict[str, Any],
    functions: dict[str, dict[str, Any]],
    texts: dict[str, str],
    tags_by_ref: dict[str, set[str]],
    config: dict[str, Any],
) -> dict[str, Any]:
    expansion = config["generic_expansion"]
    limits = config["limits"]
    producer_refs = set(task["observed_context"]["producer_function_refs"])
    producer_contracts = {
        functions[ref]["contract"] for ref in producer_refs if ref in functions
    }

    siblings = []
    for ref, function in functions.items():
        tags = tags_by_ref[ref]
        if (
            function.get("external_entry")
            and function["contract"] in producer_contracts
            and ref not in producer_refs
            and tags & {"bytes_surface", "dynamic_dispatch", "concrete_effect"}
        ):
            siblings.append((sibling_score(ctx, function, tags), function["canonical_name"], ref))
    siblings.sort(key=lambda item: (-item[0], item[1], item[2]))
    sibling_refs = {
        item[2]
        for item in siblings[
            : int(expansion["global_producer_contract_sibling_routes"])
        ]
    }

    consumers = []
    effect_radius = int(expansion["effect_reachability_radius"])
    for ref, function in functions.items():
        tags = tags_by_ref[ref]
        if not function.get("external_entry") or "effective_sender_use" not in tags:
            continue
        reachable = forward_reachable(ctx, ref, effect_radius)
        effects = concrete_effect_count(ctx, reachable)
        if effects == 0 and "authorization_consumer" not in tags:
            continue
        consumers.append(
            (consumer_score(ctx, function, tags, effects), function["canonical_name"], ref)
        )
    consumers.sort(key=lambda item: (-item[0], item[1], item[2]))
    consumer_refs = {
        item[2]
        for item in consumers[
            : int(expansion["effective_sender_reachable_effect_endpoints"])
        ]
    }

    existing = {item["function_ref"]: item for item in task["entrypoints"]}
    for ref in sibling_refs | consumer_refs:
        entry = ctx.entry_by_function.get(ref)
        if not entry:
            continue
        reason = (
            "producer_contract_sibling_route"
            if ref in sibling_refs
            else "effective_sender_reachable_effect_endpoint"
        )
        score = (
            300 + sibling_score(ctx, functions[ref], tags_by_ref[ref])
            if ref in sibling_refs
            else 250
            + consumer_score(
                ctx,
                functions[ref],
                tags_by_ref[ref],
                concrete_effect_count(ctx, forward_reachable(ctx, ref, effect_radius)),
            )
        )
        current = existing.get(ref)
        row = {
            "entry_ref": entry["entry_ref"],
            "function_ref": ref,
            "canonical_name": functions[ref]["canonical_name"],
            "mechanical_score": max(score, current["mechanical_score"] if current else 0),
            "observed_tags": sorted(tags_by_ref[ref]),
            "reserved_reason": reason,
        }
        existing[ref] = row
    entries = sorted(
        existing.values(),
        key=lambda item: (-item["mechanical_score"], item["canonical_name"], item["function_ref"]),
    )[: int(limits["max_entries_per_task"])]
    task["entrypoints"] = entries
    retained = {item["function_ref"] for item in entries}
    source_roots = (sibling_refs | consumer_refs) & retained
    source_refs = v2.undirected_neighbors(
        ctx, source_roots, int(expansion["reserved_neighbor_radius"])
    )
    ordered = sorted(
        source_refs,
        key=lambda ref: (
            0 if ref in source_roots else 1,
            functions.get(ref, {}).get("canonical_name", ""),
            ref,
        ),
    )
    existing_source = {v2.source_identity(item) for item in task["source_units"]}
    current_bytes = sum(
        len(item["source_text"].encode("utf-8")) for item in task["source_units"]
    )
    for ref in ordered:
        if ref not in functions:
            continue
        identity = v1.source_key(functions[ref])
        if identity in existing_source:
            continue
        roles = {"reserved_context_neighbor"}
        if ref in sibling_refs:
            roles.add("producer_contract_sibling_route")
        if ref in consumer_refs:
            roles.add("effective_sender_reachable_effect_endpoint")
        byte_count = len(texts[ref].encode("utf-8"))
        if len(task["source_units"]) >= int(limits["max_source_units"]):
            break
        if current_bytes + byte_count > int(limits["max_source_bytes"]):
            continue
        task["source_units"].append(
            v1.function_payload(ctx, functions[ref], tags_by_ref[ref], roles)
        )
        existing_source.add(identity)
        current_bytes += byte_count

    task["observed_context"]["reserved_sibling_function_refs"] = sorted(sibling_refs)
    task["observed_context"]["reserved_consumer_endpoint_refs"] = sorted(consumer_refs)
    task["observed_context"]["route_profiles"] = [
        {
            "entry_ref": item["entry_ref"],
            "function_ref": item["function_ref"],
            "tags": item["observed_tags"],
            **(
                {"reserved_reason": item["reserved_reason"]}
                if item.get("reserved_reason")
                else {}
            ),
        }
        for item in entries
    ]
    task["metrics"].update(
        {
            "source_units": len(task["source_units"]),
            "source_bytes": current_bytes,
            "entrypoints": len(entries),
            "reserved_sibling_routes": len(sibling_refs),
            "reserved_consumer_endpoints": len(consumer_refs),
        }
    )
    task["schema_version"] = "caller-context-authorization-closure-v3"
    task["task_id"] = stable_id(
        "task30v3",
        ctx.snapshot_sha256,
        task["protocol"],
        [item["entry_ref"] for item in entries],
        [item["source_unit_ref"] for item in task["source_units"]],
    )
    return task


def build(config_path: Path = CONFIG) -> dict[str, Any]:
    config, base = load_config(config_path)
    patterns = v1.compile_patterns(base)
    rows = []
    violations = []
    RESULTS.mkdir(parents=True, exist_ok=True)
    INPUTS.mkdir(parents=True, exist_ok=True)
    for ctx in v1.load_contexts(base):
        functions = v1.unique_functions(ctx)
        texts = {ref: source_text(ctx, function) for ref, function in functions.items()}
        tags_by_ref = {
            ref: v1.classify(ctx, function, texts[ref], patterns)
            for ref, function in functions.items()
        }
        tasks = []
        for protocol in ("trailing_identity", "bounded_payload"):
            task = v1.build_task(ctx, protocol, functions, texts, tags_by_ref, base)
            if task:
                tasks.append(expand_task(ctx, task, functions, texts, tags_by_ref, config))
        tasks.sort(
            key=lambda item: (
                -len(item["observed_context"]["producer_function_refs"]),
                -len(item["observed_context"]["parser_function_refs"]),
                -len(item["observed_context"]["payload_reader_function_refs"]),
                item["task_id"],
            )
        )
        tasks = tasks[: int(base["limits"]["max_tasks_per_project"])]
        project_dir = RESULTS / stable_id("project30", ctx.sample_id, ctx.snapshot_sha256)
        project_dir.mkdir(parents=True, exist_ok=True)
        for task in tasks:
            task_path = project_dir / f"{task['task_id']}.json"
            write_json(task_path, task)
            rendered = v1.render_task(task)
            task_violations = v1.isolation_violations(rendered, base)
            input_path = INPUTS / f"{task['task_id']}.txt"
            input_path.write_text(rendered, encoding="utf-8")
            violations.extend(
                {"task_id": task["task_id"], "fragment": item}
                for item in task_violations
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
        "schema_version": "caller-context-closure-index-v3",
        "status": "materialized",
        "bindings": {
            "config": {"path": rel(config_path), "sha256": sha256_file(config_path)},
            "base_config": config["base_config"],
            "parent_config": config["parent_config"],
            "static_handoff": base["static_handoff"],
            "dataset_manifest": base["dataset_manifest"],
        },
        "tasks": sorted(rows, key=lambda item: (item["sample_id"], item["protocol"])),
        "production_isolation": {
            "violation_count": len(violations),
            "violations": violations,
        },
        "model_calls": 0,
    }
    write_json(RESULTS / "index.json", index)
    return index


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=CONFIG)
    args = parser.parse_args()
    print(canonical_bytes(build(args.config)).decode("utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
