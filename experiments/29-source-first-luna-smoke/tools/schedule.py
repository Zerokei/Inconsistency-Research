#!/usr/bin/env python3
"""Select a tiny GT-neutral source-task smoke cohort."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

from common29 import EXP_DIR, load_json, rel, repo_path, sha256_file, verify, write_json


CALLER_RE = re.compile(r"\b(?:msg\.sender|tx\.origin|_msgSender\s*\()")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config", type=Path, default=EXP_DIR / "config/scheduler-v1.json"
    )
    parser.add_argument(
        "--output", type=Path, default=EXP_DIR / "selection/schedule-v1.json"
    )
    return parser.parse_args()


def features(task: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    facts = task["observed_facts"]
    unused = [
        comparison
        for modifier in facts["modifiers"]
        for comparison in modifier.get("unused_comparisons", [])
        if not comparison.get("control_flow_enforcement_observed", True)
    ]
    nonterminating = sum(
        modifier.get("observed_enforcement") == "no_terminating_guard_observed"
        for modifier in facts["modifiers"]
    )
    boundary_edges = [
        edge
        for trace in facts["traces"]
        for edge in trace.get("edge_groups", [])
        if edge.get("cross_contract") or edge.get("cross_file")
    ]
    frame_counts = [len(trace.get("frames", [])) for trace in facts["traces"]]
    caller_guards = sum(
        bool(CALLER_RE.search(guard.get("raw_predicate") or ""))
        for guard in facts["guards"]
    )
    caller_context_transforms = sum(
        "caller_context_transform" in closure.get("reasons", [])
        for closure in facts.get("authorization_closures", [])
    )
    return {
        "entries": len(task["seeds"]["entry_refs"]),
        "traces": len(task["seeds"]["trace_refs"]),
        "effects": len(task["seeds"]["effect_refs"]),
        "relations": len(task["seeds"]["relation_refs"]),
        "guards": len(facts["guards"]),
        "caller_guards": caller_guards,
        "caller_context_transforms": caller_context_transforms,
        "authority_candidates": len(facts["authority_candidates"]),
        "unused_comparisons": len(unused),
        "nonterminating_modifiers": nonterminating,
        "boundary_edges": len(boundary_edges),
        "max_trace_frames": max(frame_counts, default=0),
        "source_units": len(task["source_unit_refs"]),
        "rendered_bytes": row["rendered_bytes"],
    }


def lane_score(lane: str, task: dict[str, Any], f: dict[str, Any]) -> int | None:
    if lane == "enforcement_anomaly":
        if f["unused_comparisons"] == 0:
            return None
        return (
            10000 * f["unused_comparisons"]
            + 1000 * f["nonterminating_modifiers"]
            + 100 * f["authority_candidates"]
            + 20 * f["entries"]
            + min(f["guards"], 50)
        )
    if lane == "caller_context_boundary":
        if task["task_family"] != "caller_context_cluster" or f["boundary_edges"] == 0:
            return None
        return (
            1000 * f["boundary_edges"]
            + 100 * f["max_trace_frames"]
            + 20 * f["caller_guards"]
            + 10 * f["authority_candidates"]
            + f["guards"]
        )
    if lane == "enforcement_anomaly_direct":
        if (
            f["unused_comparisons"] == 0
            or task["task_family"] not in {"effect_cluster", "caller_context_cluster"}
            or f["entries"] != 1
            or f["effects"] == 0
        ):
            return None
        family_bonus = 2000 if task["task_family"] == "effect_cluster" else 1000
        return (
            10000 * f["unused_comparisons"]
            + 1000 * f["nonterminating_modifiers"]
            + family_bonus
            + 500 * f["effects"]
            + 100 * f["authority_candidates"]
            + min(f["guards"], 50)
        )
    if lane == "caller_context_transform":
        if (
            task["task_family"] != "caller_context_cluster"
            or f["caller_context_transforms"] == 0
        ):
            return None
        return (
            10000 * f["caller_context_transforms"]
            + 1000 * f["effects"]
            + 100 * f["authority_candidates"]
            + 10 * f["max_trace_frames"]
            + f["boundary_edges"]
        )
    if lane == "multi_entry_relation":
        if task["task_family"] != "relation_cluster" or f["entries"] < 2:
            return None
        return (
            1000 * f["authority_candidates"]
            + 200 * f["relations"]
            + 100 * f["entries"]
            + 10 * f["effects"]
            + min(f["guards"], 99)
        )
    raise KeyError(lane)


def main() -> int:
    args = parse_args()
    config = load_json(args.config)
    upstream = config["upstream"]
    verify(
        upstream["experiment28_config"]["path"],
        upstream["experiment28_config"]["sha256"],
    )
    run_index_path = verify(
        upstream["experiment28_run_index"]["path"],
        upstream["experiment28_run_index"]["sha256"],
    )
    run_index = load_json(run_index_path)
    candidates: list[dict[str, Any]] = []
    for project in run_index["projects"]:
        task_index_path = repo_path(project["task_index"]["path"])
        if sha256_file(task_index_path) != project["task_index"]["sha256"]:
            raise RuntimeError("upstream task index changed")
        task_index = load_json(task_index_path)
        for row in task_index["tasks"]:
            task_path = repo_path(row["path"])
            if sha256_file(task_path) != row["sha256"]:
                raise RuntimeError("upstream task changed")
            task = load_json(task_path)
            candidates.append(
                {
                    "opaque_project_id": project["opaque_project_id"],
                    "task_id": task["task_id"],
                    "task_family": task["task_family"],
                    "task_path": row["path"],
                    "task_sha256": row["sha256"],
                    "source_catalog_path": project["source_catalog"]["path"],
                    "source_catalog_sha256": project["source_catalog"]["sha256"],
                    "features": features(task, row),
                    "task": task,
                }
            )

    selected: list[dict[str, Any]] = []
    used_projects: set[str] = set()
    lane_diagnostics = []
    for lane in config["selection"]["lanes"]:
        ranked = []
        for candidate in candidates:
            score = lane_score(lane, candidate["task"], candidate["features"])
            if score is None:
                continue
            ranked.append({**candidate, "score": score})
        ranked.sort(
            key=lambda item: (
                -item["score"],
                item["features"]["rendered_bytes"],
                item["task_id"],
            )
        )
        eligible = [
            item
            for item in ranked
            if not config["selection"]["require_distinct_projects"]
            or item["opaque_project_id"] not in used_projects
        ]
        if not eligible:
            raise RuntimeError(f"no eligible task for lane {lane}")
        chosen = eligible[0]
        used_projects.add(chosen["opaque_project_id"])
        selected.append(
            {
                key: value
                for key, value in {**chosen, "selection_lane": lane}.items()
                if key != "task"
            }
        )
        lane_diagnostics.append(
            {
                "lane": lane,
                "eligible_tasks": len(ranked),
                "top_candidates": [
                    {
                        key: value
                        for key, value in item.items()
                        if key
                        in {
                            "opaque_project_id",
                            "task_id",
                            "task_family",
                            "score",
                            "features",
                        }
                    }
                    for item in ranked[
                        : config["selection"]["record_top_candidates_per_lane"]
                    ]
                ],
                "selected_task_id": chosen["task_id"],
            }
        )
    if len(selected) != config["selection"]["max_selected_tasks"]:
        raise RuntimeError("selected task count differs from frozen budget")
    result = {
        "schema_version": "source-task-schedule-v1",
        "status": "frozen_selection",
        "production_only": True,
        "gt_or_evaluation_inputs_read": False,
        "bindings": {
            "config": {"path": rel(args.config), "sha256": sha256_file(args.config)},
            "experiment28_run_index": upstream["experiment28_run_index"],
        },
        "population_tasks": len(candidates),
        "selected_tasks": selected,
        "lane_diagnostics": lane_diagnostics,
    }
    write_json(args.output, result, immutable=True)
    for item in selected:
        print(
            f"{item['selection_lane']} {item['opaque_project_id']} "
            f"{item['task_id']} score={item['score']} bytes={item['features']['rendered_bytes']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

