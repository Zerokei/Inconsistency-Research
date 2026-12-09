#!/usr/bin/env python3
"""Evaluate unified candidate recovery on the known eight-family development scope."""

from __future__ import annotations

import argparse
import json
from typing import Any

from common60 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, verify_binding, write_json


ORACLE = EXP_DIR / "evaluation/development-oracle-v1.json"
CANDIDATE_INDEX = EXP_DIR / "results/candidate-index-v1.json"
OUTPUT = EXP_DIR / "evaluation/development-candidate-evaluation-v1.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    oracle = load_json(ORACLE)
    index = load_json(CANDIDATE_INDEX)
    verify_binding(oracle["candidate_freeze"])
    candidates: dict[str, dict[str, Any]] = {}
    for project in index["projects"]:
        bundle_path = verify_binding(project["candidate_bundle"])
        bundle = load_json(bundle_path)
        for candidate in bundle["candidates"]:
            claim_id = candidate["claim"]["claim_id"]
            candidates[f"{project['project_id']}:{candidate['lane_id']}:{claim_id}"] = candidate

    outcomes = []
    recovered_records = 0
    for family in oracle["families"]:
        matches = []
        for claim_id in family["matching_claim_ids"]:
            key = f"{family['project_id']}:{family['lane_id']}:{claim_id}"
            if key in candidates:
                matches.append({
                    "candidate_id": candidates[key]["candidate_id"],
                    "claim_id": claim_id,
                })
        recovered = bool(matches)
        if recovered:
            recovered_records += len(family["registered_gt_records"])
        outcomes.append({
            "family_id": family["family_id"],
            "lane_id": family["lane_id"],
            "project_id": family["project_id"],
            "status": "recovered" if recovered else "missed",
            "matching_candidates": matches,
            "registered_gt_records": family["registered_gt_records"],
        })

    metrics = {
        "semantic_families_recovered": sum(row["status"] == "recovered" for row in outcomes),
        "semantic_families_total": len(outcomes),
        "registered_gt_records_projected": recovered_records,
        "registered_gt_records_total": sum(
            len(row["registered_gt_records"]) for row in oracle["families"]
        ),
        "candidate_count": index["metrics"]["candidate_count"],
        "candidate_truncations": index["metrics"]["candidate_truncations"],
        "new_model_calls": 0,
    }
    result = {
        "schema_version": "atomic-binding-replacement-development-candidate-evaluation-v1",
        "claim_boundary": (
            "Known development target recovery after all three lanes are run on every configured "
            "project. This is not fresh-holdout recall or semantic precision."
        ),
        "bindings": {
            "oracle": {"path": relative(ORACLE), "sha256": sha256_file(ORACLE)},
            "candidate_index": {
                "path": relative(CANDIDATE_INDEX),
                "sha256": sha256_file(CANDIDATE_INDEX),
            },
        },
        "outcomes": outcomes,
        "routed_out": oracle["routed_out"],
        "metrics": metrics,
        "status": "pass" if (
            metrics["semantic_families_recovered"] == oracle["acceptance"]["required_family_recovery"]
            and metrics["registered_gt_records_projected"]
            == oracle["acceptance"]["required_registered_record_projection"]
            and metrics["candidate_truncations"] == oracle["acceptance"]["candidate_truncations"]
        ) else "fail",
    }
    write_json(OUTPUT, result, check=args.check)
    print(json.dumps({"status": result["status"], **metrics}, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
