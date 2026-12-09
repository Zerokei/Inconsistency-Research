#!/usr/bin/env python3
"""Evaluate the 18-case v4 repaired regression and ten benign controls."""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

from common44 import EXP_DIR, REPO_ROOT, canonical_bytes, load_json, relative, sha256_file, write_bytes


ORACLE = EXP_DIR / "evaluation/oracle-v1.json"
INDEX = EXP_DIR / "results/regression-input-index-v1.json"
IR_ROOT = EXP_DIR / "results/ir-v4-regression-v1"
RESULT = EXP_DIR / "evaluation/regression-result-v1.json"


def match_value(actual: Any, key: str, expected: Any) -> bool:
    if key.endswith("_contains"):
        if isinstance(actual, str):
            return str(expected) in actual
        if isinstance(actual, list):
            return expected in actual
        return False
    if key.endswith("_all"):
        return isinstance(actual, list) and set(expected) <= set(actual)
    if key.endswith("_any"):
        return isinstance(actual, list) and bool(set(expected) & set(actual))
    if key.endswith("_prefix"):
        return isinstance(actual, str) and actual.startswith(str(expected))
    return actual == expected


def matches(value: dict[str, Any], match: dict[str, Any]) -> bool:
    for key, expected in match.items():
        field = key
        for suffix in ("_contains", "_all", "_any", "_prefix"):
            if field.endswith(suffix):
                field = field.removesuffix(suffix)
                break
        if not match_value(value.get(field), key, expected):
            return False
    return True


def compose_oracle() -> dict[str, Any]:
    metadata = load_json(ORACLE)
    parents = []
    for key in ("development_parent", "validation_parent"):
        item = metadata[key]
        path = REPO_ROOT / item["path"]
        if sha256_file(path) != item["sha256"]:
            raise RuntimeError(f"Oracle parent changed: {item['path']}")
        parents.append(load_json(path))
    development, validation = parents
    findings = copy.deepcopy(development["cases"] + validation["findings"])
    for finding in findings[: len(development["cases"])]:
        for requirement in finding["requirements"]:
            requirement["frame_match"] = {"name": requirement.pop("frame")}
    controls = copy.deepcopy(validation["legal_controls"])
    by_id = {
        requirement["id"]: requirement
        for item in findings + controls
        for requirement in item["requirements"]
    }
    for correction in metadata["corrections"]:
        requirement = by_id[correction["requirement_id"]]
        container, field = correction["field"].split(".", 1)
        if requirement[container][field] != correction["old"]:
            raise RuntimeError("Oracle correction old value differs")
        requirement[container][field] = correction["new"]
    return {"findings": findings, "legal_controls": controls}


def select_frames(ir: dict[str, Any], requirement: dict[str, Any]) -> list[dict[str, Any]]:
    return [frame for frame in ir["frames"] if matches(frame, requirement.get("frame_match", {}))]


def evaluate_requirement(ir: dict[str, Any], requirement: dict[str, Any]) -> tuple[bool, str]:
    kind = requirement["type"]
    if kind == "state":
        values = [state for state in ir["states"] if matches(state, requirement["match"])]
        return bool(values), values[0]["source_ref"] if values else "no matching state"
    if kind in {"global_record", "global_absence_record"}:
        values = [
            record
            for frame in ir["frames"]
            if not requirement.get("frame_contract") or frame["contract"] == requirement["frame_contract"]
            for record in frame["records"]
            if matches(record, requirement["match"])
        ]
        if kind == "global_record":
            return bool(values), values[0]["source_ref"] if values else "no matching record in project"
        return not values, "no matching record in project" if not values else values[0]["source_ref"]

    frames = select_frames(ir, requirement)
    if not frames:
        return False, "no matching frame"
    if kind == "frame":
        return True, frames[0]["source_ref"]
    if kind in {"record", "absence_record"}:
        values = [record for frame in frames for record in frame["records"] if matches(record, requirement["match"])]
        if kind == "record":
            return bool(values), values[0]["source_ref"] if values else "no matching record"
        return not values, "no matching record in matched frames" if not values else values[0]["source_ref"]
    if kind == "binding":
        for frame in frames:
            for record in frame["records"]:
                if not matches(record, requirement["call"]):
                    continue
                for binding in record.get("bindings", []):
                    if matches(binding, requirement["binding"]):
                        return True, record["source_ref"]
        return False, "no matching call binding"
    if kind in {"modifier", "absence_modifier"}:
        values = [
            modifier
            for frame in frames
            for modifier in frame["modifier_applications"]
            if matches(modifier, requirement["match"])
        ]
        if kind == "modifier":
            return bool(values), frames[0]["source_ref"] if values else "no matching modifier application"
        return not values, "no matching modifier application" if not values else frames[0]["source_ref"]
    raise ValueError(kind)


def evaluate_group(ir: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
    requirements = []
    for requirement in item["requirements"]:
        passed, evidence = evaluate_requirement(ir, requirement)
        requirements.append({
            "id": requirement["id"],
            "claim": requirement["claim"],
            "passed": passed,
            "evidence": evidence,
        })
    return {
        "case_id": item["case_id"],
        "id": item.get("id", item["case_id"]),
        "status": "complete" if all(value["passed"] for value in requirements) else "incomplete",
        "requirements": requirements,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    oracle = compose_oracle()
    index = load_json(INDEX)
    cases = {item["case_id"] for item in index["projects"]}
    expected = {item["case_id"] for item in oracle["findings"]}
    if cases != expected:
        raise RuntimeError("regression index and composed Oracle case sets differ")
    irs = {case_id: load_json(IR_ROOT / f"{case_id}.json") for case_id in sorted(cases)}
    findings = [evaluate_group(irs[item["case_id"]], item) for item in oracle["findings"]]
    controls = [evaluate_group(irs[item["case_id"]], item) for item in oracle["legal_controls"]]
    finding_complete = sum(item["status"] == "complete" for item in findings)
    control_complete = sum(item["status"] == "complete" for item in controls)
    status = "pass" if finding_complete == len(findings) and control_complete == len(controls) else "fail"
    result = {
        "schema_version": "authorization-ir-v4-regression-result-v1",
        "status": status,
        "interpretation": "seen repaired regression; not fresh validation",
        "model_calls": 0,
        "oracle": {"path": relative(ORACLE), "sha256": sha256_file(ORACLE)},
        "input_index": {"path": relative(INDEX), "sha256": sha256_file(INDEX)},
        "summary": {
            "finding_complete": finding_complete,
            "finding_total": len(findings),
            "legal_control_complete": control_complete,
            "legal_control_total": len(controls),
        },
        "findings": findings,
        "legal_controls": controls,
    }
    write_bytes(RESULT, canonical_bytes(result), check=args.check)
    print(json.dumps({"status": status, **result["summary"]}, indent=2, sort_keys=True))
    return 0 if status == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
