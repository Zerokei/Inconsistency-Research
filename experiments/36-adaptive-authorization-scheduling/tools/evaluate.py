#!/usr/bin/env python3
"""Evaluate adaptive schedules with GT isolated from production scheduling."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from typing import Any

from common36 import EXP_DIR, load_json, rel, repo_path, sha256_file, verify, write_json


DEFAULT_CONFIG = EXP_DIR / "config/scheduler-development-v1.json"
DEFAULT_ORACLE = REPO_ROOT_ORACLE = Path(
    "experiments/23-static-screening-feasibility/evaluation/feasibility-v1.json"
)


def load_config(path: Path) -> dict[str, Any]:
    config = load_json(path)
    for key in ("dataset_manifest", "handoff_config", "candidate_run", "sample_registry"):
        verify(config["bindings"][key])
    return config


def _hit(selected_refs: set[str], roots: set[str]) -> tuple[bool, bool, int]:
    matched = selected_refs & roots
    return bool(matched), bool(roots) and roots <= selected_refs, len(matched)


def _size_stratum(candidate_count: int) -> str:
    if candidate_count <= 32:
        return "small_le_32"
    if candidate_count <= 96:
        return "medium_33_96"
    return "large_gt_96"


def _aggregate(rows: list[dict[str, Any]], strategy: str) -> dict[str, Any]:
    selected = [row["strategies"][strategy]["selected_candidates"] for row in rows]
    result = {
        "cases": len(rows),
        "any_root_hits": sum(row["strategies"][strategy]["any_root_hit"] for row in rows),
        "all_root_hits": sum(row["strategies"][strategy]["all_roots_hit"] for row in rows),
        "cases_with_roots": sum(bool(row["oracle_root_refs"]) for row in rows),
        "selected_candidates": sum(selected),
        "median_selected_candidates": median(selected) if selected else 0,
        "maximum_selected_candidates": max(selected, default=0),
        "selected_source_bytes": sum(
            row["strategies"][strategy].get("selected_source_bytes", 0)
            for row in rows
        ),
    }
    if any(
        "selected_estimated_cost_bytes" in row["strategies"][strategy]
        for row in rows
    ):
        result["selected_estimated_cost_bytes"] = sum(
            row["strategies"][strategy].get("selected_estimated_cost_bytes", 0)
            for row in rows
        )
    return result


def evaluate(
    *,
    config_path: Path,
    schedule_index_path: Path,
    output_path: Path,
    oracle_path: Path,
    development_index_path: Path | None = None,
) -> dict[str, Any]:
    config = load_config(config_path)
    schedule_index = load_json(schedule_index_path)
    oracle_full_path = repo_path(oracle_path)
    oracle = load_json(oracle_full_path)
    oracle_by_sample = {row["sample_id"]: row for row in oracle["cases"]}
    development_ids: set[str] = set()
    development_full_path: Path | None = None
    if development_index_path is not None:
        development_full_path = repo_path(development_index_path)
        development_index = load_json(development_full_path)
        development_ids = {
            row["sample_id"] for row in development_index["projects"]
        }

    run_index_path = verify(config["bindings"]["candidate_run"])
    run_index = load_json(run_index_path)
    queue_by_sample = {row["sample_id"]: row["output"] for row in run_index["samples"]}

    fixed_ks = [int(value) for value in config["baselines"]["fixed_top_k"]]
    rows: list[dict[str, Any]] = []
    for project in schedule_index["projects"]:
        sample_id = project["sample_id"]
        schedule_path = verify(project["schedule"])
        schedule = load_json(schedule_path)
        queue = load_json(verify(queue_by_sample[sample_id]))
        oracle_row = oracle_by_sample[sample_id]
        roots = set(oracle_row.get("oracle_root_refs") or [])

        selected_refs = {
            ref for candidate in schedule["selected"] for ref in candidate["function_refs"]
        }
        any_hit, all_hit, matched = _hit(selected_refs, roots)
        strategies: dict[str, Any] = {
            "adaptive": {
                "selected_candidates": len(schedule["selected"]),
                "any_root_hit": any_hit,
                "all_roots_hit": all_hit,
                "matched_roots": matched,
                "selected_estimated_cost_bytes": schedule["selection"][
                    "selected_estimated_cost_bytes"
                ],
                "selected_source_bytes": schedule["selection"]["selected_source_bytes"],
            }
        }
        for k in fixed_ks:
            candidates = queue["candidates"][:k]
            refs = {ref for candidate in candidates for ref in candidate["function_refs"]}
            baseline_any, baseline_all, baseline_matched = _hit(refs, roots)
            strategies[f"top_{k:02d}"] = {
                "selected_candidates": len(candidates),
                "any_root_hit": baseline_any,
                "all_roots_hit": baseline_all,
                "matched_roots": baseline_matched,
                "selected_source_bytes": sum(
                    int(candidate.get("source_ref", {}).get("length", 0))
                    for candidate in candidates
                ),
            }

        rows.append(
            {
                "sample_id": sample_id,
                "case_id": project["case_id"],
                "evaluation_partition": project["evaluation_partition"],
                "context_conditioning": project["context_conditioning"],
                "experiment36_role": (
                    "development_18"
                    if sample_id in development_ids
                    else "frozen_transfer_99"
                )
                if development_full_path is not None
                else "not_partitioned",
                "size_stratum": _size_stratum(
                    project["complexity"]["canonical_candidates"]
                ),
                "canonical_candidates": project["complexity"]["canonical_candidates"],
                "eligible_candidates": project["complexity"]["eligible_candidates"],
                "effective_high_value_domains": project["complexity"][
                    "effective_high_value_domains"
                ],
                "oracle_root_refs": sorted(roots),
                "strategies": strategies,
                "adaptive_selected_names": [
                    candidate["canonical_name"] for candidate in schedule["selected"]
                ],
            }
        )

    strategy_names = ["adaptive", *(f"top_{k:02d}" for k in fixed_ks)]
    summary = {name: _aggregate(rows, name) for name in strategy_names}
    by_size: dict[str, Any] = {}
    for stratum in sorted({row["size_stratum"] for row in rows}):
        subset = [row for row in rows if row["size_stratum"] == stratum]
        by_size[stratum] = {name: _aggregate(subset, name) for name in strategy_names}
    by_partition: dict[str, Any] = {}
    for partition in sorted({row["evaluation_partition"] for row in rows}):
        subset = [row for row in rows if row["evaluation_partition"] == partition]
        by_partition[partition] = {
            name: _aggregate(subset, name) for name in strategy_names
        }
    by_experiment36_role: dict[str, Any] = {}
    by_experiment36_role_and_size: dict[str, Any] = {}
    for role in sorted({row["experiment36_role"] for row in rows}):
        subset = [row for row in rows if row["experiment36_role"] == role]
        by_experiment36_role[role] = {
            name: _aggregate(subset, name) for name in strategy_names
        }
        by_experiment36_role_and_size[role] = {
            stratum: {
                name: _aggregate(
                    [row for row in subset if row["size_stratum"] == stratum],
                    name,
                )
                for name in strategy_names
            }
            for stratum in sorted({row["size_stratum"] for row in subset})
        }

    adaptive_hits = {
        row["sample_id"] for row in rows if row["strategies"]["adaptive"]["any_root_hit"]
    }
    comparison: dict[str, Any] = {}
    for k in fixed_ks:
        name = f"top_{k:02d}"
        top_hits = {
            row["sample_id"] for row in rows if row["strategies"][name]["any_root_hit"]
        }
        comparison[name] = {
            "adaptive_only_hits": sorted(adaptive_hits - top_hits),
            "baseline_only_hits": sorted(top_hits - adaptive_hits),
            "net_hit_change": len(adaptive_hits) - len(top_hits),
            "candidate_change": summary["adaptive"]["selected_candidates"]
            - summary[name]["selected_candidates"],
        }

    result = {
        "schema_version": "adaptive-authorization-schedule-evaluation-v1",
        "status": "complete_zero_model",
        "metric_boundary": (
            "Oracle roots are evaluation-only. A root hit means the scheduler retained an external entry from which "
            "experiment 26 can recover the registered focus; it is candidate recall, not vulnerability detection or "
            "single-packet evidence completeness."
        ),
        "bindings": {
            "config": {"path": rel(config_path), "sha256": sha256_file(config_path)},
            "schedule_index": {
                "path": rel(schedule_index_path),
                "sha256": sha256_file(schedule_index_path),
            },
            "oracle": {"path": rel(oracle_full_path), "sha256": sha256_file(oracle_full_path)},
        },
        "cases": sorted(rows, key=lambda row: row["sample_id"]),
        "summary": summary,
        "by_size": by_size,
        "by_partition": by_partition,
        "by_experiment36_role": by_experiment36_role,
        "by_experiment36_role_and_size": by_experiment36_role_and_size,
        "comparison": comparison,
        "misses": {
            name: [
                {
                    "sample_id": row["sample_id"],
                    "case_id": row["case_id"],
                    "candidate_count": row["canonical_candidates"],
                    "selected_candidates": row["strategies"][name]["selected_candidates"],
                    "oracle_roots": len(row["oracle_root_refs"]),
                }
                for row in rows
                if row["oracle_root_refs"] and not row["strategies"][name]["any_root_hit"]
            ]
            for name in strategy_names
        },
        "model_calls": 0,
    }
    if development_full_path is not None:
        result["bindings"]["development_index"] = {
            "path": rel(development_full_path),
            "sha256": sha256_file(development_full_path),
        }
    write_json(output_path, result)
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument(
        "--schedule-index",
        type=Path,
        default=EXP_DIR / "results/development-v1/index.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=EXP_DIR / "evaluation/development-v1.json",
    )
    parser.add_argument("--oracle", type=Path, default=DEFAULT_ORACLE)
    parser.add_argument(
        "--development-index",
        type=Path,
        help="Evaluation-only index whose sample IDs define the disclosed development cohort.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = evaluate(
        config_path=args.config,
        schedule_index_path=args.schedule_index,
        output_path=args.output,
        oracle_path=args.oracle,
        development_index_path=args.development_index,
    )
    adaptive = result["summary"]["adaptive"]
    print(
        f"cases={adaptive['cases']} hits={adaptive['any_root_hits']} "
        f"selected={adaptive['selected_candidates']} output={rel(args.output)}"
    )


if __name__ == "__main__":
    main()

