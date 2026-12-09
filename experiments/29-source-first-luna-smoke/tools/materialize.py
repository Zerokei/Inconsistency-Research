#!/usr/bin/env python3
"""Materialize paired source-only and deterministic-query inputs."""

from __future__ import annotations

import argparse
from argparse import Namespace
from pathlib import Path
from typing import Any

from common29 import (
    EXP_DIR,
    canonical_bytes,
    load_json,
    rel,
    repo_path,
    sha256_bytes,
    sha256_file,
    stable_id,
    verify,
    write_json,
)
from planner import (
    load_config as load28_config,
    load_runtimes,
    render_task,
    virtual_path,
)
from query_source import execute as execute_query


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config", type=Path, default=EXP_DIR / "config/scheduler-v2.json"
    )
    parser.add_argument(
        "--schedule", type=Path, default=EXP_DIR / "selection/schedule-v2.json"
    )
    parser.add_argument("--output-dir", type=Path, default=EXP_DIR / "inputs-v3")
    return parser.parse_args()


def query_args(operation: str, **values: Any) -> Namespace:
    fields = {
        "operation": operation,
        "function_ref": None,
        "entry_ref": None,
        "variable_ref": None,
        "effect_ref": None,
        "guard_ref": None,
        "source_id": None,
        "start": None,
        "length": None,
    }
    fields.update(values)
    return Namespace(**fields)


def sanitize_source_paths(value: Any, ctx: Any) -> Any:
    """Virtualize every nested registered-source path before model exposure."""
    if isinstance(value, dict):
        output = {
            key: sanitize_source_paths(child, ctx) for key, child in value.items()
        }
        source_id = output.get("source_id")
        if isinstance(source_id, str) and "path" in output:
            output["path"] = virtual_path(ctx, {"source_id": source_id})
        return output
    if isinstance(value, list):
        return [sanitize_source_paths(item, ctx) for item in value]
    if isinstance(value, str) and (
        "datasets/test_cases/" in value
        or "/fixed/" in value
        or "/description/" in value
    ):
        return "<virtualized-source-path>"
    return value


def query_plan(task: dict[str, Any], limits: dict[str, Any]) -> list[dict[str, Any]]:
    plan: list[dict[str, Any]] = []

    def add(priority: int, operation: str, **arguments: Any) -> None:
        clean = {key: value for key, value in arguments.items() if value is not None}
        identity = (operation, tuple(sorted(clean.items())))
        if any(item["identity"] == identity for item in plan):
            return
        plan.append(
            {
                "identity": identity,
                "priority": priority,
                "operation": operation,
                "arguments": clean,
            }
        )

    for entry_ref in task["seeds"]["entry_refs"][: limits["max_modifier_queries"]]:
        add(10, "get_modifier_bodies", entry_ref=entry_ref)
    for trace in task["observed_facts"]["traces"]:
        target = trace.get("target") or {}
        effect_ref = target.get("effect_ref")
        if not effect_ref:
            continue
        for entry_ref in trace.get("entry_refs", []):
            add(20, "trace_to_effect", entry_ref=entry_ref, effect_ref=effect_ref)
    guard_ranked = sorted(
        task["observed_facts"]["guards"],
        key=lambda guard: (
            0
            if guard.get("control_effect") in {"revert_on_true", "revert_on_false"}
            else 1,
            0
            if "sender" in (guard.get("raw_predicate") or "").lower()
            else 1,
            guard["guard_ref"],
        ),
    )
    for guard in guard_ranked[: limits["max_guard_queries"]]:
        add(30, "explain_guard", guard_ref=guard["guard_ref"])
    for candidate in task["observed_facts"]["authority_candidates"][
        : limits["max_state_writer_queries"]
    ]:
        add(40, "get_state_writers", variable_ref=candidate["variable_ref"])
    effect_functions = sorted(
        {
            effect["function_ref"]
            for effect in task["observed_facts"]["effects"]
            if effect.get("function_ref")
        }
    )
    for function_ref in effect_functions[: limits["max_caller_queries"]]:
        add(50, "get_callers", function_ref=function_ref)
    for entry_ref in task["seeds"]["entry_refs"][: limits["max_callee_queries"]]:
        add(60, "get_callees", entry_ref=entry_ref)
    plan.sort(key=lambda item: (item["priority"], item["operation"], item["identity"]))
    return plan


def prompt_payload(
    arm: str,
    task: dict[str, Any],
    rendered: str,
    query_supplement: dict[str, Any] | None,
) -> str:
    header = (
        f"TASK_ID: {task['task_id']}\n"
        f"ARM: {arm}\n"
        "BEGIN AUTHORIZATION SOURCE TASK\n"
    )
    value = header + rendered + "END AUTHORIZATION SOURCE TASK\n"
    if query_supplement is not None:
        value += (
            "BEGIN DETERMINISTIC QUERY SUPPLEMENT\n"
            + canonical_bytes(query_supplement).decode("utf-8")
            + "END DETERMINISTIC QUERY SUPPLEMENT\n"
        )
    return value


def main() -> int:
    args = parse_args()
    config = load_json(args.config)
    schedule = load_json(args.schedule)
    if sha256_file(args.config) != schedule["bindings"]["config"]["sha256"]:
        raise RuntimeError("scheduler config changed after selection")
    upstream_config = verify(
        config["upstream"]["experiment28_config"]["path"],
        config["upstream"]["experiment28_config"]["sha256"],
    )
    runtimes = {
        runtime.opaque_project_id: runtime
        for runtime in load_runtimes(load28_config(upstream_config))
    }
    rows = []
    violations = []
    for selected in schedule["selected_tasks"]:
        task_path = verify(selected["task_path"], selected["task_sha256"])
        catalog_path = verify(
            selected["source_catalog_path"], selected["source_catalog_sha256"]
        )
        task = load_json(task_path)
        catalog = load_json(catalog_path)
        rendered = render_task(task, catalog)
        if not isinstance(rendered, str):
            raise RuntimeError("experiment 29 requires source-markdown tasks")
        runtime = runtimes[selected["opaque_project_id"]]
        supplement = {
            "schema_version": "deterministic-query-supplement-v1",
            "task_id": task["task_id"],
            "results": [],
            "skipped": [],
            "budget_bytes": config["query_augmentation"]["max_total_bytes_per_task"],
        }
        used = 0
        for item in query_plan(task, config["query_augmentation"]):
            result = sanitize_source_paths(
                execute_query(
                    runtime, query_args(item["operation"], **item["arguments"])
                ),
                runtime.ctx,
            )
            query_id = stable_id("query29", item["operation"], item["arguments"])
            record = {
                "query_id": query_id,
                "operation": item["operation"],
                "arguments": item["arguments"],
                "result": result,
            }
            size = len(canonical_bytes(record))
            if used + size > supplement["budget_bytes"]:
                supplement["skipped"].append(
                    {
                        "query_id": query_id,
                        "operation": item["operation"],
                        "arguments": item["arguments"],
                        "bytes": size,
                        "reason": "complete_result_exceeds_remaining_budget",
                    }
                )
                continue
            record["bytes"] = size
            supplement["results"].append(record)
            used += size
        supplement["included_bytes"] = used
        for arm in ("source_only", "query_augmented"):
            payload = prompt_payload(
                arm,
                task,
                rendered,
                supplement if arm == "query_augmented" else None,
            )
            found = [
                fragment
                for fragment in config["production_forbidden_fragments"]
                if fragment in payload
            ]
            if found:
                violations.append(
                    {"task_id": task["task_id"], "arm": arm, "fragments": found}
                )
            path = args.output_dir / arm / f"{task['task_id']}.txt"
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and path.read_text(encoding="utf-8") != payload:
                raise RuntimeError(f"frozen input differs: {path}")
            path.write_text(payload, encoding="utf-8")
            rows.append(
                {
                    "arm": arm,
                    "selection_lane": selected["selection_lane"],
                    "opaque_project_id": selected["opaque_project_id"],
                    "task_id": task["task_id"],
                    "entry_refs": task["seeds"]["entry_refs"],
                    "task_family": task["task_family"],
                    "path": rel(path),
                    "sha256": sha256_file(path),
                    "bytes": path.stat().st_size,
                    "source_task_rendered_sha256": sha256_bytes(rendered.encode("utf-8")),
                    "source_task_rendered_bytes": len(rendered.encode("utf-8")),
                    "query_results": len(supplement["results"]) if arm == "query_augmented" else 0,
                    "query_bytes": supplement["included_bytes"] if arm == "query_augmented" else 0,
                    "query_skipped": len(supplement["skipped"]) if arm == "query_augmented" else 0,
                }
            )
        supplement_path = args.output_dir / "query-supplements" / f"{task['task_id']}.json"
        write_json(supplement_path, supplement, immutable=True)
    index = {
        "schema_version": "source-task-paired-input-index-v1",
        "status": "frozen_inputs",
        "model_calls": 0,
        "bindings": {
            "scheduler_config": {"path": rel(args.config), "sha256": sha256_file(args.config)},
            "schedule": {"path": rel(args.schedule), "sha256": sha256_file(args.schedule)},
            "experiment28_config": config["upstream"]["experiment28_config"],
            "experiment28_run_index": config["upstream"]["experiment28_run_index"],
        },
        "production_isolation": {"violation_count": len(violations), "violations": violations},
        "inputs": rows,
    }
    write_json(args.output_dir / "index.json", index, immutable=True)
    if violations:
        raise RuntimeError(f"production isolation failed: {violations}")
    print(
        f"tasks={len(schedule['selected_tasks'])} inputs={len(rows)} "
        f"source_only_bytes={sum(row['bytes'] for row in rows if row['arm']=='source_only')} "
        f"query_augmented_bytes={sum(row['bytes'] for row in rows if row['arm']=='query_augmented')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

