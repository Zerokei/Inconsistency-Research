#!/usr/bin/env python3
"""Compare experiment-24 semantic outputs across input orderings."""

from __future__ import annotations

import argparse
from pathlib import Path

from closure_stubs import production_semantic_projection
from common import REPO_ROOT, canonical_bytes, load_json, rel, repo_path, write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--left", required=True, type=Path)
    parser.add_argument("--right", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def absolute(path: Path) -> Path:
    return path if path.is_absolute() else REPO_ROOT / path


def main() -> int:
    args = parse_args()
    left_path = absolute(args.left)
    right_path = absolute(args.right)
    output_path = absolute(args.output)
    left = load_json(left_path)
    right = load_json(right_path)
    left_by_sample = {item["sample_id"]: item for item in left["samples"]}
    right_by_sample = {item["sample_id"]: item for item in right["samples"]}
    sample_ids = sorted(set(left_by_sample) | set(right_by_sample))
    cases = []
    for sample_id in sample_ids:
        left_row = left_by_sample.get(sample_id)
        right_row = right_by_sample.get(sample_id)
        same = False
        if (
            left_row is not None
            and right_row is not None
            and left_row["status"] == right_row["status"] == "success"
        ):
            left_analysis = load_json(repo_path(left_row["output"]["path"]))
            right_analysis = load_json(repo_path(right_row["output"]["path"]))
            same = canonical_bytes(
                production_semantic_projection(left_analysis)
            ) == canonical_bytes(production_semantic_projection(right_analysis))
        cases.append(
            {
                "sample_id": sample_id,
                "left_present": left_row is not None,
                "right_present": right_row is not None,
                "semantic_output_equal": same,
            }
        )
    output = {
        "schema_version": 1,
        "left": rel(left_path),
        "right": rel(right_path),
        "sample_count": len(cases),
        "equal_samples": sum(item["semantic_output_equal"] for item in cases),
        "all_equal": all(item["semantic_output_equal"] for item in cases),
        "cases": cases,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print({"samples": len(cases), "all_equal": output["all_equal"]})
    return int(not output["all_equal"])


if __name__ == "__main__":
    raise SystemExit(main())
