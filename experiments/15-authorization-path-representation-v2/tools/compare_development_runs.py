#!/usr/bin/env python3
"""Compare two development runs by deterministic artifact hashes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=False) + "\n").encode()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-a", required=True, type=Path)
    parser.add_argument("--run-b", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    run_a = load_json(args.run_a)
    run_b = load_json(args.run_b)
    by_id_a = {sample["sample_id"]: sample for sample in run_a["samples"]}
    by_id_b = {sample["sample_id"]: sample for sample in run_b["samples"]}
    sample_ids = sorted(set(by_id_a) | set(by_id_b), key=lambda value: int(value.split("-")[1]))
    comparisons: list[dict[str, Any]] = []
    for sample_id in sample_ids:
        left = by_id_a.get(sample_id)
        right = by_id_b.get(sample_id)
        record: dict[str, Any] = {
            "sample_id": sample_id,
            "status_a": left.get("status") if left else "missing",
            "status_b": right.get("status") if right else "missing",
            "facts_byte_identical": False,
            "capsules_byte_identical": False,
        }
        if left and right and left.get("status") == right.get("status") == "success":
            record["facts_byte_identical"] = left["facts"]["sha256"] == right["facts"]["sha256"]
            record["capsules_byte_identical"] = [item["sha256"] for item in left["capsules"]] == [
                item["sha256"] for item in right["capsules"]
            ]
        comparisons.append(record)
    successful_pairs = [
        item for item in comparisons if item["status_a"] == item["status_b"] == "success"
    ]
    report = {
        "schema_version": 1,
        "sample_count": len(comparisons),
        "successful_pairs": len(successful_pairs),
        "all_successful_facts_byte_identical": all(
            item["facts_byte_identical"] for item in successful_pairs
        ),
        "all_successful_capsules_byte_identical": all(
            item["capsules_byte_identical"] for item in successful_pairs
        ),
        "samples": comparisons,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(canonical_bytes(report))
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0 if (
        len(successful_pairs) == len(comparisons)
        and report["all_successful_facts_byte_identical"]
        and report["all_successful_capsules_byte_identical"]
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
