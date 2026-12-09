#!/usr/bin/env python3
"""Read-only, label-free evidence queries over IR v4 and evidence-index-v1."""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import copy
import json
from pathlib import Path
import sys
from typing import Any

from common50 import load_json, parse_anchor
from evidence_index import frame_summary, path_query, resolve_frames


def dump(value: Any) -> None:
    json.dump(value, sys.stdout, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    sys.stdout.write("\n")


def bounded(values: list[Any], limit: int) -> tuple[list[Any], dict[str, Any]]:
    if limit < 0:
        raise ValueError("limit must be zero or positive")
    selected = values if limit == 0 else values[:limit]
    return selected, {
        "returned": len(selected),
        "total": len(values),
        "truncated": bool(limit and len(values) > limit),
        "next_offset": len(selected) if limit and len(values) > limit else None,
    }


def source_window(frame: dict[str, Any], sources_root: Path) -> dict[str, Any] | None:
    ref = frame.get("source_ref")
    if not ref:
        return None
    source_id, start, end = parse_anchor(ref)
    lines = (sources_root / f"{source_id}.sol").read_text(encoding="utf-8").splitlines()
    return {
        "source_id": source_id,
        "start": start,
        "end": end,
        "lines": [{"line": number, "text": lines[number - 1]} for number in range(start, end + 1)],
    }


def common_status(status: str, *, ceiling: str = "source_confirmable", unresolved_kind: str | None = None) -> dict[str, Any]:
    return {"status": status, "evidence_ceiling": ceiling, "unresolved_kind": unresolved_kind}


def cmd_frame(ir: dict[str, Any], index: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    resolution = resolve_frames(ir, args.selector)
    matches = []
    for frame in resolution["matches"]:
        value = copy.deepcopy(frame)
        if args.include_source:
            value["source_window"] = source_window(frame, args.sources_root)
        matches.append(value)
    ceiling = "source_confirmable" if matches else "requires_dependency_source"
    return {
        **common_status(resolution["status"], ceiling=ceiling, unresolved_kind=None if matches else "frame_not_in_registered_source"),
        "selector": args.selector,
        "matches": matches,
    }


def _adjacency(index: dict[str, Any], *, include_candidates: bool) -> tuple[dict[str, list[tuple[str, dict[str, Any]]]], dict[str, list[tuple[str, dict[str, Any]]]]]:
    forward: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    reverse: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    for edge in index.get("edges", []):
        if edge["resolution_status"] == "unavailable":
            continue
        if edge["resolution_status"] == "ambiguous" and not include_candidates:
            continue
        for target in edge.get("callee_candidates", []):
            forward[edge["caller_frame_id"]].append((target, edge))
            reverse[target].append((edge["caller_frame_id"], edge))
    for values in (forward, reverse):
        for frame_id in values:
            values[frame_id].sort(key=lambda item: (item[0], item[1]["id"]))
    return forward, reverse


def _selectors(ir: dict[str, Any], selectors: list[str]) -> tuple[list[str], list[dict[str, Any]]]:
    ids: list[str] = []
    resolutions = []
    for selector in selectors:
        result = resolve_frames(ir, selector)
        resolutions.append({
            "selector": selector,
            "status": result["status"],
            "frame_ids": [frame["id"] for frame in result["matches"]],
        })
        for frame in result["matches"]:
            if frame["id"] not in ids:
                ids.append(frame["id"])
    return ids, resolutions


def cmd_expand(ir: dict[str, Any], index: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    starts, resolutions = _selectors(ir, args.selector)
    by_id = {frame["id"]: frame for frame in ir.get("frames", [])}
    forward, reverse = _adjacency(index, include_candidates=args.include_candidates)
    queue = deque((frame_id, 0) for frame_id in starts)
    distances: dict[str, int] = {}
    edge_ids: set[str] = set()
    while queue:
        current, depth = queue.popleft()
        if current in distances and distances[current] <= depth:
            continue
        distances[current] = depth
        if depth >= args.depth:
            continue
        candidates = []
        if args.direction in {"forward", "both"}:
            candidates.extend(forward.get(current, []))
        if args.direction in {"reverse", "both"}:
            candidates.extend(reverse.get(current, []))
        for adjacent, edge in candidates:
            edge_ids.add(edge["id"])
            queue.append((adjacent, depth + 1))
    frames = [
        {"distance": distances[frame_id], "frame": frame_summary(by_id[frame_id])}
        for frame_id in sorted(distances, key=lambda value: (distances[value], value))
    ]
    selected, page = bounded(frames, args.limit)
    visible_ids = {item["frame"]["id"] for item in selected}
    edges = [
        copy.deepcopy(edge) for edge in index.get("edges", [])
        if edge["id"] in edge_ids and edge["caller_frame_id"] in visible_ids
        and any(candidate in visible_ids for candidate in edge.get("callee_candidates", []))
    ]
    return {
        **common_status("resolved" if starts else "unavailable", ceiling="source_confirmable" if starts else "requires_dependency_source"),
        "selector_resolution": resolutions,
        "direction": args.direction,
        "depth": args.depth,
        "frames": selected,
        "edges": edges,
        "page": page,
    }


def cmd_trace(ir: dict[str, Any], index: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    starts, start_resolutions = _selectors(ir, args.start)
    goals, goal_resolutions = _selectors(ir, args.goal)
    value = path_query(
        ir,
        index,
        starts,
        goals,
        max_depth=args.max_depth,
        include_candidates=args.edge_policy == "include_candidates",
        limit=args.limit,
    )
    value["start_resolution"] = start_resolutions
    value["goal_resolution"] = goal_resolutions
    return value


def cmd_state(ir: dict[str, Any], index: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    needle = args.selector.casefold()
    exact = [state for state in index.get("states", []) if args.selector in {state.get("id"), state.get("name")}]
    states = exact or [
        state for state in index.get("states", [])
        if needle in str(state.get("name", "")).casefold()
        or needle in str(state.get("declaration", "")).casefold()
    ]
    by_id = {frame["id"]: frame for frame in ir.get("frames", [])}
    values = []
    for state in states:
        refs = sorted(set(state.get("reader_function_refs", []) + state.get("writer_function_refs", [])))
        frame_values = []
        for frame_id in refs:
            frame = by_id.get(frame_id)
            if not frame:
                continue
            records = [
                {"record_index": index_value, "record": record}
                for index_value, record in enumerate(frame.get("records", []))
                if record.get("kind") in {"READ", "WRITE", "BIND", "CHECK", "EFFECT"}
                and needle in json.dumps(record, ensure_ascii=False, sort_keys=True).casefold()
            ]
            frame_values.append({"frame": frame_summary(frame), "matching_records": records})
        values.append({"state": copy.deepcopy(state), "access_frames": frame_values})
    status = "resolved" if len(states) == 1 else "ambiguous" if states else "unavailable"
    return {
        **common_status(status, ceiling="source_confirmable" if states else "requires_dependency_source", unresolved_kind=None if states else "state_not_in_registered_source"),
        "selector": args.selector,
        "matches": values,
    }


def _frame_features(frame: dict[str, Any]) -> dict[str, Any]:
    checks = [record for record in frame.get("records", []) if record.get("kind") == "CHECK"]
    effects = [record for record in frame.get("records", []) if record.get("kind") in {"WRITE", "EFFECT"}]
    calls = [record for record in frame.get("records", []) if record.get("kind") == "CALL"]
    principals = sorted({value for record in frame.get("records", []) for value in record.get("principal_refs", [])})
    return {
        "frame": frame_summary(frame),
        "checks": checks,
        "effects": effects,
        "calls": calls,
        "principal_refs": principals,
    }


def cmd_compare(ir: dict[str, Any], index: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    left = resolve_frames(ir, args.left)
    right = resolve_frames(ir, args.right)
    status = "resolved" if left["status"] == right["status"] == "resolved" else "ambiguous" if left["matches"] and right["matches"] else "unavailable"
    left_features = [_frame_features(frame) for frame in left["matches"]]
    right_features = [_frame_features(frame) for frame in right["matches"]]
    diff = None
    if len(left_features) == len(right_features) == 1:
        lvalue, rvalue = left_features[0], right_features[0]
        diff = {
            "left_only_modifiers": sorted(set(str(value) for value in lvalue["frame"]["modifiers"]) - set(str(value) for value in rvalue["frame"]["modifiers"])),
            "right_only_modifiers": sorted(set(str(value) for value in rvalue["frame"]["modifiers"]) - set(str(value) for value in lvalue["frame"]["modifiers"])),
            "left_only_state_reads": sorted(set(lvalue["frame"]["state_reads"]) - set(rvalue["frame"]["state_reads"])),
            "right_only_state_reads": sorted(set(rvalue["frame"]["state_reads"]) - set(lvalue["frame"]["state_reads"])),
            "left_only_state_writes": sorted(set(lvalue["frame"]["state_writes"]) - set(rvalue["frame"]["state_writes"])),
            "right_only_state_writes": sorted(set(rvalue["frame"]["state_writes"]) - set(lvalue["frame"]["state_writes"])),
            "left_only_principals": sorted(set(lvalue["principal_refs"]) - set(rvalue["principal_refs"])),
            "right_only_principals": sorted(set(rvalue["principal_refs"]) - set(lvalue["principal_refs"])),
        }
    return {
        **common_status(status, ceiling="source_confirmable" if status != "unavailable" else "requires_dependency_source"),
        "left_selector": args.left,
        "right_selector": args.right,
        "left_status": left["status"],
        "right_status": right["status"],
        "left": left_features,
        "right": right_features,
        "mechanical_diff": diff,
        "note": "The comparison reports source facts only and does not choose an expected authorization policy.",
    }


def cmd_boundary(ir: dict[str, Any], index: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    resolution = resolve_frames(ir, args.frame)
    if resolution["status"] != "resolved":
        return {
            **common_status(resolution["status"], ceiling="requires_dependency_source" if not resolution["matches"] else "source_confirmable"),
            "frame_selector": args.frame,
            "frame_candidates": [frame_summary(frame) for frame in resolution["matches"]],
            "edges": [],
        }
    frame = resolution["matches"][0]
    edges = [
        copy.deepcopy(edge) for edge in index.get("edges", [])
        if edge["caller_frame_id"] == frame["id"] and edge.get("record_index") == args.record_index
    ]
    if not edges:
        return {
            **common_status("unavailable", ceiling="requires_dependency_source", unresolved_kind="call_record_not_indexed"),
            "frame": frame_summary(frame),
            "record_index": args.record_index,
            "edges": [],
        }
    edge = edges[0]
    by_id = {item["id"]: item for item in ir.get("frames", [])}
    return {
        **common_status(edge["resolution_status"], ceiling=edge["evidence_ceiling"], unresolved_kind=edge.get("unresolved_kind")),
        "frame": frame_summary(frame),
        "record_index": args.record_index,
        "edge": edge,
        "implementation_candidates": [frame_summary(by_id[value]) for value in edge.get("callee_candidates", []) if value in by_id],
    }


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    root.add_argument("--ir", type=Path, required=True)
    root.add_argument("--index", type=Path, required=True)
    root.add_argument("--sources-root", type=Path, required=True)
    commands = root.add_subparsers(dest="command", required=True)

    item = commands.add_parser("frame")
    item.add_argument("--selector", required=True)
    item.add_argument("--include-source", action="store_true")
    item.set_defaults(run=cmd_frame)

    item = commands.add_parser("expand")
    item.add_argument("--selector", action="append", required=True)
    item.add_argument("--direction", choices=["forward", "reverse", "both"], default="both")
    item.add_argument("--depth", type=int, default=2)
    item.add_argument("--include-candidates", action="store_true")
    item.add_argument("--limit", type=int, default=100)
    item.set_defaults(run=cmd_expand)

    item = commands.add_parser("trace")
    item.add_argument("--start", action="append", required=True)
    item.add_argument("--goal", action="append", required=True)
    item.add_argument("--max-depth", type=int, default=12)
    item.add_argument("--edge-policy", choices=["resolved_only", "include_candidates"], default="include_candidates")
    item.add_argument("--limit", type=int, default=20)
    item.set_defaults(run=cmd_trace)

    item = commands.add_parser("state")
    item.add_argument("--selector", required=True)
    item.set_defaults(run=cmd_state)

    item = commands.add_parser("compare")
    item.add_argument("--left", required=True)
    item.add_argument("--right", required=True)
    item.set_defaults(run=cmd_compare)

    item = commands.add_parser("boundary")
    item.add_argument("--frame", required=True)
    item.add_argument("--record-index", type=int, required=True)
    item.set_defaults(run=cmd_boundary)
    return root


def main() -> int:
    args = parser().parse_args()
    ir = load_json(args.ir)
    index = load_json(args.index)
    if ir.get("schema_version") != "authorization-program-ir-v4":
        raise ValueError("unexpected IR schema")
    if index.get("schema_version") != "authorization-evidence-index-v1":
        raise ValueError("unexpected evidence index schema")
    dump(args.run(ir, index, args))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

