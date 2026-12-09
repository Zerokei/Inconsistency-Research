#!/usr/bin/env python3
"""Rerank neutral structural candidates with a diversity-preserving scheduler.

Authorization defects occur both in small public wrappers and in complex state
transitions.  A single complexity score starves the former on large projects.
This scheduler interleaves five generic structural views and does not inspect
names, paths, GT, reports, or focus data.
"""

from __future__ import annotations

import argparse
from collections import deque
from pathlib import Path
from typing import Any, Callable

from common import EXP_DIR, REPO_ROOT, load_json, rel, repo_path, sha256_file, write_json


DEFAULT_INPUT = EXP_DIR / "results/structural-ranking-v1/candidate-index.json"
DEFAULT_CONFIG = EXP_DIR / "config/diverse-lanes-v2.json"
DEFAULT_OUTPUT = EXP_DIR / "results/diverse-lanes-v2"


def boundary_activity(candidate: dict[str, Any]) -> int:
    counts = candidate["summary_counts"]
    return counts["state_writes"] + counts["call_edges"]


def structural_size(candidate: dict[str, Any]) -> int:
    counts = candidate["summary_counts"]
    return sum(
        counts[name]
        for name in (
            "state_writes",
            "effects",
            "call_edges",
            "data_edges",
            "guards",
            "modifiers",
            "unresolved",
        )
    )


def guard_count(candidate: dict[str, Any]) -> int:
    counts = candidate["summary_counts"]
    return counts["guards"] + counts["modifiers"]


def lane_definitions() -> dict[str, tuple[Callable[[dict[str, Any]], bool], Callable[[dict[str, Any]], tuple[Any, ...]]]]:
    return {
        "small_unguarded_boundary": (
            lambda item: boundary_activity(item) > 0 and guard_count(item) == 0,
            lambda item: (structural_size(item), item["candidate_id"]),
        ),
        "small_guarded_boundary": (
            lambda item: boundary_activity(item) > 0 and guard_count(item) > 0,
            lambda item: (guard_count(item), structural_size(item), item["candidate_id"]),
        ),
        "direct_state_change": (
            lambda item: item["summary_counts"]["state_writes"] > 0,
            lambda item: (
                guard_count(item),
                -item["summary_counts"]["state_writes"],
                -item["summary_counts"]["unresolved"],
                item["candidate_id"],
            ),
        ),
        "external_boundary": (
            lambda item: item["summary_counts"]["call_edges"] > 0,
            lambda item: (
                -item["summary_counts"]["unresolved"],
                guard_count(item),
                -item["summary_counts"]["call_edges"],
                item["candidate_id"],
            ),
        ),
        "complex_activity": (
            lambda item: True,
            lambda item: (-item["score"], item["candidate_id"]),
        ),
    }


def rerank(candidates: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    definitions = lane_definitions()
    if set(config["lane_order"]) - set(definitions):
        raise ValueError("unknown lane in configuration")
    queues: dict[str, deque[dict[str, Any]]] = {}
    memberships: dict[str, list[str]] = {item["candidate_id"]: [] for item in candidates}
    for lane in config["lane_order"]:
        predicate, key = definitions[lane]
        selected = sorted((item for item in candidates if predicate(item)), key=key)
        queues[lane] = deque(selected)
        for item in selected:
            memberships[item["candidate_id"]].append(lane)

    output: list[dict[str, Any]] = []
    emitted: set[str] = set()
    while len(emitted) < len(candidates):
        progress = False
        for lane in config["lane_order"]:
            quota = config["round_robin_quota"]
            produced = 0
            queue = queues[lane]
            while queue and produced < quota:
                candidate = queue.popleft()
                if candidate["candidate_id"] in emitted:
                    continue
                record = dict(candidate)
                record["selected_from_lane"] = lane
                record["lane_memberships"] = memberships[candidate["candidate_id"]]
                output.append(record)
                emitted.add(candidate["candidate_id"])
                produced += 1
                progress = True
        if not progress:
            raise RuntimeError("lane scheduler stopped before emitting every candidate")

    for rank, candidate in enumerate(output, start=1):
        candidate["rank"] = rank
    return output


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-index", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    input_path = args.input_index if args.input_index.is_absolute() else REPO_ROOT / args.input_index
    config_path = args.config if args.config.is_absolute() else REPO_ROOT / args.config
    output_dir = args.output_dir if args.output_dir.is_absolute() else REPO_ROOT / args.output_dir
    input_index = load_json(input_path)
    config = load_json(config_path)
    samples: list[dict[str, Any]] = []
    for item in input_index["samples"]:
        source_path = repo_path(item["path"])
        source = load_json(source_path)
        output = dict(source)
        output["ranking"] = {
            "name": config["name"],
            "lexical_features_used": False,
            "candidate_count": len(source["candidates"]),
            "deduplicated_function_ref_count": source["ranking"]["deduplicated_function_ref_count"],
            "parent_ranking": source["ranking"]["name"],
        }
        output["candidates"] = rerank(source["candidates"], config)
        output["provenance"] = {
            **source["provenance"],
            "parent_candidates": rel(source_path),
            "parent_candidates_sha256": sha256_file(source_path),
            "reranker": rel(Path(__file__)),
            "reranker_sha256": sha256_file(Path(__file__)),
            "reranking_config": rel(config_path),
            "reranking_config_sha256": sha256_file(config_path),
        }
        sample_path = output_dir / item["sample_id"] / "candidates.json"
        write_json(sample_path, output)
        samples.append(
            {
                **{key: item[key] for key in ("sample_id", "case_id", "source_cohort")},
                "path": rel(sample_path),
                "sha256": sha256_file(sample_path),
                "bytes": sample_path.stat().st_size,
                "candidate_count": len(output["candidates"]),
                "deduplicated_function_ref_count": output["ranking"]["deduplicated_function_ref_count"],
                "neutral_view_sha256": item["neutral_view_sha256"],
            }
        )

    index = {
        "schema_version": 1,
        "scope": "focus-free diverse structural candidate scheduling",
        "parent_candidate_index": rel(input_path),
        "parent_candidate_index_sha256": sha256_file(input_path),
        "config": rel(config_path),
        "config_sha256": sha256_file(config_path),
        "reranker": rel(Path(__file__)),
        "reranker_sha256": sha256_file(Path(__file__)),
        "sample_count": len(samples),
        "samples": samples,
    }
    index_path = output_dir / "candidate-index.json"
    write_json(index_path, index)
    print(rel(index_path))


if __name__ == "__main__":
    main()
