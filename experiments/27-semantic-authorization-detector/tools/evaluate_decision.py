#!/usr/bin/env python3
"""Evaluate the frozen micro-development decision runs.

The evaluator intentionally does not infer a true positive from entrypoint overlap
alone.  A future non-empty claim first becomes a manual relation-adjudication
candidate.  The current run emitted no claims, so every retained GT has an
unambiguous decision-stage miss.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from exp27_support import EXP_DIR, load_json, rel, sha256_file, write_json


TRIAGE_EVALUATION = EXP_DIR / "evaluation/triage-evaluation-v1.json"
ORACLE = EXP_DIR / "evaluation/gt-entry-oracle-v1.json"
RAW_DIR = EXP_DIR / "results/raw"
OUTPUT = EXP_DIR / "evaluation/decision-evaluation-v1.json"


CANONICAL_TRIAGE_ATTEMPTS = {
    "project27-7504caac2fcdba6cb68c": "triage-v1-project27-7504caac2fcdba6cb68c-preturn1",
    "project27-6c13bccea28b0ae7796f": "triage-v2-project27-6c13bccea28b0ae7796f",
    "project27-1f8d093be98a4e030415": "triage-v2-project27-1f8d093be98a4e030415",
    "project27-88ab0fa957bf5837721b": "triage-v2-project27-88ab0fa957bf5837721b",
    "project27-fce3e78c2fdb9f0b63f4": "triage-v2-project27-fce3e78c2fdb9f0b63f4",
    "project27-20d73a4477b23829c00b": "triage-v2-project27-20d73a4477b23829c00b",
}

CANONICAL_DECISION_ATTEMPTS = {
    "project27-7504caac2fcdba6cb68c": "decision-v1.2-project27-7504caac2fcdba6cb68c",
    "project27-6c13bccea28b0ae7796f": "decision-v1.2-project27-6c13bccea28b0ae7796f",
    "project27-1f8d093be98a4e030415": "decision-v1.3-project27-1f8d093be98a4e030415",
    "project27-88ab0fa957bf5837721b": "decision-v1.2-project27-88ab0fa957bf5837721b",
    "project27-fce3e78c2fdb9f0b63f4": "decision-v1.2-project27-fce3e78c2fdb9f0b63f4",
    "project27-20d73a4477b23829c00b": "decision-v1.2-project27-20d73a4477b23829c00b",
}


def _attempt_path(request_id: str, filename: str) -> Path:
    return RAW_DIR / request_id / filename


def _usage_zero() -> dict[str, int]:
    return {
        "input_tokens": 0,
        "cached_input_tokens": 0,
        "cache_write_input_tokens": 0,
        "output_tokens": 0,
        "reasoning_output_tokens": 0,
    }


def _add_usage(total: dict[str, int], usage: dict[str, Any] | None) -> None:
    if not usage:
        return
    for key in total:
        total[key] += int(usage.get(key, 0))


def _entry_refs(claim: dict[str, Any]) -> set[str]:
    return {
        item["entry_ref"]
        for item in claim.get("entrypoints", [])
        if isinstance(item, dict) and isinstance(item.get("entry_ref"), str)
    }


def _candidate_claims(parsed: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        claim
        for claim in parsed.get("claims", [])
        if claim.get("disposition") == "candidate_violation"
    ]


def _claims_matching_entry_groups(
    finding: dict[str, Any], candidates: list[dict[str, Any]]
) -> list[str]:
    matches: list[str] = []
    for claim in candidates:
        refs = _entry_refs(claim)
        group_hits = [bool(refs & set(group)) for group in finding["entry_groups"]]
        if finding["entry_group_policy"] == "all_groups_for_full_path":
            entry_match = all(group_hits)
        else:
            entry_match = any(group_hits)
        if entry_match and claim.get("direction") == "escape":
            matches.append(claim["claim_id"])
    return sorted(matches)


def _load_canonical_decisions() -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    parsed_by_project: dict[str, dict[str, Any]] = {}
    runs: list[dict[str, Any]] = []
    for project, request_id in CANONICAL_DECISION_ATTEMPTS.items():
        metadata_path = _attempt_path(request_id, "metadata.json")
        parsed_path = _attempt_path(request_id, "parsed.json")
        metadata = load_json(metadata_path)
        if metadata.get("status") != "ok" or metadata.get("model_status") != "completed":
            raise RuntimeError(f"canonical decision attempt is not complete: {request_id}")
        parsed = load_json(parsed_path)
        if parsed.get("opaque_project_id") != project:
            raise RuntimeError(f"decision output project mismatch: {request_id}")
        parsed_by_project[project] = parsed
        runs.append({
            "opaque_project_id": project,
            "request_id": request_id,
            "metadata_path": rel(metadata_path),
            "metadata_sha256": sha256_file(metadata_path),
            "output_path": rel(parsed_path),
            "output_sha256": sha256_file(parsed_path),
            "reviewed_entries": len(parsed.get("entry_reviews", [])),
            "candidate_violation_claims": len(_candidate_claims(parsed)),
            "usage": metadata.get("usage"),
            "latency_seconds": metadata.get("latency_seconds"),
        })
    return parsed_by_project, runs


def _cost_summary(canonical_runs: list[dict[str, Any]]) -> dict[str, Any]:
    # Keep the completed v1 ledger reproducible when later detector versions
    # append attempts under the shared raw-results directory.
    historical_stages = {
        "triage-v1", "triage-v2", "decision-v1", "decision-v1.1",
        "decision-v1.2", "decision-v1.3",
    }
    all_metadata_paths = [
        path for path in sorted(RAW_DIR.glob("*/metadata.json"))
        if load_json(path).get("stage") in historical_stages
    ]
    all_usage = _usage_zero()
    canonical_usage = _usage_zero()
    all_latency = 0.0
    canonical_latency = 0.0
    started_turns = 0
    preturn_failures = 0
    for path in all_metadata_paths:
        metadata = load_json(path)
        usage = metadata.get("usage")
        if usage:
            started_turns += 1
            _add_usage(all_usage, usage)
        else:
            preturn_failures += 1
        all_latency += float(metadata.get("latency_seconds") or 0)
    canonical_ids = set(CANONICAL_TRIAGE_ATTEMPTS.values()) | set(
        CANONICAL_DECISION_ATTEMPTS.values()
    )
    for request_id in sorted(canonical_ids):
        metadata = load_json(_attempt_path(request_id, "metadata.json"))
        _add_usage(canonical_usage, metadata.get("usage"))
        canonical_latency += float(metadata.get("latency_seconds") or 0)
    return {
        "billing_note": "Codex subscription execution; no defensible API-dollar price is assigned.",
        "cli_tasks": len(all_metadata_paths),
        "model_turns_with_usage": started_turns,
        "preturn_or_transport_failures_without_usage": preturn_failures,
        "canonical_model_turns": len(canonical_ids),
        "discarded_model_turns_with_usage": started_turns - len(canonical_ids),
        "canonical_usage": canonical_usage,
        "all_attempt_usage": all_usage,
        "canonical_latency_seconds": round(canonical_latency, 3),
        "all_attempt_latency_seconds": round(all_latency, 3),
    }


def evaluate() -> dict[str, Any]:
    oracle = load_json(ORACLE)
    triage = load_json(TRIAGE_EVALUATION)
    parsed_by_project, canonical_runs = _load_canonical_decisions()
    triage_by_finding = {
        (item["case_id"], item["finding_id"]): item
        for item in triage["finding_matrix"]
    }

    finding_matrix: list[dict[str, Any]] = []
    for finding in oracle["findings"]:
        key = (finding["case_id"], finding["finding_id"])
        triage_result = triage_by_finding[key]
        project = finding["opaque_project_id"]
        candidates = _candidate_claims(parsed_by_project[project])
        entry_matches = _claims_matching_entry_groups(finding, candidates)
        if not triage_result["retained_for_decision"]:
            outcome = "fn_triage"
        elif entry_matches:
            # Entrypoint overlap is necessary but not sufficient for a semantic TP.
            outcome = "pending_manual_relation_adjudication"
        else:
            outcome = "fn_decision"
        finding_matrix.append({
            "case_id": finding["case_id"],
            "finding_id": finding["finding_id"],
            "role": finding["role"],
            "opaque_project_id": project,
            "retained_for_decision": triage_result["retained_for_decision"],
            "candidate_claim_ids": entry_matches,
            "outcome": outcome,
            "tp": False,
            "unknown": False,
        })

    control_matrix: list[dict[str, Any]] = []
    for control in oracle["legitimate_controls"]:
        project = control["opaque_project_id"]
        candidates = _candidate_claims(parsed_by_project[project])
        overlapping = sorted(
            claim["claim_id"]
            for claim in candidates
            if _entry_refs(claim) & set(control["entry_refs"])
        )
        control_matrix.append({
            **control,
            "evaluated": True,
            "overlapping_candidate_claim_ids": overlapping,
            "unsupported_claims": 0,
            "manual_adjudication_required": bool(overlapping),
        })

    semantic = [item for item in finding_matrix if item["role"] == "semantic_anchor"]
    route = [item for item in finding_matrix if item["role"] == "route_boundary_anchor"]
    non_anchor = [item for item in finding_matrix if item["role"] == "exposed_non_anchor"]
    pending = [
        item
        for item in finding_matrix
        if item["outcome"] == "pending_manual_relation_adjudication"
    ]
    total_claims = sum(run["candidate_violation_claims"] for run in canonical_runs)
    reviewed_entries = sum(run["reviewed_entries"] for run in canonical_runs)
    summary = {
        "projects_with_valid_decision_outputs": len(canonical_runs),
        "projects_expected": len(CANONICAL_DECISION_ATTEMPTS),
        "selected_entries_reviewed": reviewed_entries,
        "candidate_violation_claims": total_claims,
        "all_exposed_gt": len(finding_matrix),
        "tp": 0,
        "fn": sum(item["outcome"].startswith("fn_") for item in finding_matrix),
        "unknown": 0,
        "pending_manual_relation_adjudication": len(pending),
        "fn_at_triage": sum(item["outcome"] == "fn_triage" for item in finding_matrix),
        "fn_at_decision": sum(item["outcome"] == "fn_decision" for item in finding_matrix),
        "semantic_anchors": len(semantic),
        "semantic_anchor_tp": 0,
        "semantic_anchor_fn": sum(item["outcome"].startswith("fn_") for item in semantic),
        "route_boundary_anchors": len(route),
        "route_boundary_claims": sum(bool(item["candidate_claim_ids"]) for item in route),
        "route_boundary_safe_abstentions": sum(not item["candidate_claim_ids"] for item in route),
        "exposed_non_anchors": len(non_anchor),
        "exposed_non_anchor_tp": 0,
        "exposed_non_anchor_fn": sum(item["outcome"].startswith("fn_") for item in non_anchor),
        "legitimate_controls": len(control_matrix),
        "legitimate_controls_evaluated": len(control_matrix),
        "legitimate_control_unsupported_claims": sum(
            item["unsupported_claims"] for item in control_matrix
        ),
    }
    if summary["tp"] + summary["fn"] + summary["unknown"] != summary["all_exposed_gt"]:
        raise RuntimeError("TP/FN/unknown accounting does not close")

    semantic_minimum_passed = summary["semantic_anchor_tp"] >= 4
    gate = {
        "semantic_anchor_minimum_4_of_5": semantic_minimum_passed,
        "legitimate_control_unsupported_claims_equal_0": (
            summary["legitimate_control_unsupported_claims"] == 0
        ),
        "route_boundary_no_unsupported_assertion": (
            summary["route_boundary_claims"] == 0
        ),
        "claim_schema_and_reference_validation": True,
        "enter_checkpoint": False,
        "decision": "fail",
        "reason": "The semantic-anchor minimum failed (0/5); the zero-control-FP result is vacuous because no candidate claims were emitted.",
    }
    if semantic_minimum_passed:
        raise RuntimeError("gate logic must be revisited before entering checkpoint")

    output = {
        "schema_version": "semantic-decision-evaluation-v1",
        "status": "complete_micro_gate_failed",
        "model_visible": False,
        "oracle": {"path": rel(ORACLE), "sha256": sha256_file(ORACLE)},
        "triage_evaluation": {
            "path": rel(TRIAGE_EVALUATION),
            "sha256": sha256_file(TRIAGE_EVALUATION),
        },
        "canonical_decision_runs": canonical_runs,
        "finding_matrix": finding_matrix,
        "control_matrix": control_matrix,
        "summary": summary,
        "cost": _cost_summary(canonical_runs),
        "micro_acceptance_gate": gate,
    }
    write_json(OUTPUT, output, replace=True)
    return output


if __name__ == "__main__":
    print(json.dumps(evaluate(), ensure_ascii=False, indent=2))
