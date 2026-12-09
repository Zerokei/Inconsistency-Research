#!/usr/bin/env python3
"""Compact model wire format and deterministic authorization-path-v1 expansion."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
from typing import Any


HERE = Path(__file__).resolve().parents[1]


def _canonical_module():
    spec = importlib.util.spec_from_file_location("ac14_wire_canonical", HERE / "tools" / "schema.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("canonical schema module unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules["ac14_wire_canonical"] = module
    spec.loader.exec_module(module)
    return module


canonical = _canonical_module()


class WireError(ValueError):
    pass


def _obj(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def _arr(item: dict[str, Any], minimum: int = 0) -> dict[str, Any]:
    value: dict[str, Any] = {"type": "array", "items": item}
    if minimum:
        value["minItems"] = minimum
    return value


TEXT = {"type": "string", "minLength": 1}
STRINGS = _arr(TEXT)
REF_IDS = STRINGS
REF_IDS_REQUIRED = _arr(TEXT, 1)
EVIDENCE = _obj({
    "evidence_id": TEXT,
    "file": TEXT,
    "start_line": {"type": "integer", "minimum": 1},
    "end_line": {"type": "integer", "minimum": 1},
})
ARGUMENT = _obj({"parameter": TEXT, "bound_expression": TEXT, "meaning": TEXT})
GUARD = _obj({
    "expression": TEXT,
    "status": {"type": "string", "enum": ["present", "absent", "bypassed", "mismatched"]},
    "meaning": TEXT,
    "source_ref_ids": REF_IDS,
})
PRINCIPAL = _obj({
    "principal_id": TEXT,
    "role": {"type": "string", "enum": list(canonical.PRINCIPAL_ROLES)},
    "address_expression": TEXT,
    "binding": TEXT,
    "source_ref_ids": REF_IDS,
})
PROTECTED_OBJECT = _obj({
    "object_id": TEXT,
    "object_kind": {"type": "string", "enum": ["asset", "state", "configuration", "authority", "workflow", "capability", "identity", "other"]},
    "description": TEXT,
    "owner_or_controller": TEXT,
    "source_ref_ids": REF_IDS_REQUIRED,
})
EFFECT = _obj({
    "effect_id": TEXT,
    "operation": TEXT,
    "target": TEXT,
    "before": TEXT,
    "after": TEXT,
    "source_ref_ids": REF_IDS_REQUIRED,
})
FRAME = _obj({
    "frame_id": TEXT,
    "order": {"type": "integer", "minimum": 1},
    "path_id": TEXT,
    "path_order": {"type": "integer", "minimum": 1},
    "trace_role": {"type": "string", "enum": ["expected_path", "observed_path", "shared_path", "context"]},
    "contract": TEXT,
    "function": TEXT,
    "call_kind": {"type": "string", "enum": list(canonical.CALL_KINDS)},
    "caller_expression": TEXT,
    "callee_expression": TEXT,
    "argument_bindings": _arr(ARGUMENT),
    "guards": _arr(GUARD),
    "source_ref_ids": REF_IDS_REQUIRED,
})
RELATION = _obj({
    "authorized_principal_ids": STRINGS,
    "authority_basis": TEXT,
    "relation": TEXT,
    "enforced_at_frames": STRINGS,
    "evidence_kind": {"type": "string", "enum": ["source_fact", "explicit_policy", "inferred_policy", "external_fact", "missing"]},
    "source_ref_ids": REF_IDS,
})
PRECONDITION = _obj({
    "kind": {"type": "string", "enum": ["code", "state", "call_context", "temporal", "economic", "semantic", "deployment", "trust", "topology", "other"]},
    "statement": TEXT,
    "evidence_status": {"type": "string", "enum": ["source_confirmable", "missing_project_fact", "missing_deployment_fact", "unknown"]},
    "source_ref_ids": REF_IDS,
})
CALL_CONTEXT = _obj({
    "transaction_boundary": {"type": "string", "enum": ["single_transaction", "multiple_transactions", "cross_chain", "deployment_initialization", "unknown"]},
    "msg_sender_evolution": _arr(TEXT, 1),
    "effective_subject_evolution": _arr(TEXT, 1),
    "value_and_data_flow": STRINGS,
})
BENIGN = _obj({
    "scenario": TEXT,
    "why_benign_or_nearest_safe_neighbor": TEXT,
    "distinguishing_conditions": _arr(TEXT, 1),
    "source_ref_ids": REF_IDS,
})
CLAIM = _obj({
    "claim_id": TEXT,
    "direction": {"type": "string", "enum": list(canonical.DIRECTIONS)},
    "entry_frame_ids": _arr(TEXT, 1),
    "principals": _arr(PRINCIPAL, 1),
    "protected_object": PROTECTED_OBJECT,
    "effect": EFFECT,
    "call_trace": _arr(FRAME, 1),
    "expected_authorization": RELATION,
    "observed_authorization": RELATION,
    "violation_kind": {"type": "string", "enum": [
        "missing_guard", "wrong_principal", "wrong_binding", "guard_not_enforced",
        "bypass_path", "unreachable_authorized_path", "context_corruption",
        "source_authentication_mismatch", "other",
    ]},
    "violation_difference": TEXT,
    "preconditions": _arr(PRECONDITION),
    "call_context": CALL_CONTEXT,
    "benign_boundary": BENIGN,
    "evidence_ceiling": {"type": "string", "enum": list(canonical.EVIDENCE_CEILINGS)},
    "source_ref_ids": REF_IDS_REQUIRED,
    "assumptions": STRINGS,
    "uncertainties": STRINGS,
    "missing_evidence": STRINGS,
})
UNRESOLVED = _obj({
    "boundary_id": TEXT,
    "question": TEXT,
    "needed_evidence": TEXT,
    "source_ref_ids": REF_IDS,
})
WIRE_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "authorization-path-recovery-wire-v3",
    **_obj({
        "wire_version": {"type": "string", "const": "authorization-path-recovery-wire-v3"},
        "status": {"type": "string", "enum": ["completed", "insufficient_input", "refused"]},
        "evidence_catalog": _arr(EVIDENCE, 1),
        "claims": _arr(CLAIM),
        "unresolved_boundaries": _arr(UNRESOLVED),
        "coverage_summary": TEXT,
    }),
}


def _json_validate(value: Any, schema: dict[str, Any], path: str = "$") -> None:
    if "const" in schema and value != schema["const"]:
        raise WireError(f"{path}: wrong constant")
    if "enum" in schema and value not in schema["enum"]:
        raise WireError(f"{path}: value outside enum")
    kind = schema.get("type")
    if kind == "object":
        if not isinstance(value, dict):
            raise WireError(f"{path}: expected object")
        properties = schema.get("properties", {})
        missing = set(schema.get("required", [])) - set(value)
        extra = set(value) - set(properties) if schema.get("additionalProperties") is False else set()
        if missing or extra:
            raise WireError(f"{path}: missing={sorted(missing)}, extra={sorted(extra)}")
        for key, child in value.items():
            _json_validate(child, properties[key], f"{path}.{key}")
    elif kind == "array":
        if not isinstance(value, list) or len(value) < schema.get("minItems", 0):
            raise WireError(f"{path}: invalid array")
        for index, child in enumerate(value):
            _json_validate(child, schema["items"], f"{path}[{index}]")
    elif kind == "string":
        if not isinstance(value, str) or len(value.strip()) < schema.get("minLength", 0):
            raise WireError(f"{path}: expected nonempty string")
    elif kind == "integer":
        if not isinstance(value, int) or isinstance(value, bool) or value < schema.get("minimum", value):
            raise WireError(f"{path}: invalid integer")


def _source_id_lists(value: Any):
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "source_ref_ids":
                yield child
            else:
                yield from _source_id_lists(child)
    elif isinstance(value, list):
        for child in value:
            yield from _source_id_lists(child)


def validate_wire(value: Any, source_texts: dict[str, str]) -> dict[str, dict[str, Any]]:
    _json_validate(value, WIRE_SCHEMA)
    catalog: dict[str, dict[str, Any]] = {}
    ranges = set()
    for item in value["evidence_catalog"]:
        identity = item["evidence_id"]
        if identity in catalog:
            raise WireError(f"duplicate evidence_id: {identity}")
        source = source_texts.get(item["file"])
        start, end = item["start_line"], item["end_line"]
        if source is None or end < start or end > len(source.splitlines()):
            raise WireError(f"invalid source range: {identity}")
        range_key = (item["file"], start, end)
        if range_key in ranges:
            raise WireError(f"duplicate source range instead of reused evidence ID: {range_key}")
        ranges.add(range_key)
        catalog[identity] = item
    for ids in _source_id_lists(value):
        if len(ids) != len(set(ids)) or any(identity not in catalog for identity in ids):
            raise WireError("duplicate or unknown source_ref_ids")
    claim_ids = set()
    for claim in value["claims"]:
        if claim["claim_id"] in claim_ids:
            raise WireError(f"duplicate claim_id: {claim['claim_id']}")
        claim_ids.add(claim["claim_id"])
        frames = {item["frame_id"]: item for item in claim["call_trace"]}
        if len(frames) != len(claim["call_trace"]):
            raise WireError(f"{claim['claim_id']}: duplicate frame")
        if any(identity not in frames for identity in claim["entry_frame_ids"]):
            raise WireError(f"{claim['claim_id']}: unknown entry frame")
        orders = [item["order"] for item in claim["call_trace"]]
        if len(orders) != len(set(orders)) or orders != sorted(orders):
            raise WireError(f"{claim['claim_id']}: frame order must be unique and increasing")
        by_path: dict[str, list[int]] = {}
        for frame in claim["call_trace"]:
            by_path.setdefault(frame["path_id"], []).append(frame["path_order"])
        if any(values != list(range(1, len(values) + 1)) for values in by_path.values()):
            raise WireError(f"{claim['claim_id']}: path_order must be consecutive")
        principals = {item["principal_id"] for item in claim["principals"]}
        for relation in (claim["expected_authorization"], claim["observed_authorization"]):
            if any(identity not in principals for identity in relation["authorized_principal_ids"]):
                raise WireError(f"{claim['claim_id']}: unknown principal")
            if any(identity not in frames for identity in relation["enforced_at_frames"]):
                raise WireError(f"{claim['claim_id']}: unknown relation frame")
    return catalog


def normalize(value: dict[str, Any], source_texts: dict[str, str], reviewed_sources: list[dict[str, Any]]) -> dict[str, Any]:
    catalog = validate_wire(value, source_texts)

    def refs(identities: list[str]) -> list[dict[str, Any]]:
        result = []
        for identity in identities:
            item = catalog[identity]
            lines = source_texts[item["file"]].splitlines()
            result.append({
                "file": item["file"],
                "start_line": item["start_line"],
                "end_line": item["end_line"],
                "quote": "\n".join(lines[item["start_line"] - 1:item["end_line"]]),
            })
        return result

    claims = []
    for item in value["claims"]:
        effect_id = item["effect"]["effect_id"]
        frames = []
        for frame in item["call_trace"]:
            frame_refs = refs(frame["source_ref_ids"])
            frames.append({
                "frame_id": frame["frame_id"], "order": frame["order"],
                "path_id": frame["path_id"], "path_order": frame["path_order"],
                "trace_role": frame["trace_role"], "file": frame_refs[0]["file"],
                "contract": frame["contract"], "function": frame["function"],
                "call_kind": frame["call_kind"], "caller_expression": frame["caller_expression"],
                "callee_expression": frame["callee_expression"],
                "argument_bindings": frame["argument_bindings"],
                "guards": [{
                    "expression": guard["expression"], "status": guard["status"],
                    "meaning": guard["meaning"], "source_refs": refs(guard["source_ref_ids"]),
                } for guard in frame["guards"]],
                "effects": [effect_id], "source_refs": frame_refs,
            })
        frame_map = {frame["frame_id"]: frame for frame in frames}

        def relation(name: str) -> dict[str, Any]:
            relation_value = item[name]
            return {
                "authorized_principals": relation_value["authorized_principal_ids"],
                "authority_basis": relation_value["authority_basis"],
                "relation": relation_value["relation"],
                "enforced_at_frames": relation_value["enforced_at_frames"],
                "evidence_kind": relation_value["evidence_kind"],
                "source_refs": refs(relation_value["source_ref_ids"]),
            }

        expected = relation("expected_authorization")
        observed = relation("observed_authorization")
        claims.append({
            "claim_id": item["claim_id"], "direction": item["direction"],
            "entrypoints": [{
                "frame_id": identity, "path_id": frame_map[identity]["path_id"],
                "file": frame_map[identity]["file"], "contract": frame_map[identity]["contract"],
                "function": frame_map[identity]["function"],
                "external_reachability": "public or external source entry identified by the recovery model",
                "source_refs": frame_map[identity]["source_refs"],
            } for identity in item["entry_frame_ids"]],
            "principals": [{
                "principal_id": principal["principal_id"], "role": principal["role"],
                "address_expression": principal["address_expression"], "binding": principal["binding"],
                "source_refs": refs(principal["source_ref_ids"]),
            } for principal in item["principals"]],
            "protected_object": {
                "object_id": item["protected_object"]["object_id"],
                "object_kind": item["protected_object"]["object_kind"],
                "description": item["protected_object"]["description"],
                "owner_or_controller": item["protected_object"]["owner_or_controller"],
                "source_refs": refs(item["protected_object"]["source_ref_ids"]),
            },
            "effect": {
                "effect_id": effect_id, "operation": item["effect"]["operation"],
                "target": item["effect"]["target"], "before": item["effect"]["before"],
                "after": item["effect"]["after"], "source_refs": refs(item["effect"]["source_ref_ids"]),
            },
            "call_trace": frames, "expected_authorization": expected,
            "observed_authorization": observed,
            "violation": {
                "violation_kind": item["violation_kind"],
                "expected_relation": expected["relation"],
                "observed_relation": observed["relation"],
                "difference": item["violation_difference"],
            },
            "preconditions": [{
                "kind": condition["kind"], "statement": condition["statement"],
                "evidence_status": condition["evidence_status"],
                "source_refs": refs(condition["source_ref_ids"]),
            } for condition in item["preconditions"]],
            "call_context": item["call_context"],
            "benign_boundary": {
                "scenario": item["benign_boundary"]["scenario"],
                "why_benign_or_nearest_safe_neighbor": item["benign_boundary"]["why_benign_or_nearest_safe_neighbor"],
                "distinguishing_conditions": item["benign_boundary"]["distinguishing_conditions"],
                "source_refs": refs(item["benign_boundary"]["source_ref_ids"]),
            },
            "evidence_ceiling": item["evidence_ceiling"],
            "source_refs": refs(item["source_ref_ids"]),
            "assumptions": item["assumptions"], "uncertainties": item["uncertainties"],
            "missing_evidence": item["missing_evidence"],
        })
    document = {
        "interface_version": canonical.INTERFACE_VERSION,
        "status": value["status"],
        "reviewed_sources": reviewed_sources,
        "claims": claims,
        "unresolved_boundaries": [{
            "boundary_id": item["boundary_id"], "question": item["question"],
            "needed_evidence": item["needed_evidence"], "source_refs": refs(item["source_ref_ids"]),
        } for item in value["unresolved_boundaries"]],
        "coverage_summary": value["coverage_summary"],
    }
    canonical.validate_document(document, source_texts)
    return document


def write_schema(path: Path) -> None:
    data = (json.dumps(WIRE_SCHEMA, ensure_ascii=False, indent=2) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() != data:
        raise WireError(f"frozen wire schema differs: {path}")
    path.write_bytes(data)


if __name__ == "__main__":
    destination = HERE / "evaluation" / "frozen" / "authorization-path-recovery-wire-v3.schema.json"
    write_schema(destination)
    print(destination)
