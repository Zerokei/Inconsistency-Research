"""Strict structured-output schemas for the two detector stages."""

from __future__ import annotations


STRING = {"type": "string"}
STRINGS = {"type": "array", "items": STRING}


def object_schema(properties: dict, *, required: list[str] | None = None) -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
        "required": required or list(properties),
    }


SOURCE_REF = object_schema({
    "file": STRING,
    "start_line": {"type": "integer", "minimum": 1},
    "end_line": {"type": "integer", "minimum": 1},
    "quote": STRING,
})


POLICY_OPERATION = object_schema({
    "operation_id": STRING,
    "symbol": STRING,
    "reachability": {"type": "string", "enum": ["external", "public", "cross_contract", "internal_sensitive"]},
    "sensitive_effects": STRINGS,
    "resources": STRINGS,
    "principal_roles": STRINGS,
    "guards": STRINGS,
    "call_frame_bindings": STRINGS,
    "policy_candidates": STRINGS,
    "legitimate_exceptions": STRINGS,
    "source_refs": {"type": "array", "items": SOURCE_REF},
    "uncertainties": STRINGS,
})


def policy_schema() -> dict:
    return object_schema({
        "status": {"type": "string", "enum": ["completed", "insufficient_input", "refused"]},
        "scope_summary": STRING,
        "operations": {"type": "array", "items": POLICY_OPERATION},
        "global_identity_relations": STRINGS,
        "multi_transaction_workflows": STRINGS,
        "coverage": STRINGS,
        "uncertainties": STRINGS,
    })


TRACE_STEP = object_schema({
    "order": {"type": "integer", "minimum": 1},
    "symbol": STRING,
    "call_frame_sender": STRING,
    "guard_or_binding": STRING,
    "effect": STRING,
    "source_ref": SOURCE_REF,
})


WITNESS = object_schema({
    "principals": STRINGS,
    "preconditions": STRINGS,
    "transactions": STRINGS,
    "expected_authorized_behavior": STRING,
    "actual_behavior": STRING,
})


FINDING = object_schema({
    "finding_id": STRING,
    "title": STRING,
    "status": {"type": "string", "enum": ["supported_candidate"]},
    "category": {"type": "string", "enum": [
        "identity_existence",
        "gate_coverage",
        "identity_domain_binding",
        "principal_mismatch",
        "authorization_continuity",
        "workflow_preemption",
        "asset_authority",
        "other_authorization",
    ]},
    "operation": STRING,
    "authorization_rule": STRING,
    "policy_basis": STRING,
    "expected_relation": STRING,
    "actual_relation": STRING,
    "implementation_trace": {"type": "array", "items": TRACE_STEP},
    "witness": WITNESS,
    "normal_control": STRING,
    "impact": STRING,
    "counterevidence_considered": STRINGS,
    "source_refs": {"type": "array", "items": SOURCE_REF},
    "confidence": {"type": "string", "enum": ["high", "medium"]},
    "limitations": STRINGS,
})


REJECTED = object_schema({
    "hypothesis": STRING,
    "reason_rejected": STRING,
    "source_refs": {"type": "array", "items": SOURCE_REF},
})


CANDIDATE_REVIEW = object_schema({
    "candidate_id": STRING,
    "decision": {"type": "string", "enum": ["supported_candidate", "rejected", "unresolved"]},
    "finding_id": STRING,
    "rationale": STRING,
    "source_refs": {"type": "array", "items": SOURCE_REF},
})


def detection_schema() -> dict:
    return object_schema({
        "status": {"type": "string", "enum": ["completed", "insufficient_input", "refused"]},
        "scope_summary": STRING,
        "findings": {"type": "array", "items": FINDING},
        "candidate_reviews": {"type": "array", "items": CANDIDATE_REVIEW},
        "rejected_hypotheses": {"type": "array", "items": REJECTED},
        "coverage": STRINGS,
        "uncertainties": STRINGS,
    })

