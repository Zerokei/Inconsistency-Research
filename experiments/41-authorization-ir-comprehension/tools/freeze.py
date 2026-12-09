#!/usr/bin/env python3
"""Freeze experiment 41 inputs, protocol bindings, and four-turn execution order."""

from __future__ import annotations

from pathlib import Path

from common41 import EXP_DIR, REPO_ROOT, directory_digest, load_json, relative, sha256_file, write_json


CONFIG = EXP_DIR / "config/run-v1.json"
INDEX = EXP_DIR / "results/input-index-v1.json"


def file_binding(path: Path) -> dict[str, object]:
    return {"path": relative(path), "sha256": sha256_file(path)}


def directory_binding(path: Path) -> dict[str, object]:
    digest, file_count = directory_digest(path)
    return {
        "kind": "directory",
        "path": relative(path),
        "sha256": digest,
        "file_count": file_count,
    }


def main() -> int:
    raw = EXP_DIR / "results/raw"
    if raw.exists() and any(raw.iterdir()):
        raise RuntimeError("model results already exist; run-v1 can no longer be frozen")
    index = load_json(INDEX)
    if index["model_calls"] != 0:
        raise RuntimeError("input index is not pre-model")
    projects = {row["project_id"]: row for row in index["projects"]}
    if set(projects) != {"project-a", "project-b"}:
        raise RuntimeError("the frozen pilot must contain exactly project-a and project-b")
    for row in projects.values():
        for key in ("source_input", "ir_input", "ir_json"):
            path = REPO_ROOT / row[key]["path"]
            if sha256_file(path) != row[key]["sha256"] or path.stat().st_size != row[key]["bytes"]:
                raise RuntimeError(f"input index binding changed: {row['project_id']} {key}")
        if row["ir_input"]["bytes"] >= row["source_input"]["bytes"]:
            raise RuntimeError(f"IR is not smaller than source: {row['project_id']}")

    order = [
        ("project-a-source", "project-a", "source"),
        ("project-b-ir", "project-b", "ir"),
        ("project-a-ir", "project-a", "ir"),
        ("project-b-source", "project-b", "source"),
    ]
    execution_order = []
    for attempt_id, project_id, representation in order:
        row = projects[project_id]
        input_row = row["source_input" if representation == "source" else "ir_input"]
        ir = load_json(REPO_ROOT / row["ir_json"]["path"])
        execution_order.append({
            "attempt_id": attempt_id,
            "task_id": project_id,
            "representation": representation,
            "input": input_row,
            "source_line_counts": {item["id"]: item["line_count"] for item in ir["sources"]},
        })

    config = {
        "schema_version": "authorization-ir-comprehension-run-v1",
        "status": "frozen_before_first_model_turn",
        "model": "gpt-6-luna",
        "reasoning_effort": "high",
        "model_context_window": 872000,
        "tools": False,
        "concurrency": 1,
        "automatic_semantic_retries": 0,
        "timeout_seconds": 1200,
        "planned_main_tasks": 4,
        "max_cli_tasks": 4,
        "stop_on_missing_usage": True,
        "bindings": {
            "instructions": file_binding(EXP_DIR / "prompts/comprehension-v1.md"),
            "response_schema": file_binding(EXP_DIR / "schema/model-output-v1.schema.json"),
            "ir_schema": file_binding(EXP_DIR / "schema/ir-v1.schema.json"),
            "selection": file_binding(EXP_DIR / "config/selection-v1.json"),
            "input_index": file_binding(INDEX),
            "dataset_manifest": file_binding(REPO_ROOT / "datasets/manifest.json"),
            "builder": file_binding(EXP_DIR / "tools/build_inputs.py"),
            "common": file_binding(EXP_DIR / "tools/common41.py"),
            "runner": file_binding(EXP_DIR / "tools/run_model.py"),
        },
        "fact_store_bindings": {
            "project-a": directory_binding(REPO_ROOT / "experiments/22-shared-fact-store/results/validation-stores-v1/sample-004/store"),
            "project-b": directory_binding(REPO_ROOT / "experiments/22-shared-fact-store/results/validation-stores-v1/sample-071/store"),
        },
        "evaluation_bindings": {
            "oracle": file_binding(EXP_DIR / "evaluation/oracle-v1.json"),
        },
        "execution_order": execution_order,
        "result_policy": "Four isolated turns, one per project and representation. A started failure is unknown and is never resampled. No semantic retry is permitted.",
        "evaluation_isolation": "Oracle, GT, finding descriptions, fixed source, case/sample identifiers, prior summaries, and prior adjudication are excluded from requests and model-visible inputs.",
    }
    write_json(CONFIG, config)
    print(relative(CONFIG))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
