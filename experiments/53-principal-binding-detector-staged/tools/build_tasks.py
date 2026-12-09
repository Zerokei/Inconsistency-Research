#!/usr/bin/env python3
"""Materialize isolated evidence projects and atomic Taint tasks for one stage."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import shutil
import sys
from typing import Any

from common53 import EXP_DIR, REPO_ROOT, canonical_bytes, load_json, sha256_bytes, sha256_file, stable_id, write_json
from ir_semantics import IRGraph, SOURCE_REF_RE


EXP50_TOOLS = REPO_ROOT / "experiments/50-taint-evidence-query-closure/tools"
sys.path.insert(0, str(EXP50_TOOLS))
import evidence_index as evidence50  # noqa: E402


IR_INDEX = EXP_DIR / "results/ir-index-v1.json"
PROJECT_ROOT = EXP_DIR / "inputs/projects"
TASK_ROOT = EXP_DIR / "inputs/tasks"
RESULT_ROOT = EXP_DIR / "results"


def source_bindings(ir: dict[str, Any], row: dict[str, Any]) -> list[dict[str, Any]]:
    registered: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in row["registered_sources"]:
        registered[item["sha256"]].append(item)
    result = []
    for source in ir["sources"]:
        matches = sorted(registered.get(source["sha256"], []), key=lambda item: item["path"])
        if not matches:
            raise RuntimeError(f"no registered source for {row['project_id']}:{source['id']}")
        selected = matches[0]
        result.append({
            "id": source["id"],
            "display_path": Path(selected["path"]).name,
            "registered_path": selected["path"],
            "sha256": source["sha256"],
            "line_count": source["line_count"],
        })
    return result


def materialize_project(ir: dict[str, Any], row: dict[str, Any], *, check: bool) -> dict[str, Any]:
    project_id = row["project_id"]
    root = PROJECT_ROOT / project_id
    ir_output = root / "ir/authorization-ir-v4.json"
    write_json(ir_output, ir, check=check)
    evidence = evidence50.build_index(ir, project_id=project_id, ir_sha256=sha256_file(ir_output))
    evidence_output = root / "ir/authorization-evidence-index-v1.json"
    write_json(evidence_output, evidence, check=check)
    sources = source_bindings(ir, row)
    source_map = {
        "schema_version": "authorization-source-map-v1",
        "project_id": project_id,
        "sources": [{key: item[key] for key in ("id", "display_path", "sha256", "line_count")} for item in sources],
    }
    source_map_path = root / "source-map.json"
    write_json(source_map_path, source_map, check=check)
    for source in sources:
        source_path = REPO_ROOT / source["registered_path"]
        if sha256_file(source_path) != source["sha256"]:
            raise RuntimeError(f"registered source changed: {source['registered_path']}")
        destination = root / "sources" / f"{source['id']}.sol"
        if check:
            if not destination.is_file() or destination.read_bytes() != source_path.read_bytes():
                raise RuntimeError(f"materialized source differs: {destination}")
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source_path, destination)
    return {
        "project_id": project_id,
        "root": str(root.relative_to(REPO_ROOT)),
        "ir": {"path": str(ir_output.relative_to(REPO_ROOT)), "sha256": sha256_file(ir_output), "bytes": ir_output.stat().st_size},
        "evidence_index": {"path": str(evidence_output.relative_to(REPO_ROOT)), "sha256": sha256_file(evidence_output), "bytes": evidence_output.stat().st_size},
        "source_map": {"path": str(source_map_path.relative_to(REPO_ROOT)), "sha256": sha256_file(source_map_path)},
        "sources": [{key: item[key] for key in ("id", "display_path", "sha256", "line_count")} for item in sources],
    }


def merge_ranges(values: list[tuple[int, int]], line_count: int, context: int = 12) -> list[tuple[int, int]]:
    expanded = sorted((max(1, start - context), min(line_count, end + context)) for start, end in values)
    merged: list[list[int]] = []
    for start, end in expanded:
        if merged and start <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(start, end) for start, end in merged]


def source_pack(claim: dict[str, Any], project: dict[str, Any]) -> list[dict[str, Any]]:
    ranges: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for ref in claim["source_refs"]:
        ranges[ref["source_id"]].append((ref["start_line"], ref["end_line"]))
    for frame in claim["execution_hypothesis"]["frames"]:
        for ref in frame["source_refs"]:
            ranges[ref["source_id"]].append((ref["start_line"], ref["end_line"]))
    source_meta = {item["id"]: item for item in project["sources"]}
    result = []
    for source_id, values in sorted(ranges.items()):
        meta = source_meta[source_id]
        merged = merge_ranges(values, meta["line_count"])
        path = REPO_ROOT / project["root"] / "sources" / f"{source_id}.sol"
        lines = path.read_text(encoding="utf-8").splitlines()
        rendered = []
        for start, end in merged:
            rendered.append(f"// {source_id}:L{start}-L{end}")
            rendered.extend(f"{number:>6}: {lines[number - 1]}" for number in range(start, end + 1))
        result.append({
            "source_id": source_id,
            "virtual_path": next(
                (ref["virtual_path"] for ref in claim["source_refs"] if ref["source_id"] == source_id),
                f"source/{project['project_id']}/{source_id}-{meta['display_path']}",
            ),
            "sha256": meta["sha256"],
            "line_ranges": [{"start_line": start, "end_line": end} for start, end in merged],
            "exact_source": "\n".join(rendered),
        })
    return result


def build_task(claim: dict[str, Any], ir: dict[str, Any], project: dict[str, Any]) -> dict[str, Any]:
    frames_by_id = {frame["id"]: frame for frame in ir["frames"]}
    selected_ids = [frame["frame_ref"].split(":", 1)[1] for frame in claim["execution_hypothesis"]["frames"]]
    guard_refs = sorted({value for frame in claim["execution_hypothesis"]["frames"] for value in frame["guard_refs"]})
    effect_refs = sorted({value for frame in claim["execution_hypothesis"]["frames"] for value in frame["effect_refs"]})
    state_readers = sorted({f"state:{state}:reader:{frame_id}" for frame_id in selected_ids for state in frames_by_id[frame_id].get("state_reads", [])})
    state_writers = sorted({f"state:{state}:writer:{frame_id}" for frame_id in selected_ids for state in frames_by_id[frame_id].get("state_writes", [])})
    legal_neighbors = []
    unresolved = []
    for frame_id in selected_ids:
        frame = frames_by_id[frame_id]
        for record in frame["records"]:
            if record.get("kind") == "CHECK":
                legal_neighbors.append(f"check:{frame_id}:{record.get('check_id', record.get('source_ref'))}")
            if record.get("kind") == "UNRESOLVED":
                unresolved.append(f"unresolved:{frame_id}:{record.get('unresolved_kind', record.get('source_ref'))}")
    task_id = stable_id("task", claim["claim_id"], project["ir"]["sha256"])
    claim_hash = sha256_bytes(canonical_bytes(claim))
    return {
        "schema_version": "taint-task-v1",
        "task_id": task_id,
        "claim_snapshot": claim,
        "claim_sha256": claim_hash,
        "evidence_closure": {
            "entry_to_effect_traces": [claim["execution_hypothesis"]["frames"]],
            "guard_refs": guard_refs,
            "principal_binding_refs": sorted({item["principal_id"] for item in claim["principals"]}),
            "state_reader_refs": state_readers,
            "state_writer_refs": state_writers,
            "decision_consumer_refs": sorted(set(guard_refs + effect_refs)),
            "alternative_path_refs": sorted({item["entry_ref"] for item in claim["anchors"]}),
            "legal_neighbor_refs": sorted(set(legal_neighbors)),
            "unresolved_boundary_refs": sorted(set(unresolved)),
        },
        "source_pack": source_pack(claim, project),
        "obligations": [item["question"] for item in claim["open_obligations"]],
        "query_capabilities": [
            "list_sources", "read_source", "search_source", "get_frame", "expand_evidence",
            "trace_authorization_path", "inspect_state", "compare_authorization_routes",
            "resolve_boundary", "audit_principal_bindings",
        ],
        "coverage_statement": {
            "included": [
                "claim anchors and entry-to-effect trace", "guard/effect principal bindings",
                "selected-frame state readers and writers", "same-frame legal-neighbor checks",
                "focused exact-source windows with read-only full-source queries",
            ],
            "omitted": ["GT labels and reports", "fixed source", "deployment facts not present in registered buggy source"],
            "completeness": "bounded_complete",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", required=True, choices=["PB-0", "PB-1", "PB-2", "PB-3"])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    ir_index = load_json(IR_INDEX)
    claim_index_path = RESULT_ROOT / f"claim-index-{args.stage}.json"
    claim_index = load_json(claim_index_path)
    ir_rows = {row["project_id"]: row for row in ir_index["projects"]}
    project_rows = []
    tasks = []
    order = 0
    for claim_row in claim_index["projects"]:
        project_id = claim_row["project_id"]
        ir_row = ir_rows[project_id]
        ir_path = REPO_ROOT / ir_row["ir"]["path"]
        if sha256_file(ir_path) != ir_row["ir"]["sha256"]:
            raise RuntimeError(f"IR changed: {project_id}")
        ir = load_json(ir_path)
        project = materialize_project(ir, ir_row, check=args.check)
        project_rows.append(project)
        claim_path = REPO_ROOT / claim_row["path"]
        if sha256_file(claim_path) != claim_row["sha256"]:
            raise RuntimeError(f"claim bundle changed: {project_id}")
        bundle = load_json(claim_path)
        for claim in bundle["claims"]:
            order += 1
            task = build_task(claim, ir, project)
            task_path = TASK_ROOT / args.stage / f"{task['task_id']}.json"
            write_json(task_path, task, check=args.check)
            tasks.append({
                "order": order,
                "stage_id": args.stage,
                "task_id": task["task_id"],
                "claim_id": claim["claim_id"],
                "project_id": project_id,
                "input": {"path": str(task_path.relative_to(REPO_ROOT)), "sha256": sha256_file(task_path), "bytes": task_path.stat().st_size},
                "project": project,
            })
    project_index_path = RESULT_ROOT / f"evidence-project-index-{args.stage}.json"
    project_index = {
        "schema_version": "authorization-evidence-project-index-v1",
        "stage_id": args.stage,
        "projects": project_rows,
        "model_calls": 0,
    }
    write_json(project_index_path, project_index, check=args.check)
    task_index_path = RESULT_ROOT / f"task-index-{args.stage}.json"
    task_index = {
        "schema_version": "taint-task-index-v1",
        "stage_id": args.stage,
        "claim_index": {"path": str(claim_index_path.relative_to(REPO_ROOT)), "sha256": sha256_file(claim_index_path)},
        "project_index": {"path": str(project_index_path.relative_to(REPO_ROOT)), "sha256": sha256_file(project_index_path)},
        "tasks": tasks,
        "model_calls": 0,
    }
    write_json(task_index_path, task_index, check=args.check)
    print(json.dumps({"stage": args.stage, "projects": len(project_rows), "tasks": len(tasks), "bytes": sum(row["input"]["bytes"] for row in tasks)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
