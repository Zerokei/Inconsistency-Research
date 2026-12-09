#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from common43 import EXP_DIR, canonical_bytes, load_json, relative, sha256_file, write_bytes


ORACLE = EXP_DIR / "evaluation/development-oracle-v1.json"
INDEX = EXP_DIR / "results/development-input-index-v1.json"
IR_ROOT = EXP_DIR / "results/ir-v3-development-v1"
RESULT = EXP_DIR / "evaluation/development-result-v1.json"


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


def matches(value: dict[str, Any], match: dict[str, Any]) -> bool:
    for key, expected in match.items():
        if key.endswith("_contains"):
            field = key.removesuffix("_contains")
        elif key.endswith("_all"):
            field = key.removesuffix("_all")
        elif key.endswith("_any"):
            field = key.removesuffix("_any")
        else:
            field = key
        if not match_value(value.get(field), key, expected):
            return False
    return True


def evaluate_requirement(ir: dict[str, Any], requirement: dict[str, Any]) -> tuple[bool, str]:
    frame = unique_frame(ir, requirement["frame"])
    if frame is None:
        return False, "frame absent or non-unique"
    if requirement["type"] == "record":
        records = [item for item in frame["records"] if matches(item, requirement["match"])]
        return bool(records), records[0]["source_ref"] if records else "no matching record"
    if requirement["type"] == "binding":
        for record in frame["records"]:
            if not matches(record, requirement["call"]):
                continue
            for binding in record.get("bindings", []):
                if matches(binding, requirement["binding"]):
                    return True, record["source_ref"]
        return False, "no matching binding"
    if requirement["type"] == "modifier":
        values = [item for item in frame["modifier_applications"] if matches(item, requirement["match"])]
        return bool(values), frame["source_ref"] if values else "no matching modifier application"
    raise ValueError(requirement["type"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    oracle = load_json(ORACLE)
    index = load_json(INDEX)
    projects = {item["case_id"]: item for item in index["projects"]}
    results = []
    for item in oracle["cases"]:
        ir = load_json(IR_ROOT / f"{item['case_id']}.json")
        requirements = []
        for requirement in item["requirements"]:
            passed, evidence = evaluate_requirement(ir, requirement)
            requirements.append({
                "id": requirement["id"],
                "claim": requirement["claim"],
                "passed": passed,
                "evidence": evidence,
            })
        results.append({
            "case_id": item["case_id"],
            "status": "complete" if all(value["passed"] for value in requirements) else "incomplete",
            "requirements": requirements,
        })
    complete = sum(item["status"] == "complete" for item in results)
    result = {
        "schema_version": "authorization-ir-v3-development-result-v1",
        "status": "pass" if complete == len(results) else "fail",
        "model_calls": 0,
        "oracle": {"path": relative(ORACLE), "sha256": sha256_file(ORACLE)},
        "input_index": {"path": relative(INDEX), "sha256": sha256_file(INDEX)},
        "summary": {"complete": complete, "total": len(results)},
        "cases": results,
    }
    write_bytes(RESULT, canonical_bytes(result), check=args.check)
    print(json.dumps({"status": result["status"], **result["summary"]}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
