#!/usr/bin/env python3
"""Deterministic evidence index and closure operations over authorization-program-ir-v4.

The module exposes source facts only.  It never assigns vulnerability labels or
expected authorization policy.
"""

from __future__ import annotations

from collections import defaultdict, deque
import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

from common50 import parse_anchor


def compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def frame_summary(frame: dict[str, Any]) -> dict[str, Any]:
    records = frame.get("records", [])
    kinds: dict[str, int] = {}
    for record in records:
        kind = str(record.get("kind", "UNKNOWN"))
        kinds[kind] = kinds.get(kind, 0) + 1
    return {
        "id": frame.get("id"),
        "name": frame.get("name"),
        "contract": frame.get("contract"),
        "visibility": frame.get("visibility"),
        "external_entry": bool(frame.get("external_entry")),
        "source_ref": frame.get("source_ref"),
        "function_kind": frame.get("function_kind"),
        "parameters": copy.deepcopy(frame.get("parameters", [])),
        "modifiers": copy.deepcopy(frame.get("modifiers", [])),
        "record_kinds": dict(sorted(kinds.items())),
        "state_reads": list(frame.get("state_reads", [])),
        "state_writes": list(frame.get("state_writes", [])),
    }


def _targets(record: dict[str, Any]) -> list[str]:
    values: list[str] = []
    for value in record.get("static_target_candidates", []):
        if isinstance(value, str) and value and value not in values:
            values.append(value)
    target = record.get("target")
    if isinstance(target, str) and target and target not in values:
        values.append(target)
    return values


def _resolve_names(names: Iterable[str], by_name: dict[str, list[str]]) -> list[str]:
    resolved: list[str] = []
    for name in names:
        matches = list(by_name.get(name, []))
        if not matches and "." not in name:
            matches = [
                frame_id
                for candidate, ids in by_name.items()
                if candidate.rsplit(".", 1)[-1] == name
                for frame_id in ids
            ]
        for frame_id in matches:
            if frame_id not in resolved:
                resolved.append(frame_id)
    return sorted(resolved)


def _edge_ceiling(record: dict[str, Any], candidates: list[str]) -> tuple[str, str | None]:
    if candidates and record.get("call_kind") == "external" and record.get("target_in_scope") is False:
        return "requires_deployment", "runtime_external_binding"
    if candidates:
        return "source_confirmable", None
    kind = str(record.get("call_kind", ""))
    destination = record.get("destination")
    target = record.get("target")
    if kind == "low_level":
        return "requires_deployment", "dynamic_low_level_target"
    if kind in {"delegatecall", "call", "staticcall"} and (destination or not target):
        return "requires_deployment", "dynamic_dispatch"
    if record.get("target_in_scope") is False or target:
        return "requires_dependency_source", "external_or_missing_implementation"
    return "requires_dependency_source", "unresolved_call_target"


def build_index(ir: dict[str, Any], *, project_id: str, ir_sha256: str) -> dict[str, Any]:
    if ir.get("schema_version") != "authorization-program-ir-v4":
        raise ValueError("evidence index requires authorization-program-ir-v4")
    frames = ir.get("frames", [])
    by_id = {frame["id"]: frame for frame in frames}
    if len(by_id) != len(frames):
        raise ValueError("duplicate frame id")
    by_name: dict[str, list[str]] = defaultdict(list)
    for frame in frames:
        by_name[str(frame.get("name"))].append(frame["id"])

    edges: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    for frame in frames:
        caller_id = frame["id"]
        for record_index, record in enumerate(frame.get("records", [])):
            if record.get("kind") == "UNRESOLVED":
                unresolved.append({
                    "frame_id": caller_id,
                    "record_index": record_index,
                    "source_ref": record.get("source_ref"),
                    "unresolved_kind": record.get("unresolved_kind") or record.get("reason") or "ir_unresolved",
                    "evidence_ceiling": record.get("evidence_ceiling") or "requires_dependency_source",
                    "record": copy.deepcopy(record),
                })
            if record.get("kind") != "CALL":
                continue
            target_names = _targets(record)
            candidates = _resolve_names(target_names, by_name)
            ceiling, unresolved_kind = _edge_ceiling(record, candidates)
            status = (
                "ambiguous" if candidates and ceiling == "requires_deployment"
                else "resolved" if len(candidates) == 1
                else "ambiguous" if candidates
                else "unavailable"
            )
            edge_id = "edge-" + hashlib.sha256(
                f"call|{caller_id}|{record_index}|{record.get('source_ref')}".encode()
            ).hexdigest()[:20]
            edge = {
                "id": edge_id,
                "edge_kind": "call",
                "caller_frame_id": caller_id,
                "record_index": record_index,
                "source_ref": record.get("source_ref"),
                "call_kind": record.get("call_kind"),
                "target": record.get("target"),
                "target_names": target_names,
                "callee_candidates": candidates,
                "resolution_status": status,
                "evidence_ceiling": ceiling,
                "unresolved_kind": unresolved_kind,
                "caller_context": record.get("caller_context"),
                "callee_visible_caller": record.get("callee_visible_caller"),
                "execution_context": copy.deepcopy(record.get("execution_context")),
                "bindings": copy.deepcopy(record.get("bindings", [])),
                "principal_refs": copy.deepcopy(record.get("principal_refs", [])),
                "result_use": record.get("result_use"),
                "destination": record.get("destination"),
            }
            edges.append(edge)
            if status != "resolved":
                unresolved.append({
                    "frame_id": caller_id,
                    "record_index": record_index,
                    "edge_id": edge_id,
                    "source_ref": record.get("source_ref"),
                    "unresolved_kind": unresolved_kind or "multiple_static_candidates",
                    "evidence_ceiling": ceiling,
                    "candidate_frame_ids": candidates,
                })

        for application_index, application in enumerate(frame.get("modifier_applications", [])):
            ref = application.get("function_ref")
            candidates = [ref] if ref in by_id else _resolve_names([str(application.get("implementation") or application.get("name") or "")], by_name)
            ceiling = application.get("evidence_ceiling") or ("source_confirmable" if candidates else "requires_dependency_source")
            status = "resolved" if len(candidates) == 1 else "ambiguous" if candidates else "unavailable"
            edge_id = "edge-" + hashlib.sha256(
                f"modifier|{caller_id}|{application_index}|{application.get('source_ref', frame.get('source_ref'))}".encode()
            ).hexdigest()[:20]
            edge = {
                "id": edge_id,
                "edge_kind": "modifier_application",
                "caller_frame_id": caller_id,
                "record_index": None,
                "application_index": application_index,
                "source_ref": application.get("source_ref") or frame.get("source_ref"),
                "call_kind": "modifier",
                "target": application.get("implementation") or application.get("name"),
                "target_names": [value for value in [application.get("implementation"), application.get("name")] if value],
                "callee_candidates": candidates,
                "resolution_status": status,
                "evidence_ceiling": ceiling,
                "unresolved_kind": None if candidates else "missing_modifier_implementation",
                "caller_context": "preserved",
                "callee_visible_caller": "same_as_current_frame",
                "execution_context": {
                    "callee_visible_caller": "same_as_current_frame",
                    "storage_context": "same_as_current_frame",
                },
                "bindings": copy.deepcopy(application.get("arguments", [])),
                "principal_refs": [],
                "result_use": "modifier_application",
                "destination": None,
            }
            edges.append(edge)
            if status != "resolved":
                unresolved.append({
                    "frame_id": caller_id,
                    "application_index": application_index,
                    "edge_id": edge_id,
                    "source_ref": edge["source_ref"],
                    "unresolved_kind": edge["unresolved_kind"] or "multiple_modifier_candidates",
                    "evidence_ceiling": ceiling,
                    "candidate_frame_ids": candidates,
                })

    states = []
    for state in ir.get("states", []):
        states.append({
            "id": state.get("id"),
            "name": state.get("name"),
            "type": state.get("type"),
            "declaration": state.get("declaration"),
            "documentation": state.get("documentation"),
            "source_ref": state.get("source_ref"),
            "reader_function_refs": sorted(set(state.get("reader_function_refs", []))),
            "writer_function_refs": sorted(set(state.get("writer_function_refs", []))),
        })

    edges.sort(key=lambda item: (item.get("source_ref") or "", item["edge_kind"], item["id"]))
    unresolved.sort(key=lambda item: (item.get("source_ref") or "", item.get("frame_id") or "", item.get("edge_id") or ""))
    states.sort(key=lambda item: (item.get("source_ref") or "", item.get("name") or "", item.get("id") or ""))
    return {
        "schema_version": "authorization-evidence-index-v1",
        "project_id": project_id,
        "ir": {"schema_version": ir["schema_version"], "sha256": ir_sha256},
        "sources": copy.deepcopy(ir.get("sources", [])),
        "frames": [frame_summary(frame) for frame in sorted(frames, key=lambda item: item["id"])],
        "edges": edges,
        "states": states,
        "unresolved": unresolved,
        "metrics": {
            "frames": len(frames),
            "edges": len(edges),
            "resolved_edges": sum(edge["resolution_status"] == "resolved" for edge in edges),
            "ambiguous_edges": sum(edge["resolution_status"] == "ambiguous" for edge in edges),
            "unavailable_edges": sum(edge["resolution_status"] == "unavailable" for edge in edges),
            "states": len(states),
            "unresolved_records": len(unresolved),
        },
    }


def resolve_frames(ir: dict[str, Any], selector: str) -> dict[str, Any]:
    frames = ir.get("frames", [])
    exact = [frame for frame in frames if selector in {frame.get("id"), frame.get("name")}]
    matches = exact
    if not matches:
        needle = selector.casefold()
        matches = [
            frame for frame in frames
            if needle in str(frame.get("name", "")).casefold()
            or needle in str(frame.get("contract", "")).casefold()
        ]
    status = "resolved" if len(matches) == 1 else "ambiguous" if matches else "unavailable"
    return {"status": status, "selector": selector, "matches": matches}


def _adjacency(index: dict[str, Any], *, include_candidates: bool) -> tuple[dict[str, list[tuple[str, dict[str, Any]]]], dict[str, list[tuple[str, dict[str, Any]]]]]:
    forward: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    reverse: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    for edge in index.get("edges", []):
        if edge["resolution_status"] == "unavailable":
            continue
        if edge["resolution_status"] == "ambiguous" and not include_candidates:
            continue
        for callee in edge.get("callee_candidates", []):
            forward[edge["caller_frame_id"]].append((callee, edge))
            reverse[callee].append((edge["caller_frame_id"], edge))
    for mapping in (forward, reverse):
        for key in mapping:
            mapping[key].sort(key=lambda value: (value[0], value[1]["id"]))
    return forward, reverse


def shortest_path_union(index: dict[str, Any], start: str, goal: str, *, max_depth: int = 12) -> tuple[set[str], set[str]]:
    forward, _ = _adjacency(index, include_candidates=False)
    distance = {start: 0}
    predecessors: dict[str, list[tuple[str, str]]] = defaultdict(list)
    queue = deque([start])
    while queue:
        current = queue.popleft()
        depth = distance[current]
        if depth >= max_depth:
            continue
        for target, edge in forward.get(current, []):
            next_depth = depth + 1
            if target not in distance:
                distance[target] = next_depth
                predecessors[target].append((current, edge["id"]))
                queue.append(target)
            elif distance[target] == next_depth:
                predecessors[target].append((current, edge["id"]))
    if goal not in distance:
        return set(), set()
    frames = {goal}
    edges: set[str] = set()
    stack = [goal]
    while stack:
        current = stack.pop()
        if current == start:
            continue
        for previous, edge_id in predecessors[current]:
            edges.add(edge_id)
            if previous not in frames:
                frames.add(previous)
                stack.append(previous)
    return frames, edges


def _source_windows(frame_values: list[dict[str, Any]], source_lines: dict[str, list[str]]) -> list[dict[str, Any]]:
    ranges: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for frame in frame_values:
        source_ref = frame.get("source_ref")
        if not source_ref:
            continue
        source_id, start, end = parse_anchor(source_ref)
        ranges[source_id].append((start, end))
    windows: list[dict[str, Any]] = []
    for source_id, values in sorted(ranges.items()):
        merged: list[list[int]] = []
        for start, end in sorted(values):
            if merged and start <= merged[-1][1] + 1:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        lines = source_lines[source_id]
        for start, end in merged:
            windows.append({
                "source_id": source_id,
                "start": start,
                "end": end,
                "lines": [{"line": number, "text": lines[number - 1]} for number in range(start, end + 1)],
            })
    return windows


def build_baseline_closure(
    ir: dict[str, Any],
    index: dict[str, Any],
    focus: dict[str, Any],
    source_lines: dict[str, list[str]],
    *,
    max_depth: int = 12,
) -> dict[str, Any]:
    by_id = {frame["id"]: frame for frame in ir.get("frames", [])}
    seeds = list(dict.fromkeys(
        focus.get("entry_frame_ids", []) + focus.get("effect_frame_ids", []) + focus.get("support_frame_ids", [])
    ))
    missing = sorted(set(seeds) - set(by_id))
    if missing:
        raise ValueError(f"focus refers to missing frames: {missing}")
    selected = set(seeds)
    selected_edges: set[str] = set()
    disconnected = []
    for start in focus.get("entry_frame_ids", []):
        for goal in focus.get("effect_frame_ids", []):
            if start == goal:
                continue
            frames, edges = shortest_path_union(index, start, goal, max_depth=max_depth)
            if frames:
                selected.update(frames)
                selected_edges.update(edges)
            else:
                disconnected.append({"entry_frame_id": start, "effect_frame_id": goal})

    # Include exactly one static callee and resolved modifier implementations one hop from path/seed frames.
    for edge in index.get("edges", []):
        if edge["caller_frame_id"] not in selected or edge["resolution_status"] != "resolved":
            continue
        callee = edge["callee_candidates"][0]
        selected.add(callee)
        selected_edges.add(edge["id"])

    frames = [copy.deepcopy(by_id[frame_id]) for frame_id in sorted(selected)]
    edge_values = [copy.deepcopy(edge) for edge in index.get("edges", []) if edge["id"] in selected_edges]
    state_names = {
        name
        for frame in frames
        for name in frame.get("state_reads", []) + frame.get("state_writes", [])
    }
    states = [copy.deepcopy(state) for state in index.get("states", []) if state.get("name") in state_names]

    _, reverse = _adjacency(index, include_candidates=True)
    ancestor_ids: set[str] = set()
    for seed in seeds:
        queue = deque([(seed, 0)])
        visited = {seed}
        while queue:
            current, depth = queue.popleft()
            if depth >= max_depth:
                continue
            for caller, _edge in reverse.get(current, []):
                if caller in visited:
                    continue
                visited.add(caller)
                if by_id[caller].get("external_entry"):
                    ancestor_ids.add(caller)
                queue.append((caller, depth + 1))

    unresolved = [
        copy.deepcopy(value)
        for value in index.get("unresolved", [])
        if value.get("frame_id") in selected
    ]
    return {
        "schema_version": "authorization-evidence-closure-v1",
        "focus": copy.deepcopy(focus),
        "algorithm": {
            "max_depth": max_depth,
            "path_rule": "union_of_all_resolved_shortest_paths",
            "support_rule": "one_hop_unique_static_callees_and_modifier_implementations",
            "state_rule": "full_project_reader_writer_summaries_for_selected_state_names",
            "ancestor_rule": "external_entry_summaries_reaching_focus_within_depth",
        },
        "frames": frames,
        "edges": edge_values,
        "states": states,
        "external_ancestor_summaries": [frame_summary(by_id[frame_id]) for frame_id in sorted(ancestor_ids)],
        "unresolved": unresolved,
        "disconnected_focus_pairs": disconnected,
        "source_windows": _source_windows(frames, source_lines),
        "metrics": {
            "seed_frames": len(seeds),
            "closure_frames": len(frames),
            "closure_edges": len(edge_values),
            "states": len(states),
            "external_ancestors": len(ancestor_ids),
            "unresolved": len(unresolved),
            "disconnected_pairs": len(disconnected),
        },
    }


def path_query(
    ir: dict[str, Any],
    index: dict[str, Any],
    starts: list[str],
    goals: list[str],
    *,
    max_depth: int = 12,
    include_candidates: bool = True,
    limit: int = 20,
) -> dict[str, Any]:
    by_id = {frame["id"]: frame for frame in ir.get("frames", [])}
    forward, _ = _adjacency(index, include_candidates=include_candidates)
    goal_set = set(goals)
    paths: list[dict[str, Any]] = []
    queue: deque[tuple[list[str], list[dict[str, Any]]]] = deque((([start], [])) for start in starts)
    while queue and (limit == 0 or len(paths) < limit):
        frame_path, edge_path = queue.popleft()
        current = frame_path[-1]
        if current in goal_set:
            paths.append({
                "frame_ids": frame_path,
                "frames": [frame_summary(by_id[frame_id]) for frame_id in frame_path],
                "edges": edge_path,
                "path_status": "resolved" if all(edge["resolution_status"] == "resolved" for edge in edge_path) else "ambiguous",
            })
            continue
        if len(edge_path) >= max_depth:
            continue
        for target, edge in forward.get(current, []):
            if target in frame_path:
                continue
            queue.append((frame_path + [target], edge_path + [copy.deepcopy(edge)]))
    return {
        "status": "resolved" if paths and all(path["path_status"] == "resolved" for path in paths) else "ambiguous" if paths else "unavailable",
        "evidence_ceiling": "source_confirmable" if paths else "requires_dependency_source",
        "starts": starts,
        "goals": goals,
        "max_depth": max_depth,
        "include_candidates": include_candidates,
        "paths": paths,
        "page": {"returned": len(paths), "limit": limit, "truncated": bool(limit and len(paths) == limit)},
    }

