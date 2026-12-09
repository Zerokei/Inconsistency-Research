#!/usr/bin/env python3
"""Audit saved production candidate outputs for evaluator-information leakage."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from common import REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


FORBIDDEN_KEY_PARTS = (
    "oracle",
    "ground_truth",
    "known_focus",
    "finding",
    "expected_authorization",
    "vulnerability",
    "category_label",
)
ALLOWED_KEYS = {"production_isolation.reads_known_focus"}
FORBIDDEN_PATH_PARTS = (
    "/description/",
    "/fixed/",
    "ac_categories.json",
    "/evaluation/",
    "/oracle/",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-index", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def walk(value: Any, path: str = ""):
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else key
            yield child_path, key, child
            yield from walk(child, child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk(child, f"{path}[{index}]")


def main() -> int:
    args = parse_args()
    run_path = args.run_index if args.run_index.is_absolute() else REPO_ROOT / args.run_index
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    run = load_json(run_path)
    failures = []
    checked = 0
    for sample in run["samples"]:
        if sample["status"] != "success":
            failures.append({"sample_id": sample["sample_id"], "reason": "failed_sample"})
            continue
        path = repo_path(sample["output"]["path"])
        if sha256_file(path) != sample["output"]["sha256"]:
            failures.append({"sample_id": sample["sample_id"], "reason": "hash_mismatch"})
            continue
        payload = load_json(path)
        checked += 1
        isolation = payload.get("production_isolation", {})
        if isolation != {
            "reads_gt": False,
            "reads_reports": False,
            "reads_fixed": False,
            "reads_categories": False,
            "reads_known_focus": False,
            "model_calls": 0,
        }:
            failures.append({"sample_id": sample["sample_id"], "reason": "isolation_record"})
        for location, key, value in walk(payload):
            lower_key = key.lower()
            if location not in ALLOWED_KEYS and any(part in lower_key for part in FORBIDDEN_KEY_PARTS):
                failures.append(
                    {
                        "sample_id": sample["sample_id"],
                        "reason": "forbidden_key",
                        "location": location,
                    }
                )
            if isinstance(value, str) and any(part in value for part in FORBIDDEN_PATH_PARTS):
                failures.append(
                    {
                        "sample_id": sample["sample_id"],
                        "reason": "forbidden_path",
                        "location": location,
                        "value": value,
                    }
                )
    result = {
        "schema_version": 1,
        "purpose": "production/evaluation information isolation audit",
        "run_index": rel(run_path),
        "run_index_sha256": sha256_file(run_path),
        "checked_outputs": checked,
        "failure_count": len(failures),
        "failures": failures,
    }
    write_json(output_path, result)
    print(rel(output_path))
    print(result)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
