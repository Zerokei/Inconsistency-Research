#!/usr/bin/env python3
"""Audit shared fact stores against the frozen focus-free static indexes."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from common import REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


STATIC_RUN = (
    REPO_ROOT
    / "experiments/20-automatic-candidate-generation/results/static-index-v2/run-index.json"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--store-run", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    run_path = args.store_run if args.store_run.is_absolute() else REPO_ROOT / args.store_run
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    run = load_json(run_path)
    static = load_json(STATIC_RUN)
    static_by_sample = {item["sample_id"]: item for item in static["samples"]}
    comparisons = {
        "functions": "indexed_functions",
        "target_functions": "indexed_target_functions",
        "call_edges": "analyzed_call_edges",
        "data_edges": "analyzed_data_edges",
        "effects": "analyzed_effects",
        "guards": "analyzed_guards",
        "compilation_units": "compilation_units",
        "sources": "sources",
    }
    cases: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    checked_shards = 0
    for sample in run["samples"]:
        errors: list[str] = []
        if sample["status"] != "success":
            errors.append(f"store status is {sample['status']}")
            catalog = None
        else:
            catalog_path = repo_path(sample["catalog"]["path"])
            if sha256_file(catalog_path) != sample["catalog"]["sha256"]:
                errors.append("catalog hash mismatch")
            catalog = load_json(catalog_path)
            baseline = static_by_sample[sample["sample_id"]]["static_index"]["metrics"]
            for store_key, baseline_key in comparisons.items():
                if catalog["metrics"][store_key] != baseline[baseline_key]:
                    errors.append(
                        f"metric {store_key}={catalog['metrics'][store_key]} != "
                        f"{baseline_key}={baseline[baseline_key]}"
                    )
            if catalog["provenance"]["focus_count"] != 0:
                errors.append("focus leaked into project store")
            for shard_group in catalog["shards"].values():
                for shard in shard_group:
                    checked_shards += 1
                    shard_path = catalog_path.parent / shard["path"]
                    if not shard_path.is_file():
                        errors.append(f"missing shard: {shard['path']}")
                    elif sha256_file(shard_path) != shard["sha256"]:
                        errors.append(f"shard hash mismatch: {shard['path']}")
                    elif shard_path.stat().st_size != shard["bytes"]:
                        errors.append(f"shard byte mismatch: {shard['path']}")
        record = {
            "sample_id": sample["sample_id"],
            "case_id": sample["case_id"],
            "passed": not errors,
            "errors": errors,
        }
        cases.append(record)
        if errors:
            failures.append(record)
    output = {
        "schema_version": 1,
        "purpose": "focus-free fact count, shard integrity and provenance audit",
        "store_run": rel(run_path),
        "store_run_sha256": sha256_file(run_path),
        "static_index_run": rel(STATIC_RUN),
        "static_index_run_sha256": sha256_file(STATIC_RUN),
        "checked_cases": len(cases),
        "passed_cases": len(cases) - len(failures),
        "checked_shards": checked_shards,
        "failure_count": len(failures),
        "failures": failures,
        "cases": cases,
    }
    write_json(output_path, output)
    print(rel(output_path))
    print(
        {
            "checked_cases": len(cases),
            "passed_cases": output["passed_cases"],
            "checked_shards": checked_shards,
            "failure_count": len(failures),
        }
    )
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
