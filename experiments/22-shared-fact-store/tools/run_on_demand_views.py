#!/usr/bin/env python3
"""Materialize deterministic on-demand views for frozen experiment-20 candidates."""

from __future__ import annotations

import argparse
import concurrent.futures
from collections import Counter
from pathlib import Path
from typing import Any

from common import EXP_DIR, REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json
from query_on_demand_view import StoreReader, build_view, forbidden_fields


CANDIDATE_RUN = (
    REPO_ROOT
    / "experiments/20-automatic-candidate-generation/results/candidate-lanes-v3/run-index.json"
)
CONFIG = EXP_DIR / "config/retrieval-v1.json"
SCHEMA = EXP_DIR / "schemas/authorization-path-facts-v2.schema.json"


def materialize_candidate(
    sample: dict[str, Any],
    candidate: dict[str, Any],
    catalog_path: Path,
    output_dir: Path,
    config: dict[str, Any],
    config_sha256: str,
) -> dict[str, Any]:
    reader = StoreReader(catalog_path)
    metadata = {
        "sample_id": sample["sample_id"],
        "case_id": sample["case_id"],
        "rank": candidate["rank"],
        "candidate_id": candidate["candidate_id"],
        "function_ref": candidate["function_ref"],
        "canonical_name": candidate["canonical_name"],
        "candidate_queue_sha256": sample["candidate_output_sha256"],
        "config_sha256": config_sha256,
    }
    view, state = build_view(reader, metadata, config)
    leaks = forbidden_fields(view, set(config["forbidden_semantic_fields"]))
    if leaks:
        raise ValueError(f"forbidden semantic fields: {leaks}")
    candidate_dir = output_dir / sample["sample_id"] / f"candidate-{candidate['rank']:02d}"
    view_path = candidate_dir / "on-demand.json"
    state_path = candidate_dir / "continuation.json"
    write_json(view_path, view)
    write_json(state_path, state)
    if view_path.stat().st_size != view["metrics"]["serialized_bytes"]:
        raise ValueError(f"serialized byte mismatch: {view_path}")
    return {
        "rank": candidate["rank"],
        "candidate_id": candidate["candidate_id"],
        "function_ref": candidate["function_ref"],
        "canonical_name": candidate["canonical_name"],
        "view": {
            "path": rel(view_path),
            "sha256": sha256_file(view_path),
            "bytes": view_path.stat().st_size,
            "metrics": view["metrics"],
        },
        "continuation": {
            "path": rel(state_path),
            "sha256": sha256_file(state_path),
            "bytes": state_path.stat().st_size,
            "status": view["continuation"]["status"],
            "token": view["continuation"]["token"],
            "frontier_count": view["continuation"]["frontier_count"],
        },
        "retrieval": view["retrieval_evidence"],
    }


def run_sample(
    sample: dict[str, Any],
    store_sample: dict[str, Any],
    output_dir: Path,
    config: dict[str, Any],
    config_sha256: str,
    top_k: int,
) -> dict[str, Any]:
    if store_sample["status"] != "success":
        raise ValueError(f"project store unavailable: {sample['sample_id']}")
    catalog_path = repo_path(store_sample["catalog"]["path"])
    if sha256_file(catalog_path) != store_sample["catalog"]["sha256"]:
        raise ValueError(f"project catalog changed: {sample['sample_id']}")
    candidates = [
        materialize_candidate(
            sample,
            candidate,
            catalog_path,
            output_dir,
            config,
            config_sha256,
        )
        for candidate in sample["capsules"]
        if int(candidate["rank"]) <= top_k
    ]
    candidates.sort(key=lambda item: item["rank"])
    return {
        "sample_id": sample["sample_id"],
        "case_id": sample["case_id"],
        "source_cohort": sample["source_cohort"],
        "evaluation_partition": sample["evaluation_partition"],
        "context_conditioning": sample["context_conditioning"],
        "status": "success",
        "project_store": store_sample["catalog"],
        "candidate_count": len(candidates),
        "candidates": candidates,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate-run", type=Path, default=CANDIDATE_RUN)
    parser.add_argument("--store-run", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--partition",
        choices=("development", "context_neutral_validation", "context_conditioned"),
    )
    parser.add_argument("--sample-id", action="append", default=[])
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--jobs", type=int, default=2)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    candidate_path = (
        args.candidate_run
        if args.candidate_run.is_absolute()
        else REPO_ROOT / args.candidate_run
    )
    store_path = (
        args.store_run if args.store_run.is_absolute() else REPO_ROOT / args.store_run
    )
    config_path = args.config if args.config.is_absolute() else REPO_ROOT / args.config
    output_dir = (
        args.output_dir if args.output_dir.is_absolute() else REPO_ROOT / args.output_dir
    )
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError(f"refusing to overwrite non-empty output directory: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    candidate_run = load_json(candidate_path)
    store_run = load_json(store_path)
    config = load_json(config_path)
    config_sha256 = sha256_file(config_path)
    stores = {item["sample_id"]: item for item in store_run["samples"]}
    selected_ids = set(args.sample_id)
    samples = [
        item
        for item in candidate_run["samples"]
        if item["status"] == "success"
        and (args.partition is None or item["evaluation_partition"] == args.partition)
        and (not selected_ids or item["sample_id"] in selected_ids)
    ]
    if selected_ids - {item["sample_id"] for item in samples}:
        raise ValueError("unknown, failed, or out-of-partition sample requested")
    missing_stores = {item["sample_id"] for item in samples} - set(stores)
    if missing_stores:
        raise ValueError(f"missing project stores: {sorted(missing_stores)}")
    order = {item["sample_id"]: position for position, item in enumerate(samples)}
    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as executor:
        futures = {
            executor.submit(
                run_sample,
                sample,
                stores[sample["sample_id"]],
                output_dir,
                config,
                config_sha256,
                args.top_k,
            ): sample
            for sample in samples
        }
        for future in concurrent.futures.as_completed(futures):
            sample = futures[future]
            try:
                result = future.result()
            except Exception as error:  # pragma: no cover - persisted for audit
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
    continuation_counts = Counter(
        candidate["continuation"]["status"]
        for sample in results
        if sample["status"] == "success"
        for candidate in sample["candidates"]
    )
    run_index = {
        "schema_version": 1,
        "scope": "project-store on-demand candidate path facts; production input contains no GT",
        "candidate_run": rel(candidate_path),
        "candidate_run_sha256": sha256_file(candidate_path),
        "store_run": rel(store_path),
        "store_run_sha256": sha256_file(store_path),
        "config": rel(config_path),
        "config_sha256": config_sha256,
        "schema": rel(SCHEMA),
        "schema_sha256": sha256_file(SCHEMA),
        "selected_partition": args.partition,
        "top_k": args.top_k,
        "sample_count": len(results),
        "candidate_count": sum(item.get("candidate_count", 0) for item in results),
        "status_counts": dict(sorted(status_counts.items())),
        "continuation_status_counts": dict(sorted(continuation_counts.items())),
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
            "continuation_status_counts": run_index["continuation_status_counts"],
        }
    )
    return int(any(item["status"] != "success" for item in results))


if __name__ == "__main__":
    raise SystemExit(main())
