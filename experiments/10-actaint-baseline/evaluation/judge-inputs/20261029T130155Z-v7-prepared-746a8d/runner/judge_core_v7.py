"""Evaluation core v7: Judge matching against admitted evaluation references.

GT readiness is program metadata. It is validated and retained in the result,
but is never included in a model payload. Cases with withheld references only
produce clearly labelled ready-subset matching results; they cannot produce
case-level recall or any extra-finding/precision decisions.
"""

from __future__ import annotations

from copy import deepcopy

import judge_core_v6 as v6


PROTOCOL_ID = "actaint-evaluation-v7"
_ALLOWED_REVIEW_STATUSES = {"source_checked", "human_reviewed"}
_REFERENCE_FACT_FIELDS = (
    "id", "description", "structured_context",
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _registry_rows(registry) -> dict[str, dict]:
    """Normalize the program-side registry without accepting ambiguous IDs."""
    if isinstance(registry, dict):
        rows = []
        for ref_id, record in registry.items():
            _require(isinstance(record, dict), "Registry records must be objects")
            row = deepcopy(record)
            _require(row.get("reference_id", row.get("id", ref_id)) == ref_id,
                     "Registry map key disagrees with reference ID")
            row.setdefault("reference_id", ref_id)
            rows.append(row)
    else:
        _require(isinstance(registry, list), "reference_registry must be a list or object")
        rows = registry
    out = {}
    for row in rows:
        _require(isinstance(row, dict), "Registry records must be objects")
        ref_id = row.get("reference_id", row.get("id"))
        _require(isinstance(ref_id, str) and ref_id, "Registry record needs a reference ID")
        _require(ref_id not in out, "Duplicate registry reference ID")
        out[ref_id] = row
    return out


def _is_accepted(record: dict) -> bool:
    if "admitted" in record:
        _require(isinstance(record["admitted"], bool), "Registry admitted must be boolean")
        return record["admitted"]
    if "accepted" in record:
        _require(isinstance(record["accepted"], bool), "Registry accepted must be boolean")
        return record["accepted"]
    state = record.get("status", record.get("disposition", record.get("decision")))
    _require(state in {"accepted", "withheld"}, "Registry needs accepted/withheld status")
    return state == "accepted"


def _validate_bundle(bundle: dict) -> tuple[list[dict], dict[str, dict], dict]:
    _require(isinstance(bundle, dict), "Judge bundle must be an object")
    refs = bundle.get("references")
    _require(isinstance(refs, list), "references must be a list")
    _require(all(isinstance(ref, dict) for ref in refs), "References must be objects")
    ids = [ref.get("id") for ref in refs]
    _require(all(isinstance(ref_id, str) and ref_id for ref_id in ids), "Every reference needs an ID")
    _require(len(ids) == len(set(ids)), "Duplicate reference ID")
    registry = _registry_rows(bundle.get("reference_registry"))
    _require(set(ids) <= set(registry), "Every supplied reference needs a registry record")
    accepted_ids = {rid for rid, record in registry.items() if _is_accepted(record)}
    _require(set(ids) == accepted_ids, "references must contain every admitted reference and no withheld reference")
    readiness = bundle.get("gt_readiness")
    _require(isinstance(readiness, dict), "gt_readiness is required")
    total = len(registry)
    withheld = total - len(accepted_ids)
    expected_status = "not_ready" if accepted_ids == set() else (
        "ready" if withheld == 0 else "partial")
    for name, expected in (("total", total), ("accepted", len(accepted_ids)), ("withheld", withheld)):
        value = readiness.get(name)
        _require(type(value) is int and value == expected,
                 f"gt_readiness.{name} disagrees with registry")
    _require(readiness.get("status") == expected_status, "gt_readiness.status disagrees with registry")
    statuses = readiness.get("accepted_review_statuses")
    _require(isinstance(statuses, list) and all(isinstance(s, str) for s in statuses),
             "accepted_review_statuses must be a string list")
    _require(bool(statuses) and set(statuses) <= _ALLOWED_REVIEW_STATUSES,
             "accepted_review_statuses must use allowed v7 review statuses")
    _require(len(statuses) == len(set(statuses)), "accepted_review_statuses contains duplicates")
    _require(all(isinstance(record.get("review_status"), str) for record in registry.values()),
             "Every registry record needs a review_status string")
    _require(all(registry[rid]["review_status"] in statuses for rid in accepted_ids),
             "An admitted reference review_status is outside the configured allowlist")
    accepted = []
    for ref in refs:
        record = registry[ref["id"]]
        if _is_accepted(record):
            # The projection is intentionally narrow; review state, source hashes,
            # reviewer notes, classifications, and registry data cannot reach a prompt.
            factual = {key: deepcopy(ref[key]) for key in _REFERENCE_FACT_FIELDS if key in ref}
            _require("description" in factual and isinstance(factual["description"], str)
                     and bool(factual["description"].strip()),
                     "Accepted reference needs a factual description")
            if "structured_context" in factual:
                _require(isinstance(factual["structured_context"], (dict, list, str)),
                         "structured_context must be factual JSON context")
            accepted.append(factual)
    return accepted, registry, deepcopy(readiness)


def _safe_ask(ask):
    def project_blocks(blocks):
        _require(isinstance(blocks, list), "report_blocks must be a list")
        projected = []
        for block in blocks:
            _require(isinstance(block, dict) and {"id", "text"} <= set(block),
                     "Malformed report block")
            _require(isinstance(block["id"], str) and isinstance(block["text"], str),
                     "Malformed report block fields")
            projected.append({"id": block["id"], "text": block["text"]})
        return projected

    def project_evidence(evidence):
        _require(isinstance(evidence, list), "source_evidence must be a list")
        allowed = {"source_path", "start_line", "end_line", "quote"}
        projected = []
        for item in evidence:
            _require(isinstance(item, dict), "source_evidence rows must be objects")
            row = {key: deepcopy(item[key]) for key in allowed if key in item}
            _require(set(row) == allowed, "Calibration source evidence is incomplete")
            projected.append(row)
        return projected

    def project_examples(examples):
        _require(isinstance(examples, list), "calibration_examples must be a list")
        allowed = {"id", "rubric", "report_text", "reference_text", "decision",
                   "explanation", "source_evidence"}
        required = {"rubric", "report_text", "reference_text", "decision", "explanation",
                    "source_evidence"}
        projected = []
        for example in examples:
            _require(isinstance(example, dict) and required <= set(example),
                     "Malformed calibration example")
            row = {key: deepcopy(example[key]) for key in allowed if key in example}
            _require(row["rubric"] in {"strict", "lenient"}, "Invalid calibration rubric")
            for key in ("report_text", "reference_text", "decision", "explanation"):
                _require(isinstance(row[key], str), f"Calibration {key} must be text")
            row["source_evidence"] = project_evidence(row["source_evidence"])
            projected.append(row)
        return projected

    def project_findings(findings):
        _require(isinstance(findings, list), "findings must be a list")
        projected = []
        for finding in findings:
            _require(isinstance(finding, dict), "findings rows must be objects")
            _require({"id", "summary", "root_cause", "in_scope", "evidence"} <= set(finding),
                     "Malformed finding")
            evidence = []
            _require(isinstance(finding["evidence"], list), "finding evidence must be a list")
            for item in finding["evidence"]:
                _require(isinstance(item, dict) and {"block_id", "quote"} <= set(item),
                         "Malformed finding evidence")
                evidence.append({"block_id": item["block_id"], "quote": item["quote"]})
            projected.append({key: deepcopy(finding[key]) for key in
                              ("id", "summary", "root_cause", "in_scope")} | {"evidence": evidence})
        return projected

    def project_known_matches(rows):
        _require(isinstance(rows, list), "known_matches must be a list")
        projected = []
        for row in rows:
            _require(isinstance(row, dict) and {"reference_id", "report_evidence"} <= set(row),
                     "Malformed known-match alignment context")
            cites = []
            _require(isinstance(row["report_evidence"], list), "report_evidence must be a list")
            for item in row["report_evidence"]:
                _require(isinstance(item, dict) and {"block_id", "quote"} <= set(item),
                         "Malformed known-match report evidence")
                cites.append({"block_id": item["block_id"], "quote": item["quote"]})
            projected.append({"reference_id": row["reference_id"], "report_evidence": cites})
        return projected

    def project_sources(sources):
        _require(isinstance(sources, list), "sources must be a list")
        projected = []
        for source in sources:
            _require(isinstance(source, dict) and "path" in source
                     and ("text" in source or "numbered_source" in source),
                     "Malformed source context")
            row = {"path": source["path"]}
            if "text" in source:
                row["text"] = source["text"]
            if "numbered_source" in source:
                row["numbered_source"] = source["numbered_source"]
            projected.append(row)
        return projected

    def project_structured_context(context):
        _require(isinstance(context, dict), "structured_context must be an object")

        def project_rows(value, fields, name):
            _require(isinstance(value, list), f"structured_context.{name} must be a list")
            rows = []
            for item in value:
                _require(isinstance(item, dict), f"structured_context.{name} rows must be objects")
                rows.append({key: deepcopy(item[key]) for key in fields if key in item})
            return rows

        deployment = context.get("deployment", {})
        _require(isinstance(deployment, dict), "structured_context.deployment must be an object")
        projected = {"deployment": {key: deepcopy(deployment[key]) for key in
                                     ("chain", "address", "block_number", "contract_role")
                                     if key in deployment}}
        for name, fields in (
            ("locations", ("path", "contract", "function", "start_line", "end_line", "role")),
            ("evidence", ("id", "kind", "path", "start_line", "end_line", "quote", "supports")),
            ("qualifications", ("kind", "statement", "affects", "evidence_ids")),
        ):
            projected[name] = project_rows(context.get(name, []), fields, name)
        if "bindings" in context:
            projected["bindings"] = project_rows(
                context["bindings"],
                ("path", "contract", "role", "chain", "address", "block_number",
                 "execution_context", "storage_context", "context", "evidence_ids"),
                "bindings")
        return projected

    def call(stage, payload):
        if stage in {"match", "match_lenient"}:
            _require(set(payload) == {"report_blocks", "reference", "calibration_examples"},
                     "Unexpected match payload fields")
            ref = payload["reference"]
            reference = {key: deepcopy(ref[key]) for key in _REFERENCE_FACT_FIELDS if key in ref}
            _require("id" in reference and "description" in reference,
                     "Match payload lacks reference facts")
            if "structured_context" in reference:
                reference["structured_context"] = project_structured_context(reference["structured_context"])
            safe = {"report_blocks": project_blocks(payload["report_blocks"]),
                    "reference": reference,
                    "calibration_examples": project_examples(payload["calibration_examples"])}
        elif stage == "normalize":
            _require(set(payload) == {"report_blocks"}, "Unexpected normalize payload fields")
            safe = {"report_blocks": project_blocks(payload["report_blocks"])}
        elif stage == "align":
            _require(set(payload) == {"report_blocks", "findings", "known_matches"},
                     "Unexpected align payload fields")
            safe = {"report_blocks": project_blocks(payload["report_blocks"]),
                    "findings": project_findings(payload["findings"]),
                    "known_matches": project_known_matches(payload["known_matches"])}
        elif stage == "screen":
            _require(set(payload) == {"finding", "sources", "neutral_context"},
                     "Unexpected screen payload fields")
            finding = payload["finding"]
            _require(isinstance(finding, dict) and
                     {"id", "summary", "root_cause", "in_scope", "evidence"} <= set(finding),
                     "Malformed screen finding")
            _require(isinstance(payload["neutral_context"], str), "neutral_context must be text")
            safe = {"finding": project_findings([finding])[0],
                    "sources": project_sources(payload["sources"]),
                    "neutral_context": deepcopy(payload["neutral_context"])}
        else:
            raise ValueError(f"Unknown Judge stage: {stage}")
        return ask(stage, safe)
    return call


def _strict_subset_result(bundle: dict, accepted: list[dict], registry,
                          readiness: dict, ask) -> dict:
    """Run only strict/lenient reference matching for an incomplete GT case."""
    report_blocks = deepcopy(bundle["report_blocks"])
    for block in report_blocks:
        _require(isinstance(block, dict), "Report blocks must be objects")
    sources = deepcopy(bundle["sources"])
    result = {
        "schema_version": 4, "protocol_id": PROTOCOL_ID,
        "case_id": bundle["case_id"], "detector_run_id": bundle["detector_run_id"],
        "identity": deepcopy(bundle.get("identity", {})),
        "report_blocks": report_blocks, "sources": sources,
        "reference_context": deepcopy(accepted),
        "matching_context": {"report_blocks": deepcopy(report_blocks),
                             "references": deepcopy(accepted), "sources": deepcopy(sources)},
        "reference_registry": deepcopy(registry), "gt_readiness": deepcopy(readiness),
        "findings": [], "alignment": [], "references": [], "lenient_references": [],
        "raw_matching": {"strict": [], "lenient": []}, "errors": [],
        "extraction_status": "withheld_by_gt_readiness", "alignment_status": "withheld_by_gt_readiness",
        "counting_conflicts": [], "extraction_coverage_gaps": [],
        "disagreement_resolutions": [], "finding_review_history": [], "matching_review_history": [],
        "gt_readiness_status": readiness["status"],
    }
    if not report_blocks:
        for ref in accepted:
            row = {"reference_id": ref["id"], "decision": "not_matched",
                   "reason": "Completed detector run contains no final report blocks.",
                   "report_evidence": []}
            result["references"].append(deepcopy(row))
            result["lenient_references"].append(deepcopy(row))
            result["raw_matching"]["strict"].append(deepcopy(row))
            result["raw_matching"]["lenient"].append(deepcopy(row))
    else:
        safe_ask = _safe_ask(ask)
        examples = bundle.get("calibration", {}).get("examples", [])
        for ref in accepted:
            for stage, rubric, target in (("match", "strict", "references"),
                                           ("match_lenient", "lenient", "lenient_references")):
                rubric_examples = [e for e in examples if e.get("rubric") == rubric]
                try:
                    row = v6._ask_one_match(safe_ask, stage, ref, report_blocks, rubric_examples)
                except Exception as error:
                    row = {"reference_id": ref["id"], "decision": "evaluation_incomplete",
                           "reason": "Matching stage failed validation or transport", "report_evidence": []}
                    result["errors"].append({"stage": stage, "reference_id": ref["id"],
                                             "error_type": type(error).__name__, "message": str(error)})
                result[target].append(deepcopy(row))
                result["raw_matching"]["strict" if target == "references" else "lenient"].append(deepcopy(row))
    result["counting_conflicts"] = v6._known_evidence_conflicts(
        [r for r in result["references"] if r["decision"] == "matched"], report_blocks)
    result["matching_metrics"] = {
        "strict_raw": v6._metric(result["raw_matching"]["strict"]),
        "lenient_raw": v6._metric(result["raw_matching"]["lenient"]),
        "strict": v6._metric(result["references"]),
        "lenient": v6._metric(result["lenient_references"]),
    }
    result["summary"] = _summarize_incomplete(result)
    return result


def _summarize_incomplete(result: dict) -> dict:
    strict = v6._metric(result["references"])
    lenient = v6._metric(result["lenient_references"])
    raw_strict = v6._metric(result["raw_matching"]["strict"])
    raw_lenient = v6._metric(result["raw_matching"]["lenient"])
    ready_subset = {
        "reference_count": strict["total"],
        "strict": strict,
        "lenient": lenient,
        "strict_raw": raw_strict,
        "lenient_raw": raw_lenient,
    }
    summary = v6.summarize(result)
    summary.update({
        "status": "gt_not_ready", "gt_readiness_status": result["gt_readiness"]["status"],
        "known_recall_status": "incomplete_ground_truth",
        "known_recall": None, "known_recall_effective_candidate": None,
        "known_tp": strict["detected"], "known_fn": None,
        "known_reference_total": result["gt_readiness"]["total"],
        "known_reference_unresolved": None,
        "known_recall_raw": None,
        "strict_matching_status": "incomplete_ground_truth",
        "strict_matching_final": False,
        "lenient_matching_status": "incomplete_ground_truth",
        "lenient_recall": None,
        "extra_findings_status": "withheld_by_gt_readiness",
        "extra_tp": 0, "fp": 0, "precision": None, "precision_is_final": False,
        "precision_status": "withheld_by_gt_readiness",
        "ready_subset_metrics": ready_subset,
        "withheld_reference_count": result["gt_readiness"]["withheld"],
        "accepted_reference_count": result["gt_readiness"]["accepted"],
        "evaluation_error_count": len(result["errors"]),
        "counting_conflict_count": len(result["counting_conflicts"]),
        "extra_attribution_final": False,
    })
    return summary


def evaluate(bundle: dict, ask) -> dict:
    """Evaluate only references explicitly admitted by the program-side registry."""
    accepted, registry, readiness = _validate_bundle(bundle)
    if readiness["status"] == "ready":
        safe_bundle = deepcopy(bundle)
        safe_bundle["references"] = deepcopy(accepted)
        result = v6.evaluate(safe_bundle, _safe_ask(ask))
        result["schema_version"] = 4
        result["protocol_id"] = PROTOCOL_ID
        result["reference_registry"] = deepcopy(bundle["reference_registry"])
        result["gt_readiness"] = deepcopy(readiness)
        result["gt_readiness_status"] = "ready"
        result["summary"]["gt_readiness_status"] = "ready"
        return result
    return _strict_subset_result(bundle, accepted, bundle["reference_registry"], readiness, ask)


def _validate_v7_result(result: dict) -> tuple[dict, bool]:
    _require(isinstance(result, dict) and result.get("protocol_id") == PROTOCOL_ID,
             "Review requires a v7 result")
    _require(isinstance(result.get("gt_readiness"), dict), "v7 result lacks GT readiness")
    _require(isinstance(result.get("reference_registry"), (dict, list)), "v7 result lacks reference registry")
    registry = _registry_rows(result["reference_registry"])
    refs = result.get("reference_context", [])
    _require(isinstance(refs, list), "v7 result reference context is invalid")
    expected = {rid for rid, row in registry.items() if _is_accepted(row)}
    _require({r.get("id") for r in refs} == expected,
             "v7 result admitted references disagree with registry")
    _require({r.get("reference_id") for r in result.get("references", [])} == expected
             and {r.get("reference_id") for r in result.get("lenient_references", [])} == expected,
             "v7 matching rows disagree with admitted references")
    readiness = result["gt_readiness"]
    statuses = readiness.get("accepted_review_statuses")
    _require(all(isinstance(row.get("review_status"), str) for row in registry.values()),
             "v7 result registry has invalid review status")
    _require(isinstance(statuses, list) and all(isinstance(s, str) for s in statuses)
             and len(statuses) == len(set(statuses)),
             "v7 result accepted review status allowlist is invalid")
    _require(bool(statuses) and set(statuses) <= _ALLOWED_REVIEW_STATUSES,
             "v7 result accepted review status allowlist uses disallowed statuses")
    _require(all(registry[rid]["review_status"] in statuses for rid in expected),
             "v7 result admitted status is outside the configured allowlist")
    for name, expected_count in (("total", len(registry)), ("accepted", len(expected)),
                                 ("withheld", len(registry) - len(expected))):
        value = readiness.get(name)
        _require(type(value) is int and value == expected_count,
                 "v7 result readiness counters disagree with registry")
    _require(readiness.get("status") == ("not_ready" if not expected else
             "ready" if len(expected) == len(registry) else "partial"),
             "v7 result readiness status disagrees with registry")
    ready = readiness["status"] == "ready"
    return registry, ready


def _as_v6(result: dict) -> dict:
    clone = deepcopy(result)
    clone["protocol_id"] = v6.PROTOCOL_ID
    return clone


def _from_v6(updated: dict, original: dict) -> dict:
    updated["protocol_id"] = PROTOCOL_ID
    updated["reference_registry"] = deepcopy(original["reference_registry"])
    updated["gt_readiness"] = deepcopy(original["gt_readiness"])
    updated["gt_readiness_status"] = original["gt_readiness"]["status"]
    if original["gt_readiness"]["status"] != "ready":
        updated["summary"] = _summarize_incomplete(updated)
    else:
        updated["summary"]["gt_readiness_status"] = "ready"
    return updated


def apply_reviews(result: dict, review: dict) -> dict:
    _, ready = _validate_v7_result(result)
    _require(ready, "Extra-finding review is disabled while any GT reference is withheld")
    return _from_v6(v6.apply_reviews(_as_v6(result), review), result)


def apply_matching_reviews(result: dict, review: dict) -> dict:
    _validate_v7_result(result)
    return _from_v6(v6.apply_matching_reviews(_as_v6(result), review), result)


def resolve_disagreements(result: dict, review: dict) -> dict:
    _validate_v7_result(result)
    return _from_v6(v6.resolve_disagreements(_as_v6(result), review), result)


def apply_findings_review(result: dict, review: dict) -> dict:
    _, ready = _validate_v7_result(result)
    _require(ready, "Finding/extra review is disabled while any GT reference is withheld")
    return _from_v6(v6.apply_findings_review(_as_v6(result), review), result)

