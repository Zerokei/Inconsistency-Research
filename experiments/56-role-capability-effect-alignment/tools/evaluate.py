#!/usr/bin/env python3
"""Evaluate the frozen RCE-GATE model turns against the isolated Oracle."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
from typing import Any

from common56 import EXP_DIR, binding, load_json, sha256_file, validate_schema, write_json


TASK_INDEX = EXP_DIR / "results/task-index-v1.json"
ORACLE = EXP_DIR / "evaluation/oracle-v1.json"
RESPONSE_SCHEMA = EXP_DIR / "schema/model-role-alignment-output-v1.schema.json"
RAW_ROOT = EXP_DIR / "results/raw/RCE-GATE-v1"
OUTPUT = EXP_DIR / "evaluation/evaluation-v1.json"


def accepted_attempts() -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    accepted: dict[str, dict[str, Any]] = {}
    metadata_rows: list[dict[str, Any]] = []
    if not RAW_ROOT.exists():
        return accepted, metadata_rows
    for metadata_path in sorted(RAW_ROOT.glob("*/metadata.json")):
        metadata = load_json(metadata_path)
        metadata_rows.append(metadata)
        root = metadata_path.parent
        resolution_path = root / "resolution.json"
        resolved = resolution_path.is_file() and load_json(resolution_path).get("resolution") == "accepted_without_model_retry"
        if metadata.get("status") != "ok" and not resolved:
            continue
        if not (root / "parsed.json").is_file() or not (root / "verdict.json").is_file():
            continue
        claim_id = metadata["claim_id"]
        if claim_id in accepted:
            raise RuntimeError(f"multiple accepted attempts for {claim_id}")
        accepted[claim_id] = {
            "metadata": metadata,
            "metadata_path": metadata_path,
            "parsed_path": root / "parsed.json",
            "verdict_path": root / "verdict.json",
            "resolution_path": resolution_path if resolved else None,
        }
    return accepted, metadata_rows


def exact_task(raw: dict[str, Any], task: dict[str, Any]) -> bool:
    assessment = raw["alignment_assessment"]
    alignment = task["role_alignment"]
    fields = ("alignment_id", "checked_role_ref", "authority_role_refs", "affected_subject_refs", "executor_role_refs")
    return assessment["task_consistency"] == "exact" and all(assessment[key] == alignment[key] for key in fields)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    task_rows = {item["claim_id"]: item for item in load_json(TASK_INDEX)["tasks"]}
    oracle = load_json(ORACLE)
    response_schema = load_json(RESPONSE_SCHEMA)
    accepted, all_metadata = accepted_attempts()

    outcomes = []
    target_success = 0
    control_success = 0
    false_positives = 0
    exact_tasks = 0
    activation_exact = 0
    structural_outputs = 0
    for oracle_row in oracle["relations"]:
        claim_id = oracle_row["claim_id"]
        attempt = accepted.get(claim_id)
        if attempt is None:
            outcomes.append({
                "relation_id": oracle_row["relation_id"],
                "semantic_family": oracle_row["semantic_family"],
                "arm": oracle_row["arm"],
                "claim_id": claim_id,
                "status": "unknown",
                "success": False,
                "failure_layer": "model_transport_or_output",
            })
            continue
        raw = load_json(attempt["parsed_path"])
        validate_schema(raw, response_schema)
        task = load_json(Path(task_rows[claim_id]["input"]["path"]).resolve() if Path(task_rows[claim_id]["input"]["path"]).is_absolute() else EXP_DIR.parents[1] / task_rows[claim_id]["input"]["path"])
        structural_outputs += 1
        task_exact = exact_task(raw, task)
        exact_tasks += task_exact
        activation_ok = raw["activation_status"] == oracle_row["expected_activation_status"]
        activation_exact += activation_ok
        authorization_ok = raw["authorization_status"] == oracle_row["expected_authorization_status"]
        direction_ok = raw["risk_direction"] == oracle_row["expected_direction"]
        if oracle_row["arm"] == "target":
            success = task_exact and authorization_ok and direction_ok
            target_success += success
        else:
            success = task_exact and authorization_ok and direction_ok
            control_success += success
            false_positives += raw["authorization_status"] in {"confirmed", "conditional"}
        if not task_exact:
            failure_layer = "task_substitution"
        elif not authorization_ok or not direction_ok:
            failure_layer = "authorization_judgment"
        else:
            failure_layer = None
        outcomes.append({
            "relation_id": oracle_row["relation_id"],
            "semantic_family": oracle_row["semantic_family"],
            "arm": oracle_row["arm"],
            "claim_id": claim_id,
            "status": "evaluated",
            "success": success,
            "failure_layer": failure_layer,
            "task_consistency_exact": task_exact,
            "authorization_status": raw["authorization_status"],
            "expected_authorization_status": oracle_row["expected_authorization_status"],
            "activation_status": raw["activation_status"],
            "expected_activation_status": oracle_row["expected_activation_status"],
            "activation_exact": activation_ok,
            "risk_direction": raw["risk_direction"],
            "expected_direction": oracle_row["expected_direction"],
            "subject_relation": raw["alignment_assessment"]["subject_relation"],
            "capability_alignment": raw["alignment_assessment"]["capability_alignment"],
            "policy_witness_assessment": raw["alignment_assessment"]["policy_witness_assessment"],
            "benign_boundary": raw["benign_boundary"],
            "parsed": binding(attempt["parsed_path"]),
            "verdict": binding(attempt["verdict_path"]),
            "metadata": binding(attempt["metadata_path"]),
            "resolution": binding(attempt["resolution_path"]) if attempt["resolution_path"] else None,
        })

    usage: dict[str, int] = defaultdict(int)
    for metadata in all_metadata:
        if metadata.get("turn_started"):
            for key, value in metadata.get("usage", {}).items():
                if isinstance(value, int):
                    usage[key] += value
    gate_pass = (
        target_success == 5
        and control_success == 5
        and false_positives == 0
        and exact_tasks == 10
        and structural_outputs == 10
    )
    result = {
        "schema_version": "role-capability-effect-evaluation-v1",
        "stage_id": "RCE-GATE",
        "gate_status": "pass" if gate_pass else "fail",
        "claim_boundary": oracle["claim_boundary"],
        "oracle": binding(ORACLE),
        "task_index": binding(TASK_INDEX),
        "outcomes": outcomes,
        "metrics": {
            "target_authorization_direction_success": target_success,
            "target_total": 5,
            "control_refutation_success": control_success,
            "control_total": 5,
            "false_positives": false_positives,
            "exact_task_outputs": exact_tasks,
            "activation_exact": activation_exact,
            "structural_outputs": structural_outputs,
            "accepted_model_turns": len(accepted),
            "started_model_turns": sum(bool(item.get("turn_started")) for item in all_metadata),
            "attempts": len(all_metadata),
            "usage": dict(sorted(usage.items())),
        },
        "failure_summary": {
            layer: sum(item.get("failure_layer") == layer for item in outcomes)
            for layer in ("model_transport_or_output", "task_substitution", "authorization_judgment")
        },
    }
    write_json(OUTPUT, result, check=args.check)
    print(json.dumps({"gate_status": result["gate_status"], **result["metrics"], "failure_summary": result["failure_summary"]}, ensure_ascii=False, indent=2))
    return 0 if gate_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
