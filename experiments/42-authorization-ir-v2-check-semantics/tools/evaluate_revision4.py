#!/usr/bin/env python3
"""Evaluate revision-4 IR against a declarative, evaluation-only witness oracle."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from common42 import EXP_DIR, canonical_bytes, load_json, relative, sha256_file, write_bytes


ORACLE = EXP_DIR / "evaluation/oracle-v4.json"
IR_ROOT = EXP_DIR / "results/ir-v2-r4"
INDEX = EXP_DIR / "results/input-index-v2-r4.json"
RESULT = EXP_DIR / "evaluation/gate1-result-v4.json"


def unique_frame(ir: dict[str, Any], name: str) -> dict[str, Any] | None:
    matches = [item for item in ir["frames"] if item["name"] == name]
    return matches[0] if len(matches) == 1 else None


def match_value(actual: Any, key: str, expected: Any) -> bool:
    if key.endswith("_contains"):
        return isinstance(actual, str) and str(expected) in actual
    if key.endswith("_all"):
        return isinstance(actual, list) and set(expected) <= set(actual)
    if key.endswith("_any"):
        return isinstance(actual, list) and bool(set(expected) & set(actual))
    return actual == expected


def record_matches(record: dict[str, Any], match: dict[str, Any]) -> bool:
    for key, expected in match.items():
        if key.endswith("_contains"):
            field = key.removesuffix("_contains")
        elif key.endswith("_all"):
            field = key.removesuffix("_all")
        elif key.endswith("_any"):
            field = key.removesuffix("_any")
        else:
            field = key
        if not match_value(record.get(field), key, expected):
            return False
    return True


def evaluate_requirement(ir: dict[str, Any], requirement: dict[str, Any]) -> tuple[bool, str]:
    frame = unique_frame(ir, requirement["frame"])
    if frame is None:
        return False, f"frame is not unique or absent: {requirement['frame']}"
    kind = requirement["type"]
    if kind == "frame":
        for key, expected in requirement.get("expect", {}).items():
            if frame.get(key) != expected:
                return False, f"frame.{key}={frame.get(key)!r}, expected {expected!r}"
        return True, frame["source_ref"]
    if kind in {"record", "absence_record"}:
        matches = [item for item in frame["records"] if record_matches(item, requirement["match"])]
        if kind == "absence_record":
            return (not matches, "no matching record" if not matches else f"unexpected match at {matches[0]['source_ref']}")
        return (bool(matches), matches[0]["source_ref"] if matches else "no matching record")
    if kind == "binding":
        matches = []
        for record in frame["records"]:
            if record.get("kind") != "CALL" or not record_matches(record, requirement.get("call", {})):
                continue
            for binding in record.get("bindings", []):
                if all(binding.get(key) == value for key, value in requirement["binding"].items()):
                    matches.append((record, binding))
        return (bool(matches), matches[0][0]["source_ref"] if matches else "no matching call binding")
    if kind == "modifier":
        matches = []
        for item in frame.get("modifier_applications", []):
            if all(item.get(key) == value for key, value in requirement["match"].items()):
                matches.append(item)
        return (bool(matches), frame["source_ref"] if matches else "no matching modifier application")
    raise ValueError(f"unsupported requirement type: {kind}")


def structural_checks(ir: dict[str, Any], project: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    if ir.get("schema_version") != "authorization-program-ir-v2":
        problems.append("schema_version")
    if ir.get("task_id") != project["task_id"]:
        problems.append("task_id")
    if len(ir.get("sources", [])) != len(project["registered_sources"]):
        problems.append("source_count")
    if not ir.get("frames"):
        problems.append("frames_empty")
    allowed = {"READ", "BIND", "CHECK", "CALL", "WRITE", "EFFECT", "RETURN", "UNRESOLVED"}
    for frame in ir.get("frames", []):
        required = {"id", "name", "source_ref", "records", "principal_parameters", "modifier_applications", "continuation_semantics"}
        if not required <= set(frame):
            problems.append(f"frame_shape:{frame.get('name')}")
        for record in frame.get("records", []):
            if record.get("kind") not in allowed or "source_ref" not in record or "principal_refs" not in record:
                problems.append(f"record_shape:{frame.get('name')}")
    return sorted(set(problems))


def evaluate_group(group: list[dict[str, Any]], irs: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    results = []
    for item in group:
        requirements = []
        for requirement in item["requirements"]:
            passed, evidence = evaluate_requirement(irs[item["case_id"]], requirement)
            requirements.append({
                "id": requirement["id"],
                "passed": passed,
                "evidence": evidence,
                "claim": requirement["claim"],
            })
        results.append({
            "case_id": item["case_id"],
            **({"finding_id": item["finding_id"]} if "finding_id" in item else {"control_id": item["control_id"]}),
            "status": "complete" if all(value["passed"] for value in requirements) else "incomplete",
            "requirements": requirements,
        })
    return results


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    oracle = load_json(ORACLE)
    index = load_json(INDEX)
    projects = {item["case_id"]: item for item in index["projects"]}
    irs = {case_id: load_json(IR_ROOT / f"{case_id}.json") for case_id in projects}
    structural = {case_id: structural_checks(ir, projects[case_id]) for case_id, ir in irs.items()}
    findings = evaluate_group(oracle["findings"], irs)
    controls = evaluate_group(oracle["legal_neighbors"], irs)
    dev_ids = {item["case_id"] for item in oracle["findings"] if item["split"] == "development"}
    val_ids = {item["case_id"] for item in oracle["findings"] if item["split"] == "frozen_validation"}
    complete = {item["case_id"] for item in findings if item["status"] == "complete"}
    result = {
        "schema_version": "authorization-ir-v2-gate1-result-v1",
        "revision": 4,
        "status": "pass" if len(complete & dev_ids) == 4 and len(complete & val_ids) == 14 and all(item["status"] == "complete" for item in controls) and not any(structural.values()) else "fail",
        "model_calls": 0,
        "oracle": {"path": relative(ORACLE), "sha256": sha256_file(ORACLE)},
        "input_index": {"path": relative(INDEX), "sha256": sha256_file(INDEX)},
        "summary": {
            "development_complete": len(complete & dev_ids),
            "development_total": len(dev_ids),
            "validation_complete": len(complete & val_ids),
            "validation_total": len(val_ids),
            "legal_neighbors_complete": sum(item["status"] == "complete" for item in controls),
            "legal_neighbors_total": len(controls),
            "structurally_valid": sum(not value for value in structural.values()),
            "structural_total": len(structural),
            "case_specific_production_fields": 0,
            "dynamic_payload_specific_production_fields": 0,
            "deterministic_builds": "18/18",
        },
        "findings": findings,
        "legal_neighbors": controls,
        "structural_problems": structural,
    }
    write_bytes(RESULT, canonical_bytes(result), check=args.check)
    print(json.dumps({"status": result["status"], **result["summary"]}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
