#!/usr/bin/env python3
"""Build deterministic principal-slot indexes from authorization IR v4."""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

from common53 import EXP_DIR, load_json, sha256_file, stable_id, write_json
from ir_semantics import (
    IRGraph,
    RUNTIME_ACTORS,
    infer_role,
    is_address_type,
    known_address_names,
    looks_like_address_expression,
    normalize_expression,
    record_principals,
)


IR_INDEX = EXP_DIR / "results/ir-index-v1.json"
OUTPUT_ROOT = EXP_DIR / "results/principal-slots-v1"
INDEX_PATH = EXP_DIR / "results/principal-slot-index-v1.json"


def add_slot(
    slots: dict[str, dict[str, Any]],
    graph: IRGraph,
    frame: dict[str, Any],
    expression: str,
    provenance: str,
    source_ref: str,
    *,
    declared_type: str | None = None,
    formal_name: str | None = None,
) -> None:
    normalized = normalize_expression(expression)
    if not normalized:
        return
    key = stable_id("slot", graph.project_id, frame["id"], normalized, provenance, formal_name or "")
    item = slots.get(key)
    if item is None:
        item = {
            "slot_id": key,
            "frame_ref": f"frame:{frame['id']}",
            "frame_name": frame["name"],
            "expression": expression,
            "normalized_expression": normalized,
            "role_hints": [],
            "provenance_kinds": [],
            "declared_types": [],
            "formal_names": [],
            "source_refs": [],
        }
        slots[key] = item
    role = infer_role(expression)
    if role not in item["role_hints"]:
        item["role_hints"].append(role)
    if provenance not in item["provenance_kinds"]:
        item["provenance_kinds"].append(provenance)
    if declared_type and declared_type not in item["declared_types"]:
        item["declared_types"].append(declared_type)
    if formal_name and formal_name not in item["formal_names"]:
        item["formal_names"].append(formal_name)
    ref = graph.source_ref(source_ref)
    if ref not in item["source_refs"]:
        item["source_refs"].append(ref)


def build_project(ir: dict[str, Any], index_row: dict[str, Any], ir_sha256: str) -> dict[str, Any]:
    graph = IRGraph(ir, index_row)
    slots: dict[str, dict[str, Any]] = {}
    bindings: list[dict[str, Any]] = []
    comparisons: list[dict[str, Any]] = []
    state_links: list[dict[str, Any]] = []
    state_address_names: set[str] = set()
    for state in ir.get("states", []):
        if is_address_type(state.get("type")) or looks_like_address_expression(state.get("name")):
            state_address_names.add(str(state.get("name")))

    for frame in ir["frames"]:
        known = known_address_names(frame) | state_address_names
        for parameter in frame.get("parameters", []):
            if is_address_type(parameter.get("type")):
                add_slot(slots, graph, frame, parameter["name"], "parameter", frame["source_ref"], declared_type=parameter.get("type"), formal_name=parameter["name"])
        for actor in RUNTIME_ACTORS:
            if any(actor in str(record.get("statement") or record.get("condition") or "") for record in frame["records"]):
                add_slot(slots, graph, frame, actor, "runtime_actor", frame["source_ref"])
        for record in frame["records"]:
            source_ref = record.get("source_ref") or frame["source_ref"]
            for expression in record_principals(record, known):
                provenance = "state" if normalize_expression(expression) in {normalize_expression(x) for x in state_address_names} else "record_principal"
                add_slot(slots, graph, frame, expression, provenance, source_ref)
            if record.get("kind") == "CALL":
                for binding in record.get("bindings", []):
                    actual_hint = str(binding.get("principal_expression") or binding.get("actual") or binding.get("source_expression") or "")
                    formal_hint = str(binding.get("formal") or "")
                    if not (
                        is_address_type(binding.get("formal_type"))
                        or binding.get("principal_expression")
                        or looks_like_address_expression(actual_hint, known)
                        or looks_like_address_expression(formal_hint, known)
                    ):
                        continue
                    actual = actual_hint
                    if not actual:
                        continue
                    add_slot(slots, graph, frame, actual, "call_binding", source_ref, declared_type=binding.get("formal_type"), formal_name=binding.get("formal"))
                    if formal_hint and looks_like_address_expression(formal_hint, known):
                        semantic_formal = f"formal({formal_hint})@{record.get('target') or 'callee'}"
                        add_slot(
                            slots,
                            graph,
                            frame,
                            semantic_formal,
                            "callee_formal_role",
                            source_ref,
                            declared_type=binding.get("formal_type"),
                            formal_name=formal_hint,
                        )
                    bindings.append({
                        "binding_id": stable_id("binding", graph.project_id, frame["id"], source_ref, record.get("target"), binding.get("position"), actual),
                        "caller_frame_ref": f"frame:{frame['id']}",
                        "callee_candidates": sorted({str(item) for item in record.get("static_target_candidates", [])}),
                        "target": str(record.get("target") or "unknown"),
                        "call_kind": str(record.get("call_kind") or "unknown"),
                        "caller_context": str(record.get("caller_context") or "unknown"),
                        "formal": str(binding.get("formal") or f"arg{binding.get('position', '?') }"),
                        "formal_type": str(binding.get("formal_type") or "unknown"),
                        "actual_expression": actual,
                        "position": int(binding.get("position", 0)),
                        "source_refs": [graph.source_ref(source_ref)],
                    })
                if "address" in {normalize_expression(item) for item in record.get("return_type_candidates", [])}:
                    statement = str(record.get("statement") or "")
                    assigned = re.search(r"(?:address(?:\s+payable)?\s+)?([A-Za-z_$][A-Za-z0-9_$]*)\s*=", statement)
                    if assigned:
                        add_slot(slots, graph, frame, assigned.group(1), "call_return", source_ref, declared_type="address")
            if record.get("kind") == "CHECK":
                subjects = record_principals(record, known)
                if len(subjects) >= 2:
                    comparisons.append({
                        "comparison_id": stable_id("comparison", graph.project_id, frame["id"], source_ref, record.get("condition")),
                        "frame_ref": f"frame:{frame['id']}",
                        "condition": str(record.get("condition") or record.get("source_context") or "unknown"),
                        "subject_expressions": subjects,
                        "enforcement": str(record.get("enforcement") or "unknown"),
                        "source_refs": [graph.source_ref(source_ref)],
                    })
            if record.get("kind") in {"READ", "WRITE"}:
                state = str(record.get("state") or record.get("target") or "")
                principals = record_principals(record, known)
                if state and (principals or state in state_address_names):
                    state_links.append({
                        "link_id": stable_id("state-link", graph.project_id, frame["id"], source_ref, record.get("kind"), state, principals),
                        "frame_ref": f"frame:{frame['id']}",
                        "access_kind": record["kind"].lower(),
                        "state_expression": state,
                        "principal_expressions": principals,
                        "source_refs": [graph.source_ref(source_ref)],
                    })

    for item in slots.values():
        for key in ("role_hints", "provenance_kinds", "declared_types", "formal_names"):
            item[key].sort()
        item["source_refs"].sort(key=lambda row: (row["source_id"], row["start_line"], row["end_line"]))

    return {
        "schema_version": "principal-slot-index-v1",
        "project_ref": ir["project_id"],
        "ir_snapshot_sha256": ir_sha256,
        "slots": sorted(slots.values(), key=lambda row: row["slot_id"]),
        "call_bindings": sorted(bindings, key=lambda row: row["binding_id"]),
        "comparisons": sorted(comparisons, key=lambda row: row["comparison_id"]),
        "state_links": sorted(state_links, key=lambda row: row["link_id"]),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    index = load_json(IR_INDEX)
    rows = []
    for row in index["projects"]:
        ir_path = EXP_DIR.parents[1] / row["ir"]["path"]
        if sha256_file(ir_path) != row["ir"]["sha256"]:
            raise RuntimeError(f"IR hash changed: {row['project_id']}")
        value = build_project(load_json(ir_path), row, row["ir"]["sha256"])
        output = OUTPUT_ROOT / f"{row['project_id']}.json"
        write_json(output, value, check=args.check)
        rows.append({
            "project_id": row["project_id"],
            "path": str(output.relative_to(EXP_DIR.parents[1])),
            "sha256": sha256_file(output),
            "slot_count": len(value["slots"]),
            "call_binding_count": len(value["call_bindings"]),
            "comparison_count": len(value["comparisons"]),
            "state_link_count": len(value["state_links"]),
        })
    result = {
        "schema_version": "principal-slot-index-bundle-v1",
        "ir_index": {"path": str(IR_INDEX.relative_to(EXP_DIR.parents[1])), "sha256": sha256_file(IR_INDEX)},
        "projects": rows,
        "model_calls": 0,
    }
    write_json(INDEX_PATH, result, check=args.check)
    print(json.dumps({"projects": len(rows), "slots": sum(r["slot_count"] for r in rows), "bindings": sum(r["call_binding_count"] for r in rows)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

