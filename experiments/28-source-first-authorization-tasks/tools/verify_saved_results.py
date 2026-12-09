#!/usr/bin/env python3
"""Read-only verification of the final experiment 28 artifacts."""

from __future__ import annotations

from planner import load_config, load_runtimes, task_metrics
from utils28 import EXP_DIR, load_json, repo_path, sha256_bytes, sha256_file


def main() -> int:
    manifest = load_json(EXP_DIR / "manifest.json")
    if manifest["status"] != "complete_zero_model_evidence_gate_passed":
        raise RuntimeError("experiment manifest is not final")
    for artifact in manifest["artifacts"]:
        path = repo_path(artifact["path"])
        if sha256_file(path) != artifact["sha256"]:
            raise RuntimeError(f"manifest artifact changed: {artifact['path']}")
    config = load_config(EXP_DIR / "config/task-planner-v10.json")
    evaluation_path = EXP_DIR / "evaluation/evidence-sufficiency-v2.json"
    evaluation = load_json(evaluation_path)
    if evaluation["status"] != "pass" or not all(
        evaluation["gate_results"].values()
    ):
        raise RuntimeError("saved evaluation is not a complete pass")
    for binding in evaluation["bindings"].values():
        path = repo_path(binding["path"])
        if sha256_file(path) != binding["sha256"]:
            raise RuntimeError(f"binding changed: {binding['path']}")
    run_index = load_json(repo_path(evaluation["bindings"]["run_index"]["path"]))
    runtime_by_project = {
        item.opaque_project_id: item for item in load_runtimes(config)
    }
    task_count = 0
    source_count = 0
    for project in run_index["projects"]:
        if project["status"] != "success":
            raise RuntimeError(f"project not successful: {project['opaque_project_id']}")
        task_index_path = repo_path(project["task_index"]["path"])
        catalog_path = repo_path(project["source_catalog"]["path"])
        if sha256_file(task_index_path) != project["task_index"]["sha256"]:
            raise RuntimeError("task index hash mismatch")
        if sha256_file(catalog_path) != project["source_catalog"]["sha256"]:
            raise RuntimeError("source catalog hash mismatch")
        task_index = load_json(task_index_path)
        catalog = load_json(catalog_path)
        runtime = runtime_by_project[project["opaque_project_id"]]
        catalog_refs = {item["source_unit_id"] for item in catalog["source_units"]}
        for unit in catalog["source_units"]:
            payload = runtime.ctx.project.source_bytes[unit["source_id"]]
            start = int(unit["start"])
            end = start + int(unit["length"])
            text = payload[start:end].decode("utf-8")
            if text != unit["source_text"]:
                raise RuntimeError(f"source text mismatch: {unit['source_unit_id']}")
            if sha256_bytes(text.encode("utf-8")) != unit["text_sha256"]:
                raise RuntimeError(f"source text hash mismatch: {unit['source_unit_id']}")
            source_count += 1
        for row in task_index["tasks"]:
            path = repo_path(row["path"])
            if sha256_file(path) != row["sha256"]:
                raise RuntimeError(f"task hash mismatch: {row['task_id']}")
            task = load_json(path)
            missing = {
                item["source_unit_ref"] for item in task["source_unit_refs"]
            } - catalog_refs
            if missing:
                raise RuntimeError(f"task source closure failed: {row['task_id']}")
            metrics = task_metrics(task, catalog)
            if metrics["rendered_sha256"] != row["rendered_sha256"]:
                raise RuntimeError(f"render hash mismatch: {row['task_id']}")
            if metrics["rendered_bytes"] != row["rendered_bytes"]:
                raise RuntimeError(f"render size mismatch: {row['task_id']}")
            task_count += 1
    print(
        f"experiment28 verified status=pass projects={len(run_index['projects'])} "
        f"tasks={task_count} source_units={source_count}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
