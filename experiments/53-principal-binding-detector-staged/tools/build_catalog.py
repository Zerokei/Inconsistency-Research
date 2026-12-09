#!/usr/bin/env python3
"""Build deterministic effect/decision catalogs from authorization IR v4."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from common53 import EXP_DIR, load_json, sha256_file, stable_id, write_json
from ir_semantics import (
    IRGraph,
    assertion,
    effect_kind,
    effect_subjects,
    is_sensitive_call,
    known_address_names,
    record_principals,
)


IR_INDEX = EXP_DIR / "results/ir-index-v1.json"
OUTPUT_ROOT = EXP_DIR / "results/catalog-v1"
INDEX_PATH = EXP_DIR / "results/catalog-index-v1.json"


def sensitivity_signals(frame: dict[str, Any], record: dict[str, Any], kind: str) -> list[str]:
    signals = {f"effect_kind:{kind}", f"record_kind:{record['kind'].lower()}"}
    if frame.get("external_entry"):
        signals.add("direct_external_entry")
    if record.get("kind") == "WRITE":
        signals.add("persistent_state_write")
    if kind == "asset_movement":
        signals.add("asset_or_entitlement_change")
    if kind == "authority_state_change":
        signals.add("authorization_state_change")
    if kind in {"capability_use", "external_call"}:
        signals.add("external_capability")
    return sorted(signals)


def build_effects(graph: IRGraph) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    effects: list[dict[str, Any]] = []
    effects_by_frame: dict[str, list[str]] = {}
    seen: set[tuple[str, str, str, str]] = set()
    for frame in graph.ir["frames"]:
        known = known_address_names(frame)
        entries = graph.reachable_entries(frame["id"])
        if not entries:
            continue
        for record in frame["records"]:
            if record.get("kind") not in {"WRITE", "EFFECT"} and not is_sensitive_call(record):
                continue
            key = (
                frame["id"],
                record.get("kind", ""),
                record.get("source_ref", ""),
                str(record.get("target") or record.get("statement") or ""),
            )
            if key in seen:
                continue
            seen.add(key)
            kind = effect_kind(record)
            effect_id = stable_id("effect", graph.project_id, *key)
            affected, beneficiary, value = effect_subjects(record, known)
            object_expression = str(record.get("target") or record.get("statement") or frame["name"])
            item = {
                "effect_id": effect_id,
                "kind": kind,
                "object_expression": object_expression,
                "affected_subject_expression": affected,
                "beneficiary_expression": beneficiary,
                "value_expression": value,
                "conditions": [],
                "reachable_entry_refs": [f"entry:{entry}" for entry in entries],
                "sensitivity_signals": sensitivity_signals(frame, record, kind),
                "source_refs": [graph.source_ref(record["source_ref"])],
            }
            effects.append(item)
            effects_by_frame.setdefault(frame["id"], []).append(effect_id)
    return sorted(effects, key=lambda row: row["effect_id"]), effects_by_frame


def downstream_effects(graph: IRGraph, frame_id: str, effects_by_frame: dict[str, list[str]]) -> list[str]:
    result: set[str] = set()
    for target_id in graph.forward_closure(frame_id):
        result.update(effects_by_frame.get(target_id, []))
    return sorted(result)


def build_decisions(graph: IRGraph, effects_by_frame: dict[str, list[str]]) -> list[dict[str, Any]]:
    decisions: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for frame in graph.ir["frames"]:
        if not graph.reachable_entries(frame["id"]):
            continue
        known = known_address_names(frame)
        for record in frame["records"]:
            if record.get("kind") != "CHECK" or not record.get("result_consumed"):
                continue
            if record.get("enforcement") not in {"reverting_guard", "early_return_guard", "branch_only", "modifier_gate"}:
                continue
            key = (frame["id"], record.get("source_ref", ""), record.get("condition", ""))
            if key in seen:
                continue
            seen.add(key)
            source_peers = [
                peer
                for peer in frame["records"]
                if peer.get("source_ref") == record.get("source_ref") and peer.get("kind") == "CALL"
            ]
            subjects = set(record_principals(record, known))
            for peer in source_peers:
                subjects.update(record_principals(peer, known))
            consumer_refs = sorted(set(record.get("controls", [])) | set(downstream_effects(graph, frame["id"], effects_by_frame)))
            condition = str(record.get("condition") or record.get("source_context") or "unknown")
            decisions.append({
                "decision_id": stable_id("decision", graph.project_id, *key),
                "kind": "allow_deny",
                "result_expression": condition,
                "governed_operation": frame["name"],
                "subject_expressions": sorted(subjects),
                "consumer_refs": consumer_refs,
                "conditions": [assertion(condition, "source_fact", [record["source_ref"]])],
                "source_refs": [graph.source_ref(record["source_ref"])],
            })
    return sorted(decisions, key=lambda row: row["decision_id"])


def build_catalog(ir: dict[str, Any], index_row: dict[str, Any], ir_sha256: str) -> dict[str, Any]:
    graph = IRGraph(ir, index_row)
    effects, by_frame = build_effects(graph)
    decisions = build_decisions(graph, by_frame)
    unresolved = []
    for frame in ir["frames"]:
        for record in frame["records"]:
            if record.get("kind") == "UNRESOLVED":
                unresolved.append(assertion(
                    f"{record.get('unresolved_kind', 'boundary')}: {record.get('reason', record.get('statement', 'unknown'))}",
                    "unknown",
                    [record.get("source_ref", "")],
                ))
    return {
        "schema_version": "effect-decision-catalog-v1",
        "project_ref": ir["project_id"],
        "ir_snapshot_sha256": ir_sha256,
        "effects": effects,
        "decisions": decisions,
        "unresolved_boundaries": unresolved,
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
        catalog = build_catalog(load_json(ir_path), row, row["ir"]["sha256"])
        output = OUTPUT_ROOT / f"{row['project_id']}.json"
        write_json(output, catalog, check=args.check)
        rows.append({
            "project_id": row["project_id"],
            "path": str(output.relative_to(EXP_DIR.parents[1])),
            "sha256": sha256_file(output),
            "effect_count": len(catalog["effects"]),
            "decision_count": len(catalog["decisions"]),
            "unresolved_boundary_count": len(catalog["unresolved_boundaries"]),
        })
    result = {
        "schema_version": "effect-decision-catalog-index-v1",
        "ir_index": {"path": str(IR_INDEX.relative_to(EXP_DIR.parents[1])), "sha256": sha256_file(IR_INDEX)},
        "projects": rows,
        "model_calls": 0,
    }
    write_json(INDEX_PATH, result, check=args.check)
    print(json.dumps({"projects": len(rows), "effects": sum(r["effect_count"] for r in rows), "decisions": sum(r["decision_count"] for r in rows)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

