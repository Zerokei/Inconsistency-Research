#!/usr/bin/env python3
"""Build neutral focused packets for the expanded two-stage evaluation."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any

from common49 import (
    EXP_DIR,
    REPO_ROOT,
    canonical_bytes,
    load_json,
    relative,
    sha256_bytes,
    sha256_file,
    write_json,
)


P48_TOOLS = REPO_ROOT / "experiments/48-oracle-focused-two-stage/tools"
sys.path.insert(0, str(P48_TOOLS))
SPEC = importlib.util.spec_from_file_location("experiment48_prepare_helpers", P48_TOOLS / "prepare_inputs.py")
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load frozen experiment 48 packet helpers")
P48 = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = P48
SPEC.loader.exec_module(P48)


FOCUS_SPEC = EXP_DIR / "config/focus-spec-v1.json"
IR_INDEX = EXP_DIR / "results/ir-index-v1.json"
ORACLE = REPO_ROOT / "experiments/42-authorization-ir-v2-check-semantics/evaluation/oracle-v4.json"
DATASET_MANIFEST = REPO_ROOT / "datasets/manifest.json"
INPUT_ROOT = EXP_DIR / "inputs/focused-v1"
INPUT_INDEX = EXP_DIR / "results/input-index-v1.json"
INPUT_AUDIT = EXP_DIR / "results/input-audit-v1.json"
OPAQUE_MAP = EXP_DIR / "config/opaque-map-v1.json"


EXPECTED_HASHES = {
    IR_INDEX: "5bc0be9f0ae06288fec745696bb1385feb7e5b9eb12e83719928d972b64609e6",
    ORACLE: "b32f630c8dffb3c187042574578f4fe67044dbcb3419fcd504ff234b4ff048dd",
    DATASET_MANIFEST: "05eaa9e570c2808dcfffa402e8d2dafb760c5b1e4529d5480d571c01683564f9",
}


def task_id(item: dict[str, Any]) -> str:
    material = "|".join((
        "experiment49-focus-v1",
        item["case_id"],
        item["relation_kind"],
        item["relation_id"],
    ))
    return f"aclosure47-{hashlib.sha256(material.encode()).hexdigest()[:16]}"


def all_selected_ids(item: dict[str, Any]) -> list[str]:
    values = item["entry_frame_ids"] + item["effect_frame_ids"] + item["support_frame_ids"]
    return list(dict.fromkeys(values))


def source_map(project: dict[str, Any], ir: dict[str, Any]) -> dict[str, dict[str, Any]]:
    frozen = {}
    for source in project["registered_sources"]:
        path = REPO_ROOT / source["path"]
        if sha256_file(path) != source["sha256"]:
            raise RuntimeError(f"registered source changed: {source['path']}")
        lines = path.read_text(encoding="utf-8").splitlines()
        if len(lines) != source["line_count"]:
            raise RuntimeError(f"registered line count changed: {source['path']}")
        frozen[(source["sha256"], source["line_count"])] = {**source, "lines": lines}
    result = {}
    for ir_source in ir["sources"]:
        key = (ir_source["sha256"], ir_source["line_count"])
        if key not in frozen:
            raise RuntimeError(f"IR source is absent from registered source set: {project['case_id']} {ir_source['id']}")
        result[ir_source["id"]] = frozen[key]
    return result


def oracle_map() -> dict[tuple[str, str, str], dict[str, Any]]:
    value = load_json(ORACLE)
    result = {}
    for kind, key, id_key in (
        ("finding", "findings", "finding_id"),
        ("legal_control", "legal_neighbors", "control_id"),
    ):
        for row in value[key]:
            result[(kind, row["case_id"], row[id_key])] = row
    return result


def emit(path: Path, value: Any, check: bool) -> None:
    payload = canonical_bytes(value)
    if check:
        if not path.is_file() or path.read_bytes() != payload:
            raise RuntimeError(f"generated artifact differs: {relative(path)}")
        return
    write_json(path, value)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    # The generated IR index is already pinned by the focus spec; verify every
    # stable external parent here as well.
    for path, expected in EXPECTED_HASHES.items():
        if expected and sha256_file(path) != expected:
            raise RuntimeError(f"frozen parent changed: {relative(path)}")
    focus = load_json(FOCUS_SPEC)
    if focus.get("schema_version") != "expanded-oracle-focused-authorization-spec-v1":
        raise RuntimeError("unexpected focus spec schema")
    if len(focus.get("tasks", [])) != 28:
        raise RuntimeError("focus spec must contain 28 relations")
    index = load_json(IR_INDEX)
    projects = {row["case_id"]: row for row in index["projects"]}
    oracle = oracle_map()
    plan_values = [row["case_id"] for row in focus["tasks"]]
    relation_values = [row["relation_id"] for row in focus["tasks"]]

    input_rows = []
    opaque_rows = []
    audit_rows = []
    seen_tasks = set()
    for item in focus["tasks"]:
        project = projects[item["case_id"]]
        ir_path = REPO_ROOT / project["ir"]["path"]
        if sha256_file(ir_path) != project["ir"]["sha256"]:
            raise RuntimeError(f"frozen v4 IR changed: {item['case_id']}")
        ir = load_json(ir_path)
        frames_by_id = {frame["id"]: frame for frame in ir["frames"]}
        selected_ids = set(all_selected_ids(item))
        frames = P48.project_frames(ir, item)
        edges = [
            edge for edge in P48.call_graph(ir)
            if edge["caller_id"] in selected_ids and edge["callee_id"] in selected_ids
        ]
        states = P48.selected_states(ir, selected_ids)
        sources = source_map(project, ir)
        ranges = P48.merged_ranges(frames + states, sources)
        windows = P48.make_windows(ranges, sources)
        used_source_ids = sorted(ranges)
        opaque_id = task_id(item)
        if opaque_id in seen_tasks:
            raise RuntimeError("opaque task collision")
        seen_tasks.add(opaque_id)
        packet = {
            "schema_version": "oracle-focused-authorization-packet-v1",
            "task_id": opaque_id,
            "task": "Analyze the one organized authorization relation represented by these entry, effect, and support frames.",
            "evidence_note": (
                "All content is source-derived. Frame roles organize one candidate relation but do not imply that "
                "a vulnerability exists. No report, fixed code, expected policy, expected verdict, classification, "
                "or evaluator conclusion is supplied."
            ),
            "focus": {
                "entry_frame_ids": item["entry_frame_ids"],
                "effect_frame_ids": item["effect_frame_ids"],
                "support_frame_ids": item["support_frame_ids"],
            },
            "sources": [
                {
                    "id": source_id,
                    "display_path": Path(sources[source_id]["path"]).name,
                    "sha256": sources[source_id]["sha256"],
                    "line_count": sources[source_id]["line_count"],
                }
                for source_id in used_source_ids
            ],
            "relation": {"frames": frames, "call_edges": edges, "states": states},
            "source_windows": windows,
        }
        forbidden_keys = {
            "case_id", "relation_id", "relation_kind", "finding_id", "control_id",
            "expected_verdict", "manual_reason", "evidence_class", "oracle",
        }
        leaked_keys = sorted(forbidden_keys.intersection(P48.all_keys(packet)))
        packet_text = json.dumps(packet, ensure_ascii=False)
        leaked_values = sorted({
            value for value in plan_values + relation_values
            if value and value in packet_text
        })
        if leaked_keys or leaked_values:
            raise RuntimeError(f"model-visible evaluator leak: keys={leaked_keys}, values={leaked_values}")
        output = INPUT_ROOT / f"{opaque_id}.json"
        emit(output, packet, args.check)
        payload = canonical_bytes(packet)
        input_rows.append({
            "task_id": opaque_id,
            "arm": "FOCUS",
            "order": item["order"],
            "input": {"path": relative(output), "sha256": sha256_bytes(payload), "bytes": len(payload)},
            "relation_sha256": sha256_bytes(canonical_bytes(packet["relation"])),
            "source_payload_sha256": sha256_bytes(canonical_bytes({
                "sources": packet["sources"], "source_windows": packet["source_windows"]
            })),
        })
        opaque_rows.append({
            "task_id": opaque_id,
            "order": item["order"],
            "case_id": item["case_id"],
            "relation_kind": item["relation_kind"],
            "relation_id": item["relation_id"],
            "evidence_class": item["evidence_class"],
        })

        key = (item["relation_kind"], item["case_id"], item["relation_id"])
        required = oracle[key]["requirements"]
        selected_names = {frames_by_id[frame_id]["name"] for frame_id in selected_ids}
        missing_requirements = [row["id"] for row in required if row["frame"] not in selected_names]
        covered = {
            source_id: [(window["start"], window["end"]) for window in windows if window["source_id"] == source_id]
            for source_id in used_source_ids
        }
        uncovered = []
        for value in frames + states:
            source_id, start, end = P48.parse_anchor(value["source_ref"])
            if not any(left <= start and right >= end for left, right in covered.get(source_id, [])):
                uncovered.append(value.get("id", value.get("name", value["source_ref"])))
        stats = P48.relation_stats(frames, edges, states)
        audit_rows.append({
            "task_id": opaque_id,
            "order": item["order"],
            "case_id": item["case_id"],
            "relation_kind": item["relation_kind"],
            "relation_id": item["relation_id"],
            "evidence_class": item["evidence_class"],
            "selected_frame_ids": sorted(selected_ids),
            "oracle_requirement_ids": [row["id"] for row in required],
            "missing_oracle_requirement_ids": missing_requirements,
            "uncovered_source_items": uncovered,
            "leaked_keys": leaked_keys,
            "leaked_values": leaked_values,
            "relation_stats": stats,
            "focused_bytes": len(payload),
            "whole_ir_bytes": project["ir"]["bytes"],
            "compression_ratio_vs_whole_ir": round(len(payload) / project["ir"]["bytes"], 4),
            "pass": not missing_requirements and not uncovered and not leaked_keys and not leaked_values,
        })

    input_rows.sort(key=lambda row: row["order"])
    opaque_rows.sort(key=lambda row: row["order"])
    audit_rows.sort(key=lambda row: row["order"])
    focused_bytes = sum(row["input"]["bytes"] for row in input_rows)
    whole_ir_bytes = sum(row["whole_ir_bytes"] for row in audit_rows)
    summary = {
        "relations": 28,
        "findings": 18,
        "legal_controls": 10,
        "cross_contract_relations": sum(row["relation_stats"]["cross_contract_relation"] for row in audit_rows),
        "cross_file_relations": sum(row["relation_stats"]["cross_file_relation"] for row in audit_rows),
        "input_bytes": focused_bytes,
        "whole_ir_bytes_with_relation_multiplicity": whole_ir_bytes,
        "compression_ratio_vs_whole_ir": round(focused_bytes / whole_ir_bytes, 4),
    }
    model_index = {
        "schema_version": "expanded-oracle-focused-input-index-v1",
        "parents": {
            "focus_spec": {"path": relative(FOCUS_SPEC), "sha256": sha256_file(FOCUS_SPEC)},
            "ir_index": {"path": relative(IR_INDEX), "sha256": sha256_file(IR_INDEX)},
        },
        "model_visible_inputs": input_rows,
        "summary": summary,
    }
    failed = [row["task_id"] for row in audit_rows if not row["pass"]]
    audit = {
        "schema_version": "expanded-oracle-focused-input-audit-v1",
        "status": "pass" if not failed else "fail",
        "claim_boundary": (
            "This zero-model audit proves frozen frame identity, Oracle seed-frame coverage, exact registered-source "
            "integrity, source-window coverage, and evaluator-label isolation. It does not prove semantic sufficiency "
            "or model judgment quality."
        ),
        "checks": {
            "packets": f"{len(input_rows)}/28",
            "oracle_seed_frames_covered": f"{len(input_rows) - len(failed)}/28",
            "forbidden_field_leaks": sum(bool(row["leaked_keys"] or row["leaked_values"]) for row in audit_rows),
            "uncovered_source_items": sum(len(row["uncovered_source_items"]) for row in audit_rows),
        },
        "summary": summary,
        "tasks": audit_rows,
    }
    opaque = {
        "schema_version": "expanded-oracle-focused-opaque-map-v1",
        "model_visible": False,
        "rows": opaque_rows,
    }
    emit(INPUT_INDEX, model_index, args.check)
    emit(INPUT_AUDIT, audit, args.check)
    emit(OPAQUE_MAP, opaque, args.check)
    if failed:
        raise RuntimeError(f"input audit failed: {failed}")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
