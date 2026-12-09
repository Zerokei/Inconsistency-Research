#!/usr/bin/env python3
"""Verify that task grouping preserves every frozen development relation."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

from common61 import EXP_DIR, REPO_ROOT, binding, load_json, verify_binding, write_json


ORACLE = (
    REPO_ROOT
    / "experiments/60-atomic-binding-replacement-detector-v1/evaluation/development-oracle-v1.json"
)
CANDIDATE_INDEX = (
    REPO_ROOT
    / "experiments/60-atomic-binding-replacement-detector-v1/results/candidate-index-v1.json"
)
MEMBERSHIP = EXP_DIR / "results/candidate-membership-v1.json"
OUTPUT = EXP_DIR / "evaluation/development-task-coverage-v1.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    oracle = load_json(ORACLE)
    candidate_index = load_json(CANDIDATE_INDEX)
    membership = load_json(MEMBERSHIP)
    candidate_to_task = {
        row["candidate_id"]: row["task_group_id"]
        for row in membership["candidate_to_task"]
    }

    claim_candidates: dict[tuple[str, str], list[str]] = defaultdict(list)
    for project in candidate_index["projects"]:
        bundle = load_json(verify_binding(project["candidate_bundle"]))
        for candidate in bundle["candidates"]:
            claim_candidates[(project["project_id"], candidate["claim"]["claim_id"])].append(
                candidate["candidate_id"]
            )

    families = []
    projected_records = set()
    for family in oracle["families"]:
        candidate_ids = sorted({
            candidate_id
            for claim_id in family["matching_claim_ids"]
            for candidate_id in claim_candidates[(family["project_id"], claim_id)]
        })
        task_group_ids = sorted({candidate_to_task[candidate_id] for candidate_id in candidate_ids})
        status = "recovered" if candidate_ids and task_group_ids else "missing"
        for record in family["registered_gt_records"]:
            projected_records.add((record["case_id"], record["finding_id"]))
        families.append({
            "family_id": family["family_id"],
            "project_id": family["project_id"],
            "lane_id": family["lane_id"],
            "matching_claim_ids": family["matching_claim_ids"],
            "candidate_ids": candidate_ids,
            "task_group_ids": task_group_ids,
            "status": status,
        })

    recovered = sum(row["status"] == "recovered" for row in families)
    output = {
        "schema_version": "abr-development-task-coverage-v1",
        "claim_boundary": (
            "Known development relations are used only after source-only task generation; "
            "this is a losslessness check, not fresh-holdout recall or a new model run."
        ),
        "bindings": {
            "oracle": binding(ORACLE),
            "candidate_index": binding(CANDIDATE_INDEX),
            "candidate_membership": binding(MEMBERSHIP),
        },
        "families": families,
        "metrics": {
            "semantic_families_recovered": recovered,
            "semantic_families_total": len(families),
            "registered_gt_records_projected": len(projected_records),
            "registered_gt_records_total": 12,
            "new_model_calls": 0,
        },
        "status": "pass" if recovered == len(families) else "fail",
    }
    write_json(OUTPUT, output, check=args.check)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
