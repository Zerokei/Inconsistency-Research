#!/usr/bin/env python3
"""General v2 expansion for caller-context sibling routes and effect endpoints."""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

import build_closure as v1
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


CONFIG = EXP_DIR / "config/closure-v2.json"
RESULTS = EXP_DIR / "results/closures-v2"
INPUTS = EXP_DIR / "inputs/source-only-v2"


def load_config(path: Path = CONFIG) -> tuple[dict[str, Any], dict[str, Any]]:
    config = load_json(path)
    base_path = verify(config["base_config"]["path"], config["base_config"]["sha256"])
    base = v1.load_config(base_path)
    return config, base


def undirected_neighbors(ctx: Any, roots: set[str], radius: int) -> set[str]:
    reverse = v1.reverse_graph(ctx)
    seen = set(roots)
    queue = deque((ref, 0) for ref in sorted(roots))
    while queue:
        ref, distance = queue.popleft()
        if distance >= radius:
            continue
        neighbors = set(ctx.graph.adjacency.get(ref, set())) | reverse.get(ref, set())
        for neighbor in sorted(neighbors):
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append((neighbor, distance + 1))
    return seen


def source_identity(unit: dict[str, Any]) -> tuple[Any, ...]:
    ref = unit["source_ref"]
    return ref["source_id"], int(ref["start"]), int(ref["length"])


def sibling_score(ctx: Any, function: dict[str, Any], tags: set[str]) -> int:
    counts = function.get("summary_counts", {})
    return (
        (12 if "bytes_surface" in tags else 0)
        + (10 if "dynamic_dispatch" in tags else 0)
        + (8 if "concrete_effect" in tags else 0)
        + min(15, int(counts.get("call_edges", 0)))
        + min(12, int(counts.get("guards", 0)))
        + min(12, int(counts.get("effects", 0)))
    )


def consumer_score(ctx: Any, function: dict[str, Any], tags: set[str]) -> int:
    counts = function.get("summary_counts", {})
    return (
        (18 if "effective_sender_use" in tags else 0)
        + (12 if "authorization_consumer" in tags else 0)
        + (10 if "concrete_effect" in tags else 0)
        + min(12, int(counts.get("call_edges", 0)))
        + min(10, int(counts.get("effects", 0)))
        + min(10, int(counts.get("guards", 0)))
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
    parser_refs = set(task["observed_context"]["parser_function_refs"])
    producer_contracts = {
        functions[ref]["contract"] for ref in producer_refs if ref in functions
    }

    sibling_candidates: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
    for ref, function in functions.items():
        if (
            function.get("external_entry")
            and function["contract"] in producer_contracts
            and ref not in producer_refs
            and tags_by_ref[ref]
            & {"bytes_surface", "dynamic_dispatch", "concrete_effect"}
        ):
            sibling_candidates[function["contract"]].append(
                (sibling_score(ctx, function, tags_by_ref[ref]), function["canonical_name"], ref)
            )
    sibling_refs: set[str] = set()
    for rows in sibling_candidates.values():
        rows.sort(key=lambda item: (-item[0], item[1], item[2]))
        sibling_refs.update(
            item[2]
            for item in rows[: int(expansion["producer_contract_sibling_routes"])]
        )

    parser_neighborhood = undirected_neighbors(ctx, parser_refs, 2)
    consumer_candidates = []
    for ref in parser_neighborhood:
        if ref not in functions:
            continue
        function = functions[ref]
        tags = tags_by_ref[ref]
        if (
            function.get("external_entry")
            and "effective_sender_use" in tags
            and ("concrete_effect" in tags or "authorization_consumer" in tags)
        ):
            consumer_candidates.append(
                (consumer_score(ctx, function, tags), function["canonical_name"], ref)
            )
    consumer_candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
    consumer_refs = {
        item[2]
        for item in consumer_candidates[
            : int(expansion["effective_sender_effect_endpoints"])
        ]
    }

    existing_entry_refs = {item["function_ref"] for item in task["entrypoints"]}
    reserve_refs = sibling_refs | consumer_refs
    additions = []
    for ref in reserve_refs - existing_entry_refs:
        entry = ctx.entry_by_function.get(ref)
        if not entry:
            continue
        role_bonus = 200 if ref in sibling_refs else 160
        score = role_bonus + (
            sibling_score(ctx, functions[ref], tags_by_ref[ref])
            if ref in sibling_refs
            else consumer_score(ctx, functions[ref], tags_by_ref[ref])
        )
        additions.append(
            {
                "entry_ref": entry["entry_ref"],
                "function_ref": ref,
                "canonical_name": functions[ref]["canonical_name"],
                "mechanical_score": score,
                "observed_tags": sorted(tags_by_ref[ref]),
                "reserved_reason": (
                    "producer_contract_sibling_route"
                    if ref in sibling_refs
                    else "effective_sender_effect_endpoint"
                ),
            }
        )
    combined_entries = task["entrypoints"] + additions
    combined_entries.sort(
        key=lambda item: (-item["mechanical_score"], item["canonical_name"], item["function_ref"])
    )
    task["entrypoints"] = combined_entries[: int(limits["max_entries_per_task"])]
    retained_entry_function_refs = {item["function_ref"] for item in task["entrypoints"]}

    source_roots = reserve_refs & retained_entry_function_refs
    source_refs = undirected_neighbors(
        ctx, source_roots, int(expansion["reserved_neighbor_radius"])
    )
    ordered_source_refs = sorted(
        source_refs,
        key=lambda ref: (
            0 if ref in source_roots else 1,
            functions.get(ref, {}).get("canonical_name", ""),
            ref,
        ),
    )
    existing_source = {source_identity(item) for item in task["source_units"]}
    current_bytes = sum(
        len(item["source_text"].encode("utf-8")) for item in task["source_units"]
    )
    for ref in ordered_source_refs:
        if ref not in functions:
            continue
        function = functions[ref]
        identity = v1.source_key(function)
        if identity in existing_source:
            continue
        roles = {"reserved_context_neighbor"}
        if ref in sibling_refs:
            roles.add("producer_contract_sibling_route")
        if ref in consumer_refs:
            roles.add("effective_sender_effect_endpoint")
        text_bytes = len(texts[ref].encode("utf-8"))
        if len(task["source_units"]) >= int(limits["max_source_units"]):
            break
        if current_bytes + text_bytes > int(limits["max_source_bytes"]):
            continue
        task["source_units"].append(
            v1.function_payload(ctx, function, tags_by_ref[ref], roles)
        )
        existing_source.add(identity)
        current_bytes += text_bytes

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
        for item in task["entrypoints"]
    ]
    task["metrics"].update(
        {
            "source_units": len(task["source_units"]),
            "source_bytes": current_bytes,
            "entrypoints": len(task["entrypoints"]),
            "reserved_sibling_routes": len(sibling_refs),
            "reserved_consumer_endpoints": len(consumer_refs),
        }
    )
    task["schema_version"] = "caller-context-authorization-closure-v2"
    task["task_id"] = stable_id(
        "task30v2",
        ctx.snapshot_sha256,
        task["protocol"],
        [item["entry_ref"] for item in task["entrypoints"]],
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
        "schema_version": "caller-context-closure-index-v2",
        "status": "materialized",
        "bindings": {
            "config": {"path": rel(config_path), "sha256": sha256_file(config_path)},
            "base_config": config["base_config"],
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
