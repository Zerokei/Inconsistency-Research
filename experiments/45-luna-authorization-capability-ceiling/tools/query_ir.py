#!/usr/bin/env python3
"""Deterministic read-only queries over authorization-program-ir-v4.

The interface intentionally returns source facts, not vulnerability labels.  It
is used inside an isolated model workspace whose ``sources/`` directory stores
the registered Solidity files as ``S1.sol``, ``S2.sol``, ... in IR order.
"""

from __future__ import annotations

import argparse
from collections import deque
import json
from pathlib import Path
import re
import sys
from typing import Any, Iterable


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def dump(value: Any) -> None:
    json.dump(value, sys.stdout, indent=2, sort_keys=True, ensure_ascii=False)
    sys.stdout.write("\n")


def bounded(values: list[Any], limit: int) -> tuple[list[Any], dict[str, Any]]:
    if limit < 0:
        raise ValueError("--limit must be zero (all) or a positive integer")
    selected = values if limit == 0 else values[:limit]
    return selected, {
        "returned": len(selected),
        "total": len(values),
        "truncated": bool(limit and len(values) > limit),
        "request_all_hint": "repeat with --limit 0" if limit and len(values) > limit else None,
    }


def record_text(record: dict[str, Any]) -> str:
    return json.dumps(record, sort_keys=True, ensure_ascii=False)


def frame_text(frame: dict[str, Any]) -> str:
    header = " ".join(
        str(frame.get(key, ""))
        for key in ("id", "name", "contract", "visibility", "source_ref")
    )
    return header + " " + " ".join(record_text(record) for record in frame.get("records", []))


def resolve_frames(ir: dict[str, Any], selector: str) -> list[dict[str, Any]]:
    frames = ir.get("frames", [])
    exact = [
        frame
        for frame in frames
        if selector in {frame.get("id"), frame.get("name")}
    ]
    if exact:
        return exact
    needle = selector.casefold()
    return [
        frame
        for frame in frames
        if needle in str(frame.get("name", "")).casefold()
        or needle in str(frame.get("contract", "")).casefold()
    ]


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
        "external_entry": frame.get("external_entry"),
        "source_ref": frame.get("source_ref"),
        "modifiers": frame.get("modifiers", []),
        "record_kinds": dict(sorted(kinds.items())),
        "state_reads": frame.get("state_reads", []),
        "state_writes": frame.get("state_writes", []),
    }


def call_targets(record: dict[str, Any]) -> list[str]:
    if record.get("kind") != "CALL":
        return []
    values: list[str] = []
    for value in record.get("static_target_candidates", []):
        if isinstance(value, str) and value:
            values.append(value)
    target = record.get("target")
    if isinstance(target, str) and target and target not in values:
        values.append(target)
    return values


def graph(ir: dict[str, Any]) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    by_name = {str(frame.get("name")): frame for frame in ir.get("frames", [])}
    forward: dict[str, set[str]] = {name: set() for name in by_name}
    reverse: dict[str, set[str]] = {name: set() for name in by_name}
    for frame in ir.get("frames", []):
        source = str(frame.get("name"))
        for record in frame.get("records", []):
            for target in call_targets(record):
                if target not in by_name:
                    continue
                forward[source].add(target)
                reverse[target].add(source)
    return forward, reverse


def cmd_overview(ir: dict[str, Any], args: argparse.Namespace) -> None:
    frames = ir.get("frames", [])
    entries = sorted(
        (frame_summary(frame) for frame in frames if frame.get("external_entry")),
        key=lambda value: (str(value["contract"]), str(value["name"])),
    )
    selected, page = bounded(entries, args.limit)
    relations = ir.get("relations", {})
    dump({
        "schema_version": ir.get("schema_version"),
        "sources": ir.get("sources", []),
        "metrics": ir.get("metrics", {}),
        "counts": {
            "frames": len(frames),
            "states": len(ir.get("states", [])),
            "external_entries": len(entries),
            "relation_groups": {
                key: len(value) if isinstance(value, list) else None
                for key, value in sorted(relations.items())
            },
        },
        "external_entries": selected,
        "page": page,
    })


def cmd_entries(ir: dict[str, Any], args: argparse.Namespace) -> None:
    needle = args.text.casefold() if args.text else None
    values = [
        frame_summary(frame)
        for frame in ir.get("frames", [])
        if frame.get("external_entry")
        and (not needle or needle in frame_text(frame).casefold())
    ]
    values.sort(key=lambda value: (str(value["contract"]), str(value["name"])))
    selected, page = bounded(values, args.limit)
    dump({"entries": selected, "page": page})


def cmd_frames(ir: dict[str, Any], args: argparse.Namespace) -> None:
    values = resolve_frames(ir, args.selector) if args.selector else list(ir.get("frames", []))
    summaries = sorted(
        (frame_summary(frame) for frame in values),
        key=lambda value: (str(value["contract"]), str(value["name"]), str(value["id"])),
    )
    selected, page = bounded(summaries, args.limit)
    dump({"frames": selected, "page": page})


def cmd_frame(ir: dict[str, Any], args: argparse.Namespace) -> None:
    values = resolve_frames(ir, args.selector)
    selected, page = bounded(values, args.limit)
    dump({"matches": selected, "page": page})


def cmd_search(ir: dict[str, Any], args: argparse.Namespace) -> None:
    needle = args.text.casefold()
    kind = args.kind.upper() if args.kind else None
    values: list[dict[str, Any]] = []
    for frame in ir.get("frames", []):
        if needle in " ".join(
            str(frame.get(key, "")) for key in ("name", "contract", "source_ref")
        ).casefold() and not kind:
            values.append({"match_scope": "frame", "frame": frame_summary(frame)})
        for index, record in enumerate(frame.get("records", [])):
            if kind and str(record.get("kind", "")).upper() != kind:
                continue
            if needle not in record_text(record).casefold():
                continue
            values.append({
                "match_scope": "record",
                "frame_id": frame.get("id"),
                "frame_name": frame.get("name"),
                "record_index": index,
                "record": record,
            })
    selected, page = bounded(values, args.limit)
    dump({"query": {"text": args.text, "kind": kind}, "matches": selected, "page": page})


def neighborhood(ir: dict[str, Any], selector: str, direction: str) -> dict[str, Any]:
    selected = resolve_frames(ir, selector)
    forward, reverse = graph(ir)
    edge_map = forward if direction == "callees" else reverse
    values = []
    for frame in selected:
        name = str(frame.get("name"))
        neighbor_names = sorted(edge_map.get(name, set()))
        values.append({
            "frame": frame_summary(frame),
            direction: [frame_summary(match) for match in ir.get("frames", []) if match.get("name") in neighbor_names],
        })
    return {"selector": selector, "matches": values}


def cmd_callers(ir: dict[str, Any], args: argparse.Namespace) -> None:
    dump(neighborhood(ir, args.selector, "callers"))


def cmd_callees(ir: dict[str, Any], args: argparse.Namespace) -> None:
    dump(neighborhood(ir, args.selector, "callees"))


def cmd_expand(ir: dict[str, Any], args: argparse.Namespace) -> None:
    selected = resolve_frames(ir, args.selector)
    if not selected:
        dump({"selector": args.selector, "matches": [], "frames": []})
        return
    forward, reverse = graph(ir)
    by_name = {str(frame.get("name")): frame for frame in ir.get("frames", [])}
    queue = deque((str(frame.get("name")), 0) for frame in selected)
    seen: dict[str, int] = {}
    while queue:
        name, depth = queue.popleft()
        if name in seen and seen[name] <= depth:
            continue
        seen[name] = depth
        if depth >= args.depth:
            continue
        for adjacent in sorted(forward.get(name, set()) | reverse.get(name, set())):
            queue.append((adjacent, depth + 1))
    values = [
        {"distance": seen[name], "frame": frame_summary(by_name[name])}
        for name in sorted(seen, key=lambda value: (seen[value], value))
        if name in by_name
    ]
    selected_values, page = bounded(values, args.limit)
    dump({"selector": args.selector, "depth": args.depth, "frames": selected_values, "page": page})


def cmd_trace(ir: dict[str, Any], args: argparse.Namespace) -> None:
    starts = [str(frame.get("name")) for frame in resolve_frames(ir, args.start)]
    goals = {str(frame.get("name")) for frame in resolve_frames(ir, args.end)}
    forward, _ = graph(ir)
    paths: list[list[str]] = []
    queue: deque[list[str]] = deque([[start] for start in starts])
    visited_depth: dict[str, int] = {}
    while queue and (args.limit == 0 or len(paths) < args.limit):
        path = queue.popleft()
        current = path[-1]
        depth = len(path) - 1
        if current in goals:
            paths.append(path)
            continue
        if depth >= args.max_depth:
            continue
        if current in visited_depth and visited_depth[current] < depth:
            continue
        visited_depth[current] = depth
        for target in sorted(forward.get(current, set())):
            if target not in path:
                queue.append(path + [target])
    dump({
        "from": args.start,
        "to": args.end,
        "resolved_starts": starts,
        "resolved_goals": sorted(goals),
        "max_depth": args.max_depth,
        "paths": paths,
        "path_count": len(paths),
    })


def cmd_state(ir: dict[str, Any], args: argparse.Namespace) -> None:
    needle = args.text.casefold()
    states = [state for state in ir.get("states", []) if needle in record_text(state).casefold()]
    frames = []
    for frame in ir.get("frames", []):
        records = [
            {"record_index": index, "record": record}
            for index, record in enumerate(frame.get("records", []))
            if record.get("kind") in {"READ", "WRITE", "EFFECT", "BIND"}
            and needle in record_text(record).casefold()
        ]
        header_match = any(
            needle in record_text(value).casefold()
            for value in (frame.get("state_reads", []), frame.get("state_writes", []))
        )
        if records or header_match:
            frames.append({"frame": frame_summary(frame), "matching_records": records})
    selected, page = bounded(frames, args.limit)
    dump({"query": args.text, "states": states, "frames": selected, "page": page})


def cmd_modifiers(ir: dict[str, Any], args: argparse.Namespace) -> None:
    needle = args.text.casefold() if args.text else None
    values = []
    for frame in ir.get("frames", []):
        applications = frame.get("modifier_applications", [])
        if needle:
            applications = [value for value in applications if needle in record_text(value).casefold()]
        if applications:
            values.append({"frame": frame_summary(frame), "modifier_applications": applications})
    selected, page = bounded(values, args.limit)
    dump({"query": args.text, "matches": selected, "page": page})


def cmd_compare(ir: dict[str, Any], args: argparse.Namespace) -> None:
    left = resolve_frames(ir, args.left)
    right = resolve_frames(ir, args.right)
    dump({
        "left_selector": args.left,
        "right_selector": args.right,
        "left": left,
        "right": right,
    })


def cmd_source(ir: dict[str, Any], args: argparse.Namespace) -> None:
    if not re.fullmatch(r"S[1-9][0-9]*", args.source):
        raise ValueError("--source must look like S1")
    source_ids = {item.get("id") for item in ir.get("sources", [])}
    if args.source not in source_ids:
        raise ValueError(f"unknown source id: {args.source}")
    path = args.sources_root / f"{args.source}.sol"
    lines = path.read_text(encoding="utf-8").splitlines()
    start = max(1, args.start)
    end = min(len(lines), args.end)
    if start > end:
        raise ValueError("source window is empty")
    dump({
        "source": args.source,
        "start": start,
        "end": end,
        "line_count": len(lines),
        "lines": [
            {"line": number, "text": lines[number - 1]}
            for number in range(start, end + 1)
        ],
    })


def add_limit(parser: argparse.ArgumentParser, default: int = 50) -> None:
    parser.add_argument("--limit", type=int, default=default, help="0 returns all matches")


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    root.add_argument("--ir", type=Path, default=Path("ir/authorization-ir-v4.json"))
    root.add_argument("--sources-root", type=Path, default=Path("sources"))
    commands = root.add_subparsers(dest="command", required=True)

    item = commands.add_parser("overview")
    add_limit(item, 40)
    item.set_defaults(run=cmd_overview)

    item = commands.add_parser("entries")
    item.add_argument("--text")
    add_limit(item)
    item.set_defaults(run=cmd_entries)

    item = commands.add_parser("frames")
    item.add_argument("--selector")
    add_limit(item)
    item.set_defaults(run=cmd_frames)

    item = commands.add_parser("frame")
    item.add_argument("--selector", required=True)
    add_limit(item, 0)
    item.set_defaults(run=cmd_frame)

    item = commands.add_parser("search")
    item.add_argument("--text", required=True)
    item.add_argument("--kind", choices=["READ", "BIND", "CHECK", "CALL", "WRITE", "EFFECT", "RETURN", "UNRESOLVED"])
    add_limit(item)
    item.set_defaults(run=cmd_search)

    for name, runner in (("callers", cmd_callers), ("callees", cmd_callees)):
        item = commands.add_parser(name)
        item.add_argument("--selector", required=True)
        item.set_defaults(run=runner)

    item = commands.add_parser("expand")
    item.add_argument("--selector", required=True)
    item.add_argument("--depth", type=int, default=2)
    add_limit(item, 0)
    item.set_defaults(run=cmd_expand)

    item = commands.add_parser("trace")
    item.add_argument("--from", dest="start", required=True)
    item.add_argument("--to", dest="end", required=True)
    item.add_argument("--max-depth", type=int, default=12)
    add_limit(item, 20)
    item.set_defaults(run=cmd_trace)

    item = commands.add_parser("state")
    item.add_argument("--text", required=True)
    add_limit(item)
    item.set_defaults(run=cmd_state)

    item = commands.add_parser("modifiers")
    item.add_argument("--text")
    add_limit(item)
    item.set_defaults(run=cmd_modifiers)

    item = commands.add_parser("compare")
    item.add_argument("--left", required=True)
    item.add_argument("--right", required=True)
    item.set_defaults(run=cmd_compare)

    item = commands.add_parser("source")
    item.add_argument("--source", required=True)
    item.add_argument("--start", type=int, required=True)
    item.add_argument("--end", type=int, required=True)
    item.set_defaults(run=cmd_source)

    return root


def main() -> int:
    args = parser().parse_args()
    ir = load_json(args.ir)
    if ir.get("schema_version") != "authorization-program-ir-v4":
        raise ValueError("query interface requires authorization-program-ir-v4")
    args.run(ir, args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

