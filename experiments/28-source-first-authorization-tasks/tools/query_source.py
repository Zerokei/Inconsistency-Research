#!/usr/bin/env python3
"""Deterministic on-demand source interface for experiment 28."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
from typing import Any

from planner import explain_guard, load_config, load_runtimes, source_text, virtual_path
from utils28 import EXP_DIR, canonical_bytes


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-id", required=True)
    parser.add_argument(
        "--operation",
        required=True,
        choices=[
            "get_function_source",
            "get_callers",
            "get_callees",
            "get_modifier_bodies",
            "get_state_writers",
            "trace_to_effect",
            "explain_guard",
            "get_source_range",
        ],
    )
    parser.add_argument("--function-ref")
    parser.add_argument("--entry-ref")
    parser.add_argument("--variable-ref")
    parser.add_argument("--effect-ref")
    parser.add_argument("--guard-ref")
    parser.add_argument("--source-id")
    parser.add_argument("--start", type=int)
    parser.add_argument("--length", type=int)
    parser.add_argument(
        "--config", type=Path, default=EXP_DIR / "config/task-planner-v10.json"
    )
    return parser.parse_args()


def function_source(ctx: Any, function_ref: str) -> dict[str, Any]:
    function = ctx.functions[function_ref]
    source_ref = function["source_ref"]
    return {
        "function_ref": function_ref,
        "canonical_name": function["canonical_name"],
        "contract": function["contract"],
        "signature": function["signature"],
        "function_kind": function["function_kind"],
        "virtual_path": virtual_path(ctx, source_ref),
        "source_ref": {
            key: source_ref.get(key)
            for key in ("source_id", "start", "length", "line_start", "line_end")
        },
        "source_text": source_text(ctx, source_ref),
    }


def require(value: str | None, name: str) -> str:
    if not value:
        raise ValueError(f"{name} is required for this operation")
    return value


def execute(runtime: Any, args: argparse.Namespace) -> dict[str, Any]:
    ctx = runtime.ctx
    operation = args.operation
    result: Any
    if operation == "get_function_source":
        result = function_source(ctx, require(args.function_ref, "function_ref"))
    elif operation in {"get_callers", "get_callees"}:
        roots: set[str] = set()
        if args.function_ref:
            roots.add(args.function_ref)
        if args.entry_ref:
            roots.update(ctx.entry_by_ref[args.entry_ref]["function_refs"])
        if not roots:
            raise ValueError("function_ref or entry_ref is required")
        unknown = sorted(roots - set(ctx.functions))
        if unknown:
            raise KeyError(f"unknown functions: {unknown}")
        if operation == "get_callees":
            refs = sorted(
                {
                    ref
                    for root in roots
                    for ref in ctx.graph.adjacency.get(root, set())
                }
            )
        else:
            reverse: dict[str, set[str]] = defaultdict(set)
            for source, targets in ctx.graph.adjacency.items():
                for target in targets:
                    reverse[target].add(source)
            refs = sorted({ref for root in roots for ref in reverse.get(root, set())})
        result = {
            "root_function_refs": sorted(roots),
            "related_functions": [function_source(ctx, ref) for ref in refs],
        }
    elif operation == "get_modifier_bodies":
        roots: set[str] = set()
        if args.entry_ref:
            roots.update(ctx.entry_by_ref[args.entry_ref]["function_refs"])
        if args.function_ref:
            roots.add(args.function_ref)
        if not roots:
            raise ValueError("entry_ref or function_ref is required")
        modifiers = []
        for root in sorted(roots):
            for modifier in ctx.functions[root].get("modifiers", []):
                target = modifier.get("function_ref")
                modifiers.append(
                    {
                        "invoking_function_ref": root,
                        "modifier_name": modifier.get("name"),
                        "argument_expressions": modifier.get("argument_expressions", []),
                        "body": function_source(ctx, target) if target else None,
                    }
                )
        result = {"root_function_refs": sorted(roots), "modifiers": modifiers}
    elif operation == "get_state_writers":
        variable_ref = require(args.variable_ref, "variable_ref")
        relation = ctx.state_by_variable.get(variable_ref)
        if not relation:
            result = {"variable_ref": variable_ref, "writers": [], "readers": []}
        else:
            result = {
                "variable_ref": variable_ref,
                "writers": [
                    function_source(ctx, ref)
                    for ref in relation.get("writer_function_refs", [])
                    if ref in ctx.functions
                ],
                "readers": [
                    {
                        "function_ref": ref,
                        "canonical_name": ctx.functions[ref]["canonical_name"],
                    }
                    for ref in relation.get("reader_function_refs", [])
                    if ref in ctx.functions
                ],
            }
    elif operation == "trace_to_effect":
        entry_ref = require(args.entry_ref, "entry_ref")
        effect_ref = require(args.effect_ref, "effect_ref")
        handoff = __import__("handoff").trace_to_target(
            ctx, entry_ref, effect_ref=effect_ref, include_comparisons=True
        )
        refs = [frame["function_ref"] for frame in handoff["execution"]["frames"]]
        result = {
            "entry_ref": entry_ref,
            "effect_ref": effect_ref,
            "ordered_source_frames": [function_source(ctx, ref) for ref in refs],
            "edge_groups": handoff["execution"]["edges"],
            "actual_authorization_facts": handoff["actual_authorization_facts"],
            "comparison_neighbors": handoff["comparison_neighbors"],
            "unresolved": handoff["unresolved"],
        }
    elif operation == "explain_guard":
        guard_ref = require(args.guard_ref, "guard_ref")
        guard = next(item for item in ctx.project.guards if item["id"] == guard_ref)
        result = explain_guard(ctx, guard)
        result["enclosing_function"] = function_source(ctx, guard["function_ref"])
    elif operation == "get_source_range":
        source_id = require(args.source_id, "source_id")
        if args.start is None or args.length is None:
            raise ValueError("start and length are required")
        payload = ctx.project.source_bytes[source_id]
        if args.start < 0 or args.length < 0 or args.start + args.length > len(payload):
            raise ValueError("source range is outside the registered source")
        source_ref = {
            "source_id": source_id,
            "start": args.start,
            "length": args.length,
        }
        result = {
            "virtual_path": virtual_path(ctx, source_ref),
            "source_ref": source_ref,
            "source_text": payload[
                args.start : args.start + args.length
            ].decode("utf-8"),
        }
    else:  # pragma: no cover
        raise AssertionError(operation)
    return {
        "schema_version": "authorization-source-query-result-v1",
        "opaque_project_id": runtime.opaque_project_id,
        "operation": operation,
        "result": result,
        "evidence_semantics": "verbatim registered buggy source plus observed static facts",
    }


def main() -> int:
    args = parse_args()
    runtimes = {
        item.opaque_project_id: item for item in load_runtimes(load_config(args.config))
    }
    if args.project_id not in runtimes:
        raise KeyError(f"unknown project: {args.project_id}")
    print(canonical_bytes(execute(runtimes[args.project_id], args)).decode("utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
