#!/usr/bin/env python3
"""Frozen authorization-path-v1 interface and offline validators.

The interface describes one atomic authorization proposition.  It deliberately
does not contain protocol-family or DeFi-business category fields.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


INTERFACE_VERSION = "authorization-path-v1"
DIRECTIONS = ("escape", "blocked")
EVIDENCE_CEILINGS = (
    "source_confirmable",
    "requires_project_semantics",
    "requires_deployment",
    "insufficient_source",
)
PRINCIPAL_ROLES = (
    "caller",
    "effective_subject",
    "authority_holder",
    "affected_subject",
    "beneficiary",
    "callee",
    "intermediary",
    "owner",
    "administrator",
    "trusted_source",
    "delegate",
    "other",
)
CALL_KINDS = (
    "external_entry",
    "internal_call",
    "external_call",
    "call",
    "delegatecall",
    "staticcall",
    "create",
    "callback",
    "context_resolution",
    "state_effect",
)


class SchemaError(ValueError):
    pass


def _obj(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _arr(item: dict[str, Any], minimum: int = 0) -> dict[str, Any]:
    result: dict[str, Any] = {"type": "array", "items": item}
    if minimum:
        result["minItems"] = minimum
    return result


TEXT = {"type": "string", "minLength": 1}
STRINGS = _arr(TEXT)
SOURCE_REF = _obj({
    "file": TEXT,
    "start_line": {"type": "integer", "minimum": 1},
    "end_line": {"type": "integer", "minimum": 1},
    "quote": TEXT,
})
SOURCE_REFS = _arr(SOURCE_REF, 1)
ARGUMENT_BINDING = _obj({
    "parameter": TEXT,
    "bound_expression": TEXT,
    "meaning": TEXT,
})
GUARD = _obj({
    "expression": TEXT,
    "status": {"type": "string", "enum": ["present", "absent", "bypassed", "mismatched"]},
    "meaning": TEXT,
    "source_refs": _arr(SOURCE_REF),
})
ENTRYPOINT = _obj({
    "frame_id": TEXT,
    "path_id": TEXT,
    "file": TEXT,
    "contract": TEXT,
    "function": TEXT,
    "external_reachability": TEXT,
    "source_refs": SOURCE_REFS,
})
PRINCIPAL = _obj({
    "principal_id": TEXT,
    "role": {"type": "string", "enum": list(PRINCIPAL_ROLES)},
    "address_expression": TEXT,
    "binding": TEXT,
    "source_refs": _arr(SOURCE_REF),
})
PROTECTED_OBJECT = _obj({
    "object_id": TEXT,
    "object_kind": {"type": "string", "enum": ["asset", "state", "configuration", "authority", "workflow", "capability", "identity", "other"]},
    "description": TEXT,
    "owner_or_controller": TEXT,
    "source_refs": SOURCE_REFS,
})
EFFECT = _obj({
    "effect_id": TEXT,
    "operation": TEXT,
    "target": TEXT,
    "before": TEXT,
    "after": TEXT,
    "source_refs": SOURCE_REFS,
})
CALL_FRAME = _obj({
    "frame_id": TEXT,
    "order": {"type": "integer", "minimum": 1},
    "path_id": TEXT,
    "path_order": {"type": "integer", "minimum": 1},
    "trace_role": {"type": "string", "enum": ["expected_path", "observed_path", "shared_path", "context"]},
    "file": TEXT,
    "contract": TEXT,
    "function": TEXT,
    "call_kind": {"type": "string", "enum": list(CALL_KINDS)},
    "caller_expression": TEXT,
    "callee_expression": TEXT,
    "argument_bindings": _arr(ARGUMENT_BINDING),
    "guards": _arr(GUARD),
    "effects": STRINGS,
    "source_refs": SOURCE_REFS,
})
AUTHORIZATION_RELATION = _obj({
    "authorized_principals": STRINGS,
    "authority_basis": TEXT,
    "relation": TEXT,
    "enforced_at_frames": STRINGS,
    "evidence_kind": {"type": "string", "enum": ["source_fact", "explicit_policy", "inferred_policy", "external_fact", "missing"]},
    "source_refs": _arr(SOURCE_REF),
})
VIOLATION = _obj({
    "violation_kind": {"type": "string", "enum": [
        "missing_guard", "wrong_principal", "wrong_binding", "guard_not_enforced",
        "bypass_path", "unreachable_authorized_path", "context_corruption",
        "source_authentication_mismatch", "other",
    ]},
    "expected_relation": TEXT,
    "observed_relation": TEXT,
    "difference": TEXT,
})
PRECONDITION = _obj({
    "kind": {"type": "string", "enum": ["code", "state", "call_context", "temporal", "economic", "semantic", "deployment", "trust", "topology", "other"]},
    "statement": TEXT,
    "evidence_status": {"type": "string", "enum": ["source_confirmable", "missing_project_fact", "missing_deployment_fact", "unknown"]},
    "source_refs": _arr(SOURCE_REF),
})
CALL_CONTEXT = _obj({
    "transaction_boundary": {"type": "string", "enum": ["single_transaction", "multiple_transactions", "cross_chain", "deployment_initialization", "unknown"]},
    "msg_sender_evolution": _arr(TEXT, 1),
    "effective_subject_evolution": _arr(TEXT, 1),
    "value_and_data_flow": STRINGS,
})
BENIGN_BOUNDARY = _obj({
    "scenario": TEXT,
    "why_benign_or_nearest_safe_neighbor": TEXT,
    "distinguishing_conditions": _arr(TEXT, 1),
    "source_refs": _arr(SOURCE_REF),
})
CLAIM = _obj({
    "claim_id": TEXT,
    "direction": {"type": "string", "enum": list(DIRECTIONS)},
    "entrypoints": _arr(ENTRYPOINT, 1),
    "principals": _arr(PRINCIPAL, 1),
    "protected_object": PROTECTED_OBJECT,
    "effect": EFFECT,
    "call_trace": _arr(CALL_FRAME, 1),
    "expected_authorization": AUTHORIZATION_RELATION,
    "observed_authorization": AUTHORIZATION_RELATION,
    "violation": VIOLATION,
    "preconditions": _arr(PRECONDITION),
    "call_context": CALL_CONTEXT,
    "benign_boundary": BENIGN_BOUNDARY,
    "evidence_ceiling": {"type": "string", "enum": list(EVIDENCE_CEILINGS)},
    "source_refs": SOURCE_REFS,
    "assumptions": STRINGS,
    "uncertainties": STRINGS,
    "missing_evidence": STRINGS,
})
REVIEWED_SOURCE = _obj({
    "file": TEXT,
    "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
    "scope_role": TEXT,
})
UNRESOLVED_BOUNDARY = _obj({
    "boundary_id": TEXT,
    "question": TEXT,
    "needed_evidence": TEXT,
    "source_refs": _arr(SOURCE_REF),
})


AUTHORIZATION_PATH_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "authorization-path-v1",
    "title": "Authorization path source-only recovery",
    **_obj({
        "interface_version": {"type": "string", "const": INTERFACE_VERSION},
        "status": {"type": "string", "enum": ["completed", "insufficient_input", "refused"]},
        "reviewed_sources": _arr(REVIEWED_SOURCE, 1),
        "claims": _arr(CLAIM),
        "unresolved_boundaries": _arr(UNRESOLVED_BOUNDARY),
        "coverage_summary": TEXT,
    }),
}


def _validate_json(value: Any, schema: dict[str, Any], path: str = "$") -> None:
    if "const" in schema and value != schema["const"]:
        raise SchemaError(f"{path}: expected constant {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        raise SchemaError(f"{path}: value outside enum")
    kind = schema.get("type")
    if kind == "object":
        if not isinstance(value, dict):
            raise SchemaError(f"{path}: expected object")
        properties = schema.get("properties", {})
        missing = sorted(set(schema.get("required", [])) - set(value))
        extra = sorted(set(value) - set(properties)) if schema.get("additionalProperties") is False else []
        if missing or extra:
            raise SchemaError(f"{path}: missing={missing}, extra={extra}")
        for key, child in value.items():
            _validate_json(child, properties[key], f"{path}.{key}")
    elif kind == "array":
        if not isinstance(value, list) or len(value) < schema.get("minItems", 0):
            raise SchemaError(f"{path}: invalid array length")
        for index, child in enumerate(value):
            _validate_json(child, schema["items"], f"{path}[{index}]")
    elif kind == "string":
        if not isinstance(value, str) or len(value.strip()) < schema.get("minLength", 0):
            raise SchemaError(f"{path}: expected nonempty string")
    elif kind == "integer":
        if not isinstance(value, int) or isinstance(value, bool) or value < schema.get("minimum", value):
            raise SchemaError(f"{path}: invalid integer")


def _all_refs(value: Any):
    if isinstance(value, dict):
        if set(value) == {"file", "start_line", "end_line", "quote"}:
            yield value
        for child in value.values():
            yield from _all_refs(child)
    elif isinstance(value, list):
        for child in value:
            yield from _all_refs(child)


def validate_document(value: Any, source_texts: dict[str, str] | None = None) -> None:
    """Validate schema, graph references, frame order, and exact source quotes."""
    _validate_json(value, AUTHORIZATION_PATH_SCHEMA)
    claim_ids: set[str] = set()
    for claim in value["claims"]:
        claim_id = claim["claim_id"]
        if claim_id in claim_ids:
            raise SchemaError(f"duplicate claim_id: {claim_id}")
        claim_ids.add(claim_id)
        principals = {item["principal_id"] for item in claim["principals"]}
        if len(principals) != len(claim["principals"]):
            raise SchemaError(f"{claim_id}: duplicate principal_id")
        frames = {item["frame_id"] for item in claim["call_trace"]}
        if len(frames) != len(claim["call_trace"]):
            raise SchemaError(f"{claim_id}: duplicate frame_id")
        orders = [item["order"] for item in claim["call_trace"]]
        if len(orders) != len(set(orders)) or orders != sorted(orders):
            raise SchemaError(f"{claim_id}: call frames must have unique increasing order values")
        by_path: dict[str, list[int]] = {}
        for frame in claim["call_trace"]:
            by_path.setdefault(frame["path_id"], []).append(frame["path_order"])
        if any(path_orders != list(range(1, len(path_orders) + 1)) for path_orders in by_path.values()):
            raise SchemaError(f"{claim_id}: each path must have consecutive path_order values")
        if any(item["frame_id"] not in frames for item in claim["entrypoints"]):
            raise SchemaError(f"{claim_id}: entrypoint references an unknown frame")
        effect_id = claim["effect"]["effect_id"]
        if any(effect_id not in frame["effects"] for frame in claim["call_trace"]):
            raise SchemaError(f"{claim_id}: every call frame must bind the atomic effect")
        for relation_name in ("expected_authorization", "observed_authorization"):
            relation = claim[relation_name]
            if any(item not in principals for item in relation["authorized_principals"]):
                raise SchemaError(f"{claim_id}: {relation_name} references unknown principal")
            if any(item not in frames for item in relation["enforced_at_frames"]):
                raise SchemaError(f"{claim_id}: {relation_name} references unknown frame")
    if source_texts is not None:
        for ref in _all_refs(value):
            source = source_texts.get(ref["file"])
            if source is None:
                raise SchemaError(f"unknown source file in ref: {ref['file']}")
            lines = source.splitlines()
            start, end = ref["start_line"], ref["end_line"]
            if end < start or end > len(lines):
                raise SchemaError(f"invalid source range: {ref['file']}:{start}-{end}")
            actual = "\n".join(lines[start - 1:end])
            if actual != ref["quote"]:
                raise SchemaError(f"source quote mismatch: {ref['file']}:{start}-{end}")


def write_schema(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(AUTHORIZATION_PATH_SCHEMA, ensure_ascii=False, indent=2) + "\n").encode()
    if path.exists() and path.read_bytes() != data:
        raise SchemaError(f"frozen schema differs: {path}")
    path.write_bytes(data)


if __name__ == "__main__":
    destination = Path(__file__).resolve().parents[1] / "evaluation" / "frozen" / "authorization-path-v1.schema.json"
    write_schema(destination)
    print(destination)
