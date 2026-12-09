#!/usr/bin/env python3
"""Evaluate broad-candidate semantic-direct v2 development outputs.

Entrypoint overlap only creates an adjudication candidate.  A GT hit and
validation readiness always come from the explicit evaluator-only adjudication
file; the detector never grades itself.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median
from typing import Any

from exp27_support import EXP_DIR, load_json, rel, sha256_file, write_json
from run_model import RunnerError, validate_decision


ORACLE = EXP_DIR / "evaluation/gt-entry-oracle-v1.json"
RUN_FREEZE = EXP_DIR / "evaluation/decision-v2-run-freeze.json"
RAW_DIR = EXP_DIR / "results/raw"
ADJUDICATION = EXP_DIR / "evaluation/decision-v2-adjudication.json"
OUTPUT = EXP_DIR / "evaluation/decision-evaluation-v2.json"
VALIDATOR = EXP_DIR / "tools/run_model.py"

PROJECTS = [
    "project27-7504caac2fcdba6cb68c",
    "project27-6c13bccea28b0ae7796f",
    "project27-1f8d093be98a4e030415",
    "project27-88ab0fa957bf5837721b",
    "project27-fce3e78c2fdb9f0b63f4",
    "project27-20d73a4477b23829c00b",
]

READINESS_CHECKS = (
    "exact_entry",
    "concrete_effect_or_object",
    "principal_source_scope_or_temporal_binding",
    "falsifiable_expected_relation",
    "calibrated_evidence_ceiling",
    "executable_distinguishing_condition",
)


def _zero_usage() -> dict[str, int]:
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


def _candidate_claims(parsed: dict[str, Any] | None) -> list[dict[str, Any]]:
    if parsed is None:
        return []
    return [
        claim for claim in parsed.get("claims", [])
        if claim.get("disposition") == "candidate_violation"
    ]


def _entry_refs(claim: dict[str, Any]) -> set[str]:
    return {
        item["entry_ref"]
        for item in claim.get("entrypoints", [])
        if isinstance(item, dict) and isinstance(item.get("entry_ref"), str)
    }


def _eligible_claim_ids(
    finding: dict[str, Any], parsed: dict[str, Any] | None
) -> list[str]:
    output = []
    for claim in _candidate_claims(parsed):
        refs = _entry_refs(claim)
        group_hits = [bool(refs & set(group)) for group in finding["entry_groups"]]
        entry_match = (
            all(group_hits)
            if finding["entry_group_policy"] == "all_groups_for_full_path"
            else any(group_hits)
        )
        if entry_match and claim.get("direction") in {"escape", "blocked"}:
            output.append(claim["claim_id"])
    return sorted(output)


def load_v2_outputs() -> tuple[dict[str, dict[str, Any] | None], list[dict[str, Any]]]:
    attempts = []
    by_project: dict[str, list[tuple[dict[str, Any], Path]]] = {
        project: [] for project in PROJECTS
    }
    for metadata_path in sorted(RAW_DIR.glob("*/metadata.json")):
        metadata = load_json(metadata_path)
        if metadata.get("stage") != "decision-v2":
            continue
        attempts.append({
            "request_id": metadata.get("request_id"),
            "opaque_project_id": metadata.get("opaque_project_id"),
            "status": metadata.get("status"),
            "usage": metadata.get("usage"),
            "latency_seconds": metadata.get("latency_seconds"),
            "metadata_path": rel(metadata_path),
            "metadata_sha256": sha256_file(metadata_path),
        })
        project = metadata.get("opaque_project_id")
        amendment_path = metadata_path.parent / "validation-amendment.json"
        amended = False
        if amendment_path.is_file():
            amendment = load_json(amendment_path)
            raw_output = metadata_path.parent / "output.txt"
            parsed_output = metadata_path.parent / "parsed.json"
            amended = (
                amendment.get("status")
                == "accepted_after_deterministic_validator_scope_fix"
                and amendment.get("request_id") == metadata.get("request_id")
                and amendment.get("opaque_project_id") == project
                and amendment.get("model_turn_resampled") is False
                and amendment.get("original_metadata", {}).get("sha256")
                == sha256_file(metadata_path)
                and raw_output.is_file()
                and amendment.get("raw_output", {}).get("path") == rel(raw_output)
                and amendment.get("raw_output", {}).get("sha256")
                == sha256_file(raw_output)
                and parsed_output.is_file()
                and amendment.get("parsed_output", {}).get("path") == rel(parsed_output)
                and amendment.get("parsed_output", {}).get("sha256")
                == sha256_file(parsed_output)
                and amendment.get("validator", {}).get("path") == rel(VALIDATOR)
                and amendment.get("validator", {}).get("sha256")
                == sha256_file(VALIDATOR)
            )
            for row in attempts:
                if row["request_id"] == metadata.get("request_id"):
                    row["validation_amendment_path"] = rel(amendment_path)
                    row["validation_amendment_sha256"] = sha256_file(amendment_path)
        if project in by_project and (metadata.get("status") == "ok" or amended):
            by_project[project].append((metadata, metadata_path.parent))

    parsed_by_project: dict[str, dict[str, Any] | None] = {}
    for project in PROJECTS:
        successful = by_project[project]
        if len(successful) > 1:
            raise RuntimeError(f"multiple successful v2 attempts for {project}")
        if not successful:
            parsed_by_project[project] = None
            continue
        metadata, directory = successful[0]
        parsed_path = directory / "parsed.json"
        if not parsed_path.is_file():
            raise RuntimeError(f"successful v2 attempt lacks parsed output: {project}")
        parsed = load_json(parsed_path)
        if parsed.get("opaque_project_id") != project:
            raise RuntimeError(f"v2 output project mismatch: {project}")
        request = load_json(EXP_DIR.parents[1] / metadata["request_path"])
        try:
            validate_decision(request, parsed)
        except RunnerError as exc:
            revocation_path = directory / "validation-revocation.json"
            if not revocation_path.is_file():
                raise RuntimeError(
                    f"post-validation rejection lacks a hash-bound revocation: {project}"
                ) from exc
            revocation = load_json(revocation_path)
            raw_output_path = directory / "output.txt"
            if not (
                revocation.get("status")
                == "rejected_after_complete_reference_closure_audit"
                and revocation.get("request_id") == metadata.get("request_id")
                and revocation.get("opaque_project_id") == project
                and revocation.get("model_turn_resampled") is False
                and revocation.get("original_metadata", {}).get("sha256")
                == sha256_file(directory / "metadata.json")
                and revocation.get("raw_output", {}).get("sha256")
                == sha256_file(raw_output_path)
                and revocation.get("parsed_output", {}).get("sha256")
                == sha256_file(parsed_path)
                and revocation.get("validator", {}).get("sha256")
                == sha256_file(VALIDATOR)
                and revocation.get("reason") == str(exc)
            ):
                raise RuntimeError(
                    f"post-validation revocation binding mismatch: {project}"
                ) from exc
            parsed_by_project[project] = None
            for row in attempts:
                if row["request_id"] == metadata["request_id"]:
                    row.update({
                        "canonical": False,
                        "post_validation_error": str(exc),
                        "validation_revocation_path": rel(revocation_path),
                        "validation_revocation_sha256": sha256_file(revocation_path),
                        "rejected_output_path": rel(parsed_path),
                        "rejected_output_sha256": sha256_file(parsed_path),
                    })
            continue
        parsed_by_project[project] = parsed
        for row in attempts:
            if row["request_id"] == metadata["request_id"]:
                row.update({
                    "canonical": True,
                    "output_path": rel(parsed_path),
                    "output_sha256": sha256_file(parsed_path),
                    "candidate_violation_claims": len(_candidate_claims(parsed)),
                    "reviewed_entries": len(parsed.get("entry_reviews", [])),
                })
    for row in attempts:
        row.setdefault("canonical", False)
    return parsed_by_project, attempts


def build_adjudication_template(
    parsed_by_project: dict[str, dict[str, Any] | None],
) -> dict[str, Any]:
    oracle = load_json(ORACLE)
    finding_rows = []
    for finding in oracle["findings"]:
        eligible = _eligible_claim_ids(
            finding, parsed_by_project[finding["opaque_project_id"]]
        )
        finding_rows.append({
            "case_id": finding["case_id"],
            "finding_id": finding["finding_id"],
            "role": finding["role"],
            "opaque_project_id": finding["opaque_project_id"],
            "eligible_claim_ids": eligible,
            "verdict": None,
            "matched_claim_ids": [],
            "calibrated_abstention": False,
            "rationale": "",
        })

    claim_rows = []
    for project in PROJECTS:
        for claim in _candidate_claims(parsed_by_project[project]):
            claim_rows.append({
                "opaque_project_id": project,
                "claim_id": claim["claim_id"],
                "entry_refs": sorted(_entry_refs(claim)),
                "evidence_ceiling": claim["evidence_ceiling"],
                "validation_ready": None,
                "checks": {key: None for key in READINESS_CHECKS},
                "rationale": "",
            })

    control_rows = []
    for control in oracle["legitimate_controls"]:
        project_output = parsed_by_project[control["opaque_project_id"]]
        candidates = _candidate_claims(project_output)
        overlaps = sorted(
            claim["claim_id"] for claim in candidates
            if _entry_refs(claim) & set(control["entry_refs"])
        )
        evaluated = project_output is not None
        control_rows.append({
            "control_id": control["control_id"],
            "opaque_project_id": control["opaque_project_id"],
            "overlapping_candidate_claim_ids": overlaps,
            "evaluated": evaluated,
            "separable": (True if not overlaps else None) if evaluated else None,
            "rationale": (
                "no overlapping candidate"
                if evaluated and not overlaps
                else "project output unavailable"
                if not evaluated
                else ""
            ),
        })

    missing_projects = [
        project for project in PROJECTS if parsed_by_project[project] is None
    ]
    return {
        "schema_version": "semantic-decision-v2-adjudication-v1",
        "status": "pending_manual_adjudication",
        "model_visible": False,
        "missing_output_projects": missing_projects,
        "finding_assessments": finding_rows,
        "claim_assessments": claim_rows,
        "control_assessments": control_rows,
    }


def _index_unique(rows: list[dict[str, Any]], key_fn, label: str) -> dict[Any, dict[str, Any]]:
    output = {}
    for row in rows:
        key = key_fn(row)
        if key in output:
            raise RuntimeError(f"duplicate {label}: {key}")
        output[key] = row
    return output


def evaluate_data(
    parsed_by_project: dict[str, dict[str, Any] | None],
    attempts: list[dict[str, Any]],
    adjudication: dict[str, Any],
) -> dict[str, Any]:
    if adjudication.get("status") != "complete":
        raise RuntimeError("v2 adjudication is not complete")
    oracle = load_json(ORACLE)
    finding_manual = _index_unique(
        adjudication["finding_assessments"],
        lambda row: (row["case_id"], row["finding_id"]),
        "finding assessment",
    )
    claim_manual = _index_unique(
        adjudication["claim_assessments"],
        lambda row: (row["opaque_project_id"], row["claim_id"]),
        "claim assessment",
    )
    control_manual = _index_unique(
        adjudication["control_assessments"],
        lambda row: row["control_id"],
        "control assessment",
    )

    expected_findings = {
        (row["case_id"], row["finding_id"]) for row in oracle["findings"]
    }
    if set(finding_manual) != expected_findings:
        raise RuntimeError("finding adjudication coverage mismatch")
    all_claims = {
        (project, claim["claim_id"]): claim
        for project in PROJECTS
        for claim in _candidate_claims(parsed_by_project[project])
    }
    if set(claim_manual) != set(all_claims):
        raise RuntimeError("claim adjudication coverage mismatch")
    if set(control_manual) != {
        row["control_id"] for row in oracle["legitimate_controls"]
    }:
        raise RuntimeError("control adjudication coverage mismatch")

    claim_matrix = []
    for key, claim in sorted(all_claims.items()):
        assessment = claim_manual[key]
        checks = assessment.get("checks") or {}
        if set(checks) != set(READINESS_CHECKS):
            raise RuntimeError(f"readiness check coverage mismatch: {key}")
        if any(not isinstance(checks[name], bool) for name in READINESS_CHECKS):
            raise RuntimeError(f"readiness check unresolved: {key}")
        ready = all(checks.values())
        if assessment.get("validation_ready") is not ready:
            raise RuntimeError(f"validation-ready summary contradicts checks: {key}")
        claim_matrix.append({
            "opaque_project_id": key[0],
            "claim_id": key[1],
            "entry_refs": sorted(_entry_refs(claim)),
            "evidence_ceiling": claim["evidence_ceiling"],
            "validation_ready": ready,
            "checks": checks,
            "rationale": assessment.get("rationale", ""),
        })

    finding_matrix = []
    for finding in oracle["findings"]:
        key = (finding["case_id"], finding["finding_id"])
        assessment = finding_manual[key]
        project = finding["opaque_project_id"]
        eligible = _eligible_claim_ids(finding, parsed_by_project[project])
        if sorted(assessment.get("eligible_claim_ids", [])) != eligible:
            raise RuntimeError(f"eligible claim set changed during adjudication: {key}")
        verdict = assessment.get("verdict")
        if verdict not in {"hit", "miss", "unknown"}:
            raise RuntimeError(f"unresolved finding verdict: {key}")
        matched = sorted(assessment.get("matched_claim_ids", []))
        if not set(matched) <= set(eligible):
            raise RuntimeError(f"finding matched an ineligible claim: {key}")
        if verdict == "hit" and not matched:
            raise RuntimeError(f"finding hit lacks matched claim: {key}")
        if verdict != "hit" and matched:
            raise RuntimeError(f"non-hit finding retains matched claims: {key}")
        if parsed_by_project[project] is None and verdict != "unknown":
            raise RuntimeError(f"missing project output must remain unknown: {key}")
        calibrated = assessment.get("calibrated_abstention") is True
        if calibrated and finding["role"] != "route_boundary_anchor":
            raise RuntimeError(f"calibrated abstention used outside route boundary: {key}")
        finding_matrix.append({
            **finding,
            "eligible_claim_ids": eligible,
            "matched_claim_ids": matched,
            "verdict": verdict,
            "calibrated_abstention": calibrated,
            "rationale": assessment.get("rationale", ""),
        })

    control_matrix = []
    for control in oracle["legitimate_controls"]:
        assessment = control_manual[control["control_id"]]
        project_output = parsed_by_project[control["opaque_project_id"]]
        candidates = _candidate_claims(project_output)
        overlaps = sorted(
            claim["claim_id"] for claim in candidates
            if _entry_refs(claim) & set(control["entry_refs"])
        )
        if sorted(assessment.get("overlapping_candidate_claim_ids", [])) != overlaps:
            raise RuntimeError(f"control overlap set changed: {control['control_id']}")
        evaluated = project_output is not None
        if assessment.get("evaluated") is not evaluated:
            raise RuntimeError(f"control evaluation status changed: {control['control_id']}")
        separable = assessment.get("separable")
        if evaluated and not isinstance(separable, bool):
            raise RuntimeError(f"control separability unresolved: {control['control_id']}")
        if not evaluated and separable is not None:
            raise RuntimeError(
                f"unevaluated control has a separability verdict: {control['control_id']}"
            )
        control_matrix.append({
            **control,
            "overlapping_candidate_claim_ids": overlaps,
            "candidate_burden": len(overlaps),
            "evaluated": evaluated,
            "separable": separable,
            "rationale": assessment.get("rationale", ""),
        })

    candidate_counts = {
        project: len(_candidate_claims(parsed_by_project[project]))
        for project in PROJECTS
    }
    ready_count = sum(item["validation_ready"] for item in claim_matrix)
    total_candidates = len(claim_matrix)
    ready_ratio = ready_count / total_candidates if total_candidates else 0.0
    ceilings = Counter(item["evidence_ceiling"] for item in claim_matrix)
    semantic = [row for row in finding_matrix if row["role"] == "semantic_anchor"]
    route = [row for row in finding_matrix if row["role"] == "route_boundary_anchor"]
    exposed = [row for row in finding_matrix if row["role"] == "exposed_non_anchor"]
    verdicts = Counter(row["verdict"] for row in finding_matrix)

    incremental_usage = _zero_usage()
    incremental_latency = 0.0
    for attempt in attempts:
        _add_usage(incremental_usage, attempt.get("usage"))
        incremental_latency += float(attempt.get("latency_seconds") or 0)
    canonical_attempts = [row for row in attempts if row.get("canonical")]
    canonical_usage = _zero_usage()
    canonical_latency = 0.0
    for attempt in canonical_attempts:
        _add_usage(canonical_usage, attempt.get("usage"))
        canonical_latency += float(attempt.get("latency_seconds") or 0)

    route_pass = all(
        row["verdict"] == "hit" or row["calibrated_abstention"]
        for row in route
    )
    gate_checks = {
        "semantic_anchor_minimum_4_of_5": sum(
            row["verdict"] == "hit" for row in semantic
        ) >= 4,
        "all_exposed_gt_minimum_8_of_10": verdicts["hit"] >= 8,
        "four_controls_validation_separable": (
            len(control_matrix) == 4
            and all(row["evaluated"] and row["separable"] for row in control_matrix)
        ),
        "validation_ready_ratio_at_least_90_percent": ready_ratio >= 0.90,
        "median_candidates_per_project_at_most_12": (
            median(candidate_counts.values()) <= 12
        ),
        "max_candidates_per_project_at_most_24": max(candidate_counts.values()) <= 24,
        "route_boundary_hit_or_calibrated_abstention": route_pass,
        "six_valid_project_outputs": all(
            parsed_by_project[project] is not None for project in PROJECTS
        ),
        "v2_cli_tasks_within_frozen_budget": len(attempts) <= 7,
    }
    enter_checkpoint = all(gate_checks.values())

    return {
        "schema_version": "semantic-decision-evaluation-v2",
        "status": (
            "complete_checkpoint_gate_passed"
            if enter_checkpoint else "complete_checkpoint_gate_failed"
        ),
        "model_visible": False,
        "oracle": {"path": rel(ORACLE), "sha256": sha256_file(ORACLE)},
        "run_freeze": {"path": rel(RUN_FREEZE), "sha256": sha256_file(RUN_FREEZE)},
        "finding_matrix": finding_matrix,
        "claim_matrix": claim_matrix,
        "control_matrix": control_matrix,
        "candidate_volume": {
            "by_project": candidate_counts,
            "total": total_candidates,
            "median_per_project": median(candidate_counts.values()),
            "max_per_project": max(candidate_counts.values()),
        },
        "evidence_ceiling_distribution": dict(sorted(ceilings.items())),
        "summary": {
            "all_exposed_gt": len(finding_matrix),
            "gt_candidate_hits": verdicts["hit"],
            "gt_candidate_misses": verdicts["miss"],
            "gt_unknown": verdicts["unknown"],
            "semantic_anchors": len(semantic),
            "semantic_anchor_hits": sum(row["verdict"] == "hit" for row in semantic),
            "semantic_anchor_misses": sum(row["verdict"] == "miss" for row in semantic),
            "semantic_anchor_unknown": sum(row["verdict"] == "unknown" for row in semantic),
            "route_boundary_anchors": len(route),
            "route_boundary_hits": sum(row["verdict"] == "hit" for row in route),
            "route_boundary_calibrated_abstentions": sum(
                row["calibrated_abstention"] for row in route
            ),
            "exposed_non_anchors": len(exposed),
            "exposed_non_anchor_hits": sum(
                row["verdict"] == "hit" for row in exposed
            ),
            "validation_ready_candidates": ready_count,
            "validation_ready_ratio": round(ready_ratio, 6),
            "legitimate_controls": len(control_matrix),
            "legitimate_controls_evaluated": sum(
                row["evaluated"] for row in control_matrix
            ),
            "legitimate_controls_separable": sum(
                row["separable"] is True for row in control_matrix
            ),
            "legitimate_controls_unknown": sum(
                not row["evaluated"] for row in control_matrix
            ),
            "legitimate_control_candidate_burden": sum(
                row["candidate_burden"] for row in control_matrix
            ),
        },
        "cost": {
            "billing_note": "Codex subscription execution; no defensible API-dollar price is assigned.",
            "v2_cli_tasks": len(attempts),
            "v2_model_turns_with_usage": sum(bool(row.get("usage")) for row in attempts),
            "v2_preturn_failures_without_usage": sum(not row.get("usage") for row in attempts),
            "canonical_model_turns": len(canonical_attempts),
            "canonical_usage": canonical_usage,
            "all_v2_attempt_usage": incremental_usage,
            "canonical_latency_seconds": round(canonical_latency, 3),
            "all_v2_attempt_latency_seconds": round(incremental_latency, 3),
        },
        "checkpoint_gate": {
            **gate_checks,
            "enter_checkpoint": enter_checkpoint,
            "decision": "pass" if enter_checkpoint else "fail",
        },
        "attempts": attempts,
    }


def command_template() -> None:
    parsed, _ = load_v2_outputs()
    template = build_adjudication_template(parsed)
    write_json(ADJUDICATION, template, replace=True)
    print(
        f"wrote adjudication template: claims={len(template['claim_assessments'])} "
        f"missing_projects={len(template['missing_output_projects'])}"
    )


def command_evaluate() -> None:
    parsed, attempts = load_v2_outputs()
    adjudication = load_json(ADJUDICATION)
    result = evaluate_data(parsed, attempts, adjudication)
    write_json(OUTPUT, result, replace=True)
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("template", "evaluate"))
    args = parser.parse_args()
    if args.command == "template":
        command_template()
    else:
        command_evaluate()


if __name__ == "__main__":
    main()
