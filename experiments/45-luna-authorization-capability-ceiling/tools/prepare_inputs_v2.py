#!/usr/bin/env python3
"""Build complete neutral J packets for the experiment 45 smoke v2.

The model-visible packet contains source-derived frames and excerpts only.  The
evaluator-side locator file is used to select a complete development relation,
then direct support callees, modifier implementations and call bindings are
closed deterministically.
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

import prepare_inputs as v1


EXP_DIR = v1.EXP_DIR
REPO_ROOT = v1.REPO_ROOT
LOCATORS = EXP_DIR / "config/smoke-v2-judgment-locators.json"
V1_INDEX = EXP_DIR / "results/input-index-v1.json"
OUTPUT_ROOT = EXP_DIR / "inputs/judgment-v2"
OUTPUT_INDEX = EXP_DIR / "results/input-index-v2.json"


def frame_edges(ir: dict[str, Any]) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    by_name: dict[str, list[dict[str, Any]]] = {}
    for frame in ir["frames"]:
        by_name.setdefault(frame["name"], []).append(frame)
    outgoing: dict[str, list[dict[str, Any]]] = {frame["id"]: [] for frame in ir["frames"]}
    incoming: dict[str, list[dict[str, Any]]] = {frame["id"]: [] for frame in ir["frames"]}
    seen: set[tuple[str, str, str, str]] = set()
    for caller in ir["frames"]:
        for record in caller.get("records", []):
            if record.get("kind") != "CALL":
                continue
            targets = list(record.get("static_target_candidates", []))
            target = record.get("target")
            if isinstance(target, str):
                targets.append(target)
            for name in dict.fromkeys(targets):
                for callee in by_name.get(name, []):
                    key = (caller["id"], callee["id"], record.get("source_ref", ""), name)
                    if key in seen:
                        continue
                    seen.add(key)
                    edge = {
                        "caller_id": caller["id"],
                        "callee_id": callee["id"],
                        "source_ref": record.get("source_ref"),
                        "call_kind": record.get("call_kind"),
                        "target": record.get("target"),
                        "caller_context": record.get("caller_context"),
                        "callee_visible_caller": record.get("callee_visible_caller"),
                        "bindings": copy.deepcopy(record.get("bindings", [])),
                    }
                    outgoing[caller["id"]].append(edge)
                    incoming[callee["id"]].append(edge)
    for values in (outgoing, incoming):
        for edges in values.values():
            edges.sort(key=lambda edge: (edge["source_ref"] or "", edge["caller_id"], edge["callee_id"]))
    return outgoing, incoming


def exact_frames(ir: dict[str, Any], names: list[str]) -> list[dict[str, Any]]:
    by_name: dict[str, list[dict[str, Any]]] = {}
    for frame in ir["frames"]:
        by_name.setdefault(frame["name"], []).append(frame)
    selected = []
    for name in names:
        matches = by_name.get(name, [])
        if len(matches) != 1:
            raise RuntimeError(f"locator must resolve exactly once: {name} ({len(matches)})")
        selected.append(matches[0])
    return selected


def add_forward_support(
    roots: set[str],
    outgoing: dict[str, list[dict[str, Any]]],
    roles: dict[str, set[str]],
    role: str,
    max_depth: int,
) -> None:
    frontier = [(frame_id, 0) for frame_id in sorted(roots)]
    visited = set(roots)
    while frontier:
        caller_id, depth = frontier.pop(0)
        if depth >= max_depth:
            continue
        for edge in outgoing.get(caller_id, []):
            callee_id = edge["callee_id"]
            roles.setdefault(callee_id, set()).add(role)
            if callee_id not in visited:
                visited.add(callee_id)
                frontier.append((callee_id, depth + 1))


def add_modifiers(
    frames: dict[str, dict[str, Any]],
    roles: dict[str, set[str]],
    outgoing: dict[str, list[dict[str, Any]]],
) -> None:
    modifier_ids: set[str] = set()
    for frame_id in list(roles):
        for application in frames[frame_id].get("modifier_applications", []):
            reference = application.get("function_ref")
            if reference in frames:
                roles.setdefault(reference, set()).add("modifier_implementation")
                modifier_ids.add(reference)
    add_forward_support(modifier_ids, outgoing, roles, "modifier_support", 2)


def merged_windows(frame_values: list[dict[str, Any]], state_values: list[dict[str, Any]]) -> dict[str, list[tuple[int, int]]]:
    raw: dict[str, list[tuple[int, int]]] = {}
    for value in frame_values + state_values:
        source_id, start, end = v1.parse_ref(value["source_ref"])
        raw.setdefault(source_id, []).append((max(1, start - 1), end + 1))
    merged: dict[str, list[tuple[int, int]]] = {}
    for source_id, ranges in raw.items():
        output: list[list[int]] = []
        for start, end in sorted(ranges):
            if output and start <= output[-1][1] + 3:
                output[-1][1] = max(output[-1][1], end)
            else:
                output.append([start, end])
        merged[source_id] = [(start, end) for start, end in output]
    return merged


def build_packet(
    task_id: str,
    ir: dict[str, Any],
    sources: list[dict[str, Any]],
    locator_names: list[str],
) -> dict[str, Any]:
    frames = {frame["id"]: frame for frame in ir["frames"]}
    outgoing, _ = frame_edges(ir)
    located = exact_frames(ir, locator_names)
    seed_ids = {frame["id"] for frame in located}
    roles: dict[str, set[str]] = {frame_id: {"located_relation"} for frame_id in seed_ids}

    add_forward_support(seed_ids, outgoing, roles, "direct_support", 1)
    add_modifiers(frames, roles, outgoing)

    selected = [frames[frame_id] for frame_id in roles]
    selected.sort(key=lambda frame: (frame["source_ref"], frame["name"], frame["id"]))
    selected_ids = set(roles)
    edges = [
        edge
        for caller_id in selected_ids
        for edge in outgoing.get(caller_id, [])
        if edge["callee_id"] in selected_ids
    ]
    edges.sort(key=lambda edge: (edge["source_ref"] or "", edge["caller_id"], edge["callee_id"]))
    state_values: list[dict[str, Any]] = []
    source_by_id = {source["source_id"]: source for source in sources}
    ranges = merged_windows(selected, state_values)
    packet_frames = []
    for frame in selected:
        value = copy.deepcopy(frame)
        value["evidence_roles"] = sorted(roles[frame["id"]])
        packet_frames.append(value)

    return {
        "schema_version": "authorization-judgment-packet-v2",
        "task_id": task_id,
        "task": "Determine whether the supplied relation supports an authorization vulnerability, a legitimate authorization boundary, or remains insufficient.",
        "sources": [
            {
                "id": source["source_id"],
                "display_path": v1.display_path(source["registry_path"]),
                "sha256": source["sha256"],
                "line_count": source["line_count"],
            }
            for source in sources
        ],
        "closure": {
            "located_frame_ids": sorted(seed_ids),
            "external_entry_frame_ids": sorted(
                frame["id"] for frame in selected if frame.get("external_entry")
            ),
            "frame_count": len(selected),
            "call_edges": edges,
            "policy": "Evaluator-located complete relation plus direct in-scope callees and modifier implementations. No vulnerability claim or expected policy is included.",
        },
        "frames": packet_frames,
        "states": state_values,
        "source_windows": [
            v1.source_window(source_by_id[source_id], start, end)
            for source_id, windows in sorted(ranges.items())
            for start, end in windows
        ],
        "evidence_note": "All content is source-derived. Selection does not imply that a vulnerability exists. No finding name, expected authorization policy, report, fixed code, or evaluator conclusion is supplied.",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    locators = v1.load(LOCATORS)
    index_v1 = v1.load(V1_INDEX)
    manifest = v1.load(v1.DATASET_MANIFEST)
    cases = v1.case_map(manifest)
    projects = {row["case_id"]: row for row in index_v1["projects"]}
    judgments = {
        row["case_id"]: row
        for row in index_v1["judgment_tasks"]
        if row["task_kind"] == "development_finding"
    }
    locator_cases = {item["case_id"] for item in locators["cases"]}
    if locator_cases != set(projects) & locator_cases or locator_cases != set(judgments):
        raise RuntimeError("smoke v2 locator/project/judgment cases differ")

    judgment_rows = []
    for item in locators["cases"]:
        case_id = item["case_id"]
        source_case = cases[case_id]
        ir_path = REPO_ROOT / projects[case_id]["prepared_ir"]["path"]
        ir = v1.load(ir_path)
        sources = v1.match_sources(ir, v1.actual_sources(source_case))
        task_id = judgments[case_id]["task_id"]
        packet = build_packet(task_id, ir, sources, item["frames"])
        output = OUTPUT_ROOT / f"{task_id}.json"
        payload = v1.canonical(packet)
        v1.emit(output, payload, args.check)
        judgment_rows.append({
            "task_id": task_id,
            "task_kind": "development_finding_v2",
            "case_id": case_id,
            "input": {
                "path": v1.relative(output),
                "sha256": v1.sha256_file(output) if args.check else v1.sha256_bytes(payload),
            },
            "frame_count": len(packet["frames"]),
            "external_entry_count": len(packet["closure"]["external_entry_frame_ids"]),
        })

    result = {
        "schema_version": "luna-authorization-capability-input-index-v2",
        "model_calls": 0,
        "parent": {"path": v1.relative(V1_INDEX), "sha256": v1.sha256_file(V1_INDEX)},
        "locator": {"path": v1.relative(LOCATORS), "sha256": v1.sha256_file(LOCATORS), "model_visible": False},
        "source_snapshot": index_v1["source_snapshot"],
        "projects": index_v1["projects"],
        "judgment_tasks": judgment_rows,
        "summary": {
            "project_packages_reused": len(index_v1["projects"]),
            "development_judgment_packets": len(judgment_rows),
            "development_judgment_frames": sum(row["frame_count"] for row in judgment_rows),
        },
    }
    v1.emit(OUTPUT_INDEX, v1.canonical(result), args.check)
    print(json.dumps(result["summary"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
