#!/usr/bin/env python3
"""Adjudicate immutable ABR-3 outputs and evaluate family/record/control units."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from typing import Any

from common59 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json


EXP55_TOOLS = REPO_ROOT / "experiments/55-binding-replacement-taint-gate/tools"
sys.path.insert(0, str(EXP55_TOOLS))
from common55 import normalize, validate_schema  # noqa: E402


TASK_INDEX = EXP_DIR / "results/task-index-v1.json"
RUN_CONFIG = EXP_DIR / "config/run-ABR3-GATE-v1.json"
RESPONSE_SCHEMA = EXP_DIR / "schema/model-ambient-origin-output-v1.schema.json"
STATIC_EVALUATION = EXP_DIR / "evaluation/static-evaluation-v1.json"
ORACLE = EXP_DIR / "evaluation/static-oracle-spec-v1.json"
RAW_ROOT = EXP_DIR / "results/raw/ABR3-GATE-v1"
REQUEST_ROOT = EXP_DIR / "requests/ABR3-GATE-v1"
ADJUDICATED_ROOT = EXP_DIR / "results/adjudicated-v1"
ADJUDICATED_INDEX = ADJUDICATED_ROOT / "index.json"
EVALUATION = EXP_DIR / "evaluation/evaluation-v1.json"
SOURCE_REF_RE = re.compile(r"(S[0-9]+):L([0-9]+)(?:-L([0-9]+))?")
QUERY_RE = re.compile(r"\bQ[0-9]+\b")


def audit_rows(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def evidence_texts(raw: dict[str, Any]) -> list[str]:
    values = [*raw["evidence_used"], *raw["query_log"]]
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
            start, end = int(raw_start), int(raw_end or raw_start)
            if source_id not in limits or start < 1 or end < start or end > limits[source_id]:
                raise RuntimeError(f"invalid source reference: {match.group(0)}")
        for query_id in QUERY_RE.findall(text):
            if query_id not in known_queries or known_queries[query_id]["is_error"]:
                raise RuntimeError(f"invalid query reference: {query_id}")


def validate_identity(raw: dict[str, Any], task: dict[str, Any], request: dict[str, Any]) -> None:
    if raw["claim_id"] != request["claim_id"] or raw["claim_id"] != task["claim_id"]:
        raise RuntimeError("claim identity mismatch")
    alignment = task["role_alignment"]
    identity = raw["alignment_identity"]
    for field in (
        "alignment_id", "checked_role_ref", "authority_role_refs", "affected_subject_refs",
        "executor_role_refs", "beneficiary_role_refs",
    ):
        if identity[field] != alignment[field]:
            raise RuntimeError(f"alignment identity changed: {field}")
    if identity["task_consistency"] != "exact":
        raise RuntimeError("model substituted another relationship")
    expected = {item["role_id"]: item for item in alignment["roles"]}
    resolved = {item["role_ref"]: item for item in raw["resolved_roles"]}
    if set(expected) != set(resolved) or len(resolved) != len(raw["resolved_roles"]):
        raise RuntimeError("resolved roles do not exactly cover input roles")
    for role_id, item in resolved.items():
        if normalize(item["expression"]) != normalize(expected[role_id]["expression"]):
            raise RuntimeError(f"role expression changed: {role_id}")


def derived_direction(raw: dict[str, Any]) -> str:
    escape = raw["direction_predicates"]["unauthorized_effect_reachable"]["status"] == "established"
    blocked = raw["direction_predicates"]["authorized_effect_blocked"]["status"] == "established"
    if escape and blocked:
        return "mixed"
    if escape:
        return "escape"
    if blocked:
        return "blocked"
    return "none" if raw["authorization_status"] == "refuted" else "unknown"


def validate_core_decision(raw: dict[str, Any]) -> None:
    established = sum(
        item["status"] == "established" for item in raw["direction_predicates"].values()
    )
    status = raw["authorization_status"]
    if status == "confirmed":
        if not established:
            raise RuntimeError("confirmed decision has no established direction")
        if raw["effect_reachability"] not in {"confirmed", "conditional"}:
            raise RuntimeError("confirmed decision lacks effect reachability")
        if raw["activation_status"] == "not_applicable":
            raise RuntimeError("confirmed decision is marked not_applicable")
    elif established:
        raise RuntimeError(f"{status} decision asserts an established direction")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    task_index = load_json(TASK_INDEX)
    task_by_id = {item["task_id"]: item for item in task_index["tasks"]}
    config = load_json(RUN_CONFIG)
    schema = load_json(RESPONSE_SCHEMA)
    rows = []
    for execution in config["execution_order"]:
        request_id = execution["pipeline_id"] + "-taint"
        root = RAW_ROOT / request_id
        metadata_path = root / "metadata.json"
        output_path = root / "output.txt"
        request_path = REQUEST_ROOT / f"{request_id}.json"
        if not metadata_path.is_file() or not output_path.is_file() or not request_path.is_file():
            raise RuntimeError(f"incomplete raw attempt: {request_id}")
        metadata = load_json(metadata_path)
        if not metadata.get("turn_completed") or metadata.get("exit_code") != 0 or metadata["status"] != "ok":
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
        adjudicated = {
            "schema_version": "abr3-adjudicated-output-v1",
            "request_id": request_id,
            "relation_id": task_row["relation_id"],
            "evaluation_kind": task_row["evaluation_kind"],
            "project_id": task_row["project_id"],
            "task_id": task_row["task_id"],
            "claim_id": raw["claim_id"],
            "raw_output": {"path": relative(output_path), "sha256": sha256_file(output_path)},
            "core_adjudication": "accepted",
            "authorization_status": raw["authorization_status"],
            "activation_status": raw["activation_status"],
            "subject_relation": raw["subject_relation"],
            "delegation_status": raw["delegation_status"],
            "effect_reachability": raw["effect_reachability"],
            "derived_direction": derived_direction(raw),
            "direction_predicates": raw["direction_predicates"],
            "exact_violation": raw["exact_violation"],
            "benign_boundary": raw["benign_boundary"],
            "feasibility_conditions": raw["feasibility_conditions"],
            "remaining_gaps": raw["remaining_gaps"],
            "usage": metadata.get("usage"),
            "tool_calls": metadata.get("tool_audit_count", 0),
        }
        output = ADJUDICATED_ROOT / f"{request_id}.json"
        write_json(output, adjudicated, check=args.check)
        rows.append({**adjudicated, "artifact": {"path": relative(output), "sha256": sha256_file(output)}})

    index = {
        "schema_version": "abr3-adjudicated-index-v1",
        "bindings": {
            "run_config": {"path": relative(RUN_CONFIG), "sha256": sha256_file(RUN_CONFIG)},
            "task_index": {"path": relative(TASK_INDEX), "sha256": sha256_file(TASK_INDEX)},
            "response_schema": {"path": relative(RESPONSE_SCHEMA), "sha256": sha256_file(RESPONSE_SCHEMA)},
        },
        "policy": (
            "Accept only exact claim/alignment/role identity, valid source/query provenance, a required "
            "principal-binding audit, and top-level status/direction/effect consistency. The v1 interface "
            "has no ambiguous policy-witness or capability-alignment hard coupling."
        ),
        "metrics": {
            "raw_turns": len(rows),
            "core_accepted": sum(item["core_adjudication"] == "accepted" for item in rows),
            "confirmed": sum(item["authorization_status"] == "confirmed" for item in rows),
            "conditional": sum(item["authorization_status"] == "conditional" for item in rows),
            "refuted": sum(item["authorization_status"] == "refuted" for item in rows),
            "unresolved": sum(item["authorization_status"] == "unresolved" for item in rows),
        },
        "outputs": rows,
    }
    write_json(ADJUDICATED_INDEX, index, check=args.check)

    static = load_json(STATIC_EVALUATION)
    oracle = load_json(ORACLE)
    by_relation = {item["relation_id"]: item for item in rows}
    target_relations = []
    target_relation_ids: set[str] = set()
    recovered_records = 0
    for family in oracle["semantic_families"]:
        relation_ids = [f"candidate-{claim_id}" for claim_id in family["matching_claim_ids"]]
        target_relation_ids.update(relation_ids)
        candidate_results = [by_relation[item] for item in relation_ids]
        recovered = any(
            item["authorization_status"] == "confirmed"
            and item["direction_predicates"]["unauthorized_effect_reachable"]["status"] == "established"
            and item["direction_predicates"]["authorized_effect_blocked"]["status"] != "established"
            for item in candidate_results
        )
        if recovered:
            recovered_records += len(family["registered_gt_records"])
        target_relations.append({
            "family_id": family["family_id"],
            "status": "recovered" if recovered else "missed",
            "registered_gt_records": family["registered_gt_records"],
            "candidate_results": [
                {
                    "relation_id": item["relation_id"],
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
            "authorization_status": item["authorization_status"],
            "derived_direction": item["derived_direction"],
            "false_positive": item["authorization_status"] == "confirmed",
        }
        for item in controls
    ]
    production = [item for item in rows if item["evaluation_kind"] == "production_candidate"]
    confirmed_production = [item for item in production if item["authorization_status"] == "confirmed"]
    extra_confirmed = [item for item in confirmed_production if item["relation_id"] not in target_relation_ids]
    usage_keys = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens")
    usage = {key: sum((item.get("usage") or {}).get(key, 0) for item in rows) for key in usage_keys}
    evaluation = {
        "schema_version": "abr3-evaluation-v1",
        "bindings": {
            "adjudicated_index": {"path": relative(ADJUDICATED_INDEX), "sha256": sha256_file(ADJUDICATED_INDEX)},
            "static_evaluation": {"path": relative(STATIC_EVALUATION), "sha256": sha256_file(STATIC_EVALUATION)},
            "oracle": {"path": relative(ORACLE), "sha256": sha256_file(ORACLE)},
        },
        "target_semantic_families": target_relations,
        "legal_controls": control_results,
        "extra_confirmed_candidates": [
            {
                "relation_id": item["relation_id"],
                "authorization_status": item["authorization_status"],
                "derived_direction": item["derived_direction"],
                "disposition": "requires_independent_review_not_scored_as_fp",
            }
            for item in extra_confirmed
        ],
        "non_target_candidate_results": [
            {
                "relation_id": item["relation_id"],
                "authorization_status": item["authorization_status"],
                "derived_direction": item["derived_direction"],
            }
            for item in production if item["relation_id"] not in target_relation_ids
        ],
        "metrics": {
            "static_semantic_families_recovered": static["metrics"]["semantic_families_recovered"],
            "target_semantic_families_recovered": sum(item["status"] == "recovered" for item in target_relations),
            "target_semantic_families_total": len(target_relations),
            "registered_gt_records_recovered": recovered_records,
            "registered_gt_records_total": sum(
                len(item["registered_gt_records"]) for item in oracle["semantic_families"]
            ),
            "production_candidates": len(production),
            "production_candidates_confirmed": len(confirmed_production),
            "extra_confirmed_candidates": len(extra_confirmed),
            "legal_controls": len(controls),
            "legal_control_false_positives": sum(item["false_positive"] for item in control_results),
            "model_turns": len(rows),
            "core_outputs_accepted": index["metrics"]["core_accepted"],
            "tool_calls": sum(item["tool_calls"] for item in rows),
            **usage,
        },
    }
    write_json(EVALUATION, evaluation, check=args.check)
    print(json.dumps(evaluation["metrics"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
