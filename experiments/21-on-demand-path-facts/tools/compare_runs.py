#!/usr/bin/env python3
"""Compare deterministic experiment-21 view bytes across two saved runs."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from common import REPO_ROOT, load_json, rel, sha256_file, write_json


TIERS = ("direct", "authorization", "boundary")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--first", required=True, type=Path)
    parser.add_argument("--second", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def resolve(path: Path) -> Path:
    return path if path.is_absolute() else REPO_ROOT / path


def candidate_map(run: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    return {
        (sample["sample_id"], candidate["candidate_id"]): candidate
        for sample in run["samples"]
        if sample["status"] == "success"
        for candidate in sample["candidates"]
    }


def main() -> int:
    args = parse_args()
    first_path = resolve(args.first)
    second_path = resolve(args.second)
    output_path = resolve(args.output)
    first = load_json(first_path)
    second = load_json(second_path)
    first_candidates = candidate_map(first)
    second_candidates = candidate_map(second)
    candidate_keys = sorted(set(first_candidates) | set(second_candidates))
    mismatches: list[dict[str, Any]] = []
    matching_views = 0
    compared_views = 0
    adaptive_matches = 0
    for sample_id, candidate_id in candidate_keys:
        left = first_candidates.get((sample_id, candidate_id))
        right = second_candidates.get((sample_id, candidate_id))
        if left is None or right is None:
            mismatches.append(
                {
                    "sample_id": sample_id,
                    "candidate_id": candidate_id,
                    "kind": "candidate_presence",
                    "first_present": left is not None,
                    "second_present": right is not None,
                }
            )
            continue
        if left["adaptive_tier"] == right["adaptive_tier"]:
            adaptive_matches += 1
        else:
            mismatches.append(
                {
                    "sample_id": sample_id,
                    "candidate_id": candidate_id,
                    "kind": "adaptive_tier",
                    "first": left["adaptive_tier"],
                    "second": right["adaptive_tier"],
                }
            )
        for tier in TIERS:
            compared_views += 1
            first_hash = left["tiers"][tier]["sha256"]
            second_hash = right["tiers"][tier]["sha256"]
            if first_hash == second_hash:
                matching_views += 1
            else:
                mismatches.append(
                    {
                        "sample_id": sample_id,
                        "candidate_id": candidate_id,
                        "tier": tier,
                        "kind": "view_sha256",
                        "first": first_hash,
                        "second": second_hash,
                    }
                )
    output = {
        "schema_version": 1,
        "purpose": "deterministic byte-stability audit",
        "first_run": rel(first_path),
        "first_run_sha256": sha256_file(first_path),
        "second_run": rel(second_path),
        "second_run_sha256": sha256_file(second_path),
        "candidate_count": len(candidate_keys),
        "compared_views": compared_views,
        "matching_views": matching_views,
        "view_match_rate": matching_views / compared_views if compared_views else None,
        "adaptive_tier_matches": adaptive_matches,
        "adaptive_tier_match_rate": (
            adaptive_matches / len(candidate_keys) if candidate_keys else None
        ),
        "mismatches": mismatches,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print(
        {
            "candidate_count": len(candidate_keys),
            "matching_views": f"{matching_views}/{compared_views}",
            "adaptive_tier_matches": f"{adaptive_matches}/{len(candidate_keys)}",
            "mismatches": len(mismatches),
        }
    )
    return int(bool(mismatches))


if __name__ == "__main__":
    raise SystemExit(main())
