#!/usr/bin/env python3
"""Build paired SOURCE/CLOSURE packets from frozen experiment 46 evidence."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from common47 import EXP_DIR, REPO_ROOT, canonical_bytes, load_json, parse_anchor, relative, sha256_bytes, sha256_file


P46 = REPO_ROOT / "experiments/46-j-only-authorization-judgment"
PARENT_INDEX = P46 / "results/input-index-v1.json"
PARENT_SELECTION = P46 / "config/selection-v1.json"
PARENT_SOURCE_SNAPSHOT = P46 / "results/source-snapshot-v1.json"
PARENT_EVIDENCE_AUDIT = P46 / "results/evidence-audit-v1.json"
PARENT_ORACLE = P46 / "evaluation/oracle-v1.json"
PARENT_ADJUDICATION = P46 / "evaluation/adjudication-v1.json"
DATASET_MANIFEST = REPO_ROOT / "datasets/manifest.json"

INPUTS = {"SOURCE": EXP_DIR / "inputs/source-v1", "CLOSURE": EXP_DIR / "inputs/closure-v1"}
INDEX = EXP_DIR / "results/input-index-v1.json"
AUDIT = EXP_DIR / "results/input-audit-v1.json"
OPAQUE_MAP = EXP_DIR / "config/opaque-map-v1.json"


EXPECTED_PARENT_HASHES = {
    PARENT_INDEX: "933ecdfc1975f7f04cd6c619a52dbbd1069c40bc98f276d95240e38762eb42fc",
    PARENT_SELECTION: "0e87c4e0200666b503c05db6acde0c19b8f41317a65e2da8c40d6ef3202acfee",
    PARENT_SOURCE_SNAPSHOT: "055486467b353de250e3ed658141c36df70946a26e719820dfc2546c0d3f9ad5",
    PARENT_EVIDENCE_AUDIT: "e04c3acd8490cd33cab9f8e7031653f2b0a5e6115e7b083be7c581a5a717bf8c",
    PARENT_ORACLE: "25ec182467aa2db8edbd76cde1afb6264c8ac2273df374739fd51374bbc7aa73",
    PARENT_ADJUDICATION: "e4f67ee729e0f6539472563c743c27b01b3b6487a76a425e39933153189549b0",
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


def task_id(parent_task_id: str, arm: str) -> str:
    digest = hashlib.sha256(f"experiment47-v1|{arm}|{parent_task_id}".encode()).hexdigest()[:16]
    return f"aclosure47-{digest}"


def source_payload(parent: dict[str, Any]) -> dict[str, Any]:
    return {
        "sources": copy.deepcopy(parent["sources"]),
        "source_windows": copy.deepcopy(parent["source_windows"]),
    }


def relation_stats(relation: dict[str, Any]) -> dict[str, Any]:
    frames = {frame["id"]: frame for frame in relation["frames"]}
    contracts = sorted({frame.get("contract", "") for frame in frames.values() if frame.get("contract")})
    source_ids = sorted({parse_anchor(frame["source_ref"])[0] for frame in frames.values()})
    cross_contract_edges = 0
    cross_file_edges = 0
    for edge in relation["call_edges"]:
        caller = frames.get(edge["caller_id"])
        callee = frames.get(edge["callee_id"])
        if caller is None or callee is None:
            raise RuntimeError("relation edge refers to missing frame")
        if caller.get("contract") != callee.get("contract"):
            cross_contract_edges += 1
        if parse_anchor(caller["source_ref"])[0] != parse_anchor(callee["source_ref"])[0]:
            cross_file_edges += 1
    return {
        "frames": len(frames),
        "call_edges": len(relation["call_edges"]),
        "states": len(relation["states"]),
        "contracts": len(contracts),
        "source_ids_used_by_frames": len(source_ids),
        "cross_contract_edges": cross_contract_edges,
        "cross_file_edges": cross_file_edges,
        "cross_contract_relation": cross_contract_edges > 0 or len(contracts) > 1,
        "cross_file_relation": cross_file_edges > 0 or len(source_ids) > 1,
    }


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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for path, expected in EXPECTED_PARENT_HASHES.items():
        if sha256_file(path) != expected:
            raise RuntimeError(f"frozen parent changed: {relative(path)}")

    parent_index = load_json(PARENT_INDEX)
    parent_rows = parent_index["tasks"]
    if len(parent_rows) != 24:
        raise RuntimeError("experiment 46 cohort changed")
    if sum(row["task_kind"] == "finding" for row in parent_rows) != 14:
        raise RuntimeError("finding count changed")
    if sum(row["task_kind"] == "legal_control" for row in parent_rows) != 10:
        raise RuntimeError("control count changed")

    output_rows: list[dict[str, Any]] = []
    opaque_rows: list[dict[str, Any]] = []
    pair_rows: list[dict[str, Any]] = []
    model_ids: set[str] = set()
    for parent_row in parent_rows:
        parent_path = REPO_ROOT / parent_row["input"]["path"]
        if sha256_file(parent_path) != parent_row["input"]["sha256"]:
            raise RuntimeError("parent packet changed")
        parent = load_json(parent_path)
        if parent.get("schema_version") != "authorization-judgment-packet-v3":
            raise RuntimeError("unexpected parent packet schema")
        common = source_payload(parent)
        source_hash = sha256_bytes(canonical_bytes(common))
        relation_hash = sha256_bytes(canonical_bytes(parent["relation"]))
        stats = relation_stats(parent["relation"])
        pair_inputs: dict[str, dict[str, Any]] = {}
        for arm in ("SOURCE", "CLOSURE"):
            opaque_id = task_id(parent_row["task_id"], arm)
            if opaque_id in model_ids:
                raise RuntimeError("opaque task collision")
            model_ids.add(opaque_id)
            packet: dict[str, Any] = {
                "schema_version": "actaint-closure-evidence-v1",
                "task_id": opaque_id,
                "evidence_note": (
                    "All content is source-derived focused evidence. Selection does not imply that an "
                    "authorization vulnerability exists. No report, fixed code, expected policy, expected verdict, "
                    "classification, or evaluator conclusion is supplied."
                ),
                **copy.deepcopy(common),
            }
            if arm == "CLOSURE":
                packet["relation"] = copy.deepcopy(parent["relation"])
            forbidden_keys = {"case_id", "control_id", "task_kind", "expected_verdict", "oracle"}
            leaked = sorted(forbidden_keys.intersection(all_keys(packet)))
            if leaked:
                raise RuntimeError(f"forbidden model-visible fields: {leaked}")
            if parent_row["task_id"] in json.dumps(packet, ensure_ascii=False):
                raise RuntimeError("parent opaque identity leaked")
            destination = INPUTS[arm] / f"{opaque_id}.json"
            emit(destination, packet, args.check)
            input_row = {
                "path": relative(destination),
                "sha256": sha256_bytes(canonical_bytes(packet)),
                "bytes": len(canonical_bytes(packet)),
            }
            pair_inputs[arm] = input_row
            output_rows.append({
                "task_id": opaque_id,
                "arm": arm,
                "input": input_row,
                "source_payload_sha256": source_hash,
                "relation_sha256": relation_hash if arm == "CLOSURE" else None,
            })
            opaque_rows.append({
                "task_id": opaque_id,
                "arm": arm,
                "parent_task_id": parent_row["task_id"],
                "case_id": parent_row["case_id"],
                "control_id": parent_row.get("control_id"),
                "task_kind": parent_row["task_kind"],
            })
        if pair_inputs["SOURCE"]["sha256"] == pair_inputs["CLOSURE"]["sha256"]:
            raise RuntimeError("paired arm packets unexpectedly identical")
        pair_rows.append({
            "parent_task_id": parent_row["task_id"],
            "case_id": parent_row["case_id"],
            "control_id": parent_row.get("control_id"),
            "task_kind": parent_row["task_kind"],
            "source_payload_sha256": source_hash,
            "relation_sha256": relation_hash,
            "relation_stats": stats,
            "arms": pair_inputs,
        })

    output_rows.sort(key=lambda row: (row["task_id"], row["arm"]))
    opaque_rows.sort(key=lambda row: row["task_id"])
    cross_contract = sum(row["relation_stats"]["cross_contract_relation"] for row in pair_rows)
    cross_file = sum(row["relation_stats"]["cross_file_relation"] for row in pair_rows)
    index = {
        "schema_version": "actaint-closure-input-index-v1",
        "parent": {
            "input_index": {"path": relative(PARENT_INDEX), "sha256": sha256_file(PARENT_INDEX)},
            "selection": {"path": relative(PARENT_SELECTION), "sha256": sha256_file(PARENT_SELECTION)},
            "source_snapshot": {"path": relative(PARENT_SOURCE_SNAPSHOT), "sha256": sha256_file(PARENT_SOURCE_SNAPSHOT)},
        },
        "model_visible_inputs": output_rows,
        "summary": {
            "relations": 24,
            "findings": 14,
            "legal_controls": 10,
            "arms": 2,
            "packets": len(output_rows),
            "cross_contract_relations": cross_contract,
            "cross_file_relations": cross_file,
            "input_bytes": sum(row["input"]["bytes"] for row in output_rows),
        },
    }
    audit = {
        "schema_version": "actaint-closure-input-audit-v1",
        "status": "pass",
        "pairs": pair_rows,
        "checks": {
            "packets": "48/48",
            "paired_source_payloads_identical": "24/24",
            "source_arm_has_relation": 0,
            "closure_arm_relation_matches_parent": "24/24",
            "forbidden_field_leaks": 0,
            "parent_task_id_leaks": 0,
        },
    }
    opaque = {
        "schema_version": "actaint-closure-opaque-map-v1",
        "model_visible": False,
        "rows": opaque_rows,
    }
    emit(INDEX, index, args.check)
    emit(AUDIT, audit, args.check)
    emit(OPAQUE_MAP, opaque, args.check)
    print(json.dumps(index["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
