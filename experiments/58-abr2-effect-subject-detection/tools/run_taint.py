#!/usr/bin/env python3
"""Run isolated Luna High ABR-2 effect-subject confirmation tasks."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import re
import sys
from typing import Any

from common58 import EXP_DIR, REPO_ROOT, load_json, write_json


EXP55_TOOLS = REPO_ROOT / "experiments/55-binding-replacement-taint-gate/tools"
EXP56_TOOLS = REPO_ROOT / "experiments/56-role-capability-effect-alignment/tools"
sys.path.insert(0, str(EXP55_TOOLS))
sys.path.insert(0, str(EXP56_TOOLS))
from common55 import normalize, stable_id, validate_pipeline_definition, validate_schema  # noqa: E402


SPEC = importlib.util.spec_from_file_location("experiment56_run_taint", EXP56_TOOLS / "run_taint.py")
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load experiment-56 runner")
runner56 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner56)


STAGE = "ABR2-GATE"
VERSION = "v1"
RESPONSE_SCHEMA = EXP_DIR / "schema/model-effect-subject-output-v1.schema.json"
SOURCE_REF_RE = re.compile(r"(S[0-9]+):L([0-9]+)(?:-L([0-9]+))?")
runner56.EXP_DIR = EXP_DIR
runner56.STAGE = STAGE
runner56.VERSION = VERSION
runner56.RESPONSE_SCHEMA = RESPONSE_SCHEMA
runner56.base.EXP_DIR = EXP_DIR
runner56.base.LOCK = EXP_DIR / "results/.runner.lock"


def load_task_for_request(request: dict[str, Any]) -> dict[str, Any]:
    config = runner56.base.config(STAGE, VERSION)
    row = runner56.base.task_rows(config)[request["task_id"]]
    return load_json(REPO_ROOT / row["input"]["path"])


def validate_predicate_refs(raw: dict[str, Any], task: dict[str, Any]) -> None:
    limits = {item["id"]: item["line_count"] for item in task["project"]["sources"]}
    for predicate in raw["direction_predicates"].values():
        for text in predicate["evidence_refs"]:
            for match in SOURCE_REF_RE.finditer(text):
                source_id, raw_start, raw_end = match.groups()
                start = int(raw_start)
                end = int(raw_end or raw_start)
                if source_id not in limits or start < 1 or end < start or end > limits[source_id]:
                    raise runner56.base.RunnerError(f"predicate cites invalid source range: {match.group(0)}")


def predicate_direction(raw: dict[str, Any]) -> str:
    predicates = raw["direction_predicates"]
    escape = predicates["unauthorized_effect_reachable"]["status"] == "established"
    blocked = predicates["authorized_effect_blocked"]["status"] == "established"
    if escape and blocked:
        return "mixed"
    if escape:
        return "escape"
    if blocked:
        return "blocked"
    if raw["authorization_status"] == "refuted":
        return "none"
    return "unknown"


def validate_raw(raw: dict[str, Any], request: dict[str, Any], audits: list[dict[str, Any]]) -> None:
    validate_schema(raw, load_json(RESPONSE_SCHEMA))
    if raw["claim_id"] != request["claim_id"]:
        raise runner56.base.RunnerError("claim identity mismatch")
    task = load_task_for_request(request)
    alignment = task["role_alignment"]
    assessment = raw["alignment_assessment"]
    exact_fields = (
        "alignment_id",
        "checked_role_ref",
        "authority_role_refs",
        "affected_subject_refs",
        "executor_role_refs",
        "beneficiary_role_refs",
    )
    for key in exact_fields:
        if assessment[key] != alignment[key]:
            raise runner56.base.RunnerError(f"alignment assessment changed {key}")
    if assessment["task_consistency"] != "exact":
        raise runner56.base.RunnerError("model substituted another relationship")

    expected_roles = {item["role_id"]: item for item in alignment["roles"]}
    resolved = raw["resolved_roles"]
    resolved_ids = [item["role_ref"] for item in resolved]
    if len(resolved_ids) != len(set(resolved_ids)) or set(resolved_ids) != set(expected_roles):
        raise runner56.base.RunnerError("resolved roles do not exactly cover the supplied roles")
    for item in resolved:
        if normalize(item["expression"]) != normalize(expected_roles[item["role_ref"]]["expression"]):
            raise runner56.base.RunnerError(f"resolved role expression changed: {item['role_ref']}")

    status = raw["authorization_status"]
    activation = raw["activation_status"]
    capability = assessment["capability_alignment"]
    witness = assessment["policy_witness_assessment"]
    effect = assessment["effect_reachability"]
    predicate_statuses = [item["status"] for item in raw["direction_predicates"].values()]
    established = predicate_statuses.count("established")
    if status == "confirmed":
        if not established or capability != "misaligned":
            raise runner56.base.RunnerError("confirmed status lacks a concrete misalignment and direction predicate")
        if witness != "supports_misalignment" or effect not in {"confirmed", "conditional"}:
            raise runner56.base.RunnerError("confirmed status lacks policy/effect support")
        if activation == "not_applicable":
            raise runner56.base.RunnerError("confirmed risk cannot have activation_status=not_applicable")
    elif status == "refuted":
        if established or activation != "not_applicable" or capability != "aligned":
            raise runner56.base.RunnerError("refuted status must be aligned with no established direction")
        if witness != "supports_alignment":
            raise runner56.base.RunnerError("refuted status lacks an alignment witness")
    elif status == "conditional":
        if activation not in {"requires_project_semantics", "insufficient_source"}:
            raise runner56.base.RunnerError("conditional status must identify a policy/source ceiling")
        if established:
            raise runner56.base.RunnerError("conditional policy status cannot assert a proven direction")
    elif status == "unresolved" and established:
        raise runner56.base.RunnerError("unresolved status cannot assert a proven direction")

    runner56.validate_evidence_refs(raw, task)
    validate_predicate_refs(raw, task)
    runner56.validate_query_log(raw, audits)


def semantic_assertion(text: str, refs: list[str], status: str = "derived_fact") -> dict[str, Any]:
    return {"statement": text, "epistemic_status": status, "evidence_refs": list(dict.fromkeys(refs))}


def verdict_policy(raw: dict[str, Any]) -> str:
    if raw["authorization_status"] == "confirmed":
        return "supported"
    if raw["authorization_status"] == "refuted":
        return "rejected"
    activation = raw["activation_status"]
    if activation in {"requires_project_semantics", "requires_deployment", "insufficient_source"}:
        return activation
    return "insufficient_source"


def verdict_mechanism(raw: dict[str, Any]) -> str:
    if raw["authorization_status"] == "refuted":
        return "refuted"
    if raw["authorization_status"] == "unresolved":
        return "unresolved"
    return "confirmed"


def convert_verdict(raw: dict[str, Any], claim: dict[str, Any]) -> dict[str, Any]:
    refs = list(dict.fromkeys(
        [*raw["evidence_used"]]
        + [ref for item in raw["direction_predicates"].values() for ref in item["evidence_refs"]]
    ))
    principals = [
        {
            "principal_id": stable_id("principal", claim["claim_id"], item["role_ref"], item["expression"]),
            "role": "other",
            "expression": item["expression"],
            "assertion": semantic_assertion(
                f"{item['role_ref']} is resolved as {item['expression']}: {item['assessment']}",
                item["evidence_refs"],
                "source_fact" if item["evidence_refs"] else "derived_fact",
            ),
        }
        for item in raw["resolved_roles"]
    ]
    predicates = raw["direction_predicates"]
    observed_summary = (
        f"capability={raw['alignment_assessment']['capability_alignment']}; "
        f"subject_relation={raw['alignment_assessment']['subject_relation']}; "
        f"activation={raw['activation_status']}; "
        f"unauthorized_effect_reachable={predicates['unauthorized_effect_reachable']['status']}; "
        f"authorized_effect_blocked={predicates['authorized_effect_blocked']['status']}"
    )
    verdict = {
        "schema_version": "authorization-risk-verdict-v1",
        "claim_id": raw["claim_id"],
        "mechanism_state": verdict_mechanism(raw),
        "policy_state": verdict_policy(raw),
        "overall_status": raw["authorization_status"],
        "resolved_direction": predicate_direction(raw),
        "resolved_principals": principals,
        "resolved_call_trace": claim["execution_hypothesis"]["frames"],
        "resolved_effect": semantic_assertion(raw["target_path_assessment"], refs),
        "expected_relation_assessment": semantic_assertion(raw["policy_mapping_assessment"], refs),
        "observed_relation_assessment": semantic_assertion(observed_summary, refs),
        "exact_violation": semantic_assertion(raw["exact_violation"], refs),
        "feasibility_conditions": [semantic_assertion(item, refs) for item in raw["feasibility_conditions"]],
        "benign_boundary": semantic_assertion(raw["benign_boundary"], refs),
        "evidence_used": refs,
        "remaining_gaps": raw["remaining_gaps"],
        "query_log": raw["query_log"],
    }
    validate_pipeline_definition(verdict, "authorization_risk_verdict")
    return verdict


runner56.base.validate_raw = validate_raw
runner56.base.convert_verdict = convert_verdict


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare-all")
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--pipeline-id", required=True)
    prepare.add_argument("--retry-suffix")
    run = commands.add_parser("run")
    run.add_argument("request")
    commands.add_parser("run-all")
    args = parser.parse_args()
    if args.command == "prepare-all":
        for path in runner56.base.prepare_all(STAGE, VERSION):
            print(path.relative_to(REPO_ROOT))
        return 0
    if args.command == "prepare":
        path = runner56.base.prepare_request(STAGE, args.pipeline_id, args.retry_suffix, VERSION)
        print(path.relative_to(REPO_ROOT))
        return 0
    if args.command == "run":
        with runner56.base.exclusive_slot():
            metadata = runner56.base.run_request(STAGE, REPO_ROOT / args.request, VERSION)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0 if metadata["status"] == "ok" else 1

    failures = 0
    for path in runner56.base.prepare_all(STAGE, VERSION):
        with runner56.base.exclusive_slot():
            metadata = runner56.base.run_request(STAGE, path, VERSION)
        print(json.dumps({
            "logical_attempt_id": metadata["logical_attempt_id"],
            "claim_id": metadata["claim_id"],
            "project_id": metadata["project_id"],
            "status": metadata["status"],
            "authorization_status": metadata.get("overall_status"),
            "direction": metadata.get("resolved_direction"),
            "tool_calls": metadata.get("tool_audit_count"),
            "usage": metadata.get("usage"),
            "errors": metadata["errors"],
        }, ensure_ascii=False), flush=True)
        failures += metadata["status"] != "ok"
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
