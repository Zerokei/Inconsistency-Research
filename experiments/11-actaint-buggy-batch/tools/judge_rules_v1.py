"""Versioned normalization/attribution contract; frozen v9 matching is reused.

Semantic identity is a Judge decision, never inferred from prose equality or
quotation overlap. Python checks identities, exact citations, explicit links
and coverage. No model transport, mutation of old modules, or implicit replay.
"""
from __future__ import annotations

from copy import deepcopy
import json

import judge_binary_screen_v1 as binary

legacy = binary.legacy
v9 = binary.v9
v6 = v9.v6
PROTOCOL_ID = "actaint-judge-rules-v1"
FINDING_FIELDS = ("id", "summary", "root_cause", "in_scope", "evidence")


def validate_extraction(data: dict, blocks: list) -> list[dict]:
    """Keep exact evidence/coverage gates; repeated prose is not an identity."""
    legacy.keys(data, "findings blocks")
    findings = legacy.unique_ids(data["findings"], "id")
    block_map = v6._block_map(blocks)
    legacy.require(list(findings) == [f"F-{n}" for n in range(1, len(findings) + 1)],
                   "Finding IDs must be consecutive")
    associations = {bid: set() for bid in block_map}
    identical_claims = set()
    for finding in findings.values():
        legacy.keys(finding, " ".join(FINDING_FIELDS))
        legacy.text(finding["summary"])
        legacy.text(finding["root_cause"])
        legacy.require(type(finding["in_scope"]) is bool, "in_scope must be boolean")
        evidence = v6._validate_report_evidence(finding["evidence"], block_map)
        # An exact duplicate row has no distinguishing claim or evidence. Equal
        # root_cause prose alone, even across functions, is explicitly allowed.
        identity = {k: finding[k] for k in ("summary", "root_cause", "in_scope")}
        identity["evidence"] = sorted(evidence, key=lambda e: (e["block_id"], e["quote"]))
        fingerprint = json.dumps(identity, ensure_ascii=False, sort_keys=True)
        legacy.require(fingerprint not in identical_claims,
                       "Exact duplicate normalized claim; merge identical rows")
        identical_claims.add(fingerprint)
        for item in evidence:
            associations[item["block_id"]].add(finding["id"])
    coverage = legacy.unique_ids(data["blocks"], "block_id")
    legacy.require(set(coverage) == set(block_map), "Extraction must account for every report block")
    for bid, row in coverage.items():
        legacy.keys(row, "block_id finding_ids reason")
        legacy.text(row["reason"])
        legacy.array(row["finding_ids"])
        legacy.require(all(isinstance(fid, str) for fid in row["finding_ids"]), "Invalid finding ID")
        legacy.require(len(set(row["finding_ids"])) == len(row["finding_ids"]), "Duplicate block finding ID")
        legacy.require(set(row["finding_ids"]) == associations[bid], "Block coverage disagrees with evidence")
    return deepcopy(list(findings.values()))


def _reference_facts(reference: dict) -> dict:
    """Use the same allowlist as the matcher, without dispatching any model."""
    return v9._safe_ask(lambda stage, payload: payload["reference"])("match", {
        "report_blocks": [], "reference": reference, "calibration_examples": []})


def alignment_input(findings: list, matches: list, blocks: list, references: list) -> dict:
    """GT facts are available only for already matched references at this stage."""
    ref_map = legacy.unique_ids(references, "id")
    match_map = legacy.unique_ids(matches, "reference_id")
    legacy.require(set(match_map) == set(ref_map), "Alignment references disagree with matching")
    known = []
    for rid, row in match_map.items():
        if row["decision"] == "matched":
            v6.validate_raw_matching(row, ref_map[rid], blocks)
            known.append({"reference_id": rid, "report_evidence": deepcopy(row["report_evidence"]),
                          "reference": _reference_facts(ref_map[rid])})
    # Reuse the v9 projection to exclude statuses, notes, provenance and metadata.
    safe = v9._safe_ask(lambda stage, payload: payload)("align", {
        "report_blocks": blocks, "findings": [f for f in findings if f["in_scope"]],
        "known_matches": known})
    safe["known_matches"] = known
    return safe


def _index(value, rows: list, message: str) -> None:
    legacy.require(type(value) is int and 0 <= value < len(rows), message)


def validate_alignment(data: dict, findings: list, matches: list, blocks: list) -> list[dict]:
    """Validate explicit evidence bridges, not semantic similarity heuristics.

Indexes bind each end of a bridge to an independently verified quotation.
The same_root_cause explanation is the model's semantic assertion, not a
programmatic proof that the two reported claims describe the same bug.
"""
    legacy.keys(data, "findings")
    rows = legacy.unique_ids(data["findings"], "finding_id")
    in_scope = {f["id"]: f for f in findings if f["in_scope"]}
    legacy.require(list(rows) == list(in_scope), "Alignment must cover every in-scope finding in order")
    block_map = v6._block_map(blocks)
    match_map = legacy.unique_ids(matches, "reference_id")
    hits = {rid: row for rid, row in match_map.items() if row["decision"] == "matched"}
    for match in hits.values():
        v6._validate_report_evidence(match["report_evidence"], block_map)
    for fid, row in rows.items():
        legacy.keys(row, "finding_id relation reference_ids reason evidence_links additional_claims")
        finding = in_scope[fid]
        v6._validate_report_evidence(finding["evidence"], block_map)
        legacy.text(row["reason"])
        relation, refs = row["relation"], row["reference_ids"]
        legacy.require(relation in {"known", "unmatched", "mixed", "unresolved"}, "Invalid finding relation")
        legacy.array(refs)
        legacy.require(all(isinstance(rid, str) for rid in refs), "Reference IDs must be strings")
        legacy.require(len(refs) == len(set(refs)) and set(refs) <= set(hits),
                       "Alignment may cite only unique strict-matched references")
        if relation == "known":
            legacy.require(len(refs) == 1, "An atomic known finding maps to one reference")
        elif relation == "mixed":
            legacy.require(bool(refs), "Mixed finding needs a known reference")
        elif relation == "unmatched":
            legacy.require(not refs, "An unmatched finding cannot cite known references")
        legacy.array(row["evidence_links"])
        legacy.array(row["additional_claims"])
        if relation in {"known", "mixed"}:
            linked, seen = set(), set()
            for link in row["evidence_links"]:
                legacy.keys(link, "reference_id finding_evidence_index match_evidence_index same_root_cause")
                rid = link["reference_id"]
                legacy.require(rid in refs, "Evidence link cites an unassigned reference")
                _index(link["finding_evidence_index"], finding["evidence"], "Invalid finding evidence index")
                _index(link["match_evidence_index"], hits[rid]["report_evidence"], "Invalid match evidence index")
                legacy.text(link["same_root_cause"])
                key = (rid, link["finding_evidence_index"], link["match_evidence_index"])
                legacy.require(key not in seen, "Duplicate evidence link")
                seen.add(key)
                linked.add(rid)
            legacy.require(linked == set(refs), "Every known reference needs an explicit evidence link")
        else:
            legacy.require(not row["evidence_links"], "Unmatched/unresolved rows cannot assert known links")
        if relation == "mixed":
            legacy.require(bool(row["additional_claims"]), "Mixed requires a separately repairable additional claim")
            for claim in row["additional_claims"]:
                legacy.keys(claim, "root_cause evidence_indices independent_fix_reason")
                legacy.text(claim["root_cause"])
                legacy.text(claim["independent_fix_reason"])
                indices = claim["evidence_indices"]
                legacy.array(indices)
                legacy.require(bool(indices), "Additional claim needs report evidence")
                for index in indices:
                    _index(index, finding["evidence"], "Invalid additional claim evidence index")
                legacy.require(len(indices) == len(set(indices)), "Duplicate additional evidence index")
        else:
            legacy.require(not row["additional_claims"], "Only mixed rows may assert additional claims")
    return deepcopy(list(rows.values()))


def evaluate(bundle: dict, ask) -> dict:
    """Future runner: new rules + v9 matching + source-only binary screening.

All calls are injected. Each stage is attempted once, with no repair/retry loop.
Frozen old results cannot be promoted through this entry without a new run.
"""
    references, registry, readiness = v9._validate_bundle(bundle)
    binary._checked_sources(bundle)
    if readiness["status"] != "ready":
        result = binary.evaluate(bundle, ask)
        result["rules_protocol_id"] = PROTOCOL_ID
        return result
    blocks = deepcopy(bundle["report_blocks"])
    safe_ask = v9._safe_ask(ask)
    result = {
        "schema_version": 4, "protocol_id": v9.PROTOCOL_ID,
        "rules_protocol_id": PROTOCOL_ID,
        "case_id": bundle["case_id"], "detector_run_id": bundle["detector_run_id"],
        "identity": deepcopy(bundle.get("identity", {})), "sources": deepcopy(bundle["sources"]),
        "report_blocks": blocks, "reference_context": deepcopy(references),
        "matching_context": {"report_blocks": deepcopy(blocks), "references": deepcopy(references),
                             "sources": deepcopy(bundle["sources"])},
        "reference_registry": deepcopy(bundle["reference_registry"]),
        "gt_readiness": readiness, "gt_readiness_status": "ready",
        "findings": [], "alignment": [], "references": [], "lenient_references": [],
        "raw_matching": {"strict": [], "lenient": []}, "errors": [],
        "extraction_status": "not_started", "alignment_status": "not_started",
        "calibration": deepcopy(bundle.get("calibration", {"version": "none", "examples": []})),
        "counting_conflicts": [], "extraction_coverage_gaps": [],
        "disagreement_resolutions": [], "finding_review_history": [], "matching_review_history": [],
    }
    for reference in references:
        for stage, rubric, target in (("match", "strict", "references"),
                                      ("match_lenient", "lenient", "lenient_references")):
            if not blocks:
                row = {"reference_id": reference["id"], "decision": "not_matched",
                       "reason": "Completed detector run contains no final report blocks.", "report_evidence": []}
            else:
                try:
                    examples = [e for e in result["calibration"].get("examples", []) if e.get("rubric") == rubric]
                    row = v6._ask_one_match(safe_ask, stage, reference, blocks, examples)
                except Exception as error:
                    row = {"reference_id": reference["id"], "decision": "evaluation_incomplete",
                           "reason": "Matching stage failed validation or transport", "report_evidence": []}
                    result["errors"].append({"stage": stage, "reference_id": reference["id"],
                                             "error_type": type(error).__name__, "message": str(error)})
            result[target].append(deepcopy(row))
            result["raw_matching"][rubric].append(deepcopy(row))
    result["counting_conflicts"] = v6._known_evidence_conflicts(
        [r for r in result["references"] if r["decision"] == "matched"], blocks)
    try:
        extraction = safe_ask("normalize", {"report_blocks": blocks}) if blocks else {"findings": [], "blocks": []}
        result["findings"] = validate_extraction(extraction, blocks)
        result["extraction"] = deepcopy(extraction)
        result["extraction_status"] = "complete"
    except Exception as error:
        result["extraction_status"] = "failed"
        result["errors"].append({"stage": "normalize", "error_type": type(error).__name__, "message": str(error)})
    if result["extraction_status"] == "complete":
        try:
            payload = alignment_input(result["findings"], result["references"], blocks, references)
            aligned = ask("align", deepcopy(payload)) if payload["findings"] else {"findings": []}
            result["alignment_input"] = deepcopy(payload)
            result["alignment"] = validate_alignment(aligned, result["findings"], result["references"], blocks)
            result["alignment_status"] = "complete"
        except Exception as error:
            result["alignment_status"] = "failed"
            result["errors"].append({"stage": "align", "error_type": type(error).__name__, "message": str(error)})
    aligned_refs = {rid for row in result["alignment"] if row["relation"] == "known" for rid in row["reference_ids"]}
    result["extraction_coverage_gaps"] = [
        {"reference_id": row["reference_id"], "report_evidence": deepcopy(row["report_evidence"])}
        for row in result["references"] if row["decision"] == "matched" and row["reference_id"] not in aligned_refs]
    v6._set_finding_statuses(result)
    strict_ready = (all(row["decision"] in {"matched", "not_matched"} for row in result["references"])
                    and not result["counting_conflicts"])
    screens = {}
    for finding in result["findings"]:
        if finding["status"] != "screening_required":
            continue
        if not strict_ready:
            finding["status"] = "alignment_unresolved"
            continue
        try:
            reply = safe_ask("screen", {
                "finding": {k: deepcopy(finding[k]) for k in FINDING_FIELDS},
                "sources": v6._source_lines(bundle["sources"]),
                "neutral_context": bundle.get("neutral_context", "")})
            binary.validate_screening(reply, bundle["sources"])
            screens[finding["id"]] = deepcopy(reply)
            finding["screening"] = binary._as_legacy_reply(reply)
            finding["screening_status"] = legacy.SCREEN_STATUSES[finding["screening"]["decision"]]
            finding["status"] = finding["screening_status"]
        except Exception as error:
            finding["status"] = finding["screening_status"] = "evaluation_incomplete"
            result["errors"].append({"stage": "screen", "finding_id": finding["id"],
                                     "error_type": type(error).__name__, "message": str(error)})
    result["summary"] = v6.summarize(result)
    result["summary"]["gt_readiness_status"] = "ready"
    return binary.project_result(result, screen_replies=screens)
