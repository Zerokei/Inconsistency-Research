#!/usr/bin/env python3
"""Materialize complete focus-free candidate queues for experiment 26."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from typing import Any

from common import EXP_DIR, canonical_bytes, rel, sha256_file, write_json
from handoff import (
    build_candidate_queue,
    forbidden_output_violations,
    load_config,
    load_context,
    load_registry,
    load_soft_index,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config", type=Path, default=EXP_DIR / "config/handoff-v1.json"
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--sample-id", action="append", default=[])
    parser.add_argument("--partition")
    parser.add_argument("--reverse-input", action="store_true")
    return parser.parse_args()


def absolute(path: Path) -> Path:
    return path if path.is_absolute() else EXP_DIR.parents[1] / path


def main() -> int:
    args = parse_args()
    config = load_config(args.config)
    registry = load_registry(config)
    soft_index = load_soft_index(config)
    soft_by_sample = {item["sample_id"]: item for item in soft_index["samples"]}
    selected_ids = set(args.sample_id)
    samples = []
    for row in registry["samples"]:
        if selected_ids and row["sample_id"] not in selected_ids:
            continue
        if args.partition and row.get("evaluation_partition") != args.partition:
            continue
        samples.append(row)
    samples.sort(key=lambda item: item["sample_id"])
    output_dir = absolute(args.output_dir)
    counts: Counter[str] = Counter()
    rows: list[dict[str, Any]] = []
    total_bytes = 0
    isolation_violations: list[dict[str, Any]] = []
    for row in samples:
        sample_id = row["sample_id"]
        try:
            ctx = load_context(row, config, reverse_input=args.reverse_input)
            queue = build_candidate_queue(ctx, soft_by_sample[sample_id])
            violations = forbidden_output_violations(queue, config)
            if violations:
                isolation_violations.append(
                    {"sample_id": sample_id, "violations": violations}
                )
            path = output_dir / sample_id / "candidate-queue.json"
            write_json(path, queue)
            payload_bytes = path.stat().st_size
            total_bytes += payload_bytes
            rows.append(
                {
                    "sample_id": sample_id,
                    "case_id": row["case_id"],
                    "evaluation_partition": row.get("evaluation_partition"),
                    "status": "success",
                    "output": {
                        "path": rel(path),
                        "sha256": sha256_file(path),
                        "bytes": payload_bytes,
                    },
                    "canonical_entries": queue["metrics"]["canonical_entries"],
                    "soft_ranked_entries": queue["metrics"][
                        "soft_ranked_entries"
                    ],
                    "complete_tail_entries": queue["metrics"][
                        "complete_tail_entries"
                    ],
                    "lifecycle_entries": queue["metrics"]["lifecycle_entries"],
                    "caller_bound_candidates": queue["metrics"][
                        "candidate_caller_bindings"
                    ],
                }
            )
            counts["success"] += 1
            counts["canonical_entries"] += queue["metrics"]["canonical_entries"]
            counts["soft_ranked_entries"] += queue["metrics"][
                "soft_ranked_entries"
            ]
            counts["complete_tail_entries"] += queue["metrics"][
                "complete_tail_entries"
            ]
            print(
                f"{sample_id} success entries={queue['metrics']['canonical_entries']} "
                f"tail={queue['metrics']['complete_tail_entries']} bytes={payload_bytes}"
            )
        except Exception as exc:  # pragma: no cover - preserved in run index
            counts["failed"] += 1
            rows.append(
                {
                    "sample_id": sample_id,
                    "case_id": row["case_id"],
                    "evaluation_partition": row.get("evaluation_partition"),
                    "status": "failed",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            print(f"{sample_id} failed: {type(exc).__name__}: {exc}")
    run = {
        "schema_version": "static-handoff-run-index-v1",
        "run": output_dir.name,
        "reverse_input": args.reverse_input,
        "selected_partition": args.partition,
        "bindings": {
            "config": {
                "path": rel(args.config.resolve()),
                "sha256": sha256_file(args.config.resolve()),
            },
            "sample_registry": config["production_inputs"]["sample_registry"],
            "soft_candidate_queue": config["production_inputs"][
                "soft_candidate_queue"
            ],
            "graph_implementation": config["production_inputs"][
                "graph_implementation"
            ],
            "graph_config": config["production_inputs"]["graph_config"],
        },
        "sample_count": len(samples),
        "status_counts": dict(sorted(counts.items())),
        "candidate_queue_bytes": total_bytes,
        "production_isolation": {
            "violations": isolation_violations,
            "violation_count": sum(
                len(item["violations"]) for item in isolation_violations
            ),
        },
        "samples": rows,
    }
    run_path = output_dir / "run-index.json"
    write_json(run_path, run)
    print(
        canonical_bytes(
            {
                "run_index": rel(run_path),
                "samples": len(samples),
                "success": counts["success"],
                "failed": counts["failed"],
                "candidate_queue_bytes": total_bytes,
            }
        ).decode("utf-8").strip()
    )
    return 0 if counts["failed"] == 0 and not isolation_violations else 1


if __name__ == "__main__":
    raise SystemExit(main())
