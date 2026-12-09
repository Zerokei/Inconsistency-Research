#!/usr/bin/env python3
"""Run isolated Luna High Role-Capability-Effect Taint tasks."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import re
import sys
from typing import Any

from common56 import EXP_DIR, REPO_ROOT, load_json, normalize, stable_id, validate_pipeline_definition, validate_schema


EXP53_TOOLS = REPO_ROOT / "experiments/53-principal-binding-detector-staged/tools"
sys.path.insert(0, str(EXP53_TOOLS))
BASE_PATH = EXP53_TOOLS / "run_taint.py"
SPEC = importlib.util.spec_from_file_location("experiment53_run_taint", BASE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load experiment-53 runner")
base = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(base)


STAGE = "RCE-GATE"
VERSION = "v1"
RESPONSE_SCHEMA = EXP_DIR / "schema/model-role-alignment-output-v1.schema.json"
SOURCE_REF_RE = re.compile(r"(S[0-9]+):L([0-9]+)(?:-L([0-9]+))?")
QUERY_RE = re.compile(r"\bQ[0-9]+\b")
FAILED_QUERY_WORDS = ("fail", "error", "reject", "unavailable", "no fact", "no result", "not found")
base.EXP_DIR = EXP_DIR
base.LOCK = EXP_DIR / "results/.runner.lock"


def load_task_for_request(request: dict[str, Any]) -> dict[str, Any]:
    run_config = base.config(STAGE, VERSION)
    row = base.task_rows(run_config)[request["task_id"]]
    return load_json(REPO_ROOT / row["input"]["path"])


def validate_evidence_refs(raw: dict[str, Any], task: dict[str, Any]) -> None:
    limits = {item["id"]: item["line_count"] for item in task["project"]["sources"]}
    texts: list[str] = list(raw["evidence_used"])
    for role in raw["resolved_roles"]:
        texts.extend(role["evidence_refs"])
    for text in texts:
        for match in SOURCE_REF_RE.finditer(text):
            source_id, raw_start, raw_end = match.groups()
            start = int(raw_start)
            end = int(raw_end or raw_start)
            if source_id not in limits or start < 1 or end < start or end > limits[source_id]:
                raise base.RunnerError(f"output cites invalid source range: {match.group(0)}")


def validate_query_log(raw: dict[str, Any], audits: list[dict[str, Any]]) -> None:
    all_queries = {item["query_id"]: item for item in audits}
    if not any(item["tool"] == "audit_principal_bindings" and not item["is_error"] for item in audits):
        raise base.RunnerError("required principal-binding audit was not performed")
    for entry in raw["query_log"]:
        identifiers = QUERY_RE.findall(entry)
        for query_id in identifiers:
            if query_id not in all_queries:
                raise base.RunnerError(f"query log cites missing query: {query_id}")
            if all_queries[query_id]["is_error"] and not any(word in entry.lower() for word in FAILED_QUERY_WORDS):
                raise base.RunnerError(f"failed query is not marked as failed: {query_id}")
    evidence_queries = {query_id for item in raw["evidence_used"] for query_id in QUERY_RE.findall(item)}
    if any(all_queries.get(query_id, {}).get("is_error", True) for query_id in evidence_queries):
        raise base.RunnerError("evidence_used cites a failed or missing query")


def validate_raw(raw: dict[str, Any], request: dict[str, Any], audits: list[dict[str, Any]]) -> None:
    validate_schema(raw, load_json(RESPONSE_SCHEMA))
    if raw["claim_id"] != request["claim_id"]:
        raise base.RunnerError("claim identity mismatch")
    task = load_task_for_request(request)
    alignment = task["role_alignment"]
    assessment = raw["alignment_assessment"]
    exact_fields = (
        "alignment_id",
        "checked_role_ref",
        "authority_role_refs",
        "affected_subject_refs",
        "executor_role_refs",
    )
    for key in exact_fields:
        if assessment[key] != alignment[key]:
            raise base.RunnerError(f"alignment assessment changed {key}")
    if assessment["task_consistency"] != "exact":
        raise base.RunnerError("model substituted another relationship")

    expected_roles = {item["role_id"]: item for item in alignment["roles"]}
    resolved = raw["resolved_roles"]
    resolved_ids = [item["role_ref"] for item in resolved]
    if len(resolved_ids) != len(set(resolved_ids)) or set(resolved_ids) != set(expected_roles):
        raise base.RunnerError("resolved roles do not exactly cover the supplied roles")
    for item in resolved:
        if normalize(item["expression"]) != normalize(expected_roles[item["role_ref"]]["expression"]):
            raise base.RunnerError(f"resolved role expression changed: {item['role_ref']}")

    status = raw["authorization_status"]
    activation = raw["activation_status"]
    direction = raw["risk_direction"]
    capability = assessment["capability_alignment"]
    witness = assessment["policy_witness_assessment"]
    effect = assessment["effect_reachability"]
    if status == "confirmed":
        if direction not in {"escape", "blocked", "mixed"} or capability != "misaligned":
            raise base.RunnerError("confirmed authorization status lacks a concrete misalignment and direction")
        if witness != "supports_misalignment" or effect not in {"confirmed", "conditional"}:
            raise base.RunnerError("confirmed status lacks policy/effect support")
        if activation == "not_applicable":
            raise base.RunnerError("confirmed risk cannot have activation_status=not_applicable")
    elif status == "refuted":
        if direction != "none" or activation != "not_applicable" or capability != "aligned":
            raise base.RunnerError("refuted status must be aligned, non-risk and not applicable")
        if witness != "supports_alignment":
            raise base.RunnerError("refuted status lacks an alignment witness")
    elif status == "conditional":
        if activation not in {"requires_project_semantics", "insufficient_source"}:
            raise base.RunnerError("conditional authorization status must identify a policy/source ceiling")
        if direction == "none":
            raise base.RunnerError("conditional risk cannot use direction none")
    elif status == "unresolved" and direction != "unknown":
        raise base.RunnerError("unresolved authorization status must use direction unknown")

    validate_evidence_refs(raw, task)
    validate_query_log(raw, audits)


def semantic_assertion(text: str, refs: list[str], status: str = "derived_fact") -> dict[str, Any]:
    return {"statement": text, "epistemic_status": status, "evidence_refs": list(dict.fromkeys(refs))}


def verdict_policy(raw: dict[str, Any]) -> str:
    status = raw["authorization_status"]
    if status == "confirmed":
        return "supported"
    if status == "refuted":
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
    refs = list(dict.fromkeys(raw["evidence_used"]))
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
    overall = raw["authorization_status"]
    verdict = {
        "schema_version": "authorization-risk-verdict-v1",
        "claim_id": raw["claim_id"],
        "mechanism_state": verdict_mechanism(raw),
        "policy_state": verdict_policy(raw),
        "overall_status": overall,
        "resolved_direction": raw["risk_direction"],
        "resolved_principals": principals,
        "resolved_call_trace": claim["execution_hypothesis"]["frames"],
        "resolved_effect": semantic_assertion(raw["target_path_assessment"], refs),
        "expected_relation_assessment": semantic_assertion(raw["policy_mapping_assessment"], refs),
        "observed_relation_assessment": semantic_assertion(
            f"capability={raw['alignment_assessment']['capability_alignment']}; "
            f"subject_relation={raw['alignment_assessment']['subject_relation']}; "
            f"activation={raw['activation_status']}",
            refs,
        ),
        "exact_violation": semantic_assertion(raw["exact_violation"], refs),
        "feasibility_conditions": [semantic_assertion(item, refs) for item in raw["feasibility_conditions"]],
        "benign_boundary": semantic_assertion(raw["benign_boundary"], refs),
        "evidence_used": refs,
        "remaining_gaps": raw["remaining_gaps"],
        "query_log": raw["query_log"],
    }
    validate_pipeline_definition(verdict, "authorization_risk_verdict")
    return verdict


base.validate_raw = validate_raw
base.convert_verdict = convert_verdict


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare-all")
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--pipeline-id", required=True)
    prepare.add_argument("--retry-suffix")
    run = commands.add_parser("run")
    run.add_argument("request")
    adjudicate = commands.add_parser("adjudicate-existing")
    adjudicate.add_argument("request")
    commands.add_parser("run-all")
    args = parser.parse_args()
    if args.command == "prepare-all":
        for path in base.prepare_all(STAGE, VERSION):
            print(path.relative_to(REPO_ROOT))
        return 0
    if args.command == "prepare":
        path = base.prepare_request(STAGE, args.pipeline_id, args.retry_suffix, VERSION)
        print(path.relative_to(REPO_ROOT))
        return 0
    if args.command == "run":
        with base.exclusive_slot():
            metadata = base.run_request(STAGE, REPO_ROOT / args.request, VERSION)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0 if metadata["status"] == "ok" else 1
    if args.command == "adjudicate-existing":
        resolution = base.adjudicate_existing(STAGE, REPO_ROOT / args.request, VERSION)
        print(json.dumps(resolution, ensure_ascii=False, indent=2))
        return 0
    failures = 0
    for path in base.prepare_all(STAGE, VERSION):
        with base.exclusive_slot():
            metadata = base.run_request(STAGE, path, VERSION)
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
