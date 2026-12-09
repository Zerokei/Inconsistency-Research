#!/usr/bin/env python3
"""Materialize source-first authorization tasks for experiment 28."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any

from planner import (
    build_project,
    load_config,
    load_runtimes,
    production_isolation_violations,
    render_task,
    task_metrics,
)
from utils28 import EXP_DIR, canonical_bytes, rel, sha256_file, write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config", type=Path, default=EXP_DIR / "config/task-planner-v10.json"
    )
    parser.add_argument(
        "--output-dir", type=Path, default=EXP_DIR / "results/tasks-v10"
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config = load_config(args.config)
    output_dir = args.output_dir.resolve()
    project_rows: list[dict[str, Any]] = []
    all_violations: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    for runtime in load_runtimes(config):
        project_dir = output_dir / runtime.opaque_project_id
        try:
            catalog, tasks = build_project(runtime, config)
            catalog_path = project_dir / "source-catalog.json"
            write_json(catalog_path, catalog)
            task_rows = []
            rendered_sizes = []
            source_shares = []
            family_counts: Counter[str] = Counter()
            covered_entries: set[str] = set()
            for task in tasks:
                task_path = project_dir / "tasks" / f"{task['task_id']}.json"
                write_json(task_path, task)
                metrics = task_metrics(task, catalog)
                rendered = render_task(task, catalog)
                violations = production_isolation_violations(rendered, config)
                if violations:
                    all_violations.append(
                        {
                            "opaque_project_id": runtime.opaque_project_id,
                            "task_id": task["task_id"],
                            "violations": violations,
                        }
                    )
                family_counts[task["task_family"]] += 1
                covered_entries.update(task["seeds"]["entry_refs"])
                rendered_sizes.append(metrics["rendered_bytes"])
                source_shares.append(metrics["source_share"])
                task_rows.append(
                    {
                        "task_id": task["task_id"],
                        "task_family": task["task_family"],
                        "path": rel(task_path),
                        "sha256": sha256_file(task_path),
                        "bytes": task_path.stat().st_size,
                        **metrics,
                    }
                )
            task_index = {
                "schema_version": "authorization-source-task-index-v1",
                "opaque_project_id": runtime.opaque_project_id,
                "bindings": {
                    "neutral_decision_input": {
                        "path": rel(runtime.decision_path),
                        "sha256": runtime.decision_sha256,
                    },
                    "source_catalog": {
                        "path": rel(catalog_path),
                        "sha256": sha256_file(catalog_path),
                    },
                },
                "tasks": task_rows,
                "metrics": {
                    "tasks": len(tasks),
                    "task_families": dict(sorted(family_counts.items())),
                    "selected_entries": len(runtime.decision["entries"]),
                    "selected_entries_covered": len(covered_entries),
                    "rendered_bytes_total": sum(rendered_sizes),
                    "rendered_bytes_median": median(rendered_sizes) if rendered_sizes else 0,
                    "rendered_bytes_max": max(rendered_sizes, default=0),
                    "source_share_median": median(source_shares) if source_shares else 0,
                    "source_share_min": min(source_shares, default=0),
                    "source_catalog_bytes": catalog_path.stat().st_size,
                    **catalog["metrics"],
                },
            }
            task_index_path = project_dir / "task-index.json"
            write_json(task_index_path, task_index)
            source_input_bytes = next(
                item["bytes"]
                for item in load_config_index(config)["inputs"]
                if item["opaque_project_id"] == runtime.opaque_project_id
            )
            project_rows.append(
                {
                    "opaque_project_id": runtime.opaque_project_id,
                    "status": "success",
                    "task_index": {
                        "path": rel(task_index_path),
                        "sha256": sha256_file(task_index_path),
                        "bytes": task_index_path.stat().st_size,
                    },
                    "source_catalog": {
                        "path": rel(catalog_path),
                        "sha256": sha256_file(catalog_path),
                        "bytes": catalog_path.stat().st_size,
                    },
                    "experiment27_input_bytes": source_input_bytes,
                    **task_index["metrics"],
                }
            )
            counts["success"] += 1
            counts["tasks"] += len(tasks)
            counts["selected_entries"] += len(runtime.decision["entries"])
            counts["selected_entries_covered"] += len(covered_entries)
            print(
                f"{runtime.opaque_project_id} success tasks={len(tasks)} "
                f"max={task_index['metrics']['rendered_bytes_max']} "
                f"source_share_median={task_index['metrics']['source_share_median']:.3f}"
            )
        except Exception as exc:  # pragma: no cover - retained in saved run
            counts["failed"] += 1
            project_rows.append(
                {
                    "opaque_project_id": runtime.opaque_project_id,
                    "status": "failed",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            print(
                f"{runtime.opaque_project_id} failed: {type(exc).__name__}: {exc}"
            )
    index = {
        "schema_version": "authorization-source-task-run-index-v1",
        "run": output_dir.name,
        "bindings": {
            "config": {
                "path": rel(args.config.resolve()),
                "sha256": sha256_file(args.config.resolve()),
            },
            "dataset_manifest": config["dataset_manifest"],
            "static_handoff": config["static_handoff"],
            "neutral_selection": {
                key: value
                for key, value in config["neutral_selection"].items()
                if not key.startswith("private_")
            },
        },
        "status_counts": dict(sorted(counts.items())),
        "projects": project_rows,
        "production_isolation": {
            "violation_count": sum(
                len(item["violations"]) for item in all_violations
            ),
            "violations": all_violations,
        },
        "model_calls": 0,
    }
    index_path = output_dir / "index.json"
    write_json(index_path, index)
    print(
        canonical_bytes(
            {
                "index": rel(index_path),
                "projects": len(project_rows),
                "success": counts["success"],
                "failed": counts["failed"],
                "tasks": counts["tasks"],
                "isolation_violations": index["production_isolation"][
                    "violation_count"
                ],
            }
        ).decode("utf-8").strip()
    )
    return 0 if counts["failed"] == 0 and not all_violations else 1


def load_config_index(config: dict[str, Any]) -> dict[str, Any]:
    from utils28 import load_json, repo_path

    return load_json(repo_path(config["neutral_selection"]["index_path"]))


if __name__ == "__main__":
    raise SystemExit(main())
