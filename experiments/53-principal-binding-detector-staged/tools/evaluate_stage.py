#!/usr/bin/env python3
"""Evaluate a gated stage and stop deterministically at the first failed target."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
from typing import Any

from common53 import EXP_DIR, REPO_ROOT, load_json, sha256_file, write_json


def verdicts_for(stage: str) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    verdicts: dict[str, dict[str, Any]] = {}
    attempts = []
    for path in sorted((EXP_DIR / "results/raw").glob(f"{stage}*/*/verdict.json")):
        verdict = load_json(path)
        metadata_path = path.parent / "metadata.json"
        metadata = load_json(metadata_path)
        claim_id = verdict["claim_id"]
        if claim_id in verdicts:
            raise RuntimeError(f"multiple accepted verdicts for {claim_id}")
        verdicts[claim_id] = {
            "verdict": verdict,
            "path": str(path.relative_to(REPO_ROOT)),
            "sha256": sha256_file(path),
            "metadata_path": str(metadata_path.relative_to(REPO_ROOT)),
            "metadata_sha256": sha256_file(metadata_path),
        }
        attempts.append(metadata)
    return verdicts, attempts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", default="PB-0")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    oracle_path = EXP_DIR / f"evaluation/oracle-{args.stage}-v1.json"
    candidate_path = EXP_DIR / f"evaluation/candidate-evaluation-{args.stage}-v1.json"
    task_index_path = EXP_DIR / f"results/task-index-{args.stage}.json"
    oracle = load_json(oracle_path)
    candidates = load_json(candidate_path)
    task_index = load_json(task_index_path)
    verdicts, accepted_attempts = verdicts_for(args.stage)

    candidate_outcomes = {row["semantic_family"]: row for row in candidates["outcomes"]}
    outcomes = []
    for row in oracle["positives"]:
        candidate = candidate_outcomes[row["semantic_family"]]
        matching_ids = [item["claim_id"] for item in candidate["matching_claims"]]
        accepted = [verdicts[item] for item in matching_ids if item in verdicts]
        recovered = []
        for item in accepted:
            verdict = item["verdict"]
            success = (
                verdict["mechanism_state"] == "confirmed"
                and verdict["overall_status"] in oracle["taint_gate"]["allowed_positive_statuses"]
                and verdict["resolved_direction"] == row["direction"]
            )
            recovered.append({
                "claim_id": verdict["claim_id"],
                "mechanism_state": verdict["mechanism_state"],
                "policy_state": verdict["policy_state"],
                "overall_status": verdict["overall_status"],
                "resolved_direction": verdict["resolved_direction"],
                "counts_as_recovered": success,
                "verdict": {key: item[key] for key in ("path", "sha256", "metadata_path", "metadata_sha256")},
            })
        status = "recovered" if any(item["counts_as_recovered"] for item in recovered) else "failed" if recovered else "not_run"
        outcomes.append({
            "semantic_family": row["semantic_family"],
            "project_id": row["project_id"],
            "expected_direction": row["direction"],
            "candidate_claim_ids": matching_ids,
            "verdicts": recovered,
            "status": status,
        })

    attempted_claim_ids = set(verdicts)
    started_metadata = []
    for path in sorted((EXP_DIR / "results/raw").glob(f"{args.stage}*/*/metadata.json")):
        metadata = load_json(path)
        if metadata.get("turn_started"):
            started_metadata.append(metadata)
    usage = defaultdict(int)
    for metadata in started_metadata:
        for key, value in metadata.get("usage", {}).items():
            if isinstance(value, int):
                usage[key] += value
    recovered_count = sum(row["status"] == "recovered" for row in outcomes)
    failed = [row for row in outcomes if row["status"] == "failed"]
    remaining = [row for row in task_index["tasks"] if row["claim_id"] not in attempted_claim_ids]
    gate_status = "pass" if recovered_count == len(outcomes) else "fail"
    result = {
        "schema_version": "principal-binding-stage-evaluation-v1",
        "stage_id": args.stage,
        "status": "stopped_at_first_failed_gate" if gate_status == "fail" else "pass",
        "oracle": {"path": str(oracle_path.relative_to(REPO_ROOT)), "sha256": sha256_file(oracle_path)},
        "candidate_evaluation": {"path": str(candidate_path.relative_to(REPO_ROOT)), "sha256": sha256_file(candidate_path)},
        "target_outcomes": outcomes,
        "separation_controls": {
            "status": "not_run_due_to_early_positive_gate_failure" if gate_status == "fail" else "pending",
            "planned": len(oracle["separation_controls"]),
            "completed": 0,
        },
        "legal_neighbors": {
            "status": "incomplete_due_to_early_positive_gate_failure" if gate_status == "fail" else "pending",
            "note": "The three target turns inspected nearby legal checks, but the full legal-neighbor/sentinel suite was not run after the positive gate became impossible to pass.",
        },
        "metrics": {
            "static_candidate_recall": candidates["metrics"]["candidate_recall"],
            "taint_recovered": recovered_count,
            "taint_total": len(outcomes),
            "taint_recovery": recovered_count / max(1, len(outcomes)),
            "accepted_model_turns": len(attempted_claim_ids),
            "started_model_turns": len(started_metadata),
            "remaining_unrun_tasks": len(remaining),
            "usage": dict(sorted(usage.items())),
        },
        "gate_status": gate_status,
        "first_failure": failed[0]["semantic_family"] if failed else None,
        "failure_analysis": {
            "primary_layer": "claim_atomicity_and_relation_scoping" if failed else None,
            "not_primary": ["registered_source_availability", "IR_path_recovery", "model_transport"] if failed else [],
            "observed": (
                "The TraitForge claim grouped the erroneous isApprovedForAll owner slot with payout beneficiary, burn, "
                "initial owner, and unrelated same-path roles. Taint therefore evaluated an owner-payout policy and "
                "refuted it instead of judging the exact owner argument of the second approval query."
                if failed else None
            ),
            "evaluation_weakness": (
                "The static 3/3 matcher required terms to coexist in one Claim but did not require an atomic binding "
                "from the observed authorization call to the expected subject producer."
                if failed else None
            ),
            "required_next_change": (
                "Split one decision into atomic observed-call/formal-slot/effect relations and require the expected "
                "principal producer to bind to that same consumer before rerunning a new version."
                if failed else None
            ),
        },
        "stopped_before": {
            "remaining_task_ids": [row["task_id"] for row in remaining],
            "later_stages": ["PB-1", "PB-2", "PB-3"] if gate_status == "fail" else [],
        },
    }
    output = EXP_DIR / f"evaluation/stage-evaluation-{args.stage}-v1.json"
    write_json(output, result, check=args.check)
    print(json.dumps({"gate_status": gate_status, **result["metrics"], "first_failure": result["first_failure"]}, ensure_ascii=False, indent=2))
    return 0 if gate_status == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
