#!/usr/bin/env python3
"""Classify incomplete GT-root retention without feeding GT to the scheduler."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from typing import Any

from common36 import EXP_DIR, load_json, load_module, rel, repo_path, sha256_file, verify, write_json
import schedule as scheduler


DEFAULT_CONFIG = EXP_DIR / "config/scheduler-v1.json"
DEFAULT_INDEX = EXP_DIR / "results/all-v1/index.json"
DEFAULT_EVALUATION = EXP_DIR / "evaluation/all-v1.json"
DEFAULT_OUTPUT = EXP_DIR / "evaluation/incomplete-root-audit-v1.json"


def audit(
    *,
    config_path: Path,
    schedule_index_path: Path,
    evaluation_path: Path,
    output_path: Path,
) -> dict[str, Any]:
    config = scheduler.load_config(config_path)
    schedule_index = load_json(schedule_index_path)
    evaluation = load_json(evaluation_path)
    evaluation_rows = {row["sample_id"]: row for row in evaluation["cases"]}

    handoff = load_module("experiment36_audit_handoff26", scheduler.HANDOFF_MODULE)
    handoff_config = handoff.load_config(repo_path(config["bindings"]["handoff_config"]["path"]))
    registry = handoff.load_registry(handoff_config)
    registry_rows = {row["sample_id"]: row for row in registry["samples"]}
    run_index = load_json(verify(config["bindings"]["candidate_run"]))
    queue_by_sample = {row["sample_id"]: row["output"] for row in run_index["samples"]}

    cases: list[dict[str, Any]] = []
    root_status_counts: Counter[str] = Counter()
    for project in schedule_index["projects"]:
        sample_id = project["sample_id"]
        evaluation_row = evaluation_rows[sample_id]
        roots = set(evaluation_row["oracle_root_refs"])
        if not roots:
            cases.append(
                {
                    "sample_id": sample_id,
                    "case_id": project["case_id"],
                    "case_status": "no_evaluable_oracle_root",
                    "roots": [],
                }
            )
            continue

        schedule = load_json(verify(project["schedule"]))
        selected_ids = {item["candidate_id"] for item in schedule["selected"]}
        selected_refs = {
            ref for item in schedule["selected"] for ref in item["function_refs"]
        }
        if roots <= selected_refs:
            continue

        queue = load_json(verify(queue_by_sample[sample_id]))
        ctx = handoff.load_context(registry_rows[sample_id], handoff_config)
        root_rows: list[dict[str, Any]] = []
        for root in sorted(roots):
            candidates = [
                candidate
                for candidate in queue["candidates"]
                if root in candidate["function_refs"]
            ]
            candidate_rows: list[dict[str, Any]] = []
            for candidate in candidates:
                features = scheduler.candidate_features(
                    handoff, ctx, candidate, config
                )
                candidate_rows.append(
                    {
                        "candidate_id": candidate["candidate_id"],
                        "rank": candidate.get("rank"),
                        "canonical_name": candidate["canonical_name"],
                        "selected": candidate["candidate_id"] in selected_ids,
                        "eligible": features["eligible"],
                        "guard_class": features["guard_class"],
                        "soft_lane_memberships": candidate.get(
                            "soft_lane_memberships", []
                        ),
                        "summary": features["summary"],
                    }
                )
            if root in selected_refs:
                status = "selected"
            elif not candidate_rows:
                status = "missing_from_candidate_queue"
            elif not any(row["eligible"] for row in candidate_rows):
                status = "removed_by_eligibility"
            else:
                status = "eligible_not_selected"
            root_status_counts[status] += 1
            root_rows.append(
                {
                    "root_ref": root,
                    "status": status,
                    "candidates": sorted(
                        candidate_rows,
                        key=lambda row: (
                            int(row["rank"] or 10**9), row["candidate_id"]
                        ),
                    ),
                }
            )

        missing_statuses = {
            row["status"] for row in root_rows if row["status"] != "selected"
        }
        if "missing_from_candidate_queue" in missing_statuses:
            case_status = "upstream_candidate_queue_gap"
        elif "removed_by_eligibility" in missing_statuses:
            case_status = "scheduler_eligibility_gap"
        else:
            case_status = "scheduler_budget_or_objective_gap"
        cases.append(
            {
                "sample_id": sample_id,
                "case_id": project["case_id"],
                "case_status": case_status,
                "root_coverage": "none" if not (roots & selected_refs) else "partial",
                "canonical_candidates": project["complexity"]["canonical_candidates"],
                "eligible_candidates": project["complexity"]["eligible_candidates"],
                "selected_candidates": project["selection"]["selected_candidates"],
                "adaptive_cap": project["budget"]["adaptive_cap"],
                "cap_reached": project["budget"]["cap_reached"],
                "roots": root_rows,
            }
        )

    case_status_counts = Counter(row["case_status"] for row in cases)
    result = {
        "schema_version": "adaptive-incomplete-root-audit-v1",
        "status": "complete_evaluation_only",
        "metric_boundary": (
            "This evaluator uses frozen GT roots only after scheduling. It diagnoses root retention and does not "
            "change scheduler-v1 or constitute vulnerability detection."
        ),
        "bindings": {
            "config": {"path": rel(config_path), "sha256": sha256_file(config_path)},
            "schedule_index": {
                "path": rel(schedule_index_path),
                "sha256": sha256_file(schedule_index_path),
            },
            "evaluation": {
                "path": rel(evaluation_path),
                "sha256": sha256_file(evaluation_path),
            },
        },
        "summary": {
            "incomplete_or_rootless_cases": len(cases),
            "case_status_counts": dict(sorted(case_status_counts.items())),
            "root_status_counts": dict(sorted(root_status_counts.items())),
        },
        "cases": sorted(cases, key=lambda row: row["sample_id"]),
        "production_isolation": {
            "scheduler_changed": False,
            "ground_truth_used_by_scheduler": False,
            "model_calls": 0,
        },
    }
    write_json(output_path, result)
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--schedule-index", type=Path, default=DEFAULT_INDEX)
    parser.add_argument("--evaluation", type=Path, default=DEFAULT_EVALUATION)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = audit(
        config_path=args.config,
        schedule_index_path=args.schedule_index,
        evaluation_path=args.evaluation,
        output_path=args.output,
    )
    print(
        f"cases={result['summary']['incomplete_or_rootless_cases']} "
        f"statuses={result['summary']['case_status_counts']} output={rel(args.output)}"
    )


if __name__ == "__main__":
    main()
