#!/usr/bin/env python3
"""Compare two on-demand runs for byte-identical candidate artifacts."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from common import REPO_ROOT, load_json, rel, sha256_file, write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--left", required=True, type=Path)
    parser.add_argument("--right", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def resolve(path: Path) -> Path:
    return path if path.is_absolute() else REPO_ROOT / path


def candidate_map(run: dict[str, Any]) -> dict[tuple[str, int], dict[str, Any]]:
    return {
        (sample["sample_id"], candidate["rank"]): candidate
        for sample in run["samples"]
        if sample["status"] == "success"
        for candidate in sample["candidates"]
    }


def main() -> int:
    args = parse_args()
    left_path = resolve(args.left)
    right_path = resolve(args.right)
    output_path = resolve(args.output)
    left = load_json(left_path)
    right = load_json(right_path)
    left_map = candidate_map(left)
    right_map = candidate_map(right)
    keys = sorted(set(left_map) | set(right_map))
    mismatches: list[dict[str, Any]] = []
    for key in keys:
        if key not in left_map or key not in right_map:
            mismatches.append(
                {"sample_id": key[0], "rank": key[1], "kind": "candidate_presence"}
            )
            continue
        left_candidate = left_map[key]
        right_candidate = right_map[key]
        for artifact in ("view", "continuation"):
            if left_candidate[artifact]["sha256"] != right_candidate[artifact]["sha256"]:
                mismatches.append(
                    {
                        "sample_id": key[0],
                        "rank": key[1],
                        "kind": artifact,
                        "left_sha256": left_candidate[artifact]["sha256"],
                        "right_sha256": right_candidate[artifact]["sha256"],
                    }
                )
    total_artifacts = len(keys) * 2
    matched_artifacts = total_artifacts - len(mismatches)
    output = {
        "schema_version": 1,
        "purpose": "byte stability of deterministic views and continuation state",
        "left": rel(left_path),
        "left_sha256": sha256_file(left_path),
        "right": rel(right_path),
        "right_sha256": sha256_file(right_path),
        "candidate_keys": len(keys),
        "artifacts": total_artifacts,
        "matched_artifacts": matched_artifacts,
        "stability_ratio": matched_artifacts / total_artifacts if total_artifacts else None,
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print(
        {
            "candidate_keys": len(keys),
            "artifacts": total_artifacts,
            "matched_artifacts": matched_artifacts,
            "mismatch_count": len(mismatches),
        }
    )
    return int(bool(mismatches))


if __name__ == "__main__":
    raise SystemExit(main())
