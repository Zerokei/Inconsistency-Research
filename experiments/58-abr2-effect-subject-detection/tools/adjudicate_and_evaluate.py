#!/usr/bin/env python3
"""Adjudicate immutable ABR-2 raw outputs and evaluate target/control recovery."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from typing import Any

from common58 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json

import sys

EXP55_TOOLS = REPO_ROOT / "experiments/55-binding-replacement-taint-gate/tools"
sys.path.insert(0, str(EXP55_TOOLS))
from common55 import normalize, validate_schema  # noqa: E402


TASK_INDEX = EXP_DIR / "results/task-index-v1.json"
RUN_CONFIG = EXP_DIR / "config/run-ABR2-GATE-v2.json"
RESPONSE_SCHEMA = EXP_DIR / "schema/model-effect-subject-output-v2.schema.json"
STATIC_EVALUATION = EXP_DIR / "evaluation/static-evaluation-v1.json"
RAW_ROOT = EXP_DIR / "results/raw/ABR2-GATE-v2"
ADJUDICATED_ROOT = EXP_DIR / "results/adjudicated-v2"
ADJUDICATED_INDEX = ADJUDICATED_ROOT / "index.json"
EVALUATION = EXP_DIR / "evaluation/evaluation-v2.json"
SOURCE_REF_RE = re.compile(r"(S[0-9]+):L([0-9]+)(?:-L([0-9]+))?")
QUERY_RE = re.compile(r"\bQ[0-9]+\b")


def audit_rows(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def evidence_texts(raw: dict[str, Any]) -> list[str]:
    values = list(raw["evidence_used"])
    values.extend(raw["query_log"])
    for role in raw["resolved_roles"]:
        values.extend(role["evidence_refs"])
    for predicate in raw["direction_predicates"].values():
        values.extend(predicate["evidence_refs"])
    return values


def validate_source_and_query_refs(
    raw: dict[str, Any], task: dict[str, Any], audits: list[dict[str, Any]]
) -> None:
    limits = {item["id"]: item["line_count"] for item in task["project"]["sources"]}
    known_queries = {item["query_id"]: item for item in audits}
    if not any(item["tool"] == "audit_principal_bindings" and not item["is_error"] for item in audits):
        raise RuntimeError("required principal-binding audit is absent")
    for text in evidence_texts(raw):
        for match in SOURCE_REF_RE.finditer(text):
            source_id, raw_start, raw_end = match.groups()
            start = int(raw_start)
            end = int(raw_end or raw_start)
            if source_id not in limits or start < 1 or end < start or end > limits[source_id]:
                raise RuntimeError(f"invalid source reference: {match.group(0)}")
        for query_id in QUERY_RE.findall(text):
            if query_id not in known_queries or known_queries[query_id]["is_error"]:
                raise RuntimeError(f"invalid query reference: {query_id}")


def validate_identity(raw: dict[str, Any], task: dict[str, Any], request: dict[str, Any]) -> None:
    if raw["claim_id"] != request["claim_id"] or raw["claim_id"] != task["claim_id"]:
        raise RuntimeError("claim identity mismatch")
    alignment = task["role_alignment"]
    assessment = raw["alignment_assessment"]
    for field in (
        "alignment_id", "checked_role_ref", "authority_role_refs", "affected_subject_refs",
        "executor_role_refs", "beneficiary_role_refs",
    ):
        if assessment[field] != alignment[field]:
            raise RuntimeError(f"alignment identity changed: {field}")
    if assessment["task_consistency"] != "exact":
        raise RuntimeError("model substituted another relationship")
    expected = {item["role_id"]: item for item in alignment["roles"]}
    resolved = {item["role_ref"]: item for item in raw["resolved_roles"]}
    if set(expected) != set(resolved) or len(resolved) != len(raw["resolved_roles"]):
        raise RuntimeError("resolved roles do not exactly cover input roles")
    for role_id, item in resolved.items():
        if normalize(item["expression"]) != normalize(expected[role_id]["expression"]):
            raise RuntimeError(f"role expression changed: {role_id}")


def derived_direction(raw: dict[str, Any]) -> str:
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


def validate_core_decision(raw: dict[str, Any]) -> None:
    statuses = [item["status"] for item in raw["direction_predicates"].values()]
    established = statuses.count("established")
    status = raw["authorization_status"]
    if status == "confirmed" and not established:
        raise RuntimeError("confirmed decision has no established direction predicate")
    if status in {"conditional", "refuted", "unresolved"} and established:
        raise RuntimeError(f"{status} decision asserts an established direction predicate")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    tasks = load_json(TASK_INDEX)
    task_by_id = {item["task_id"]: item for item in tasks["tasks"]}
    config = load_json(RUN_CONFIG)
    schema = load_json(RESPONSE_SCHEMA)
    rows = []
    for execution in config["execution_order"]:
        request_id = execution["pipeline_id"] + "-taint"
        root = RAW_ROOT / request_id
        metadata_path = root / "metadata.json"
        output_path = root / "output.txt"
        request_path = EXP_DIR / "requests/ABR2-GATE-v2" / f"{request_id}.json"
        if not metadata_path.is_file() or not output_path.is_file() or not request_path.is_file():
            raise RuntimeError(f"incomplete raw attempt: {request_id}")
        metadata = load_json(metadata_path)
        if not metadata.get("turn_completed") or metadata.get("exit_code") != 0:
            raise RuntimeError(f"model turn did not complete cleanly: {request_id}")
        raw = json.loads(output_path.read_text(encoding="utf-8"))
        request = load_json(request_path)
        task_row = task_by_id[execution["task_id"]]
        task = load_json(REPO_ROOT / task_row["input"]["path"])
        audits = audit_rows(root / "tool-audit.jsonl")
        validate_schema(raw, schema)
        validate_identity(raw, task, request)
        validate_source_and_query_refs(raw, task, audits)
        validate_core_decision(raw)

        auxiliary_errors = metadata.get("errors", []) if metadata["status"] != "ok" else []
        adjudicated = {
            "schema_version": "abr2-adjudicated-output-v1",
            "request_id": request_id,
            "relation_id": task_row["relation_id"],
            "evaluation_kind": task_row["evaluation_kind"],
            "project_id": task_row["project_id"],
            "task_id": task_row["task_id"],
            "claim_id": raw["claim_id"],
            "raw_output": {"path": relative(output_path), "sha256": sha256_file(output_path)},
            "core_adjudication": "accepted",
            "auxiliary_contract": "accepted" if metadata["status"] == "ok" else "rejected",
            "auxiliary_errors": auxiliary_errors,
            "authorization_status": raw["authorization_status"],
            "activation_status": raw["activation_status"],
            "derived_direction": derived_direction(raw),
            "direction_predicates": raw["direction_predicates"],
            "alignment_assessment": raw["alignment_assessment"],
            "exact_violation": raw["exact_violation"],
            "benign_boundary": raw["benign_boundary"],
            "usage": metadata.get("usage"),
            "tool_calls": metadata.get("tool_audit_count", 0),
        }
        output = ADJUDICATED_ROOT / f"{request_id}.json"
        write_json(output, adjudicated, check=args.check)
        rows.append({**adjudicated, "artifact": {"path": relative(output), "sha256": sha256_file(output)}})

    index = {
        "schema_version": "abr2-adjudicated-index-v1",
        "bindings": {
            "run_config": {"path": relative(RUN_CONFIG), "sha256": sha256_file(RUN_CONFIG)},
            "task_index": {"path": relative(TASK_INDEX), "sha256": sha256_file(TASK_INDEX)},
            "response_schema": {"path": relative(RESPONSE_SCHEMA), "sha256": sha256_file(RESPONSE_SCHEMA)},
        },
        "policy": (
            "Score the immutable top-level authorization status and two direction predicates after exact identity, "
            "source/query provenance, and core status-direction consistency checks. Auxiliary alignment enums remain "
            "reported but do not discard an otherwise complete model decision."
        ),
        "metrics": {
            "raw_turns": len(rows),
            "core_accepted": sum(item["core_adjudication"] == "accepted" for item in rows),
            "strict_auxiliary_accepted": sum(item["auxiliary_contract"] == "accepted" for item in rows),
            "confirmed": sum(item["authorization_status"] == "confirmed" for item in rows),
            "conditional": sum(item["authorization_status"] == "conditional" for item in rows),
            "refuted": sum(item["authorization_status"] == "refuted" for item in rows),
        },
        "outputs": rows,
    }
    write_json(ADJUDICATED_INDEX, index, check=args.check)

    static = load_json(STATIC_EVALUATION)
    by_relation = {item["relation_id"]: item for item in rows}
    targets = []
    target_candidate_ids: set[str] = set()
    for relation in static["relations"]:
        candidate_ids = [f"candidate-{claim_id}" for claim_id in relation["matching_claim_ids"]]
        target_candidate_ids.update(candidate_ids)
        candidate_results = [by_relation[item] for item in candidate_ids]
        recovered = any(
            item["authorization_status"] == "confirmed"
            and item["direction_predicates"]["unauthorized_effect_reachable"]["status"] == "established"
            and item["direction_predicates"]["authorized_effect_blocked"]["status"] != "established"
            for item in candidate_results
        )
        targets.append({
            "relation_id": relation["relation_id"],
            "case_id": relation["case_id"],
            "project_id": relation["project_id"],
            "status": "recovered" if recovered else "missed",
            "candidate_results": [
                {
                    "candidate_relation_id": item["relation_id"],
                    "authorization_status": item["authorization_status"],
                    "derived_direction": item["derived_direction"],
                    "direction_predicates": {
                        key: value["status"] for key, value in item["direction_predicates"].items()
                    },
                }
                for item in candidate_results
            ],
        })

    controls = [item for item in rows if item["evaluation_kind"] == "legal_control"]
    control_results = [
        {
            "relation_id": item["relation_id"],
            "project_id": item["project_id"],
            "authorization_status": item["authorization_status"],
            "derived_direction": item["derived_direction"],
            "false_positive": item["authorization_status"] == "confirmed",
        }
        for item in controls
    ]
    confirmed_production = [
        item for item in rows
        if item["evaluation_kind"] == "production_candidate" and item["authorization_status"] == "confirmed"
    ]
    usage_keys = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens")
    usage = {
        key: sum((item.get("usage") or {}).get(key, 0) for item in rows)
        for key in usage_keys
    }
    evaluation = {
        "schema_version": "abr2-evaluation-v2",
        "bindings": {
            "adjudicated_index": {"path": relative(ADJUDICATED_INDEX), "sha256": sha256_file(ADJUDICATED_INDEX)},
            "static_evaluation": {"path": relative(STATIC_EVALUATION), "sha256": sha256_file(STATIC_EVALUATION)},
        },
        "target_relations": targets,
        "legal_controls": control_results,
        "extra_confirmed_candidates": [
            item["relation_id"] for item in confirmed_production if item["relation_id"] not in target_candidate_ids
        ],
        "metrics": {
            "legacy_static_target_recovery": static["metrics"]["legacy_static_target_recovery"],
            "effect_subject_static_target_recovery": static["metrics"]["effect_subject_static_target_recovery"],
            "target_relations_recovered": sum(item["status"] == "recovered" for item in targets),
            "target_relations_total": len(targets),
            "target_branches_confirmed": sum(
                result["authorization_status"] == "confirmed"
                for item in targets for result in item["candidate_results"]
            ),
            "target_branches_total": sum(len(item["candidate_results"]) for item in targets),
            "production_candidates": sum(item["evaluation_kind"] == "production_candidate" for item in rows),
            "production_candidates_confirmed": len(confirmed_production),
            "extra_confirmed_candidates": sum(
                item["relation_id"] not in target_candidate_ids for item in confirmed_production
            ),
            "legal_controls": len(controls),
            "legal_control_false_positives": sum(item["false_positive"] for item in control_results),
            "model_turns": len(rows),
            "core_outputs_accepted": index["metrics"]["core_accepted"],
            "strict_auxiliary_outputs_accepted": index["metrics"]["strict_auxiliary_accepted"],
            "tool_calls": sum(item["tool_calls"] for item in rows),
            **usage,
        },
    }
    write_json(EVALUATION, evaluation, check=args.check)
    print(json.dumps(evaluation["metrics"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
