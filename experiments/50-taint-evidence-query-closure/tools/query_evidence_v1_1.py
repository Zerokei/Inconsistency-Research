#!/usr/bin/env python3
"""Evidence query v1.1: add a compact, source-derived principal-binding audit."""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import copy
import json
from pathlib import Path
import re
import sys
from typing import Any

from common50 import load_json
from evidence_index import frame_summary, resolve_frames
import query_evidence as base


ROLE_HINTS = {
    "account", "actor", "admin", "beneficiary", "caller", "executor", "from", "holder",
    "operator", "owner", "recipient", "receiver", "sender", "spender", "subject", "to", "user",
}


def _substitute(value: str, environment: dict[str, str]) -> str:
    result = value
    for name, actual in sorted(environment.items(), key=lambda item: (-len(item[0]), item[0])):
        if actual == name:
            continue
        result = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", f"({actual})", result)
    return result


def _role_hint(name: str | None) -> str | None:
    if not name:
        return None
    normalized = re.sub(r"[^a-z0-9]+", "_", name.casefold()).strip("_")
    words = set(normalized.split("_"))
    matches = sorted(words & ROLE_HINTS)
    return matches[0] if matches else None


def _returned_principals(frame: dict[str, Any], environment: dict[str, str]) -> set[str]:
    return {
        _substitute(value, environment)
        for record in frame.get("records", [])
        if record.get("kind") == "RETURN"
        for value in record.get("principal_refs", [])
    }


def _edge_environment(edge: dict[str, Any], environment: dict[str, str]) -> dict[str, str]:
    result: dict[str, str] = {}
    if edge.get("caller_context") == "changes_to_calling_contract":
        result["msg.sender"] = edge.get("callee_visible_caller") or "immediate_calling_contract"
    elif "msg.sender" in environment:
        result["msg.sender"] = environment["msg.sender"]
    for binding in edge.get("bindings", []):
        formal = binding.get("formal")
        actual = binding.get("source_expression") or binding.get("actual")
        if formal and actual is not None:
            result[str(formal)] = _substitute(str(actual), environment)
    return result


def _same_location(left: str | None, right: str | None) -> bool:
    return bool(left and right and left == right)


def principal_audit(ir: dict[str, Any], index: dict[str, Any], selectors: list[str], depth: int, include_candidates: bool, limit: int) -> dict[str, Any]:
    starts, resolutions = base._selectors(ir, selectors)
    by_id = {frame["id"]: frame for frame in ir.get("frames", [])}
    edges_by_frame: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for edge in index.get("edges", []):
        if edge["resolution_status"] == "unavailable":
            continue
        if edge["resolution_status"] == "ambiguous" and not include_candidates:
            continue
        edges_by_frame[edge["caller_frame_id"]].append(edge)
    for values in edges_by_frame.values():
        values.sort(key=lambda item: (item.get("record_index") if isinstance(item.get("record_index"), int) else -1, item["id"]))

    queue = deque((frame_id, 0, {}, [frame_id]) for frame_id in starts)
    visited: set[tuple[str, tuple[tuple[str, str], ...]]] = set()
    facts: list[dict[str, Any]] = []
    role_bindings: list[dict[str, Any]] = []
    traversed_edges: list[dict[str, Any]] = []
    truncated = False

    while queue:
        frame_id, current_depth, environment, path = queue.popleft()
        key = (frame_id, tuple(sorted(environment.items())))
        if key in visited:
            continue
        visited.add(key)
        frame = by_id.get(frame_id)
        if not frame:
            continue
        frame_edges = edges_by_frame.get(frame_id, [])
        edges_at_record: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for edge in frame_edges:
            record_index = edge.get("record_index")
            edges_at_record[record_index if isinstance(record_index, int) else -1].append(edge)

        helper_principals: dict[int, set[str]] = defaultdict(set)
        for record_index, record in enumerate(frame.get("records", [])):
            if record.get("kind") != "CALL":
                continue
            for edge in edges_at_record.get(record_index, []):
                callee_env = _edge_environment(edge, environment)
                for candidate in edge.get("callee_candidates", []):
                    callee = by_id.get(candidate)
                    if callee:
                        helper_principals[record_index].update(_returned_principals(callee, callee_env))

        for record_index, record in enumerate(frame.get("records", [])):
            if record.get("kind") not in {"CHECK", "READ", "WRITE", "EFFECT", "CALL"}:
                continue
            principals = {_substitute(str(value), environment) for value in record.get("principal_refs", [])}
            for call_index, call_record in enumerate(frame.get("records", [])):
                if call_record.get("kind") != "CALL" or not _same_location(record.get("source_ref"), call_record.get("source_ref")):
                    continue
                principals.update(helper_principals.get(call_index, set()))
            fact = {
                "root_frame_id": path[0],
                "path": [by_id[value]["name"] for value in path if value in by_id],
                "frame_id": frame_id,
                "frame": frame["name"],
                "record_index": record_index,
                "kind": record["kind"],
                "source_ref": record.get("source_ref"),
                "statement": record.get("source_context") or record.get("statement"),
                "state": record.get("state") or record.get("target"),
                "root_principal_refs": sorted(principals),
            }
            facts.append(fact)
            if record.get("kind") == "CALL":
                for binding in record.get("bindings", []):
                    formal = binding.get("formal")
                    actual = binding.get("source_expression") or binding.get("actual")
                    if formal and actual is not None:
                        role_bindings.append({
                            "root_frame_id": path[0],
                            "path": fact["path"],
                            "frame": frame["name"],
                            "record_index": record_index,
                            "source_ref": record.get("source_ref"),
                            "target": record.get("target"),
                            "formal": formal,
                            "formal_role_hint": _role_hint(str(formal)),
                            "actual": str(actual),
                            "root_actual": _substitute(str(actual), environment),
                        })
            if len(facts) >= limit:
                truncated = True
                queue.clear()
                break

        if current_depth >= depth or truncated:
            continue
        for edge in frame_edges:
            for candidate in edge.get("callee_candidates", []):
                if candidate in path:
                    continue
                callee_env = _edge_environment(edge, environment)
                traversed_edges.append({
                    "edge_id": edge["id"],
                    "source_ref": edge.get("source_ref"),
                    "call_kind": edge.get("call_kind"),
                    "caller_frame_id": frame_id,
                    "callee_frame_id": candidate,
                    "callee_visible_caller": edge.get("callee_visible_caller"),
                    "resolution_status": edge.get("resolution_status"),
                    "root_bindings": callee_env,
                })
                queue.append((candidate, current_depth + 1, callee_env, [*path, candidate]))

    guard_facts = [value for value in facts if value["kind"] == "CHECK" and value["root_principal_refs"]]
    effect_facts = [value for value in facts if value["kind"] in {"WRITE", "EFFECT"} and value["root_principal_refs"]]
    differences = []
    seen_differences: set[tuple[Any, ...]] = set()
    for guard in guard_facts:
        for effect in effect_facts:
            if guard["root_frame_id"] != effect["root_frame_id"]:
                continue
            left = tuple(guard["root_principal_refs"])
            right = tuple(effect["root_principal_refs"])
            if left == right:
                continue
            key = (guard["source_ref"], left, effect["source_ref"], right)
            if key in seen_differences:
                continue
            seen_differences.add(key)
            differences.append({
                "guard_source_ref": guard["source_ref"],
                "guard_principals": list(left),
                "effect_source_ref": effect["source_ref"],
                "effect_principals": list(right),
                "note": "Mechanical principal-set difference only; it is not by itself a vulnerability judgment.",
            })
            if len(differences) >= 100:
                break
        if len(differences) >= 100:
            break

    status = "resolved" if starts else "unavailable"
    return {
        **base.common_status(status, ceiling="source_confirmable" if starts else "requires_dependency_source"),
        "selector_resolution": resolutions,
        "depth": depth,
        "include_candidates": include_candidates,
        "facts": facts,
        "role_bindings": role_bindings,
        "principal_set_differences": differences,
        "traversed_edges": traversed_edges,
        "page": {"returned": len(facts), "limit": limit, "truncated": truncated},
        "note": "This is a source-derived binding ledger. Differences and formal-role hints are neutral facts, not expected-policy claims.",
    }


def principal_main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ir", type=Path, required=True)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--sources-root", type=Path, required=True)
    parser.add_argument("principal-bindings")
    parser.add_argument("--selector", action="append", required=True)
    parser.add_argument("--depth", type=int, default=4)
    parser.add_argument("--include-candidates", action="store_true")
    parser.add_argument("--limit", type=int, default=500)
    args = parser.parse_args()
    if not 0 <= args.depth <= 12:
        raise ValueError("depth must be within 0..12")
    if not 1 <= args.limit <= 1000:
        raise ValueError("limit must be within 1..1000")
    ir = load_json(args.ir)
    index = load_json(args.index)
    if ir.get("schema_version") != "authorization-program-ir-v4":
        raise ValueError("unexpected IR schema")
    if index.get("schema_version") != "authorization-evidence-index-v1":
        raise ValueError("unexpected evidence index schema")
    base.dump(principal_audit(ir, index, args.selector, args.depth, args.include_candidates, args.limit))
    return 0


def main() -> int:
    if "principal-bindings" in sys.argv:
        return principal_main()
    return base.main()


if __name__ == "__main__":
    raise SystemExit(main())
