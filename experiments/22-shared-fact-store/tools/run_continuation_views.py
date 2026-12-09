#!/usr/bin/env python3
"""Post-freeze replay of one additional continuation page for every candidate."""

from __future__ import annotations

import argparse
import concurrent.futures
from collections import Counter
from pathlib import Path
from typing import Any

from common import EXP_DIR, REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json
from query_on_demand_view import StoreReader, build_view, forbidden_fields


CONFIG = EXP_DIR / "config/retrieval-v1.json"


def continue_candidate(
    sample: dict[str, Any],
    candidate: dict[str, Any],
    output_dir: Path,
    config: dict[str, Any],
    config_sha256: str,
) -> dict[str, Any]:
    initial_view = load_json(repo_path(candidate["view"]["path"]))
    initial_state = load_json(repo_path(candidate["continuation"]["path"]))
    catalog_path = repo_path(sample["project_store"]["path"])
    reader = StoreReader(catalog_path)
    metadata = {
        "sample_id": sample["sample_id"],
        "case_id": sample["case_id"],
        "rank": candidate["rank"],
        "candidate_id": candidate["candidate_id"],
        "function_ref": candidate["function_ref"],
        "canonical_name": candidate["canonical_name"],
        "candidate_queue_sha256": initial_view["candidate"]["candidate_queue_sha256"],
        "config_sha256": config_sha256,
    }
    if initial_state["frontier"]:
        view, state = build_view(reader, metadata, config, initial_state)
        resumed = True
    else:
        view, state = initial_view, initial_state
        resumed = False
    leaks = forbidden_fields(view, set(config["forbidden_semantic_fields"]))
    if leaks:
        raise ValueError(f"forbidden semantic fields: {leaks}")
    candidate_dir = output_dir / sample["sample_id"] / f"candidate-{candidate['rank']:02d}"
    view_path = candidate_dir / "on-demand-page-2.json"
    state_path = candidate_dir / "continuation-page-2.json"
    write_json(view_path, view)
    write_json(state_path, state)
    if view_path.stat().st_size != view["metrics"]["serialized_bytes"]:
        raise ValueError(f"serialized byte mismatch: {view_path}")
    return {
        "rank": candidate["rank"],
        "candidate_id": candidate["candidate_id"],
        "function_ref": candidate["function_ref"],
        "canonical_name": candidate["canonical_name"],
        "resumed": resumed,
        "initial_view_bytes": candidate["view"]["bytes"],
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
    output_dir: Path,
    config: dict[str, Any],
    config_sha256: str,
) -> dict[str, Any]:
    candidates = [
        continue_candidate(sample, candidate, output_dir, config, config_sha256)
        for candidate in sample["candidates"]
    ]
    return {
        "sample_id": sample["sample_id"],
        "case_id": sample["case_id"],
        "source_cohort": sample["source_cohort"],
        "evaluation_partition": sample["evaluation_partition"],
        "context_conditioning": sample["context_conditioning"],
        "status": "success",
        "project_store": sample["project_store"],
        "candidate_count": len(candidates),
        "candidates": candidates,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--initial-run", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    initial_path = (
        args.initial_run if args.initial_run.is_absolute() else REPO_ROOT / args.initial_run
    )
    output_dir = (
        args.output_dir if args.output_dir.is_absolute() else REPO_ROOT / args.output_dir
    )
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError(f"refusing to overwrite non-empty output directory: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    initial = load_json(initial_path)
    config = load_json(CONFIG)
    config_sha256 = sha256_file(CONFIG)
    order = {item["sample_id"]: index for index, item in enumerate(initial["samples"])}
    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as executor:
        futures = {
            executor.submit(
                run_sample, sample, output_dir, config, config_sha256
            ): sample
            for sample in initial["samples"]
            if sample["status"] == "success"
        }
        for future in concurrent.futures.as_completed(futures):
            sample = futures[future]
            try:
                result = future.result()
            except Exception as error:  # pragma: no cover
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
    candidates = [
        candidate
        for sample in results
        if sample["status"] == "success"
        for candidate in sample["candidates"]
    ]
    continuation_counts = Counter(
        item["continuation"]["status"] for item in candidates
    )
    output = {
        "schema_version": 1,
        "scope": "post-freeze one-page continuation replay using frozen query rules",
        "initial_run": rel(initial_path),
        "initial_run_sha256": sha256_file(initial_path),
        "config": rel(CONFIG),
        "config_sha256": config_sha256,
        "runner": rel(Path(__file__)),
        "runner_sha256": sha256_file(Path(__file__)),
        "sample_count": len(results),
        "candidate_count": len(candidates),
        "resumed_candidates": sum(item["resumed"] for item in candidates),
        "status_counts": dict(sorted(status_counts.items())),
        "continuation_status_counts": dict(sorted(continuation_counts.items())),
        "samples": results,
    }
    index_path = output_dir / "run-index.json"
    write_json(index_path, output)
    print(rel(index_path))
    print(
        {
            "samples": len(results),
            "candidates": len(candidates),
            "resumed_candidates": output["resumed_candidates"],
            "status_counts": output["status_counts"],
            "continuation_status_counts": output["continuation_status_counts"],
        }
    )
    return int(any(item["status"] != "success" for item in results))


if __name__ == "__main__":
    raise SystemExit(main())
