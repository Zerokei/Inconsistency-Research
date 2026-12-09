#!/usr/bin/env python3
"""Evaluate atomic tuple recovery against the isolated BR stage Oracle."""

from __future__ import annotations

import argparse
import json
from typing import Any

from common54 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json


def normalize(value: Any) -> str:
    return "".join(str(value or "").split()).casefold()


def contains_ref(refs: list[dict[str, Any]], expected: str) -> bool:
    source, lines = expected.split(":L", 1)
    if "-L" in lines:
        start_text, end_text = lines.split("-L", 1)
    else:
        start_text = end_text = lines
    start, end = int(start_text), int(end_text)
    return any(
        ref["source_id"] == source
        and ref["start_line"] <= start
        and ref["end_line"] >= end
        for ref in refs
    )


def slot_matches(actual: dict[str, Any], expected: dict[str, Any]) -> bool:
    return all(normalize(actual.get(key)) == normalize(value) for key, value in expected.items())


def match(claim: dict[str, Any], oracle: dict[str, Any]) -> tuple[bool, dict[str, bool]]:
    observed_refs = claim["observed_binding"]["source_refs"]
    competing_refs = claim["competing_binding"]["source_refs"]
    consumer_refs = claim["consumer"]["source_refs"]
    continuation_refs = claim["controlled_continuation"]["source_refs"]
    checks = {
        "delta_kind": claim["delta_kind"] == "replace",
        "carrier_kind": claim["carrier_kind"] == oracle["carrier_kind"],
        "consumer": normalize(claim["consumer"]["canonical_name"]) == normalize(oracle["consumer_name"]),
        "slot": slot_matches(claim["consumer"]["slot"], oracle["slot"]),
        "observed_binding": normalize(claim["observed_binding"]["expression"]) == normalize(oracle["observed_expression"]),
        "competing_binding": normalize(claim["competing_binding"]["expression"]) == normalize(oracle["competing_expression"]),
        "observed_producer_ref": contains_ref(observed_refs, oracle["required_observed_ref"]),
        "competing_producer_ref": (
            contains_ref(competing_refs, oracle["required_competing_ref"])
            if "required_competing_ref" in oracle
            else any(contains_ref(competing_refs, ref) for ref in oracle["required_competing_any"])
        ),
        "consumer_ref": (
            contains_ref(consumer_refs, oracle["required_consumer_ref"])
            if "required_consumer_ref" in oracle else True
        ),
        "continuation_ref": (
            contains_ref(continuation_refs, oracle["required_continuation_ref"])
            if "required_continuation_ref" in oracle else True
        ),
        "controlled_continuation": (
            bool(claim["controlled_continuation"]["effect_refs"])
            if oracle.get("require_controlled_continuation") else True
        ),
        "atomic_bindings": (
            isinstance(claim["observed_binding"], dict)
            and isinstance(claim["competing_binding"], dict)
            and not isinstance(claim["observed_binding"].get("expression"), list)
            and not isinstance(claim["competing_binding"].get("expression"), list)
        ),
    }
    return all(checks.values()), checks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", default="BR-1")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    oracle_path = EXP_DIR / f"evaluation/oracle-{args.stage}-v1.json"
    index_path = EXP_DIR / f"results/claim-index-{args.stage}.json"
    oracle = load_json(oracle_path)
    index = load_json(index_path)
    bundles = {}
    for row in index["projects"]:
        path = REPO_ROOT / row["path"]
        if sha256_file(path) != row["sha256"]:
            raise RuntimeError(f"claim bundle changed: {row['project_id']}")
        bundles[row["project_id"]] = load_json(path)
    outcomes = []
    for target in oracle["positives"]:
        matches = []
        for claim in bundles[target["project_id"]]["claims"]:
            matched, checks = match(claim, target)
            if matched:
                matches.append({"claim_id": claim["claim_id"], "checks": checks})
        outcomes.append({
            "semantic_family": target["semantic_family"],
            "project_id": target["project_id"],
            "status": "recovered" if matches else "missed",
            "matching_claims": matches,
        })
    recovered = sum(row["status"] == "recovered" for row in outcomes)
    total = len(outcomes)
    max_claims = max((row["claim_count"] for row in index["projects"]), default=0)
    metrics = {
        "recovered": recovered,
        "total": total,
        "candidate_recall": recovered / max(1, total),
        "total_claims": sum(row["claim_count"] for row in index["projects"]),
        "max_claims_per_project": max_claims,
        "overflow": index["overflow"],
        "deferred_not_counted": len(oracle.get("deferred_not_counted", [])),
    }
    result = {
        "schema_version": "binding-replacement-candidate-evaluation-v1",
        "stage_id": args.stage,
        "oracle": {"path": relative(oracle_path), "sha256": sha256_file(oracle_path)},
        "claim_index": {"path": relative(index_path), "sha256": sha256_file(index_path)},
        "outcomes": outcomes,
        "metrics": metrics,
        "gate_status": "pass" if recovered == total and not index["overflow"] else "fail",
    }
    output = EXP_DIR / f"evaluation/candidate-evaluation-{args.stage}-v1.json"
    write_json(output, result, check=args.check)
    print(json.dumps({**metrics, "gate_status": result["gate_status"]}, indent=2))
    return 0 if result["gate_status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
