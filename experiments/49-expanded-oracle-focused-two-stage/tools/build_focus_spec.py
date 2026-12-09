#!/usr/bin/env python3
"""Resolve the evaluator-only manual focus plan to frozen v4 frame IDs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from common49 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json


PLAN = EXP_DIR / "config/focus-plan-v1.json"
IR_INDEX = EXP_DIR / "results/ir-index-v1.json"
ORACLE = REPO_ROOT / "experiments/42-authorization-ir-v2-check-semantics/evaluation/oracle-v4.json"
OUTPUT = EXP_DIR / "config/focus-spec-v1.json"


def oracle_relations() -> dict[tuple[str, str, str], dict[str, Any]]:
    value = load_json(ORACLE)
    result = {}
    for kind, key, id_key in (
        ("finding", "findings", "finding_id"),
        ("legal_control", "legal_neighbors", "control_id"),
    ):
        for row in value[key]:
            result[(kind, row["case_id"], row[id_key])] = row
    return result


def referenced_modifier_ids(frames: list[dict[str, Any]], requested_names: set[str]) -> set[str]:
    result = set()
    for frame in frames:
        if frame["name"] not in requested_names:
            continue
        for application in frame.get("modifier_applications", []):
            ref = application.get("function_ref")
            if isinstance(ref, str):
                result.add(ref)
    return result


def resolve_names(
    names: list[str],
    *,
    by_name: dict[str, list[dict[str, Any]]],
    modifier_refs: set[str],
) -> tuple[list[str], list[dict[str, Any]]]:
    ids = []
    duplicate_resolutions = []
    for name in names:
        candidates = by_name.get(name, [])
        if not candidates:
            raise RuntimeError(f"manual focus frame is absent: {name}")
        if len(candidates) == 1:
            selected = candidates[0]
        else:
            linked = [candidate for candidate in candidates if candidate["id"] in modifier_refs]
            if len(linked) == 1:
                selected = linked[0]
                basis = "modifier_function_ref"
            else:
                fingerprints = {(candidate["name"], candidate["source_ref"]) for candidate in candidates}
                if len(fingerprints) != 1:
                    details = [(candidate["id"], candidate["source_ref"]) for candidate in candidates]
                    raise RuntimeError(f"ambiguous non-equivalent focus frame {name}: {details}")
                selected = sorted(candidates, key=lambda candidate: candidate["id"])[0]
                basis = "exact_name_and_source_equivalence"
            duplicate_resolutions.append({
                "name": name,
                "candidate_ids": sorted(candidate["id"] for candidate in candidates),
                "selected_id": selected["id"],
                "basis": basis,
            })
        if selected["id"] not in ids:
            ids.append(selected["id"])
    return ids, duplicate_resolutions


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    plan = load_json(PLAN)
    if plan.get("schema_version") != "expanded-oracle-focus-plan-v1":
        raise RuntimeError("unexpected focus plan schema")
    projects = {row["case_id"]: row for row in load_json(IR_INDEX)["projects"]}
    oracle = oracle_relations()
    if len(plan.get("relations", [])) != 28:
        raise RuntimeError("focus plan must contain 28 relations")
    if len(oracle) != 28:
        raise RuntimeError("frozen Oracle relation count changed")

    tasks = []
    seen = set()
    for order, item in enumerate(plan["relations"], start=1):
        key = (item["relation_kind"], item["case_id"], item["relation_id"])
        if key in seen:
            raise RuntimeError(f"duplicate relation: {key}")
        seen.add(key)
        if key not in oracle:
            raise RuntimeError(f"manual relation is absent from Oracle: {key}")
        project = projects.get(item["case_id"])
        if project is None:
            raise RuntimeError(f"case is absent from expanded IR index: {item['case_id']}")
        ir_path = REPO_ROOT / project["ir"]["path"]
        if sha256_file(ir_path) != project["ir"]["sha256"]:
            raise RuntimeError(f"IR changed: {item['case_id']}")
        ir = load_json(ir_path)
        by_name: dict[str, list[dict[str, Any]]] = {}
        for frame in ir["frames"]:
            by_name.setdefault(frame["name"], []).append(frame)
        requested = set(item["entry_frames"] + item["effect_frames"] + item["support_frames"])
        modifier_refs = referenced_modifier_ids(ir["frames"], requested)
        roles = {}
        resolutions = []
        for role in ("entry", "effect", "support"):
            ids, duplicates = resolve_names(
                item[f"{role}_frames"], by_name=by_name, modifier_refs=modifier_refs
            )
            roles[f"{role}_frame_ids"] = ids
            resolutions.extend(duplicates)
        required_names = {requirement["frame"] for requirement in oracle[key]["requirements"]}
        missing_names = sorted(required_names - requested)
        if missing_names:
            raise RuntimeError(f"manual focus omits Oracle frames for {key}: {missing_names}")
        tasks.append({
            "order": order,
            "case_id": item["case_id"],
            "relation_kind": item["relation_kind"],
            "relation_id": item["relation_id"],
            "project_task_id": project["task_id"],
            "evidence_class": item["evidence_class"],
            **roles,
            "resolved_frame_names": {
                role: list(item[f"{role}_frames"])
                for role in ("entry", "effect", "support")
            },
            "duplicate_resolutions": sorted(
                {json.dumps(value, sort_keys=True): value for value in resolutions}.values(),
                key=lambda value: value["name"],
            ),
            "oracle_requirement_ids": [row["id"] for row in oracle[key]["requirements"]],
            "manual_reason": item["manual_reason"],
        })
    if seen != set(oracle):
        raise RuntimeError(f"focus plan does not equal Oracle relation set: missing={sorted(set(oracle) - seen)}")
    output = {
        "schema_version": "expanded-oracle-focused-authorization-spec-v1",
        "status": "frozen_manual_focus_before_input_build",
        "model_visible": False,
        "parents": {
            "plan": {"path": relative(PLAN), "sha256": sha256_file(PLAN)},
            "ir_index": {"path": relative(IR_INDEX), "sha256": sha256_file(IR_INDEX)},
            "oracle": {"path": relative(ORACLE), "sha256": sha256_file(ORACLE)},
        },
        "tasks": tasks,
        "summary": {
            "relations": len(tasks),
            "findings": sum(row["relation_kind"] == "finding" for row in tasks),
            "legal_controls": sum(row["relation_kind"] == "legal_control" for row in tasks),
            "duplicate_frame_resolutions": sum(len(row["duplicate_resolutions"]) for row in tasks),
            "oracle_requirements": sum(len(row["oracle_requirement_ids"]) for row in tasks),
        },
    }
    payload = (json.dumps(output, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_bytes() != payload:
            raise RuntimeError(f"generated artifact differs: {relative(OUTPUT)}")
    else:
        write_json(OUTPUT, output)
    print(json.dumps(output["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
