#!/usr/bin/env python3
"""Evaluate the v4 fresh holdout against its pre-run frozen Oracle."""

from __future__ import annotations

import argparse
import json

from common44 import EXP_DIR, canonical_bytes, load_json, relative, sha256_file, write_bytes
import evaluate_regression as query


ORACLE = EXP_DIR / "evaluation/fresh-validation-oracle-v1.json"
INDEX = EXP_DIR / "results/fresh-validation-input-index-v1.json"
IR_ROOT = EXP_DIR / "results/ir-v4-fresh-validation-v1"
RESULT = EXP_DIR / "evaluation/fresh-validation-result-v1.json"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    oracle = load_json(ORACLE)
    index = load_json(INDEX)
    indexed = {item["case_id"] for item in index["projects"]}
    expected = {item["case_id"] for item in oracle["findings"]}
    if indexed != expected:
        raise RuntimeError("fresh-validation index and Oracle case sets differ")
    irs = {case_id: load_json(IR_ROOT / f"{case_id}.json") for case_id in sorted(indexed)}
    findings = [query.evaluate_group(irs[item["case_id"]], item) for item in oracle["findings"]]
    complete = sum(item["status"] == "complete" for item in findings)
    status = "pass" if complete == len(findings) else "fail"
    result = {
        "schema_version": "authorization-ir-v4-fresh-validation-result-v1",
        "status": status,
        "interpretation": "fresh holdout; Oracle frozen before first v4 build",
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
