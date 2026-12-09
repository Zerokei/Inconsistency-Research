#!/usr/bin/env python3
"""Evaluate the frozen v3 holdout without importing finding labels into IR.

The Oracle is evaluation-only.  Its small query language deliberately names
only IR primitives (frames, records, bindings, modifiers and states), so the
same evaluator can be used for findings and benign controls.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from common43 import EXP_DIR, canonical_bytes, load_json, relative, sha256_file, write_bytes


ORACLE = EXP_DIR / "evaluation/validation-oracle-v1.json"
INDEX = EXP_DIR / "results/validation-input-index-v1.json"
IR_ROOT = EXP_DIR / "results/ir-v3-validation-v1"
RESULT = EXP_DIR / "evaluation/validation-result-v1.json"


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


def select_frame(ir: dict[str, Any], requirement: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    frame_match = requirement.get("frame_match", {})
    selected = [frame for frame in ir["frames"] if matches(frame, frame_match)]
    if len(selected) != 1:
        return None, f"expected one frame, found {len(selected)}"
    return selected[0], selected[0]["source_ref"]


def matching_records(frame: dict[str, Any], match: dict[str, Any]) -> list[dict[str, Any]]:
    return [record for record in frame["records"] if matches(record, match)]


def evaluate_requirement(ir: dict[str, Any], requirement: dict[str, Any]) -> tuple[bool, str]:
    kind = requirement["type"]
    if kind == "state":
        values = [state for state in ir["states"] if matches(state, requirement["match"])]
        return bool(values), values[0]["source_ref"] if values else "no matching state"

    if kind in {"global_record", "global_absence_record"}:
        values = [
            (frame, record)
            for frame in ir["frames"]
            if not requirement.get("frame_contract") or frame["contract"] == requirement["frame_contract"]
            for record in frame["records"]
            if matches(record, requirement["match"])
        ]
        if kind == "global_record":
            return bool(values), values[0][1]["source_ref"] if values else "no matching record in project"
        return not values, "no matching record in project" if not values else values[0][1]["source_ref"]

    frame, frame_evidence = select_frame(ir, requirement)
    if frame is None:
        return False, frame_evidence
    if kind == "frame":
        return True, frame_evidence
    if kind in {"record", "absence_record"}:
        values = matching_records(frame, requirement["match"])
        if kind == "record":
            return bool(values), values[0]["source_ref"] if values else "no matching record"
        return not values, "no matching record in frame" if not values else values[0]["source_ref"]
    if kind == "binding":
        for record in matching_records(frame, requirement["call"]):
            for binding in record.get("bindings", []):
                if matches(binding, requirement["binding"]):
                    return True, record["source_ref"]
        return False, "no matching call binding"
    if kind in {"modifier", "absence_modifier"}:
        values = [
            value for value in frame["modifier_applications"]
            if matches(value, requirement["match"])
        ]
        if kind == "modifier":
            return bool(values), frame["source_ref"] if values else "no matching modifier application"
        return not values, "no matching modifier application" if not values else frame["source_ref"]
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
    oracle = load_json(ORACLE)
    index = load_json(INDEX)
    indexed_cases = {item["case_id"] for item in index["projects"]}
    expected_cases = {item["case_id"] for item in oracle["findings"]}
    if indexed_cases != expected_cases:
        raise RuntimeError("validation index and Oracle case sets differ")

    irs = {case_id: load_json(IR_ROOT / f"{case_id}.json") for case_id in sorted(indexed_cases)}
    findings = [evaluate_group(irs[item["case_id"]], item) for item in oracle["findings"]]
    controls = [evaluate_group(irs[item["case_id"]], item) for item in oracle["legal_controls"]]
    finding_complete = sum(item["status"] == "complete" for item in findings)
    control_complete = sum(item["status"] == "complete" for item in controls)
    status = "pass" if finding_complete == len(findings) and control_complete == len(controls) else "fail"
    result = {
        "schema_version": "authorization-ir-v3-validation-result-v1",
        "status": status,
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
