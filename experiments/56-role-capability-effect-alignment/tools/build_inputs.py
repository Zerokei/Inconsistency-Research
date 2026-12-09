#!/usr/bin/env python3
"""Build and audit the ten isolated Role-Capability-Effect tasks."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Iterable

from common56 import (
    EXP_DIR,
    REPO_ROOT,
    binding,
    canonical_bytes,
    load_json,
    sha256_bytes,
    stable_id,
    validate_pipeline_definition,
    validate_schema,
    write_json,
)


PACKETS = EXP_DIR / "config/role-packet-spec-v1.json"
ORACLE_SPEC = EXP_DIR / "evaluation/oracle-spec-v1.json"
TASK_SCHEMA = EXP_DIR / "schema/role-capability-effect-task-v1.schema.json"
BASE_INDEX = REPO_ROOT / "experiments/55-binding-replacement-taint-gate/results/task-index-v1.json"
TASK_ROOT = EXP_DIR / "inputs/tasks-v1"
TASK_INDEX = EXP_DIR / "results/task-index-v1.json"
ORACLE = EXP_DIR / "evaluation/oracle-v1.json"
RA0 = EXP_DIR / "evaluation/ra0-v1.json"


SOURCE_REF_RE = re.compile(r"^(S[0-9]+):L([0-9]+)(?:-L([0-9]+))?$")
FORBIDDEN_INPUT_MARKERS = (
    "lens-m8",
    "traitforge-m17",
    "traitforge-h6",
    "malt-m5",
    "olas-h2",
    '"arm"',
    '"expected_direction"',
    '"expected_authorization_status"',
    '"expected_activation_status"',
    "legal-owner-transfer",
    "legal-owner-approval",
    "legal-owner-setter",
    "legal-self-bond",
    "legal-bridge-sender",
)

DECISION_OBLIGATIONS = [
    "Resolve each supplied role without replacing the selected relationship with another path.",
    "Verify the target path from entry through guards and bindings to the full protected effect.",
    "Determine whether checked, authority, affected, executor and beneficiary roles are equal, separable or conditional at runtime.",
    "Verify every capability grantor, grantee, action, object and scope, including delegation limits.",
    "Verify source provenance independently from local relayer identity whenever the effect relies on remote facts.",
    "Map every policy witness to the same protected object, capability or workflow before using it as policy evidence.",
    "Execute the supplied counterfactual and test the strongest benign hypothesis.",
    "Decide authorization status independently from deployment or activation status.",
]


def artifact(path: Path) -> dict[str, Any]:
    value = binding(path)
    value["bytes"] = path.stat().st_size
    return value


def all_source_refs(value: Any) -> Iterable[str]:
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "source_refs":
                yield from child
            else:
                yield from all_source_refs(child)
    elif isinstance(value, list):
        for child in value:
            yield from all_source_refs(child)


def validate_source_refs(alignment: dict[str, Any], project: dict[str, Any]) -> int:
    limits = {item["id"]: item["line_count"] for item in project["sources"]}
    count = 0
    for ref in all_source_refs(alignment):
        match = SOURCE_REF_RE.fullmatch(ref)
        if not match:
            raise RuntimeError(f"invalid source reference: {ref}")
        source_id, raw_start, raw_end = match.groups()
        start = int(raw_start)
        end = int(raw_end or raw_start)
        if source_id not in limits or start < 1 or end < start or end > limits[source_id]:
            raise RuntimeError(f"out-of-range source reference: {ref}")
        count += 1
    if count == 0:
        raise RuntimeError("alignment has no source references")
    return count


def validate_alignment(alignment: dict[str, Any], base_task: dict[str, Any], project: dict[str, Any]) -> dict[str, int]:
    role_ids = [item["role_id"] for item in alignment["roles"]]
    if len(role_ids) != len(set(role_ids)):
        raise RuntimeError("duplicate role ids")
    known_roles = set(role_ids)
    required_refs = [alignment["checked_role_ref"]]
    for key in ("authority_role_refs", "affected_subject_refs", "executor_role_refs", "beneficiary_role_refs"):
        required_refs.extend(alignment[key])
    unknown = sorted(set(required_refs) - known_roles)
    if unknown:
        raise RuntimeError(f"unknown top-level role refs: {unknown}")

    capability_ids: set[str] = set()
    for capability in alignment["capabilities"]:
        if capability["capability_id"] in capability_ids:
            raise RuntimeError("duplicate capability id")
        capability_ids.add(capability["capability_id"])
        for ref in (capability["grantor_ref"], capability["grantee_ref"]):
            if ref is not None and ref not in known_roles:
                raise RuntimeError(f"capability references unknown role: {ref}")

    effect_refs = set(alignment["protected_effect"]["effect_refs"])
    base_effects = set(base_task["claim_snapshot"]["effect_catalog_refs"])
    if not base_effects.issubset(effect_refs):
        raise RuntimeError(f"protected effect omits base Claim effects: {sorted(base_effects - effect_refs)}")

    constraint_ids: set[str] = set()
    for constraint in alignment["constraints"]:
        if constraint["constraint_id"] in constraint_ids:
            raise RuntimeError("duplicate constraint id")
        constraint_ids.add(constraint["constraint_id"])
        for ref in (constraint["left_ref"], constraint["right_ref"]):
            if ref.startswith("role-") and ref not in known_roles:
                raise RuntimeError(f"constraint references unknown role: {ref}")
            if ref.startswith("effect-") and ref not in effect_refs:
                raise RuntimeError(f"constraint references unprotected effect: {ref}")

    witness_ids = [item["witness_id"] for item in alignment["policy_witnesses"]]
    if len(witness_ids) != len(set(witness_ids)):
        raise RuntimeError("duplicate policy witness ids")

    return {
        "role_count": len(role_ids),
        "capability_count": len(capability_ids),
        "constraint_count": len(constraint_ids),
        "source_ref_count": validate_source_refs(alignment, project),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    packet_spec = load_json(PACKETS)
    oracle_spec = load_json(ORACLE_SPEC)
    schema = load_json(TASK_SCHEMA)
    base_index = load_json(BASE_INDEX)
    base_rows = {item["relation_id"]: item for item in base_index["tasks"]}
    if len(packet_spec["packets"]) != 10 or len(base_rows) != 10:
        raise RuntimeError("RCE gate requires exactly ten base relations and packets")
    relation_ids = [item["base_relation_id"] for item in packet_spec["packets"]]
    if len(relation_ids) != len(set(relation_ids)) or set(relation_ids) != set(base_rows):
        raise RuntimeError("role packets do not match the ten base relations")

    task_rows: list[dict[str, Any]] = []
    audit_rows: list[dict[str, Any]] = []
    for order, packet in enumerate(packet_spec["packets"], start=1):
        relation_id = packet["base_relation_id"]
        base_row = base_rows[relation_id]
        base_path = REPO_ROOT / base_row["input"]["path"]
        base_task = load_json(base_path)
        claim = base_task["claim_snapshot"]
        validate_pipeline_definition(claim, "authorization_risk_claim")

        alignment = dict(packet["alignment"])
        alignment["alignment_id"] = stable_id("alignment", claim["claim_id"], packet["alignment"])
        alignment["decision_obligations"] = DECISION_OBLIGATIONS
        counts = validate_alignment(alignment, base_task, base_row["project"])
        task_id = stable_id("role-task", claim["claim_id"], alignment)
        task = {
            "schema_version": "role-capability-effect-task-v1",
            "task_id": task_id,
            "claim_id": claim["claim_id"],
            "project_id": base_row["project_id"],
            "claim_snapshot": claim,
            "role_alignment": alignment,
            "project": base_row["project"],
        }
        validate_schema(task, schema)
        task_text = canonical_bytes(task).decode().lower()
        leaked = [marker for marker in FORBIDDEN_INPUT_MARKERS if marker in task_text]
        if leaked:
            raise RuntimeError(f"evaluation label leaked into {relation_id}: {leaked}")
        task_path = TASK_ROOT / f"{task_id}.json"
        write_json(task_path, task, check=args.check)
        task_rows.append(
            {
                "order": order,
                "relation_id": relation_id,
                "packet_id": packet["packet_id"],
                "task_id": task_id,
                "claim_id": claim["claim_id"],
                "alignment_id": alignment["alignment_id"],
                "project_id": base_row["project_id"],
                "input": artifact(task_path),
                "project": base_row["project"],
                "base_task": base_row["input"],
            }
        )
        audit_rows.append({"relation_id": relation_id, "task_id": task_id, "status": "pass", **counts})

    task_index = {
        "schema_version": "role-capability-effect-task-index-v1",
        "stage_id": "RCE-GATE",
        "model_calls": 0,
        "source_task_index": binding(BASE_INDEX),
        "role_packet_spec": binding(PACKETS),
        "tasks": task_rows,
    }
    write_json(TASK_INDEX, task_index, check=args.check)

    generated_oracle_rows = []
    oracle_by_relation = {item["relation_id"]: item for item in oracle_spec["relations"]}
    if set(oracle_by_relation) != set(base_rows):
        raise RuntimeError("Oracle relations differ from task relations")
    for task_row in task_rows:
        oracle_row = oracle_by_relation[task_row["relation_id"]]
        generated_oracle_rows.append(
            {
                **oracle_row,
                "claim_id": task_row["claim_id"],
                "task_id": task_row["task_id"],
                "alignment_id": task_row["alignment_id"],
                "project_id": task_row["project_id"],
            }
        )
    oracle = {
        "schema_version": "role-capability-effect-oracle-v1",
        "stage_id": "RCE-GATE",
        "status": oracle_spec["status"],
        "development_exposure": oracle_spec["development_exposure"],
        "claim_boundary": oracle_spec["claim_boundary"],
        "relations": generated_oracle_rows,
        "acceptance": oracle_spec["acceptance"],
        "bindings": {
            "oracle_spec": binding(ORACLE_SPEC),
            "role_packet_spec": binding(PACKETS),
            "task_schema": binding(TASK_SCHEMA),
            "source_task_index": binding(BASE_INDEX),
            "task_index": binding(TASK_INDEX),
        },
    }
    write_json(ORACLE, oracle, check=args.check)

    ra0 = {
        "schema_version": "role-capability-effect-ra0-v1",
        "stage_id": "RCE-GATE",
        "status": "pass",
        "task_index": binding(TASK_INDEX),
        "oracle": binding(ORACLE),
        "packets": audit_rows,
        "metrics": {
            "packets_complete": len(audit_rows),
            "packets_total": 10,
            "source_refs_valid": len(audit_rows),
            "base_effects_preserved": len(audit_rows),
            "label_leaks": 0,
            "model_calls": 0,
            "total_source_refs": sum(item["source_ref_count"] for item in audit_rows),
        },
    }
    write_json(RA0, ra0, check=args.check)
    print(json.dumps({"status": "pass", **ra0["metrics"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
