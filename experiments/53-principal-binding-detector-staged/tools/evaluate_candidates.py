#!/usr/bin/env python3
"""Evaluate static claim recall against the isolated stage Oracle."""

from __future__ import annotations

import argparse
import json
from typing import Any

from common53 import EXP_DIR, load_json, sha256_file, write_json


def refs(claim: dict[str, Any]) -> set[str]:
    result = set()
    for item in claim["source_refs"]:
        end = f"-L{item['end_line']}" if item["end_line"] != item["start_line"] else ""
        result.add(f"{item['source_id']}:L{item['start_line']}{end}")
    for relation in (claim["observed_authorization"], claim["expected_relation_hypothesis"]):
        for evidence in relation["basis"]:
            result.update(evidence["evidence_refs"])
    return result


def contains_ref(claim: dict[str, Any], expected: str) -> bool:
    if expected in refs(claim):
        return True
    source, lines = expected.split(":L", 1)
    if "-L" in lines:
        start_text, end_text = lines.split("-L", 1)
    else:
        start_text = end_text = lines
    start, end = int(start_text), int(end_text)
    return any(
        item["source_id"] == source
        and item["start_line"] <= start
        and item["end_line"] >= end
        for item in claim["source_refs"]
    )


def matches(claim: dict[str, Any], row: dict[str, Any]) -> tuple[bool, dict[str, bool]]:
    anchors = {item["canonical_name"] for item in claim["anchors"]}
    observed = claim["observed_authorization"]["assertion"]["statement"].casefold()
    expected = claim["expected_relation_hypothesis"]["assertion"]["statement"].casefold()
    checks = {
        "anchor": bool(anchors & set(row["required_anchor_any"])),
        "guard_source": contains_ref(claim, row["required_guard_source"]),
        "observed_principals": all(term.casefold() in observed for term in row["required_observed_terms"]),
        "expected_principal": any(term.casefold() in expected for term in row["required_expected_any"]),
    }
    return all(checks.values()), checks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", default="PB-0")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    oracle_path = EXP_DIR / f"evaluation/oracle-{args.stage}-v1.json"
    index_path = EXP_DIR / f"results/claim-index-{args.stage}.json"
    oracle = load_json(oracle_path)
    index = load_json(index_path)
    bundles = {
        row["project_id"]: load_json(EXP_DIR.parents[1] / row["path"])
        for row in index["projects"]
    }
    outcomes = []
    for row in oracle["positives"]:
        candidates = []
        for claim in bundles[row["project_id"]]["claims"]:
            matched, checks = matches(claim, row)
            if matched:
                candidates.append({"claim_id": claim["claim_id"], "checks": checks})
        outcomes.append({
            "semantic_family": row["semantic_family"],
            "project_id": row["project_id"],
            "status": "recovered" if candidates else "missed",
            "matching_claims": candidates,
        })
    max_candidates = max((row["claim_count"] for row in index["projects"]), default=0)
    result = {
        "schema_version": "principal-binding-candidate-evaluation-v1",
        "stage_id": args.stage,
        "oracle": {"path": str(oracle_path.relative_to(EXP_DIR.parents[1])), "sha256": sha256_file(oracle_path)},
        "claim_index": {"path": str(index_path.relative_to(EXP_DIR.parents[1])), "sha256": sha256_file(index_path)},
        "outcomes": outcomes,
        "metrics": {
            "recovered": sum(item["status"] == "recovered" for item in outcomes),
            "total": len(outcomes),
            "candidate_recall": sum(item["status"] == "recovered" for item in outcomes) / max(1, len(outcomes)),
            "total_claims": sum(row["claim_count"] for row in index["projects"]),
            "max_claims_per_project": max_candidates,
            "overflow": max_candidates > index["candidate_overflow_per_project"],
        },
    }
    result["gate_status"] = "pass" if result["metrics"]["recovered"] == len(outcomes) and not result["metrics"]["overflow"] else "fail"
    output = EXP_DIR / f"evaluation/candidate-evaluation-{args.stage}-v1.json"
    write_json(output, result, check=args.check)
    print(json.dumps(result["metrics"] | {"gate_status": result["gate_status"]}, indent=2))
    return 0 if result["gate_status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
