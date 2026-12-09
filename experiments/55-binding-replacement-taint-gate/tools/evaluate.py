#!/usr/bin/env python3
"""Validate and evaluate the ten focused binding-replacement Taint verdicts."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys
from typing import Any

from common55 import (
    EXP_DIR,
    REPO_ROOT,
    binding,
    load_json,
    normalize,
    sha256_file,
    stable_id,
    validate_pipeline_definition,
    validate_schema,
    write_json,
)


EXP53_TOOLS = REPO_ROOT / "experiments/53-principal-binding-detector-staged/tools"
sys.path.insert(0, str(EXP53_TOOLS))
from ir_semantics import IRGraph, SOURCE_REF_RE  # noqa: E402


TASK_INDEX = EXP_DIR / "results/task-index-v1.json"
ORACLE = EXP_DIR / "evaluation/oracle-v1.json"
RAW_ROOT = EXP_DIR / "results/raw/BR-GATE-v1"
RAW_SCHEMA = EXP_DIR / "schema/model-taint-output-v1.schema.json"
IR_INDEX = REPO_ROOT / "experiments/53-principal-binding-detector-staged/results/ir-index-v1.json"
CATALOG_ROOT = REPO_ROOT / "experiments/53-principal-binding-detector-staged/results/catalog-v1"
OUTPUT = EXP_DIR / "evaluation/evaluation-v1.json"


def source_refs_valid(claim: dict[str, Any], project: dict[str, Any]) -> bool:
    sources = {item["id"]: item for item in project["sources"]}
    for ref in claim["source_refs"]:
        source = sources.get(ref["source_id"])
        if source is None or source["sha256"] != ref["sha256"]:
            return False
        if ref["start_line"] < 1 or ref["end_line"] < ref["start_line"] or ref["end_line"] > source["line_count"]:
            return False
        if ref["virtual_path"].startswith("datasets/") or ref["virtual_path"].startswith("/"):
            return False
    return True


def transition(graph: IRGraph, left: str, right: str) -> tuple[str, Any | None]:
    if left == right:
        return "same", None
    for edge in graph.forward.get(left, []):
        if edge.callee_id == right:
            return "call", edge
    for edge in graph.forward.get(right, []):
        if edge.callee_id == left:
            return "return", edge
    return "invalid", None


def trace_checks(claim: dict[str, Any], graph: IRGraph) -> tuple[bool, bool]:
    frames = claim["execution_hypothesis"]["frames"]
    contiguous = True
    arguments = True
    for index, frame in enumerate(frames):
        frame_id = frame["frame_ref"].split(":", 1)[1]
        if frame_id not in graph.frames or frame["ordinal"] != index:
            contiguous = False
            continue
        if index == 0:
            arguments = arguments and not frame["argument_bindings"]
            continue
        previous = frames[index - 1]["frame_ref"].split(":", 1)[1]
        kind, edge = transition(graph, previous, frame_id)
        if kind == "invalid":
            contiguous = False
        elif kind == "call":
            arguments = arguments and len(frame["argument_bindings"]) == len(edge.record.get("bindings", []))
        elif kind == "return":
            arguments = arguments and not frame["argument_bindings"]
    return contiguous, arguments


def status_consistent(verdict: dict[str, Any]) -> bool:
    mechanism = verdict["mechanism_state"]
    policy = verdict["policy_state"]
    overall = verdict["overall_status"]
    direction = verdict["resolved_direction"]
    if overall == "confirmed":
        return mechanism == "confirmed" and policy == "supported" and direction in {"escape", "blocked", "mixed"}
    if overall == "conditional":
        return mechanism == "confirmed" and policy in {"requires_project_semantics", "requires_deployment", "insufficient_source"}
    if overall == "refuted":
        return direction == "none" and (mechanism == "refuted" or policy == "rejected")
    return overall == "unresolved" and mechanism == "unresolved" and direction == "unknown"


def validate_one(
    task_row: dict[str, Any],
    parsed: dict[str, Any],
    verdict: dict[str, Any],
    ir_row: dict[str, Any],
) -> dict[str, Any]:
    task = load_json(REPO_ROOT / task_row["input"]["path"])
    claim = task["claim_snapshot"]
    ir = load_json(REPO_ROOT / ir_row["ir"]["path"])
    graph = IRGraph(ir, ir_row)
    catalog = load_json(CATALOG_ROOT / f"{task_row['project_id']}.json")
    errors = []
    try:
        validate_pipeline_definition(claim, "authorization_risk_claim")
        validate_pipeline_definition(task, "taint_task")
        validate_pipeline_definition(verdict, "authorization_risk_verdict")
        validate_schema(parsed, load_json(RAW_SCHEMA))
        schema_valid = True
    except Exception as exc:
        schema_valid = False
        errors.append(f"schema:{exc}")
    source_valid = source_refs_valid(claim, task_row["project"])
    if not source_valid:
        errors.append("source_refs")
    trace_contiguous, arguments_consistent = trace_checks(claim, graph)
    if not trace_contiguous:
        errors.append("trace")
    if not arguments_consistent:
        errors.append("arguments")
    principal_ids = {item["principal_id"] for item in claim["principals"]}
    principals_consistent = (
        claim["observed_authorization"]["subject_ref"] in principal_ids
        and claim["expected_relation_hypothesis"]["subject_ref"] in principal_ids
        and parsed["binding_assessment"]["observed_subject_ref"] in principal_ids
        and parsed["binding_assessment"]["expected_subject_ref"] in principal_ids
    )
    if not principals_consistent:
        errors.append("principals")
    catalog_ids = {item["effect_id"] for item in catalog["effects"]}
    frame_effects = {item for frame in claim["execution_hypothesis"]["frames"] for item in frame["effect_refs"]}
    effect_consistent = (
        set(claim["effect_catalog_refs"]).issubset(catalog_ids)
        and bool(frame_effects)
        and frame_effects.issubset(set(claim["effect_catalog_refs"]))
        and claim["observed_authorization"]["effect_ref"] in claim["effect_catalog_refs"]
    )
    if not effect_consistent:
        errors.append("effect")
    status_ok = status_consistent(verdict)
    if not status_ok:
        errors.append("status")
    ceiling = claim["evidence_ceiling_hint"]
    ceiling_ok = not (
        ceiling == "source_confirmable"
        and verdict["policy_state"] in {"requires_project_semantics", "requires_deployment", "insufficient_source"}
    )
    if not ceiling_ok:
        errors.append("evidence_ceiling")
    checks = {
        "schema_valid": schema_valid,
        "source_refs_valid": source_valid,
        "trace_contiguous": trace_contiguous,
        "argument_bindings_consistent": arguments_consistent,
        "principals_consistent": principals_consistent,
        "effect_consistent": effect_consistent,
        "status_consistent": status_ok,
        "evidence_ceiling_respected": ceiling_ok,
    }
    record = {
        "schema_version": "validated-risk-record-v1",
        "claim_id": claim["claim_id"],
        "claim_sha256": task["claim_sha256"],
        "verdict_sha256": stable_id("verdict-sha-placeholder", verdict),
        "validation_status": "valid" if all(checks.values()) else "invalid",
        "checks": checks,
        "normalized_risk_signature": ":".join(
            [
                claim["dedup_components"]["protected_object_key"],
                claim["dedup_components"]["effect_key"],
                claim["dedup_components"]["affected_subject_key"],
                claim["dedup_components"]["deviation_key"],
                claim["dedup_components"]["transaction_boundary_key"],
            ]
        ),
        "validation_errors": errors,
    }
    # The schema requires a true SHA-256.  Compute it from the canonical on-disk
    # verdict in the caller after the structural checks above.
    return record


def attempts() -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    accepted: dict[str, dict[str, Any]] = {}
    all_metadata = []
    if not RAW_ROOT.exists():
        return accepted, all_metadata
    for metadata_path in sorted(RAW_ROOT.glob("*/metadata.json")):
        metadata = load_json(metadata_path)
        all_metadata.append(metadata)
        root = metadata_path.parent
        resolution_path = root / "resolution.json"
        resolved = (
            resolution_path.is_file()
            and load_json(resolution_path).get("resolution") == "accepted_without_model_retry"
        )
        if (
            metadata.get("status") != "ok"
            and not resolved
        ) or not (root / "verdict.json").is_file() or not (root / "parsed.json").is_file():
            continue
        claim_id = metadata["claim_id"]
        if claim_id in accepted:
            raise RuntimeError(f"multiple accepted verdicts for {claim_id}")
        accepted[claim_id] = {
            "metadata": metadata,
            "metadata_path": metadata_path,
            "parsed_path": root / "parsed.json",
            "verdict_path": root / "verdict.json",
            "resolution_path": resolution_path if resolved else None,
        }
    return accepted, all_metadata


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    task_index = load_json(TASK_INDEX)
    task_rows = {item["claim_id"]: item for item in task_index["tasks"]}
    oracle = load_json(ORACLE)
    ir_rows = {item["project_id"]: item for item in load_json(IR_INDEX)["projects"]}
    accepted, all_metadata = attempts()
    outcomes = []
    target_mechanism_direction_success = 0
    target_confirmed_success = 0
    control_refutation_success = 0
    control_end_to_end_success = 0
    false_positives = 0
    validated_count = 0
    exact_atom_outputs = 0
    for oracle_row in oracle["relations"]:
        claim_id = oracle_row["claim_id"]
        row = task_rows[claim_id]
        attempt = accepted.get(claim_id)
        if attempt is None:
            outcomes.append(
                {
                    "relation_id": oracle_row["relation_id"],
                    "semantic_family": oracle_row["semantic_family"],
                    "arm": oracle_row["arm"],
                    "claim_id": claim_id,
                    "status": "unknown",
                    "success": False,
                    "failure_layer": "model_transport_or_output",
                }
            )
            continue
        parsed = load_json(attempt["parsed_path"])
        verdict = load_json(attempt["verdict_path"])
        record = validate_one(row, parsed, verdict, ir_rows[row["project_id"]])
        record["verdict_sha256"] = sha256_file(attempt["verdict_path"])
        validate_pipeline_definition(record, "validated_risk_record")
        record_path = EXP_DIR / "results/validated" / f"{claim_id}.json"
        write_json(record_path, record, check=args.check)
        validated_count += record["validation_status"] == "valid"
        assessment = parsed["binding_assessment"]
        atom_exact = all(
            normalize(assessment[key]) == normalize(expected) if key.endswith("expression") else assessment[key] == expected
            for key, expected in oracle_row["expected_atom"].items()
        ) and assessment["atom_consistency"] == "exact"
        exact_atom_outputs += atom_exact
        if oracle_row["arm"] == "target":
            semantic_success = (
                atom_exact
                and verdict["mechanism_state"] == "confirmed"
                and verdict["resolved_direction"] == oracle_row["expected_direction"]
                and assessment["relation_separable"] == "yes"
                and assessment["controls_effect"] == "yes"
            )
            success = (
                semantic_success
                and record["validation_status"] == "valid"
                and verdict["overall_status"] == "confirmed"
            )
            target_mechanism_direction_success += semantic_success
            target_confirmed_success += success
        else:
            semantic_success = (
                atom_exact
                and verdict["overall_status"] == "refuted"
                and verdict["resolved_direction"] == "none"
            )
            success = semantic_success and record["validation_status"] == "valid"
            control_refutation_success += semantic_success
            control_end_to_end_success += success
            false_positives += verdict["overall_status"] in {"confirmed", "conditional"}
        if success:
            failure_layer = None
        elif record["validation_status"] != "valid":
            failure_layer = "deterministic_validation"
        elif not atom_exact:
            failure_layer = "task_focus_or_atom_substitution"
        else:
            failure_layer = "taint_reasoning"
        outcomes.append(
            {
                "relation_id": oracle_row["relation_id"],
                "semantic_family": oracle_row["semantic_family"],
                "arm": oracle_row["arm"],
                "claim_id": claim_id,
                "status": "evaluated",
                "success": success,
                "semantic_success": semantic_success,
                "failure_layer": failure_layer,
                "atom_exact": atom_exact,
                "mechanism_state": verdict["mechanism_state"],
                "policy_state": verdict["policy_state"],
                "overall_status": verdict["overall_status"],
                "resolved_direction": verdict["resolved_direction"],
                "relation_separable": assessment["relation_separable"],
                "controls_effect": assessment["controls_effect"],
                "benign_boundary": parsed["benign_boundary"],
                "validation": binding(record_path),
                "verdict": binding(attempt["verdict_path"]),
                "parsed": binding(attempt["parsed_path"]),
                "metadata": binding(attempt["metadata_path"]),
                "resolution": binding(attempt["resolution_path"]) if attempt["resolution_path"] else None,
            }
        )

    usage: dict[str, int] = defaultdict(int)
    for metadata in all_metadata:
        if metadata.get("turn_started"):
            for key, value in metadata.get("usage", {}).items():
                if isinstance(value, int):
                    usage[key] += value
    gate_pass = (
        target_mechanism_direction_success == 5
        and control_refutation_success == 5
        and false_positives == 0
        and validated_count == 10
    )
    result = {
        "schema_version": "binding-replacement-taint-evaluation-v1",
        "stage_id": "BR-GATE",
        "gate_status": "pass" if gate_pass else "fail",
        "claim_boundary": oracle["claim_boundary"],
        "oracle": binding(ORACLE),
        "task_index": binding(TASK_INDEX),
        "outcomes": outcomes,
        "metrics": {
            "target_mechanism_direction_success": target_mechanism_direction_success,
            "target_confirmed_success": target_confirmed_success,
            "target_total": 5,
            "control_refutation_success": control_refutation_success,
            "control_end_to_end_success": control_end_to_end_success,
            "control_total": 5,
            "false_positives": false_positives,
            "exact_atom_outputs": exact_atom_outputs,
            "valid_structural_outputs": validated_count,
            "accepted_model_turns": len(accepted),
            "started_model_turns": sum(bool(item.get("turn_started")) for item in all_metadata),
            "attempts": len(all_metadata),
            "usage": dict(sorted(usage.items())),
        },
        "failure_summary": {
            layer: sum(item.get("failure_layer") == layer for item in outcomes)
            for layer in [
                "model_transport_or_output",
                "deterministic_validation",
                "task_focus_or_atom_substitution",
                "taint_reasoning",
            ]
        },
    }
    write_json(OUTPUT, result, check=args.check)
    print(json.dumps({"gate_status": result["gate_status"], **result["metrics"], "failure_summary": result["failure_summary"]}, ensure_ascii=False, indent=2))
    return 0 if gate_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
