"""Strict, family-neutral schemas and cross-stage proof/coverage checks.

These checks establish structural completeness, not semantic truth. A model's
``proved`` assertion remains an evidence claim requiring offline review.
"""

from __future__ import annotations

from typing import Any


class SchemaError(ValueError):
    """A structured response violates its schema or evidence contract."""


TEXT = {"type": "string", "minLength": 1}
STRING = {"type": "string"}
STRINGS = {"type": "array", "items": TEXT}
STATUS = {"type": "string", "enum": ["completed", "insufficient_input", "refused"]}
PROOF_OBLIGATIONS = (
    "scope", "reachability", "attacker_control", "prestate", "affected_subject",
    "policy_basis", "actual_relation", "authorization_gap", "impact", "benign_alternative",
)
POLICY_DISPOSITIONS_V1 = ("reconstructed", "dependency_context_only", "out_of_scope", "unresolved")
POLICY_DISPOSITIONS = (*POLICY_DISPOSITIONS_V1, "no_authorization_relation")
POLICY_DISPOSITIONS_V3 = (
    "relation_present", "no_relation", "unresolved", "dependency_context_only", "out_of_scope",
)
HYPOTHESIS_DISPOSITIONS = (
    "hypotheses_generated", "no_hypothesis", "unresolved_policy", "dependency_context_only", "out_of_scope",
)
VALIDATION_DISPOSITIONS = (
    "supported", "rejected", "unresolved_policy", "unresolved_feasibility", "unresolved_evidence",
)


def array(items: dict[str, Any], minimum: int = 0) -> dict[str, Any]:
    return {"type": "array", "items": items, "minItems": minimum}


def object_schema(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "properties": properties, "required": list(properties)}


SOURCE_REF = object_schema({
    "source_id": TEXT, "start_line": {"type": "integer", "minimum": 1},
    "end_line": {"type": "integer", "minimum": 1}, "quote": TEXT,
})
SOURCE_REFS = array(SOURCE_REF)
CONFIDENCE = {"type": "string", "enum": ["high", "medium", "low"]}


def _coverage(identity: str, decisions: tuple[str, ...], *, hypotheses: bool = False,
              rationale_max_length: int | None = None) -> dict[str, Any]:
    rationale = dict(TEXT)
    if rationale_max_length is not None:
        rationale["maxLength"] = rationale_max_length
    properties = {identity: TEXT, "disposition": {"type": "string", "enum": list(decisions)}, "rationale": rationale}
    if hypotheses:
        properties["hypothesis_ids"] = STRINGS
    return object_schema(properties)


OPERATION = object_schema({
    "operation_id": TEXT, "principals": STRINGS, "resources": STRINGS,
    "guards": STRINGS, "bindings": STRINGS, "paths": STRINGS,
    "legitimate_exceptions": STRINGS, "parser_fact_ids": STRINGS,
    "source_refs": array(SOURCE_REF, 1), "uncertainties": STRINGS,
})
RELATION = object_schema({
    "relation_id": TEXT, "statement": TEXT,
    "evidence_kind": {"type": "string", "enum": ["parser_fact", "source_fact", "explicit_policy", "inference"]},
    "operation_ids": STRINGS, "effect_ids": STRINGS, "parser_fact_ids": STRINGS,
    "source_refs": array(SOURCE_REF, 1), "confidence": CONFIDENCE, "assumptions": STRINGS,
})
RELATION_V3 = object_schema({
    "relation_id": TEXT, "statement": TEXT,
    "evidence_kind": {"type": "string", "enum": ["parser_fact", "source_fact", "explicit_policy", "inference"]},
    "operation_ids": STRINGS, "effect_ids": STRINGS, "parser_fact_ids": STRINGS,
    "principals": STRINGS, "resources": STRINGS, "authorization_constraints": STRINGS,
    "bindings": STRINGS, "paths": STRINGS,
    "source_refs": array(SOURCE_REF, 1), "confidence": CONFIDENCE, "assumptions": STRINGS,
})
POLICY_EVIDENCE = object_schema({
    "policy_id": TEXT, "statement": TEXT, "scope": TEXT,
    "evidence_kind": {"type": "string", "enum": ["source_fact", "explicit_policy", "inference"]},
    "operation_ids": STRINGS, "effect_ids": STRINGS, "parser_fact_ids": STRINGS,
    "source_refs": array(SOURCE_REF, 1), "confidence": CONFIDENCE, "assumptions": STRINGS,
})
ADDITIONAL_ITEM = object_schema({
    "local_id": TEXT, "item_kind": {"type": "string", "enum": ["operation", "effect"]},
    "symbol": TEXT, "description": TEXT, "source_refs": array(SOURCE_REF, 1),
})


def policy_schema(*, rationale_max_length: int | None = None,
                  dispositions: tuple[str, ...] = POLICY_DISPOSITIONS,
                  relation_v3: bool = False) -> dict[str, Any]:
    return object_schema({
        "status": STATUS, "operation_coverage": array(_coverage("operation_id", dispositions, rationale_max_length=rationale_max_length)),
        "effect_coverage": array(_coverage("effect_id", dispositions, rationale_max_length=rationale_max_length)),
        "operations": array(OPERATION), "relations": array(RELATION_V3 if relation_v3 else RELATION),
        "policy_evidence": array(POLICY_EVIDENCE), "additional_items": array(ADDITIONAL_ITEM),
        "coverage_summary": TEXT, "uncertainties": STRINGS,
    })


HYPOTHESIS = object_schema({
    "hypothesis_id": TEXT, "claim": TEXT, "expected_relation": TEXT, "observed_relation": TEXT,
    "operation_ids": array(TEXT, 1), "effect_ids": array(TEXT, 1), "resource": TEXT,
    "principals": array(TEXT, 1), "path": array(TEXT, 1), "policy_evidence_ids": array(TEXT, 1),
    "relation_ids": array(TEXT, 1), "parser_fact_ids": STRINGS,
    "attacker_control": TEXT, "preconditions": STRINGS, "benign_alternative": TEXT,
    "falsification_conditions": array(TEXT, 1),
    "proof_obligations": object_schema({key: TEXT for key in PROOF_OBLIGATIONS}),
    "source_refs": array(SOURCE_REF, 1), "uncertainties": STRINGS, "assumptions": STRINGS,
})


def hypothesis_schema() -> dict[str, Any]:
    return object_schema({
        "status": STATUS,
        "operation_reviews": array(_coverage("operation_id", HYPOTHESIS_DISPOSITIONS, hypotheses=True)),
        "effect_reviews": array(_coverage("effect_id", HYPOTHESIS_DISPOSITIONS, hypotheses=True)),
        "hypotheses": array(HYPOTHESIS), "coverage_summary": TEXT, "uncertainties": STRINGS,
    })


OBLIGATION_RESULT = object_schema({
    "obligation": {"type": "string", "enum": list(PROOF_OBLIGATIONS)},
    "status": {"type": "string", "enum": ["proved", "disproved", "unknown"]},
    "rationale": TEXT, "source_refs": SOURCE_REFS, "tool_evidence_ids": STRINGS,
})
WITNESS = object_schema({
    "principals": STRINGS, "preconditions": STRINGS, "controlled_inputs": STRINGS,
    "actions": STRINGS, "call_frames": STRINGS, "guards": STRINGS,
    "effect": STRING, "resulting_state": STRING, "source_refs": SOURCE_REFS,
})
HYPOTHESIS_REVIEW = object_schema({
    "hypothesis_id": TEXT, "disposition": {"type": "string", "enum": list(VALIDATION_DISPOSITIONS)},
    "obligations": array(OBLIGATION_RESULT, len(PROOF_OBLIGATIONS)), "witness": WITNESS,
    "normal_control": STRING, "counterevidence": STRINGS, "impact": STRING,
    "source_refs": SOURCE_REFS, "rationale": TEXT, "missing_evidence": STRINGS, "limitations": STRINGS,
})


def validation_schema() -> dict[str, Any]:
    return object_schema({
        "status": STATUS, "hypothesis_reviews": array(HYPOTHESIS_REVIEW),
        "coverage_summary": TEXT, "uncertainties": STRINGS,
    })


def schema_for(stage: str, *, wire_version: str = "sparse-policy-operations-v2") -> dict[str, Any]:
    try:
        if stage == "policy":
            if wire_version == "relational-policy-coverage-v3":
                return policy_schema(rationale_max_length=160, dispositions=POLICY_DISPOSITIONS_V3,
                                     relation_v3=True)
            v2 = wire_version == "sparse-policy-operations-v2"
            return policy_schema(rationale_max_length=160 if v2 else None,
                                 dispositions=POLICY_DISPOSITIONS if v2 else POLICY_DISPOSITIONS_V1)
        return {"hypothesis": hypothesis_schema, "validation": validation_schema}[stage]()
    except KeyError as exc:
        raise SchemaError(f"unknown stage: {stage}") from exc


def validate(value: Any, schema: dict[str, Any], path: str = "$") -> None:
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
            if key in properties:
                validate(child, properties[key], f"{path}.{key}")
    elif kind == "array":
        if not isinstance(value, list) or len(value) < schema.get("minItems", 0):
            raise SchemaError(f"{path}: expected array with at least {schema.get('minItems', 0)} items")
        for index, child in enumerate(value):
            validate(child, schema["items"], f"{path}[{index}]")
    elif kind == "string":
        if not isinstance(value, str) or len(value.strip()) < schema.get("minLength", 0):
            raise SchemaError(f"{path}: expected nonempty string" if schema.get("minLength") else f"{path}: expected string")
        if len(value) > schema.get("maxLength", float("inf")):
            raise SchemaError(f"{path}: string exceeds maxLength")
    elif kind == "integer":
        if not isinstance(value, int) or isinstance(value, bool) or value < schema.get("minimum", value):
            raise SchemaError(f"{path}: invalid integer")
    if "enum" in schema and value not in schema["enum"]:
        raise SchemaError(f"{path}: value outside enum")


def _by_id(items: list[dict[str, Any]], key: str, label: str) -> dict[str, dict[str, Any]]:
    result = {}
    for item in items:
        identity = item.get(key)
        if not isinstance(identity, str) or not identity.strip() or identity in result:
            raise SchemaError(f"{label}: missing or duplicate {key}: {identity!r}")
        result[identity] = item
    return result


def _subset(values: list[str], expected: set[str], label: str) -> None:
    if len(values) != len(set(values)) or not set(values) <= expected:
        raise SchemaError(f"{label}: duplicate or unknown references: {values}")


def _inventory(facts: dict[str, Any], policy: dict[str, Any] | None = None) -> tuple[dict, dict, set[str]]:
    if not isinstance(facts, dict) or not all(isinstance(facts.get(key), list) for key in ("operations", "effects")):
        raise SchemaError("facts require explicit operation and effect inventories, including empty lists")
    operations = _by_id(facts.get("operations", []), "operation_id", "operation inventory")
    effects = _by_id(facts.get("effects", []), "effect_id", "effect inventory")
    effects = {identity: {"scope_role": operations.get(item.get("operation_id"), {}).get("scope_role"), **item}
               for identity, item in effects.items()}
    parser = _by_id(facts.get("parser_facts", facts.get("facts", [])), "fact_id", "parser facts")
    if policy:
        for item in policy.get("additional_items", []):
            identity = item["local_id"]
            if identity in operations or identity in effects:
                raise SchemaError(f"additional item collides with inventory: {identity}")
            (operations if item["item_kind"] == "operation" else effects)[identity] = item
    return operations, effects, set(parser)


def _coverage_check(items: list[dict], key: str, inventory: dict, *, complete: bool) -> dict:
    records = _by_id(items, key, key + " coverage")
    if not set(records) <= set(inventory) or (complete and set(records) != set(inventory)):
        raise SchemaError(f"{key} coverage mismatch; missing={sorted(set(inventory)-set(records))}, extra={sorted(set(records)-set(inventory))}")
    for identity, record in records.items():
        role = inventory[identity].get("scope_role", inventory[identity].get("target_role"))
        if (role in {"target", "production_target"} or isinstance(role, str) and role.startswith("audit_target")) and record["disposition"] in {"out_of_scope", "dependency_context_only"}:
            raise SchemaError(f"registered target cannot be excluded by the model: {identity}")
    return records


def validate_source_quotes(value: Any, sources: dict[str, Any]) -> None:
    """Recursively check all source references, including trace/proof references.

    Source values may be strings, lists of lines, or objects with ``text`` or
    ``content``. The caller must separately verify their frozen byte hashes.
    """
    if isinstance(value, list):
        for child in value:
            validate_source_quotes(child, sources)
    elif isinstance(value, dict):
        if {"source_id", "start_line", "end_line", "quote"} <= set(value):
            validate(value, SOURCE_REF)
            source = sources.get(value["source_id"])
            if isinstance(source, dict):
                source = source.get("text", source.get("content", source.get("lines")))
            lines = source.splitlines() if isinstance(source, str) else source
            start, end = value["start_line"], value["end_line"]
            if not isinstance(lines, list) or end < start or end > len(lines):
                raise SchemaError(f"unknown source or invalid line range: {value['source_id']}:{start}-{end}")
            if value["quote"] not in "\n".join(lines[start - 1:end]):
                raise SchemaError(f"source quote mismatch: {value['source_id']}:{start}-{end}")
        else:
            for child in value.values():
                validate_source_quotes(child, sources)


def validate_stage_output(stage: str, document: dict[str, Any], facts: dict[str, Any], *,
                          policy: dict[str, Any] | None = None,
                          hypotheses: dict[str, Any] | None = None,
                          sources: dict[str, Any] | None = None,
                          wire_version: str = "sparse-policy-operations-v2") -> None:
    validate(document, schema_for(stage, wire_version=wire_version))
    operations, effects, parser_ids = _inventory(facts, policy if stage != "policy" else None)
    complete = document["status"] == "completed"
    if stage == "policy":
        op_coverage = _coverage_check(document["operation_coverage"], "operation_id", operations, complete=complete)
        _coverage_check(document["effect_coverage"], "effect_id", effects, complete=complete)
        recovered = _by_id(document["operations"], "operation_id", "recovered operations")
        _subset(list(recovered), set(operations), "recovered operations")
        reconstructed = {identity for identity, item in op_coverage.items() if item["disposition"] == "reconstructed"}
        if wire_version == "sparse-policy-operations-v2" and set(recovered) != reconstructed:
            raise SchemaError("operation models must match exactly the reconstructed operation coverage IDs")
        if wire_version not in {"sparse-policy-operations-v2", "relational-policy-coverage-v3"} and reconstructed - set(recovered):
            raise SchemaError("reconstructed operation has no operation model")
        if wire_version == "relational-policy-coverage-v3":
            for identity in recovered:
                if op_coverage[identity]["disposition"] != "relation_present":
                    raise SchemaError("sparse operation detail must point to relation_present coverage")
            relation_operations = set()
            relation_effects = set()
            for relation in document["relations"]:
                relation_operations.update(relation["operation_ids"])
                relation_effects.update(relation["effect_ids"])
                if any(op_coverage[identity]["disposition"] != "relation_present"
                       for identity in relation["operation_ids"]):
                    raise SchemaError("relation references an operation not marked relation_present")
                if any(next((row for row in document["effect_coverage"] if row["effect_id"] == identity), {})
                       .get("disposition") != "relation_present" for identity in relation["effect_ids"]):
                    raise SchemaError("relation references an effect not marked relation_present")
            modeled_operations = relation_operations | set(recovered)
            missing_operations = {identity for identity, row in op_coverage.items()
                                 if row["disposition"] == "relation_present"} - modeled_operations
            missing_effects = {row["effect_id"] for row in document["effect_coverage"]
                               if row["disposition"] == "relation_present"} - relation_effects
            if missing_operations or missing_effects:
                raise SchemaError("relation_present coverage lacks a semantic relation/detail: "
                                  f"operations={sorted(missing_operations)}, effects={sorted(missing_effects)}")
        _by_id(document["relations"], "relation_id", "relations")
        _by_id(document["policy_evidence"], "policy_id", "policy evidence")
        _by_id(document["additional_items"], "local_id", "additional items")
        _inventory(facts, document)
        # Exact effect coverage already records that every inventory item was
        # reviewed, with a disposition and rationale. Relations represent
        # nontrivial semantic claims, not a second copy of that inventory.
        records = document["operations"] + document["relations"] + document["policy_evidence"]
        for item in records:
            _subset(item.get("operation_ids", []), set(operations), "policy operation references")
            _subset(item.get("effect_ids", []), set(effects), "policy effect references")
            _subset(item.get("parser_fact_ids", []), parser_ids, "policy parser references")
        if wire_version == "relational-policy-coverage-v3":
            operation_sources = {identity: item.get("source_id") for identity, item in operations.items()}
            parser_facts = _by_id(facts.get("parser_facts", facts.get("facts", [])), "fact_id", "parser facts")
            for item in records:
                if "operation_id" in item:
                    operation_ids = {item["operation_id"]}
                else:
                    operation_ids = set(item.get("operation_ids", []))
                cited_sources = {ref["source_id"] for ref in item.get("source_refs", [])}
                for parser_id in item.get("parser_fact_ids", []):
                    fact = parser_facts[parser_id]
                    fact_operation = fact.get("operation_id")
                    if fact_operation is not None and fact_operation not in operation_ids:
                        raise SchemaError(f"parser fact {parser_id} belongs to an operation outside this model")
                    fact_source = fact.get("source_id")
                    source_ref = fact.get("source_ref")
                    if fact_source is None and isinstance(source_ref, dict):
                        fact_source = source_ref.get("source_id")
                    if fact_source is not None and fact_source not in cited_sources:
                        raise SchemaError(f"parser fact {parser_id} source is absent from cited source references")
                    if fact_operation in operation_sources and fact_source is not None:
                        operation_source = operation_sources[fact_operation]
                        # Cross-file modifiers/callees are valid when explicitly cited.
                        # The operation's own source must also remain in the evidence set.
                        if operation_source not in cited_sources:
                            raise SchemaError(f"parser fact {parser_id} is not tied to cited operation source")
    elif stage == "hypothesis":
        if policy is None or policy.get("status") != "completed":
            raise SchemaError("hypothesis stage requires a completed policy model")
        validate(policy, schema_for("policy", wire_version=wire_version))
        op_reviews = _coverage_check(document["operation_reviews"], "operation_id", operations, complete=complete)
        effect_reviews = _coverage_check(document["effect_reviews"], "effect_id", effects, complete=complete)
        items = _by_id(document["hypotheses"], "hypothesis_id", "hypotheses")
        policy_ids = set(_by_id(policy["policy_evidence"], "policy_id", "policy evidence"))
        relation_ids = set(_by_id(policy["relations"], "relation_id", "relations"))
        for item in items.values():
            for key, allowed in (("operation_ids", set(operations)), ("effect_ids", set(effects)),
                                 ("policy_evidence_ids", policy_ids), ("relation_ids", relation_ids),
                                 ("parser_fact_ids", parser_ids)):
                _subset(item[key], allowed, key)
        for reviews, key in ((op_reviews, "operation_ids"), (effect_reviews, "effect_ids")):
            for identity, review in reviews.items():
                _subset(review["hypothesis_ids"], set(items), "coverage hypothesis references")
                generated = review["disposition"] == "hypotheses_generated"
                if bool(review["hypothesis_ids"]) != generated:
                    raise SchemaError("hypotheses_generated requires IDs; other dispositions require an empty list")
                if any(identity not in items[hypothesis_id][key] for hypothesis_id in review["hypothesis_ids"]):
                    raise SchemaError("coverage links an unrelated hypothesis")
            for hypothesis_id, item in items.items():
                if any(identity not in reviews or hypothesis_id not in reviews[identity]["hypothesis_ids"] for identity in item[key]):
                    raise SchemaError("hypothesis lacks reverse operation/effect coverage")
    else:
        if hypotheses is None or hypotheses.get("status") != "completed":
            raise SchemaError("validation requires a completed hypothesis document")
        validate(hypotheses, hypothesis_schema())
        expected = _by_id(hypotheses["hypotheses"], "hypothesis_id", "hypotheses")
        reviews = _by_id(document["hypothesis_reviews"], "hypothesis_id", "hypothesis reviews")
        if not set(reviews) <= set(expected) or (complete and set(reviews) != set(expected)):
            raise SchemaError("hypothesis review coverage mismatch")
        tool_ids = set(_by_id(facts.get("tool_evidence", []), "evidence_id", "tool evidence"))
        for review in reviews.values():
            obligations = _by_id(review["obligations"], "obligation", "proof obligations")
            if set(obligations) != set(PROOF_OBLIGATIONS):
                raise SchemaError("every proof obligation must appear exactly once")
            for item in obligations.values():
                _subset(item["tool_evidence_ids"], tool_ids, "tool evidence references")
                if item["status"] != "unknown" and not item["source_refs"] and not item["tool_evidence_ids"]:
                    raise SchemaError("proved/disproved obligation requires cited evidence")
            statuses = {key: item["status"] for key, item in obligations.items()}
            decision = review["disposition"]
            if decision == "supported":
                if any(status != "proved" for status in statuses.values()):
                    raise SchemaError("supported requires every proof obligation proved")
                witness = review["witness"]
                if any(not witness[key] for key in ("principals", "preconditions", "controlled_inputs", "actions", "call_frames", "guards", "effect", "resulting_state", "source_refs")):
                    raise SchemaError("supported requires a complete witness")
                if not review["normal_control"].strip() or not review["counterevidence"] or not review["impact"].strip() or not review["source_refs"] or review["missing_evidence"]:
                    raise SchemaError("supported requires normal control, counterevidence, impact and evidence without open proof gaps")
            elif decision == "rejected" and "disproved" not in statuses.values():
                raise SchemaError("rejected requires a disproved necessary premise; missing evidence is unresolved")
            elif decision.startswith("unresolved"):
                if "unknown" not in statuses.values() or not review["missing_evidence"]:
                    raise SchemaError("unresolved requires an unknown obligation and precise missing evidence")
                if decision == "unresolved_policy" and statuses["policy_basis"] != "unknown":
                    raise SchemaError("unresolved_policy requires an unknown policy basis")
                if decision == "unresolved_feasibility" and (statuses["policy_basis"] != "proved" or not any(statuses[k] == "unknown" for k in ("reachability", "attacker_control", "prestate"))):
                    raise SchemaError("unresolved_feasibility requires proved policy and missing feasibility")
    if sources is not None:
        validate_source_quotes(document, sources)


# Short aliases keep the runner and verifier on the same implementation.
validate_output = validate_stage_output
get_schema = schema_for
