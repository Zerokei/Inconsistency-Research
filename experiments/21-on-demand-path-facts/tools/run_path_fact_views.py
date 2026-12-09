#!/usr/bin/env python3
"""Materialize three deterministic fact tiers for frozen experiment-20 candidates."""

from __future__ import annotations

import argparse
import concurrent.futures
from collections import Counter
from pathlib import Path
from typing import Any

from common import EXP_DIR, REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json
from extract_path_fact_view import adaptive_tier, build_view


SOURCE_RUN = (
    REPO_ROOT
    / "experiments/20-automatic-candidate-generation/results/candidate-lanes-v3/run-index.json"
)
CONFIG = EXP_DIR / "config/path-fact-tiers-v1.json"
SCHEMA = EXP_DIR / "schemas/authorization-path-facts-v1.schema.json"


def forbidden_fields(value: Any, forbidden: set[str], path: str = "$") -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key in forbidden:
                found.append(f"{path}.{key}")
            found.extend(forbidden_fields(child, forbidden, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(forbidden_fields(child, forbidden, f"{path}[{index}]"))
    return found


def materialize_candidate(
    sample: dict[str, Any],
    capsule_record: dict[str, Any],
    output_dir: Path,
    config: dict[str, Any],
) -> dict[str, Any]:
    capsule_path = repo_path(capsule_record["path"])
    if sha256_file(capsule_path) != capsule_record["sha256"]:
        raise ValueError(f"source capsule changed: {capsule_record['path']}")
    capsule = load_json(capsule_path)
    metadata = {
        "sample_id": sample["sample_id"],
        "case_id": sample["case_id"],
        "rank": capsule_record["rank"],
        "candidate_id": capsule_record["candidate_id"],
        "function_ref": capsule_record["function_ref"],
        "canonical_name": capsule_record["canonical_name"],
        "source_capsule_sha256": capsule_record["sha256"],
    }
    functions = {item["id"]: item for item in capsule["functions"]}
    selected_tier, reasons = adaptive_tier(
        capsule_record["function_ref"], functions, capsule["call_edges"], config
    )
    candidate_dir = output_dir / sample["sample_id"] / f"candidate-{capsule_record['rank']:02d}"
    tiers: dict[str, dict[str, Any]] = {}
    for tier in config["tier_order"]:
        view = build_view(capsule, metadata, config, tier)
        leaks = forbidden_fields(view, set(config["forbidden_semantic_fields"]))
        if leaks:
            raise ValueError(f"forbidden semantic fields: {leaks}")
        path = candidate_dir / f"{tier}.json"
        write_json(path, view)
        if path.stat().st_size != view["metrics"]["serialized_bytes"]:
            raise ValueError(f"serialized byte mismatch: {path}")
        tiers[tier] = {
            "path": rel(path),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
            "metrics": view["metrics"],
        }
    return {
        "rank": capsule_record["rank"],
        "candidate_id": capsule_record["candidate_id"],
        "function_ref": capsule_record["function_ref"],
        "canonical_name": capsule_record["canonical_name"],
        "source_capsule": capsule_record["path"],
        "source_capsule_sha256": capsule_record["sha256"],
        "source_capsule_bytes": capsule_record["bytes"],
        "adaptive_tier": selected_tier,
        "adaptive_reasons": reasons,
        "tiers": tiers,
    }


def run_sample(
    sample: dict[str, Any], output_dir: Path, config: dict[str, Any]
) -> dict[str, Any]:
    candidates = [
        materialize_candidate(sample, capsule, output_dir, config)
        for capsule in sample["capsules"]
    ]
    candidates.sort(key=lambda item: item["rank"])
    return {
        "sample_id": sample["sample_id"],
        "case_id": sample["case_id"],
        "source_cohort": sample["source_cohort"],
        "evaluation_partition": sample["evaluation_partition"],
        "context_conditioning": sample["context_conditioning"],
        "status": "success",
        "candidate_count": len(candidates),
        "candidates": candidates,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-run", type=Path, default=SOURCE_RUN)
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--partition",
        choices=("development", "context_neutral_validation", "context_conditioned"),
    )
    parser.add_argument("--sample-id", action="append", default=[])
    parser.add_argument("--jobs", type=int, default=2)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    source_path = args.source_run if args.source_run.is_absolute() else REPO_ROOT / args.source_run
    config_path = args.config if args.config.is_absolute() else REPO_ROOT / args.config
    output_dir = args.output_dir if args.output_dir.is_absolute() else REPO_ROOT / args.output_dir
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError(f"refusing to overwrite non-empty output directory: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    source = load_json(source_path)
    config = load_json(config_path)
    selected_ids = set(args.sample_id)
    samples = [
        item
        for item in source["samples"]
        if (args.partition is None or item["evaluation_partition"] == args.partition)
        and (not selected_ids or item["sample_id"] in selected_ids)
    ]
    if selected_ids - {item["sample_id"] for item in samples}:
        raise ValueError("unknown or out-of-partition sample requested")
    order = {item["sample_id"]: position for position, item in enumerate(samples)}
    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as executor:
        futures = {
            executor.submit(run_sample, sample, output_dir, config): sample
            for sample in samples
        }
        for future in concurrent.futures.as_completed(futures):
            sample = futures[future]
            try:
                result = future.result()
            except Exception as error:
                result = {
                    "sample_id": sample["sample_id"],
                    "case_id": sample["case_id"],
                    "source_cohort": sample["source_cohort"],
                    "evaluation_partition": sample["evaluation_partition"],
                    "status": "failed",
                    "error_type": type(error).__name__,
                    "error": str(error),
                }
            results.append(result)
            print({"sample_id": sample["sample_id"], "status": result["status"]})
    results.sort(key=lambda item: order[item["sample_id"]])
    status_counts = Counter(item["status"] for item in results)
    adaptive_counts = Counter(
        candidate["adaptive_tier"]
        for sample in results
        if sample["status"] == "success"
        for candidate in sample["candidates"]
    )
    run_index = {
        "schema_version": 1,
        "scope": "candidate-local three-tier path facts; production input contains no GT",
        "source_run": rel(source_path),
        "source_run_sha256": sha256_file(source_path),
        "config": rel(config_path),
        "config_sha256": sha256_file(config_path),
        "schema": rel(SCHEMA),
        "schema_sha256": sha256_file(SCHEMA),
        "selected_partition": args.partition,
        "sample_count": len(results),
        "candidate_count": sum(item.get("candidate_count", 0) for item in results),
        "status_counts": dict(sorted(status_counts.items())),
        "adaptive_tier_counts": dict(sorted(adaptive_counts.items())),
        "samples": results,
    }
    index_path = output_dir / "run-index.json"
    write_json(index_path, run_index)
    print(rel(index_path))
    print(
        {
            "samples": len(results),
            "candidates": run_index["candidate_count"],
            "status_counts": run_index["status_counts"],
            "adaptive_tier_counts": run_index["adaptive_tier_counts"],
        }
    )
    return int(any(item["status"] != "success" for item in results))


if __name__ == "__main__":
    raise SystemExit(main())

