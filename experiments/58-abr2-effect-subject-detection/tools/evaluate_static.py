#!/usr/bin/env python3
"""Evaluate the frozen ABR-2 static candidates against an isolated Oracle."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from common58 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json


SPEC = EXP_DIR / "evaluation/static-oracle-spec-v1.json"
STATIC_INDEX = EXP_DIR / "results/static-index-v1.json"
OUTPUT = EXP_DIR / "evaluation/static-evaluation-v1.json"


def normalize(value: Any) -> str:
    return "".join(str(value or "").split()).casefold()


def source_lines(claim: dict[str, Any]) -> set[int]:
    lines: set[int] = set()
    for ref in claim["source_refs"]:
        lines.update(range(ref["start_line"], ref["end_line"] + 1))
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    spec = load_json(SPEC)
    if sha256_file(STATIC_INDEX) != spec["candidate_freeze"]["sha256"]:
        raise RuntimeError("static candidate freeze changed before Oracle evaluation")
    index = load_json(STATIC_INDEX)
    bundles: dict[str, dict[str, Any]] = {}
    for row in index["projects"]:
        path = REPO_ROOT / row["candidate_bundle"]["path"]
        if sha256_file(path) != row["candidate_bundle"]["sha256"]:
            raise RuntimeError(f"candidate bundle changed: {row['project_id']}")
        bundles[row["project_id"]] = load_json(path)

    rows = []
    for oracle in spec["relations"]:
        candidates = bundles[oracle["project_id"]]["candidates"]
        matches = []
        for candidate in candidates:
            claim = candidate["claim"]
            if normalize(claim["observed_binding"]["expression"]) != normalize(oracle["observed_expression"]):
                continue
            if normalize(claim["competing_binding"]["expression"]) != normalize(oracle["expected_expression"]):
                continue
            if not source_lines(claim).intersection(oracle["required_effect_lines_any"]):
                continue
            matches.append(claim["claim_id"])
        rows.append({
            "relation_id": oracle["relation_id"],
            "case_id": oracle["case_id"],
            "project_id": oracle["project_id"],
            "status": "recovered" if matches else "missed",
            "matching_claim_ids": sorted(matches),
        })

    recovered = sum(row["status"] == "recovered" for row in rows)
    output = {
        "schema_version": "abr2-static-evaluation-v1",
        "bindings": {
            "oracle_spec": {"path": relative(SPEC), "sha256": sha256_file(SPEC)},
            "static_index": {"path": relative(STATIC_INDEX), "sha256": sha256_file(STATIC_INDEX)},
        },
        "relations": rows,
        "metrics": {
            "legacy_static_target_recovery": spec["acceptance"]["legacy_static_target_recovery"],
            "effect_subject_static_target_recovery": recovered,
            "target_relation_count": len(rows),
            "candidate_count": index["metrics"]["effect_subject_candidate_count"],
            "candidate_overflow": index["metrics"]["overflow"],
            "model_calls": 0,
        },
    }
    write_json(OUTPUT, output, check=args.check)
    print(json.dumps(output["metrics"], ensure_ascii=False, indent=2))
    return 0 if recovered == spec["acceptance"]["effect_subject_static_target_recovery"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
