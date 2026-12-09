#!/usr/bin/env python3
"""Run isolated Luna High ABR-3 tasks with the simplified v3 contract."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import re
import sys
from typing import Any

from common59 import EXP_DIR, REPO_ROOT, load_json


BASE_TOOL = REPO_ROOT / "experiments/58-abr2-effect-subject-detection/tools/run_taint.py"
SPEC = importlib.util.spec_from_file_location("experiment58_runner_for_abr3", BASE_TOOL)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load experiment-58 isolated runner")
runner = importlib.util.module_from_spec(SPEC)
sys.path.insert(0, str(BASE_TOOL.parent))
SPEC.loader.exec_module(runner)


STAGE = "ABR3-GATE"
VERSION = "v1"
RESPONSE_SCHEMA = EXP_DIR / "schema/model-ambient-origin-output-v1.schema.json"
SOURCE_REF_RE = re.compile(r"(S[0-9]+):L([0-9]+)(?:-L([0-9]+))?")

runner.EXP_DIR = EXP_DIR
runner.STAGE = STAGE
runner.VERSION = VERSION
runner.RESPONSE_SCHEMA = RESPONSE_SCHEMA
runner.runner56.EXP_DIR = EXP_DIR
runner.runner56.STAGE = STAGE
runner.runner56.VERSION = VERSION
runner.runner56.RESPONSE_SCHEMA = RESPONSE_SCHEMA
runner.runner56.base.EXP_DIR = EXP_DIR
runner.runner56.base.LOCK = EXP_DIR / "results/.runner.lock"


def load_task(request: dict[str, Any]) -> dict[str, Any]:
    config = runner.runner56.base.config(STAGE, VERSION)
    row = runner.runner56.base.task_rows(config)[request["task_id"]]
    return load_json(REPO_ROOT / row["input"]["path"])


def validate_predicate_refs(raw: dict[str, Any], task: dict[str, Any]) -> None:
    limits = {item["id"]: item["line_count"] for item in task["project"]["sources"]}
    for predicate in raw["direction_predicates"].values():
        for text in predicate["evidence_refs"]:
            for match in SOURCE_REF_RE.finditer(text):
                source_id, raw_start, raw_end = match.groups()
                start, end = int(raw_start), int(raw_end or raw_start)
                if source_id not in limits or start < 1 or end < start or end > limits[source_id]:
                    raise runner.runner56.base.RunnerError(
                        f"predicate cites invalid source range: {match.group(0)}"
                    )


def predicate_direction(raw: dict[str, Any]) -> str:
    escape = raw["direction_predicates"]["unauthorized_effect_reachable"]["status"] == "established"
    blocked = raw["direction_predicates"]["authorized_effect_blocked"]["status"] == "established"
    if escape and blocked:
        return "mixed"
    if escape:
        return "escape"
    if blocked:
        return "blocked"
    return "none" if raw["authorization_status"] == "refuted" else "unknown"


def validate_raw(
    raw: dict[str, Any], request: dict[str, Any], audits: list[dict[str, Any]]
) -> None:
    runner.validate_schema(raw, load_json(RESPONSE_SCHEMA))
    if raw["claim_id"] != request["claim_id"]:
        raise runner.runner56.base.RunnerError("claim identity mismatch")
    task = load_task(request)
    alignment = task["role_alignment"]
    identity = raw["alignment_identity"]
    for key in (
        "alignment_id", "checked_role_ref", "authority_role_refs", "affected_subject_refs",
        "executor_role_refs", "beneficiary_role_refs",
    ):
        if identity[key] != alignment[key]:
            raise runner.runner56.base.RunnerError(f"alignment identity changed {key}")
    if identity["task_consistency"] != "exact":
        raise runner.runner56.base.RunnerError("model substituted another relationship")

    expected_roles = {item["role_id"]: item for item in alignment["roles"]}
    resolved = raw["resolved_roles"]
    resolved_ids = [item["role_ref"] for item in resolved]
    if len(resolved_ids) != len(set(resolved_ids)) or set(resolved_ids) != set(expected_roles):
        raise runner.runner56.base.RunnerError("resolved roles do not exactly cover supplied roles")
    for item in resolved:
        expected = expected_roles[item["role_ref"]]["expression"]
        if runner.normalize(item["expression"]) != runner.normalize(expected):
            raise runner.runner56.base.RunnerError(
                f"resolved role expression changed: {item['role_ref']}"
            )

    statuses = [item["status"] for item in raw["direction_predicates"].values()]
    established = statuses.count("established")
    status = raw["authorization_status"]
    if status == "confirmed":
        if not established:
            raise runner.runner56.base.RunnerError("confirmed status lacks established direction")
        if raw["effect_reachability"] not in {"confirmed", "conditional"}:
            raise runner.runner56.base.RunnerError("confirmed status lacks reachable effect")
        if raw["activation_status"] == "not_applicable":
            raise runner.runner56.base.RunnerError("confirmed risk cannot be not_applicable")
    elif status == "refuted":
        if established:
            raise runner.runner56.base.RunnerError("refuted status has established direction")
    elif established:
        raise runner.runner56.base.RunnerError(
            f"{status} status cannot assert an established direction"
        )

    runner.runner56.validate_evidence_refs(raw, task)
    validate_predicate_refs(raw, task)
    runner.runner56.validate_query_log(raw, audits)


def semantic_assertion(text: str, refs: list[str], status: str = "derived_fact") -> dict[str, Any]:
    return {
        "statement": text,
        "epistemic_status": status,
        "evidence_refs": list(dict.fromkeys(refs)),
    }


def convert_verdict(raw: dict[str, Any], claim: dict[str, Any]) -> dict[str, Any]:
    refs = list(dict.fromkeys(
        [*raw["evidence_used"]]
        + [ref for item in raw["direction_predicates"].values() for ref in item["evidence_refs"]]
    ))
    principals = [
        {
            "principal_id": runner.stable_id(
                "principal", claim["claim_id"], item["role_ref"], item["expression"]
            ),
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
    status = raw["authorization_status"]
    if status == "confirmed":
        policy_state = "supported"
        mechanism_state = "confirmed"
    elif status == "refuted":
        policy_state = "rejected"
        mechanism_state = "refuted"
    else:
        policy_state = (
            raw["activation_status"]
            if raw["activation_status"] in {
                "requires_project_semantics", "requires_deployment", "insufficient_source"
            }
            else "insufficient_source"
        )
        mechanism_state = "unresolved" if status == "unresolved" else "confirmed"
    predicates = raw["direction_predicates"]
    verdict = {
        "schema_version": "authorization-risk-verdict-v1",
        "claim_id": raw["claim_id"],
        "mechanism_state": mechanism_state,
        "policy_state": policy_state,
        "overall_status": status,
        "resolved_direction": predicate_direction(raw),
        "resolved_principals": principals,
        "resolved_call_trace": claim["execution_hypothesis"]["frames"],
        "resolved_effect": semantic_assertion(raw["target_path_assessment"], refs),
        "expected_relation_assessment": semantic_assertion(raw["authorization_assessment"], refs),
        "observed_relation_assessment": semantic_assertion(
            f"subject_relation={raw['subject_relation']}; delegation={raw['delegation_status']}; "
            f"effect={raw['effect_reachability']}; activation={raw['activation_status']}; "
            f"unauthorized_effect_reachable={predicates['unauthorized_effect_reachable']['status']}; "
            f"authorized_effect_blocked={predicates['authorized_effect_blocked']['status']}",
            refs,
        ),
        "exact_violation": semantic_assertion(raw["exact_violation"], refs),
        "feasibility_conditions": [
            semantic_assertion(item, refs) for item in raw["feasibility_conditions"]
        ],
        "benign_boundary": semantic_assertion(raw["benign_boundary"], refs),
        "evidence_used": refs,
        "remaining_gaps": raw["remaining_gaps"],
        "query_log": raw["query_log"],
    }
    runner.validate_pipeline_definition(verdict, "authorization_risk_verdict")
    return verdict


runner.runner56.base.validate_raw = validate_raw
runner.runner56.base.convert_verdict = convert_verdict


if __name__ == "__main__":
    raise SystemExit(runner.main())
