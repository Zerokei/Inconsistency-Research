#!/usr/bin/env python3
"""Evaluate the replacement v4 holdout against its pre-build frozen Oracle."""

from __future__ import annotations

import argparse
import copy
import json

from common44 import EXP_DIR, REPO_ROOT, canonical_bytes, load_json, relative, sha256_file, write_bytes
import evaluate_regression as query


FREEZE = EXP_DIR / "config/fresh-validation-freeze-v2.json"
ORACLE = EXP_DIR / "evaluation/fresh-validation-oracle-v2.json"
INDEX = EXP_DIR / "results/fresh-validation-input-index-v2.json"
IR_ROOT = EXP_DIR / "results/ir-v4-fresh-validation-v2"
RESULT = EXP_DIR / "evaluation/fresh-validation-result-v2.json"


def verify_freeze() -> dict:
    freeze = load_json(FREEZE)
    for section in ("production", "selection", "evaluation"):
        for item in freeze[section].values():
            if not isinstance(item, dict) or "path" not in item:
                continue
            path = REPO_ROOT / item["path"]
            if sha256_file(path) != item["sha256"]:
                raise RuntimeError(f"frozen artifact changed: {item['path']}")
    return freeze


def compose_oracle() -> dict:
    delta = load_json(ORACLE)
    parent_path = REPO_ROOT / delta["parent"]["path"]
    if sha256_file(parent_path) != delta["parent"]["sha256"]:
        raise RuntimeError("fresh-validation Oracle parent changed")
    parent = load_json(parent_path)
    findings = copy.deepcopy(parent["findings"])
    remove_id = delta["replacement"]["remove"]
    positions = [index for index, item in enumerate(findings) if item["case_id"] == remove_id]
    if len(positions) != 1:
        raise RuntimeError("replacement case is not unique in parent Oracle")
    replacement = copy.deepcopy(delta["replacement"]["add"])
    findings[positions[0]] = replacement
    if len({item["case_id"] for item in findings}) != len(findings):
        raise RuntimeError("composed Oracle contains duplicate cases")
    return {"findings": findings}


def ensure_first_write() -> None:
    if RESULT.exists():
        raise RuntimeError("fresh validation v2 was already evaluated; use --check")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    verify_freeze()
    if not args.check:
        ensure_first_write()
    oracle = compose_oracle()
    index = load_json(INDEX)
    indexed = {item["case_id"] for item in index["projects"]}
    expected = {item["case_id"] for item in oracle["findings"]}
    if indexed != expected:
        raise RuntimeError("fresh-validation v2 index and Oracle case sets differ")
    irs = {case_id: load_json(IR_ROOT / f"{case_id}.json") for case_id in sorted(indexed)}
    findings = [query.evaluate_group(irs[item["case_id"]], item) for item in oracle["findings"]]
    complete = sum(item["status"] == "complete" for item in findings)
    status = "pass" if complete == len(findings) else "fail"
    result = {
        "schema_version": "authorization-ir-v4-fresh-validation-result-v2",
        "status": status,
        "interpretation": "fresh holdout; production rules and Oracle frozen before the first v2 build",
        "model_calls": 0,
        "oracle": {"path": relative(ORACLE), "sha256": sha256_file(ORACLE)},
        "input_index": {"path": relative(INDEX), "sha256": sha256_file(INDEX)},
        "summary": {"finding_complete": complete, "finding_total": len(findings)},
        "findings": findings,
    }
    write_bytes(RESULT, canonical_bytes(result), check=args.check)
    print(json.dumps({"status": status, **result["summary"]}, indent=2, sort_keys=True))
    return 0 if status == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
