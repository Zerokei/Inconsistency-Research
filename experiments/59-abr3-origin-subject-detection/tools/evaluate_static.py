#!/usr/bin/env python3
"""Evaluate the frozen ABR-3 static candidates against the post-freeze Oracle."""

from __future__ import annotations

import argparse
import json
from typing import Any

from common59 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json


STATIC_INDEX = EXP_DIR / "results/static-index-v1.json"
ORACLE = EXP_DIR / "evaluation/static-oracle-spec-v1.json"
OUTPUT = EXP_DIR / "evaluation/static-evaluation-v1.json"


def ref_lines(candidate: dict[str, Any]) -> set[int]:
    return {
        line
        for ref in candidate["claim"]["source_refs"]
        for line in range(ref["start_line"], ref["end_line"] + 1)
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    static = load_json(STATIC_INDEX)
    oracle = load_json(ORACLE)
    if oracle["candidate_freeze"]["sha256"] != sha256_file(STATIC_INDEX):
        raise RuntimeError("static candidate freeze changed")
    candidates: dict[str, dict[str, Any]] = {}
    for row in static["projects"]:
        path = REPO_ROOT / row["candidate_bundle"]["path"]
        if sha256_file(path) != row["candidate_bundle"]["sha256"]:
            raise RuntimeError("candidate bundle changed")
        for item in load_json(path)["candidates"]:
            candidates[item["claim"]["claim_id"]] = item
    rows = []
    record_total = 0
    for family in oracle["semantic_families"]:
        matches = []
        for claim_id in family["matching_claim_ids"]:
            candidate = candidates.get(claim_id)
            if candidate is None:
                continue
            claim = candidate["claim"]
            if (
                claim["observed_binding"]["expression"] == family["observed_expression"]
                and claim["competing_binding"]["expression"] == family["competing_expression"]
                and candidate["exact_consumer_target"] == family["exact_consumer_target"]
                and set(family["required_effect_lines_any"]) & ref_lines(candidate)
            ):
                matches.append(claim_id)
        recovered = bool(matches)
        if recovered:
            record_total += len(family["registered_gt_records"])
        rows.append({
            "family_id": family["family_id"],
            "status": "recovered" if recovered else "missed",
            "matching_claim_ids": matches,
            "registered_gt_records": family["registered_gt_records"],
        })
    result = {
        "schema_version": "abr3-static-evaluation-v1",
        "bindings": {
            "static_index": {"path": relative(STATIC_INDEX), "sha256": sha256_file(STATIC_INDEX)},
            "oracle": {"path": relative(ORACLE), "sha256": sha256_file(ORACLE)},
        },
        "families": rows,
        "metrics": {
            "semantic_families_recovered": sum(item["status"] == "recovered" for item in rows),
            "semantic_families_total": len(rows),
            "registered_gt_records_projected": record_total,
            "registered_gt_records_total": sum(
                len(item["registered_gt_records"]) for item in oracle["semantic_families"]
            ),
            "production_candidates": len(candidates),
            "candidate_overflow": static["metrics"]["overflow"],
            "model_calls": 0,
        },
    }
    write_json(OUTPUT, result, check=args.check)
    print(json.dumps(result["metrics"], ensure_ascii=False, indent=2))
    accept = oracle["acceptance"]
    return 0 if (
        result["metrics"]["semantic_families_recovered"] >= accept["required_semantic_family_recovery"]
        and result["metrics"]["registered_gt_records_projected"] >= accept["required_registered_gt_record_projection"]
        and not result["metrics"]["candidate_overflow"]
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
