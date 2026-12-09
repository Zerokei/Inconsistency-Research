#!/usr/bin/env python3
"""Build the self-contained structured-output schema for decision turns."""

from __future__ import annotations

from copy import deepcopy

from exp27_support import EXP_DIR, load_json, write_json


CLAIM_SCHEMA = EXP_DIR / "schema/authorization-claim-v1.schema.json"
OUTPUT_SCHEMA = EXP_DIR / "schema/semantic-decision-wire-v1.schema.json"
STRICT_OUTPUT_SCHEMA = EXP_DIR / "schema/semantic-decision-wire-v1.1.schema.json"
STRICT_OUTPUT_SCHEMA_V12 = EXP_DIR / "schema/semantic-decision-wire-v1.2.schema.json"


UNSUPPORTED_STRICT_KEYWORDS = {
    "allOf",
    "uniqueItems",
    "minLength",
    "maxLength",
    "minItems",
    "maxItems",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "multipleOf",
    "pattern",
    "format",
}


def strict_transport_projection(value):
    if isinstance(value, dict):
        return {
            key: strict_transport_projection(child)
            for key, child in value.items()
            if key not in UNSUPPORTED_STRICT_KEYWORDS
        }
    if isinstance(value, list):
        return [strict_transport_projection(child) for child in value]
    return value


def build(*, strict_projection: bool = False, strict_projection_v12: bool = False) -> dict:
    claim = deepcopy(load_json(CLAIM_SCHEMA))
    definitions = claim.pop("$defs")
    for key in ("$schema", "$id", "title"):
        claim.pop(key, None)
    if strict_projection or strict_projection_v12:
        claim.pop("allOf", None)
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "semantic-decision-wire-v1",
        "title": "Semantic Decision Wire v1",
        "type": "object",
        "required": [
            "schema_version",
            "status",
            "opaque_project_id",
            "coverage_attestation",
            "entry_reviews",
            "claims",
            "project_uncertainties",
            "analysis_summary",
        ],
        "properties": {
            "schema_version": {"const": "semantic-decision-wire-v1"},
            "status": {"enum": ["completed", "unknown"]},
            "opaque_project_id": {"type": "string", "minLength": 1},
            "coverage_attestation": {
                "type": "object",
                "required": [
                    "selected_entry_count",
                    "all_selected_entries_reviewed",
                    "omitted_entries_are_not_safe",
                ],
                "properties": {
                    "selected_entry_count": {"type": "integer", "minimum": 0},
                    "all_selected_entries_reviewed": {"type": "boolean"},
                    "omitted_entries_are_not_safe": {"const": True},
                },
                "additionalProperties": False,
            },
            "entry_reviews": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": [
                        "entry_ref",
                        "disposition",
                        "claim_ids",
                        "rationale",
                        "unresolved_facts",
                    ],
                    "properties": {
                        "entry_ref": {"type": "string", "minLength": 1},
                        "disposition": {
                            "enum": [
                                "candidate_violation",
                                "benign_explanation",
                                "insufficient_evidence",
                            ]
                        },
                        "claim_ids": {
                            "type": "array",
                            "items": {"type": "string"},
                            "uniqueItems": True,
                        },
                        "rationale": {"type": "string"},
                        "unresolved_facts": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                    },
                    "additionalProperties": False,
                },
            },
            "claims": {
                "type": "array",
                "maxItems": 24,
                "items": claim,
            },
            "project_uncertainties": {
                "type": "array",
                "items": {"type": "string"},
            },
            "analysis_summary": {"type": "string"},
        },
        "$defs": definitions,
        "additionalProperties": False,
    }
    if strict_projection_v12:
        schema = strict_transport_projection(schema)
        output_path = STRICT_OUTPUT_SCHEMA_V12
    else:
        output_path = STRICT_OUTPUT_SCHEMA if strict_projection else OUTPUT_SCHEMA
    write_json(output_path, schema, replace=True)
    return schema


if __name__ == "__main__":
    build()
    build(strict_projection=True)
    build(strict_projection_v12=True)
    print(STRICT_OUTPUT_SCHEMA_V12)
