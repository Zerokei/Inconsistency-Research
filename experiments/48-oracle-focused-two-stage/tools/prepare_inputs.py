#!/usr/bin/env python3
"""Build neutral, manually focused relation packets without model calls."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from common48 import (
    EXP_DIR,
    REPO_ROOT,
    canonical_bytes,
    load_json,
    parse_anchor,
    relative,
    sha256_bytes,
    sha256_file,
)


P46 = REPO_ROOT / "experiments/46-j-only-authorization-judgment"
P47 = REPO_ROOT / "experiments/47-actaint-closure-consumption"
FOCUS_SPEC = EXP_DIR / "config/focus-spec-v1.json"
PARENT_INDEX = P46 / "results/input-index-v1.json"
PARENT_SOURCE_SNAPSHOT = P46 / "results/source-snapshot-v1.json"
PARENT_EVIDENCE_AUDIT = P46 / "results/evidence-audit-v1.json"
PARENT_ORACLE = P46 / "evaluation/oracle-v1.json"
P47_INDEX = P47 / "results/input-index-v1.json"
P47_OPAQUE = P47 / "config/opaque-map-v1.json"
DATASET_MANIFEST = REPO_ROOT / "datasets/manifest.json"
INPUT_ROOT = EXP_DIR / "inputs/focused-v1"
INPUT_INDEX = EXP_DIR / "results/input-index-v1.json"
INPUT_AUDIT = EXP_DIR / "results/input-audit-v1.json"
OPAQUE_MAP = EXP_DIR / "config/opaque-map-v1.json"


EXPECTED_PARENT_HASHES = {
    PARENT_INDEX: "933ecdfc1975f7f04cd6c619a52dbbd1069c40bc98f276d95240e38762eb42fc",
    PARENT_SOURCE_SNAPSHOT: "055486467b353de250e3ed658141c36df70946a26e719820dfc2546c0d3f9ad5",
    PARENT_EVIDENCE_AUDIT: "e04c3acd8490cd33cab9f8e7031653f2b0a5e6115e7b083be7c581a5a717bf8c",
    PARENT_ORACLE: "25ec182467aa2db8edbd76cde1afb6264c8ac2273df374739fd51374bbc7aa73",
    DATASET_MANIFEST: "05eaa9e570c2808dcfffa402e8d2dafb760c5b1e4529d5480d571c01683564f9",
}


def emit(path: Path, value: Any, check: bool) -> None:
    payload = canonical_bytes(value)
    if check:
        if not path.is_file() or path.read_bytes() != payload:
            raise RuntimeError(f"generated artifact differs: {relative(path)}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def task_id(parent_task_id: str) -> str:
    # Keep the experiment-47 opaque prefix so the exactly reused output schemas
    # remain valid.  The digest domain is nevertheless unique to experiment 48.
    digest = hashlib.sha256(f"experiment48-focus-v1|{parent_task_id}".encode()).hexdigest()[:16]
    return f"aclosure47-{digest}"


def all_keys(value: Any) -> set[str]:
    result: set[str] = set()
    if isinstance(value, dict):
        result.update(value)
        for child in value.values():
            result.update(all_keys(child))
    elif isinstance(value, list):
        for child in value:
            result.update(all_keys(child))
    return result


def selected_ids(item: dict[str, Any]) -> list[str]:
    values = item["entry_frame_ids"] + item["effect_frame_ids"] + item["support_frame_ids"]
    return list(dict.fromkeys(values))


def call_graph(ir: dict[str, Any]) -> list[dict[str, Any]]:
    frames = {frame["id"]: frame for frame in ir["frames"]}
    by_name: dict[str, list[str]] = {}
    for frame in ir["frames"]:
        by_name.setdefault(frame["name"], []).append(frame["id"])
    edges: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str, str]] = set()
    for caller in ir["frames"]:
        applied = {
            application.get("name")
            for application in caller.get("modifier_applications", [])
            if application.get("name")
        }
        for record in caller.get("records", []):
            if record.get("kind") != "CALL":
                continue
            target = record.get("target")
            if isinstance(target, str) and (target in applied or target.rsplit(".", 1)[-1] in applied):
                continue
            names = list(record.get("static_target_candidates", []))
            if isinstance(target, str):
                names.append(target)
            for name in dict.fromkeys(names):
                for callee_id in by_name.get(name, []):
                    if callee_id == caller["id"]:
                        continue
                    key = (caller["id"], callee_id, record.get("source_ref", ""), "call")
                    if key in seen:
                        continue
                    seen.add(key)
                    edges.append({
                        "edge_kind": "call",
                        "caller_id": caller["id"],
                        "callee_id": callee_id,
                        "source_ref": record.get("source_ref"),
                        "call_kind": record.get("call_kind"),
                        "target": target,
                        "caller_context": record.get("caller_context"),
                        "callee_visible_caller": record.get("callee_visible_caller"),
                        "execution_context": copy.deepcopy(record.get("execution_context")),
                        "bindings": copy.deepcopy(record.get("bindings", [])),
                    })
        for application in caller.get("modifier_applications", []):
            callee_id = application.get("function_ref")
            if callee_id not in frames or callee_id == caller["id"]:
                continue
            key = (caller["id"], callee_id, application.get("source_ref", caller["source_ref"]), "modifier")
            if key in seen:
                continue
            seen.add(key)
            edges.append({
                "edge_kind": "modifier_application",
                "caller_id": caller["id"],
                "callee_id": callee_id,
                "source_ref": application.get("source_ref", caller["source_ref"]),
                "call_kind": "modifier",
                "target": application.get("name"),
                "caller_context": "preserved",
                "callee_visible_caller": "same_as_current_frame",
                "execution_context": {
                    "callee_visible_caller": "same_as_current_frame",
                    "storage_context": "same_as_current_frame",
                },
                "bindings": copy.deepcopy(application.get("arguments", [])),
            })
    return sorted(edges, key=lambda edge: (
        edge.get("source_ref") or "", edge["edge_kind"], edge["caller_id"], edge["callee_id"]
    ))


def project_frames(ir: dict[str, Any], item: dict[str, Any]) -> list[dict[str, Any]]:
    frames = {frame["id"]: frame for frame in ir["frames"]}
    roles: dict[str, list[str]] = {}
    for role, key in (
        ("entry", "entry_frame_ids"),
        ("effect", "effect_frame_ids"),
        ("support", "support_frame_ids"),
    ):
        for frame_id in item[key]:
            roles.setdefault(frame_id, []).append(role)
    missing = sorted(set(roles) - set(frames))
    if missing:
        raise RuntimeError(f"manual focus refers to missing frames: {missing}")
    values = []
    for frame_id in roles:
        frame = copy.deepcopy(frames[frame_id])
        frame["focus_roles"] = roles[frame_id]
        values.append(frame)
    return sorted(values, key=lambda frame: (frame["source_ref"], frame["name"], frame["id"]))


def selected_states(ir: dict[str, Any], selected: set[str]) -> list[dict[str, Any]]:
    frames = {frame["id"]: frame for frame in ir["frames"]}
    names: set[str] = set()
    for frame_id in selected:
        names.update(frames[frame_id].get("state_reads", []))
        names.update(frames[frame_id].get("state_writes", []))
    values = []
    for state in ir["states"]:
        if (
            state.get("name") in names
            or selected.intersection(state.get("reader_function_refs", []))
            or selected.intersection(state.get("writer_function_refs", []))
        ):
            # Project state metadata to this relation.  Whole-project reader and
            # writer lists are exactly the closure noise that the organizer is
            # meant to remove; declarations and selected producer/consumer
            # membership retain the relevant semantics.
            values.append({
                key: copy.deepcopy(state[key])
                for key in ("id", "name", "type", "declaration", "documentation", "source_ref")
                if key in state
            } | {
                "reader_function_refs": sorted(selected.intersection(state.get("reader_function_refs", []))),
                "writer_function_refs": sorted(selected.intersection(state.get("writer_function_refs", []))),
            })
    return sorted(values, key=lambda state: (state.get("source_ref", ""), state.get("name", ""), state.get("id", "")))


def source_files_for_case(snapshot_case: dict[str, Any], ir: dict[str, Any]) -> dict[str, dict[str, Any]]:
    by_fingerprint: dict[tuple[str, int], dict[str, Any]] = {}
    for source in snapshot_case["source_files"]:
        path = REPO_ROOT / source["path"]
        if sha256_file(path) != source["sha256"]:
            raise RuntimeError(f"source snapshot changed: {source['path']}")
        lines = path.read_text(encoding="utf-8").splitlines()
        if len(lines) != source["line_count"]:
            raise RuntimeError(f"source line count changed: {source['path']}")
        by_fingerprint[(source["sha256"], source["line_count"])] = {**source, "lines": lines}
    result = {}
    for ir_source in ir["sources"]:
        key = (ir_source["sha256"], ir_source["line_count"])
        if key not in by_fingerprint:
            raise RuntimeError(f"IR source is absent from frozen snapshot: {ir_source['id']}")
        result[ir_source["id"]] = by_fingerprint[key]
    return result


def merged_ranges(values: list[dict[str, Any]], source_map: dict[str, dict[str, Any]]) -> dict[str, list[tuple[int, int]]]:
    raw: dict[str, list[tuple[int, int]]] = {}
    for value in values:
        source_ref = value.get("source_ref")
        if not source_ref:
            continue
        source_id, start, end = parse_anchor(source_ref)
        line_count = source_map[source_id]["line_count"]
        raw.setdefault(source_id, []).append((max(1, start - 1), min(line_count, end + 1)))
    result: dict[str, list[tuple[int, int]]] = {}
    for source_id, ranges in raw.items():
        merged: list[list[int]] = []
        for start, end in sorted(ranges):
            if merged and start <= merged[-1][1] + 2:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        result[source_id] = [(start, end) for start, end in merged]
    return result


def make_windows(ranges: dict[str, list[tuple[int, int]]], source_map: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    windows = []
    for source_id, values in sorted(ranges.items()):
        source = source_map[source_id]
        display = Path(source["path"]).name
        for start, end in values:
            windows.append({
                "source_id": source_id,
                "display_path": display,
                "start": start,
                "end": end,
                "lines": [
                    {"line": number, "text": source["lines"][number - 1]}
                    for number in range(start, end + 1)
                ],
            })
    return windows


def relation_stats(frames: list[dict[str, Any]], edges: list[dict[str, Any]], states: list[dict[str, Any]]) -> dict[str, Any]:
    by_id = {frame["id"]: frame for frame in frames}
    contracts = {frame.get("contract") for frame in frames if frame.get("contract")}
    source_ids = {parse_anchor(frame["source_ref"])[0] for frame in frames}
    cross_contract_edges = sum(
        by_id[edge["caller_id"]].get("contract") != by_id[edge["callee_id"]].get("contract")
        for edge in edges
    )
    cross_file_edges = sum(
        parse_anchor(by_id[edge["caller_id"]]["source_ref"])[0]
        != parse_anchor(by_id[edge["callee_id"]]["source_ref"])[0]
        for edge in edges
    )
    return {
        "frames": len(frames),
        "call_edges": len(edges),
        "states": len(states),
        "contracts": len(contracts),
        "source_ids": len(source_ids),
        "cross_contract_edges": cross_contract_edges,
        "cross_file_edges": cross_file_edges,
        "cross_contract_relation": cross_contract_edges > 0 or len(contracts) > 1,
        "cross_file_relation": cross_file_edges > 0 or len(source_ids) > 1,
    }


def equivalent_required_coverage(
    required_ids: list[str], selected: set[str], frames: dict[str, dict[str, Any]]
) -> tuple[list[str], list[dict[str, str]]]:
    missing = []
    equivalents = []
    for required_id in required_ids:
        if required_id in selected:
            continue
        required = frames[required_id]
        candidates = [
            candidate_id
            for candidate_id in selected
            if frames[candidate_id]["name"] == required["name"]
            and frames[candidate_id]["source_ref"] == required["source_ref"]
        ]
        if candidates:
            equivalents.append({"required_frame_id": required_id, "selected_equivalent_id": sorted(candidates)[0]})
        else:
            missing.append(required_id)
    return missing, equivalents


def parent_closure_bytes() -> dict[str, int]:
    index = load_json(P47_INDEX)
    inputs = {row["task_id"]: row for row in index["model_visible_inputs"]}
    opaque = load_json(P47_OPAQUE)
    by_parent = {
        row["parent_task_id"]: inputs[row["task_id"]]["input"]["bytes"]
        for row in opaque["rows"]
        if row["arm"] == "CLOSURE"
    }
    return by_parent


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for path, expected in EXPECTED_PARENT_HASHES.items():
        if sha256_file(path) != expected:
            raise RuntimeError(f"frozen parent changed: {relative(path)}")

    focus = load_json(FOCUS_SPEC)
    if focus.get("schema_version") != "oracle-focused-authorization-spec-v1" or len(focus.get("tasks", [])) != 24:
        raise RuntimeError("focus spec cardinality or schema changed")
    parent_index = load_json(PARENT_INDEX)
    parent_rows = {row["task_id"]: row for row in parent_index["tasks"]}
    source_snapshot = {row["case_id"]: row for row in load_json(PARENT_SOURCE_SNAPSHOT)["cases"]}
    parent_audit = {row["task_id"]: row for row in load_json(PARENT_EVIDENCE_AUDIT)["tasks"]}
    closure_bytes = parent_closure_bytes()

    input_rows = []
    opaque_rows = []
    audit_rows = []
    seen_tasks: set[str] = set()
    case_id_values = [item["case_id"] for item in focus["tasks"]]
    control_id_values = [item["control_id"] for item in focus["tasks"] if item.get("control_id")]

    for item in focus["tasks"]:
        parent_task_id = item["parent_task_id"]
        if parent_task_id not in parent_rows:
            raise RuntimeError(f"unknown parent task: {parent_task_id}")
        parent_row = parent_rows[parent_task_id]
        if parent_row["case_id"] != item["case_id"] or parent_row["task_kind"] != item["task_kind"]:
            raise RuntimeError("focus identity disagrees with frozen parent")
        ir_path = REPO_ROOT / parent_row["ir"]["path"]
        if sha256_file(ir_path) != parent_row["ir"]["sha256"]:
            raise RuntimeError(f"frozen IR changed: {parent_row['case_id']}")
        ir = load_json(ir_path)
        frames_by_id = {frame["id"]: frame for frame in ir["frames"]}
        selected = set(selected_ids(item))
        frames = project_frames(ir, item)
        edges = [
            edge for edge in call_graph(ir)
            if edge["caller_id"] in selected and edge["callee_id"] in selected
        ]
        states = selected_states(ir, selected)
        source_map = source_files_for_case(source_snapshot[item["case_id"]], ir)
        ranges = merged_ranges(frames + states, source_map)
        windows = make_windows(ranges, source_map)
        used_source_ids = sorted(ranges)
        opaque_id = task_id(parent_task_id)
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
                "entry_frame_ids": list(dict.fromkeys(item["entry_frame_ids"])),
                "effect_frame_ids": list(dict.fromkeys(item["effect_frame_ids"])),
                "support_frame_ids": list(dict.fromkeys(item["support_frame_ids"])),
            },
            "sources": [
                {
                    "id": source_id,
                    "display_path": Path(source_map[source_id]["path"]).name,
                    "sha256": source_map[source_id]["sha256"],
                    "line_count": source_map[source_id]["line_count"],
                }
                for source_id in used_source_ids
            ],
            "relation": {"frames": frames, "call_edges": edges, "states": states},
            "source_windows": windows,
        }
        forbidden_keys = {
            "case_id", "control_id", "task_kind", "expected_verdict", "target_title",
            "target_description", "manual_reason", "evidence_class", "oracle",
        }
        leaked_keys = sorted(forbidden_keys.intersection(all_keys(packet)))
        packet_text = json.dumps(packet, ensure_ascii=False)
        leaked_values = sorted(
            value for value in case_id_values + control_id_values + [parent_task_id]
            if value and value in packet_text
        )
        if leaked_keys or leaked_values:
            raise RuntimeError(f"model-visible evaluator leak: keys={leaked_keys}, values={leaked_values}")
        output = INPUT_ROOT / f"{opaque_id}.json"
        emit(output, packet, args.check)
        payload = canonical_bytes(packet)
        input_rows.append({
            "task_id": opaque_id,
            "arm": "FOCUS",
            "input": {"path": relative(output), "sha256": sha256_bytes(payload), "bytes": len(payload)},
            "relation_sha256": sha256_bytes(canonical_bytes(packet["relation"])),
            "source_payload_sha256": sha256_bytes(canonical_bytes({
                "sources": packet["sources"], "source_windows": packet["source_windows"]
            })),
        })
        opaque_rows.append({
            "task_id": opaque_id,
            "parent_task_id": parent_task_id,
            "case_id": item["case_id"],
            "control_id": item.get("control_id"),
            "task_kind": item["task_kind"],
            "evidence_class": item["evidence_class"],
        })
        required_ids = parent_audit[parent_task_id]["required_frame_ids"]
        missing_required, equivalents = equivalent_required_coverage(required_ids, selected, frames_by_id)
        stats = relation_stats(frames, edges, states)
        covered = {
            source_id: [(window["start"], window["end"]) for window in windows if window["source_id"] == source_id]
            for source_id in used_source_ids
        }
        uncovered = []
        for value in frames + states:
            source_id, start, end = parse_anchor(value["source_ref"])
            if not any(left <= start and right >= end for left, right in covered.get(source_id, [])):
                uncovered.append(value.get("id", value.get("name", value["source_ref"])))
        audit_rows.append({
            "task_id": opaque_id,
            "parent_task_id": parent_task_id,
            "case_id": item["case_id"],
            "task_kind": item["task_kind"],
            "evidence_class": item["evidence_class"],
            "selected_frame_ids": sorted(selected),
            "required_frame_ids": required_ids,
            "missing_required_frame_ids": missing_required,
            "equivalent_required_frames": equivalents,
            "uncovered_source_items": uncovered,
            "leaked_keys": leaked_keys,
            "leaked_values": leaked_values,
            "relation_stats": stats,
            "focused_bytes": len(payload),
            "parent_closure_bytes": closure_bytes[parent_task_id],
            "compression_ratio_vs_parent_closure": round(len(payload) / closure_bytes[parent_task_id], 4),
            "pass": not missing_required and not uncovered and not leaked_keys and not leaked_values,
        })

    input_rows.sort(key=lambda row: row["task_id"])
    opaque_rows.sort(key=lambda row: row["task_id"])
    focused_bytes = sum(row["input"]["bytes"] for row in input_rows)
    original_bytes = sum(row["parent_closure_bytes"] for row in audit_rows)
    index = {
        "schema_version": "oracle-focused-input-index-v1",
        "parent": {
            "focus_spec": {"path": relative(FOCUS_SPEC), "sha256": sha256_file(FOCUS_SPEC)},
            "input_index": {"path": relative(PARENT_INDEX), "sha256": sha256_file(PARENT_INDEX)},
            "source_snapshot": {"path": relative(PARENT_SOURCE_SNAPSHOT), "sha256": sha256_file(PARENT_SOURCE_SNAPSHOT)},
        },
        "model_visible_inputs": input_rows,
        "summary": {
            "relations": 24,
            "findings": sum(row["task_kind"] == "finding" for row in opaque_rows),
            "legal_controls": sum(row["task_kind"] == "legal_control" for row in opaque_rows),
            "packets": len(input_rows),
            "cross_contract_relations": sum(row["relation_stats"]["cross_contract_relation"] for row in audit_rows),
            "cross_file_relations": sum(row["relation_stats"]["cross_file_relation"] for row in audit_rows),
            "input_bytes": focused_bytes,
            "parent_closure_bytes": original_bytes,
            "compression_ratio_vs_parent_closure": round(focused_bytes / original_bytes, 4),
        },
    }
    failed = [row["task_id"] for row in audit_rows if not row["pass"]]
    audit = {
        "schema_version": "oracle-focused-input-audit-v1",
        "status": "pass" if not failed else "fail",
        "claim_boundary": (
            "This audit proves deterministic frame identity, Oracle-frame coverage (including exact duplicate "
            "equivalence), source integrity, source-window coverage, and evaluator-label isolation. It does not "
            "prove semantic sufficiency or model judgment quality."
        ),
        "checks": {
            "packets": f"{len(input_rows)}/24",
            "manual_frame_ids_exist": f"{len(input_rows)}/24",
            "oracle_required_frames_covered": f"{len(input_rows) - len(failed)}/24",
            "equivalent_required_frame_substitutions": sum(len(row["equivalent_required_frames"]) for row in audit_rows),
            "forbidden_field_leaks": sum(bool(row["leaked_keys"] or row["leaked_values"]) for row in audit_rows),
            "uncovered_source_items": sum(len(row["uncovered_source_items"]) for row in audit_rows),
        },
        "summary": index["summary"],
        "tasks": audit_rows,
    }
    opaque = {
        "schema_version": "oracle-focused-opaque-map-v1",
        "model_visible": False,
        "rows": opaque_rows,
    }
    emit(INPUT_INDEX, index, args.check)
    emit(INPUT_AUDIT, audit, args.check)
    emit(OPAQUE_MAP, opaque, args.check)
    if failed:
        raise RuntimeError(f"input audit failed: {failed}")
    print(json.dumps(index["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
