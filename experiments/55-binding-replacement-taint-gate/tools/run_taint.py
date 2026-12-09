#!/usr/bin/env python3
"""Run the isolated Luna High binding-replacement Taint gate."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import re
import sys
from typing import Any

from common55 import EXP_DIR, REPO_ROOT, load_json, normalize, stable_id, validate_pipeline_definition


EXP53_TOOLS = REPO_ROOT / "experiments/53-principal-binding-detector-staged/tools"
sys.path.insert(0, str(EXP53_TOOLS))
BASE_PATH = EXP53_TOOLS / "run_taint.py"
SPEC = importlib.util.spec_from_file_location("experiment53_run_taint", BASE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load experiment-53 runner")
base = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(base)


STAGE = "BR-GATE"
VERSION = "v1"
base.EXP_DIR = EXP_DIR
base.LOCK = EXP_DIR / "results/.runner.lock"


RAW_KEYS = {
    "schema_version",
    "claim_id",
    "binding_assessment",
    "mechanism_state",
    "policy_state",
    "overall_status",
    "resolved_direction",
    "resolved_principals",
    "resolved_effect",
    "expected_relation_assessment",
    "observed_relation_assessment",
    "exact_violation",
    "feasibility_conditions",
    "benign_boundary",
    "evidence_used",
    "remaining_gaps",
    "query_log",
}


def producer_from_principal(principal: dict[str, Any]) -> str:
    derivation = principal["assertion"].get("derivation") or ""
    if not derivation.startswith("producer_ref="):
        raise base.RunnerError("binding principal lacks producer derivation")
    return derivation.split("=", 1)[1]


def expected_atom(claim: dict[str, Any]) -> dict[str, str]:
    principals = {item["principal_id"]: item for item in claim["principals"]}
    observed_ref = claim["observed_authorization"]["subject_ref"]
    expected_ref = claim["expected_relation_hypothesis"]["subject_ref"]
    return {
        "object_ref": claim["observed_authorization"]["object_ref"],
        "observed_subject_ref": observed_ref,
        "expected_subject_ref": expected_ref,
        "observed_expression": principals[observed_ref]["expression"],
        "competing_expression": principals[expected_ref]["expression"],
        "observed_producer_ref": producer_from_principal(principals[observed_ref]),
        "competing_producer_ref": producer_from_principal(principals[expected_ref]),
    }


def load_task_for_request(request: dict[str, Any]) -> dict[str, Any]:
    run_config = base.config(STAGE, VERSION)
    row = base.task_rows(run_config)[request["task_id"]]
    return load_json(REPO_ROOT / row["input"]["path"])


def validate_raw(raw: dict[str, Any], request: dict[str, Any], audits: list[dict[str, Any]]) -> None:
    if set(raw) != RAW_KEYS or raw.get("schema_version") != "binding-replacement-model-taint-output-v1":
        raise base.RunnerError("raw verdict schema mismatch")
    if raw["claim_id"] != request["claim_id"]:
        raise base.RunnerError("claim identity mismatch")
    task = load_task_for_request(request)
    atom = expected_atom(task["claim_snapshot"])
    assessment = raw["binding_assessment"]
    for key, expected in atom.items():
        actual = assessment.get(key)
        if key.endswith("expression"):
            matched = normalize(actual) == normalize(expected)
        else:
            matched = actual == expected
        if not matched:
            raise base.RunnerError(f"binding assessment changed {key}: {actual!r} != {expected!r}")
    if assessment["atom_consistency"] != "exact":
        raise base.RunnerError("model did not adjudicate the supplied atomic relation")

    mechanism = raw["mechanism_state"]
    policy = raw["policy_state"]
    overall = raw["overall_status"]
    direction = raw["resolved_direction"]
    if overall in {"confirmed", "conditional"} and mechanism != "confirmed":
        raise base.RunnerError("positive or conditional status lacks confirmed mechanism")
    if overall == "confirmed" and (policy != "supported" or direction not in {"escape", "blocked", "mixed"}):
        raise base.RunnerError("confirmed status lacks supported policy or risk direction")
    if overall == "conditional" and policy not in {"requires_project_semantics", "requires_deployment", "insufficient_source"}:
        raise base.RunnerError("conditional status lacks a non-source evidence ceiling")
    if overall == "refuted":
        allowed = (mechanism == "refuted" or policy == "rejected") and direction == "none"
        if not allowed:
            raise base.RunnerError("refuted status must refute mechanism or policy with direction none")
    if overall == "unresolved" and (mechanism != "unresolved" or direction != "unknown"):
        raise base.RunnerError("unresolved status is inconsistent")
    if assessment["controls_effect"] == "no" and mechanism == "confirmed":
        raise base.RunnerError("confirmed mechanism contradicts controls_effect=no")
    if assessment["relation_separable"] == "no" and overall in {"confirmed", "conditional"}:
        raise base.RunnerError("positive status contradicts inseparable subjects")

    successful = {item["query_id"] for item in audits if not item["is_error"]}
    logged = {
        match.group(0)
        for item in raw["query_log"]
        for match in [re.match(r"Q\d+", item)]
        if match
    }
    if not logged.issubset(successful):
        raise base.RunnerError("query log cites missing or failed query")
    if not any(item["tool"] == "audit_principal_bindings" and not item["is_error"] for item in audits):
        raise base.RunnerError("required principal-binding audit was not performed")


def semantic_assertion(text: str, refs: list[str], status: str = "derived_fact") -> dict[str, Any]:
    return {
        "statement": text,
        "epistemic_status": status,
        "evidence_refs": sorted(set(refs)),
    }


def convert_verdict(raw: dict[str, Any], claim: dict[str, Any]) -> dict[str, Any]:
    refs = list(dict.fromkeys(raw["evidence_used"]))
    principals = []
    for item in raw["resolved_principals"]:
        principals.append(
            {
                "principal_id": stable_id("principal", claim["claim_id"], item["role"], item["expression"]),
                "role": item["role"],
                "expression": item["expression"],
                "assertion": semantic_assertion(
                    f"{item['role']} is resolved as {item['expression']}",
                    item["evidence_refs"],
                    "source_fact" if item["evidence_refs"] else "derived_fact",
                ),
            }
        )
    verdict = {
        "schema_version": "authorization-risk-verdict-v1",
        "claim_id": raw["claim_id"],
        "mechanism_state": raw["mechanism_state"],
        "policy_state": raw["policy_state"],
        "overall_status": raw["overall_status"],
        "resolved_direction": raw["resolved_direction"],
        "resolved_principals": principals,
        "resolved_call_trace": claim["execution_hypothesis"]["frames"],
        "resolved_effect": semantic_assertion(raw["resolved_effect"], refs),
        "expected_relation_assessment": semantic_assertion(raw["expected_relation_assessment"], refs),
        "observed_relation_assessment": semantic_assertion(raw["observed_relation_assessment"], refs),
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
    failures = 0
    for path in base.prepare_all(STAGE, VERSION):
        with base.exclusive_slot():
            metadata = base.run_request(STAGE, path, VERSION)
        print(
            json.dumps(
                {
                    "logical_attempt_id": metadata["logical_attempt_id"],
                    "claim_id": metadata["claim_id"],
                    "project_id": metadata["project_id"],
                    "status": metadata["status"],
                    "mechanism_state": metadata.get("mechanism_state"),
                    "overall_status": metadata.get("overall_status"),
                    "direction": metadata.get("resolved_direction"),
                    "tool_calls": metadata.get("tool_audit_count"),
                    "usage": metadata.get("usage"),
                    "errors": metadata["errors"],
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        failures += metadata["status"] != "ok"
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
