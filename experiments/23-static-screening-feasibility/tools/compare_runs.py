#!/usr/bin/env python3
"""Compare candidate semantics across deterministic development reruns."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from common import REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--left", required=True, type=Path)
    parser.add_argument("--right", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def semantics(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "eligible_roots": payload["eligible_roots"],
        "function_shard_bytes": payload["function_shard_bytes"],
        "strategies": payload["strategies"],
    }


def main() -> int:
    args = parse_args()
    left_path = args.left if args.left.is_absolute() else REPO_ROOT / args.left
    right_path = args.right if args.right.is_absolute() else REPO_ROOT / args.right
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    left = load_json(left_path)
    right = load_json(right_path)
    right_samples = {item["sample_id"]: item for item in right["samples"]}
    mismatches = []
    checked = 0
    for item in left["samples"]:
        peer = right_samples.get(item["sample_id"])
        if peer is None:
            mismatches.append({"sample_id": item["sample_id"], "reason": "missing"})
            continue
        if item["status"] != "success" or peer["status"] != "success":
            mismatches.append({"sample_id": item["sample_id"], "reason": "failed"})
            continue
        checked += 1
        left_output = load_json(repo_path(item["output"]["path"]))
        right_output = load_json(repo_path(peer["output"]["path"]))
        if semantics(left_output) != semantics(right_output):
            mismatches.append(
                {"sample_id": item["sample_id"], "reason": "semantic_mismatch"}
            )
    result = {
        "schema_version": 1,
        "purpose": "input-order permutation stability",
        "left": rel(left_path),
        "left_sha256": sha256_file(left_path),
        "right": rel(right_path),
        "right_sha256": sha256_file(right_path),
        "checked_samples": checked,
        "mismatch_count": len(mismatches),
        "stability": checked / len(left["samples"]) if left["samples"] else None,
        "mismatches": mismatches,
    }
    write_json(output_path, result)
    print(rel(output_path))
    print(result)
    return int(bool(mismatches))


if __name__ == "__main__":
    raise SystemExit(main())
