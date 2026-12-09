#!/usr/bin/env python3
"""Build an evaluator-only catalogue around the frozen Oracle frame names.

This helper never produces model-visible input.  It exists to make the manual
focus pass reviewable: for every Oracle seed it lists the exact v4 frame, its
modifier/call neighbours, and callers that consume the seed.
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

from common49 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json


ORACLE = REPO_ROOT / "experiments/42-authorization-ir-v2-check-semantics/evaluation/oracle-v4.json"
IR_INDEX = EXP_DIR / "results/ir-index-v1.json"
OUTPUT = EXP_DIR / "results/focus-candidates-v1.json"


def record_summary(record: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "kind",
        "source_ref",
        "statement",
        "target",
        "call_kind",
        "result_use",
        "condition",
        "enforcement",
        "guard_kind",
        "principal_refs",
        "bindings",
        "static_target_candidates",
    )
    return {key: copy.deepcopy(record[key]) for key in keys if key in record}


def frame_summary(frame: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": frame["id"],
        "name": frame["name"],
        "source_ref": frame["source_ref"],
        "contract": frame.get("contract"),
        "visibility": frame.get("visibility"),
        "external_entry": frame.get("external_entry"),
        "modifier_applications": copy.deepcopy(frame.get("modifier_applications", [])),
        "state_reads": copy.deepcopy(frame.get("state_reads", [])),
        "state_writes": copy.deepcopy(frame.get("state_writes", [])),
        "records": [record_summary(record) for record in frame.get("records", [])],
    }


def targets(record: dict[str, Any]) -> set[str]:
    values = set(record.get("static_target_candidates", []))
    target = record.get("target")
    if isinstance(target, str):
        values.add(target)
    return values


def relation_catalog(
    relation: dict[str, Any], ir: dict[str, Any], *, relation_kind: str
) -> dict[str, Any]:
    by_name: dict[str, list[dict[str, Any]]] = {}
    by_id = {frame["id"]: frame for frame in ir["frames"]}
    for frame in ir["frames"]:
        by_name.setdefault(frame["name"], []).append(frame)

    seed_names = list(dict.fromkeys(requirement["frame"] for requirement in relation["requirements"]))
    missing = [name for name in seed_names if name not in by_name]
    seeds = [frame for name in seed_names for frame in by_name.get(name, [])]
    seed_name_set = set(seed_names)
    seed_id_set = {frame["id"] for frame in seeds}

    callers = []
    neighbours: dict[str, dict[str, Any]] = {}
    for frame in ir["frames"]:
        consumed = []
        for record in frame.get("records", []):
            if record.get("kind") == "CALL" and targets(record).intersection(seed_name_set):
                consumed.append(record_summary(record))
        for application in frame.get("modifier_applications", []):
            if application.get("function_ref") in seed_id_set:
                consumed.append({"kind": "MODIFIER_APPLICATION", **copy.deepcopy(application)})
        if consumed and frame["id"] not in seed_id_set:
            summary = frame_summary(frame)
            summary["seed_consumption"] = consumed
            callers.append(summary)

    for seed in seeds:
        for application in seed.get("modifier_applications", []):
            ref = application.get("function_ref")
            if ref in by_id and ref not in seed_id_set:
                neighbours[ref] = frame_summary(by_id[ref])
        for record in seed.get("records", []):
            if record.get("kind") != "CALL":
                continue
            for name in targets(record):
                for frame in by_name.get(name, []):
                    if frame["id"] not in seed_id_set:
                        neighbours[frame["id"]] = frame_summary(frame)

    return {
        "relation_kind": relation_kind,
        "case_id": relation["case_id"],
        "relation_id": relation.get("finding_id") or relation.get("control_id"),
        "requirements": copy.deepcopy(relation["requirements"]),
        "seed_frame_names": seed_names,
        "missing_seed_frame_names": missing,
        "seed_frames": [frame_summary(frame) for frame in seeds],
        "seed_callers": sorted(callers, key=lambda frame: (frame["source_ref"], frame["name"], frame["id"])),
        "seed_neighbours": sorted(neighbours.values(), key=lambda frame: (frame["source_ref"], frame["name"], frame["id"])),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    oracle = load_json(ORACLE)
    index = load_json(IR_INDEX)
    projects = {row["case_id"]: row for row in index["projects"]}
    relations = []
    for kind, key in (("finding", "findings"), ("legal_control", "legal_neighbors")):
        for relation in oracle[key]:
            project = projects.get(relation["case_id"])
            if project is None:
                raise RuntimeError(f"Oracle case is absent from expanded set: {relation['case_id']}")
            path = REPO_ROOT / project["ir"]["path"]
            if sha256_file(path) != project["ir"]["sha256"]:
                raise RuntimeError(f"IR changed: {project['case_id']}")
            relations.append(relation_catalog(relation, load_json(path), relation_kind=kind))
    output = {
        "schema_version": "expanded-focus-candidate-catalog-v1",
        "model_visible": False,
        "parents": {
            "oracle": {"path": relative(ORACLE), "sha256": sha256_file(ORACLE)},
            "ir_index": {"path": relative(IR_INDEX), "sha256": sha256_file(IR_INDEX)},
        },
        "relations": relations,
        "summary": {
            "relations": len(relations),
            "findings": sum(row["relation_kind"] == "finding" for row in relations),
            "legal_controls": sum(row["relation_kind"] == "legal_control" for row in relations),
            "missing_seed_frames": sum(len(row["missing_seed_frame_names"]) for row in relations),
        },
    }
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_bytes() != (
            json.dumps(output, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
        ).encode():
            raise RuntimeError(f"generated artifact differs: {relative(OUTPUT)}")
    else:
        write_json(OUTPUT, output)
    print(json.dumps(output["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
