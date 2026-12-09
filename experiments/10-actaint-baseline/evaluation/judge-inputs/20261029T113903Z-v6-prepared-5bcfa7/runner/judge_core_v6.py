"""Evaluation core v6: reference-first matching with independent finding alignment.

This module is deliberately separate from the frozen v1-v5 implementation.
It contains no model transport; ``ask`` is injected by the caller.
"""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
import hashlib
import json
import re

from judge_core import (
    SCREEN_STATUSES, array, keys, require, text, unique_ids,
    validate_extraction, validate_screening, validate_source_evidence,
)


PROTOCOL_ID = "actaint-evaluation-v6"
SCREEN_STATUS_NAMES = set(SCREEN_STATUSES.values()) | {
    "extra_tp", "fp", "out_of_scope", "unresolved", "evaluation_incomplete",
    "screening_required", "alignment_unresolved", "known_tp",
}
FINAL_EXTRA_REVIEW = {"extra_tp", "fp", "out_of_scope", "unresolved"}
REVIEW_CATEGORIES = {
    "equivalent_analysis", "detector_reasoning_error", "judge_misjudgment",
    "gt_issue", "cross_function_reporting", "rubric_difference", "other",
}


def _block_map(report_blocks: list[dict]) -> dict[str, dict]:
    blocks = unique_ids(report_blocks, "id")
    for block in blocks.values():
        text(block.get("text"))
    return blocks


def _validate_report_evidence(evidence: list, blocks: dict[str, dict]) -> list[dict]:
    array(evidence)
    require(bool(evidence), "A positive match needs report evidence")
    seen = set()
    normalized = []
    for item in evidence:
        keys(item, "block_id quote")
        require(item["block_id"] in blocks, "Unknown report block")
        text(item["quote"])
        require(item["quote"] in blocks[item["block_id"]]["text"],
                "Report evidence is not a verbatim substring of the cited block")
        key = (item["block_id"], item["quote"])
        require(key not in seen, "Duplicate report evidence")
        seen.add(key)
        normalized.append({"block_id": item["block_id"], "quote": item["quote"]})
    return normalized


def validate_raw_matching(data: dict, reference: dict, report_blocks: list[dict]) -> dict:
    """Validate one independent per-reference match response, with no finding IDs."""
    keys(data, "reference_id decision reason report_evidence")
    require(data["reference_id"] == reference["id"], "Match response has the wrong reference ID")
    require(data["decision"] in {"matched", "not_matched"}, "Match decision must be binary")
    text(data["reason"])
    blocks = _block_map(report_blocks)
    array(data["report_evidence"])
    if data["decision"] == "matched":
        evidence = _validate_report_evidence(data["report_evidence"], blocks)
    else:
        require(not data["report_evidence"], "A non-match cannot claim report evidence")
        evidence = []
    return {"reference_id": reference["id"], "decision": data["decision"],
            "reason": data["reason"], "report_evidence": evidence}


def _row_fingerprint(row: dict) -> str:
    raw = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def disagreement_digest(strict: dict, lenient: dict) -> str:
    """Bind an explicit resolution to both current effective judgments."""
    payload = {"strict": strict, "lenient": lenient}
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def _strict_map(strict_matches: list[dict], references: list[dict]) -> dict[str, dict]:
    rows = unique_ids(strict_matches, "reference_id")
    require(set(rows) == {r["id"] for r in references}, "Strict matches must cover every reference")
    return rows


def validate_alignment(data: dict, findings: list[dict], strict_matches: list[dict],
                       report_blocks: list[dict]) -> list[dict]:
    """Validate mapping of normalized findings to strict-known or novel roots."""
    keys(data, "findings")
    rows = unique_ids(data["findings"], "finding_id")
    in_scope = {f["id"]: f for f in findings if f["in_scope"]}
    require(set(rows) == set(in_scope), "Alignment must account for every in-scope finding exactly once")
    blocks = _block_map(report_blocks)
    matches = {r["reference_id"]: r for r in strict_matches}
    strict_hit_ids = {rid for rid, row in matches.items() if row["decision"] == "matched"}
    out = []
    for fid, row in rows.items():
        keys(row, "finding_id relation reference_ids reason")
        text(row["reason"])
        relation = row["relation"]
        require(relation in {"known", "unmatched", "mixed", "unresolved"}, "Invalid finding relation")
        array(row["reference_ids"])
        refs = row["reference_ids"]
        require(all(isinstance(rid, str) for rid in refs), "Reference IDs must be strings")
        require(len(refs) == len(set(refs)), "Duplicate reference ID in alignment")
        if relation in {"known", "mixed"}:
            require(bool(refs) and set(refs) <= strict_hit_ids,
                    "Known alignment may cite only strict-matched references")
            if relation == "known":
                require(len(refs) == 1, "An atomic known finding can map to exactly one reference")
        elif relation == "unmatched":
            require(not refs, "An unmatched finding cannot cite known references")
            for strict_row in strict_matches:
                if strict_row["decision"] != "matched":
                    continue
                for matched_evidence in strict_row["report_evidence"]:
                    if any(ev["block_id"] == matched_evidence["block_id"]
                           and (matched_evidence["quote"] in ev["quote"]
                                or ev["quote"] in matched_evidence["quote"])
                           for ev in in_scope[fid]["evidence"]):
                        raise ValueError("Unmatched finding reuses report evidence for a strict-known match")
        else:
            # Unresolved alignments may retain candidate IDs for human investigation,
            # but these IDs never count as matches or extras.
            require(set(refs) <= set(matches), "Unresolved alignment cites an unknown reference")
        out.append({"finding_id": fid, "relation": relation, "reference_ids": list(refs),
                    "reason": row["reason"]})

    # A finding aligned to a GT must include a report citation that is actually
    # associated with that normalized finding and was used by the strict match.
    # The alignment response itself has no citation field; establish this from the
    # match's exact evidence and normalized finding evidence.
    block_text = {bid: b["text"] for bid, b in blocks.items()}
    for row in out:
        if row["relation"] not in {"known", "mixed"}:
            continue
        finding = in_scope[row["finding_id"]]
        finding_evidence = finding["evidence"]
        for rid in row["reference_ids"]:
            match_evidence = matches[rid]["report_evidence"]
            related = False
            for cited in match_evidence:
                b_id, quote = cited["block_id"], cited["quote"]
                if any(ev["block_id"] == b_id and (quote in ev["quote"] or ev["quote"] in quote)
                       and quote in block_text[b_id] for ev in finding_evidence):
                    related = True
                    break
            require(related, "Known alignment is not linked to the matched report evidence")
    return [rows[fid] for fid in in_scope]


def _known_evidence_conflicts(strict_rows: list[dict], report_blocks: list[dict]) -> list[dict]:
    """Detect cross-GT evidence overlap and citations with ambiguous locations."""
    blocks = _block_map(report_blocks)
    citations = []
    conflicts = []
    for row in strict_rows:
        if row["decision"] != "matched":
            continue
        for evidence in row["report_evidence"]:
            block_id, quote = evidence["block_id"], evidence["quote"]
            body = blocks[block_id]["text"]
            locations = []
            start = 0
            while True:
                index = body.find(quote, start)
                if index < 0:
                    break
                locations.append([index, index + len(quote)])
                start = index + 1
            citations.append({"reference_id": row["reference_id"], "block_id": block_id,
                              "quote": quote, "locations": locations})

    seen = set()
    for index, left in enumerate(citations):
        for right in citations[index + 1:]:
            if left["reference_id"] == right["reference_id"] or left["block_id"] != right["block_id"]:
                continue
            overlaps = [(a, b) for a in left["locations"] for b in right["locations"]
                        if max(a[0], b[0]) < min(a[1], b[1])]
            if not overlaps:
                continue
            refs = tuple(sorted((left["reference_id"], right["reference_id"])))
            key = (left["block_id"], refs, tuple(sorted({tuple(x) for pair in overlaps for x in pair})))
            if key in seen:
                continue
            seen.add(key)
            conflict_type = ("ambiguous_location" if len(left["locations"]) != 1
                             or len(right["locations"]) != 1 else "overlapping_claims")
            conflicts.append({"type": conflict_type, "block_id": left["block_id"],
                              "reference_ids": list(refs),
                              "citations": [{"reference_id": left["reference_id"], "quote": left["quote"]},
                                            {"reference_id": right["reference_id"], "quote": right["quote"]}],
                              "overlapping_locations": [[max(a[0], b[0]), min(a[1], b[1])]
                                                         for a, b in overlaps]})
    return conflicts


def _finding_identity(finding: dict) -> str:
    return _row_fingerprint({key: finding[key] for key in ("id", "summary", "root_cause", "in_scope", "evidence")})


def _source_lines(sources: list[dict]) -> list[dict]:
    return [{"path": source["path"], "numbered_source": "\n".join(
        f"{n}: {line}" for n, line in enumerate(source["text"].splitlines(), 1))}
        for source in sources]


def _reference_rows(rows: list[dict], references: list[dict]) -> list[dict]:
    by_id = {row["reference_id"]: row for row in rows}
    return [deepcopy(by_id[ref["id"]]) for ref in references]


def _set_finding_statuses(result: dict) -> None:
    known_by_finding: dict[str, list[str]] = {}
    for row in result.get("alignment", []):
        if row["relation"] == "known":
            known_by_finding[row["finding_id"]] = row["reference_ids"]
    alignment_by_finding = {row["finding_id"]: row for row in result.get("alignment", [])}
    for finding in result.get("findings", []):
        finding.pop("reference_ids", None)
        if not finding["in_scope"]:
            finding["status"] = "out_of_scope"
            continue
        alignment = alignment_by_finding.get(finding["id"])
        if alignment is None or alignment["relation"] in {"mixed", "unresolved"}:
            finding["status"] = "alignment_unresolved"
        elif alignment["relation"] == "known":
            finding["status"] = "known_tp"
            finding["reference_ids"] = list(known_by_finding[finding["id"]])
        else:
            finding.pop("reference_ids", None)
            if finding.get("human_review", {}).get("decision") in FINAL_EXTRA_REVIEW:
                finding["status"] = finding["human_review"]["decision"]
            elif "screening_status" in finding:
                finding["status"] = finding["screening_status"]
            else:
                finding["status"] = "screening_required"


def _refresh_disagreements(result: dict) -> None:
    strict = {r["reference_id"]: r for r in result["references"]}
    lenient = {r["reference_id"]: r for r in result["lenient_references"]}
    raw_strict = {r["reference_id"]: r for r in result["raw_matching"]["strict"]}
    raw_lenient = {r["reference_id"]: r for r in result["raw_matching"]["lenient"]}
    resolved = {row["reference_id"]: row for row in result.get("disagreement_resolutions", [])}
    differences = []
    for rid in strict:
        s, l = strict[rid], lenient[rid]
        raw_s, raw_l = raw_strict[rid], raw_lenient[rid]
        raw_diff = raw_s["decision"] in {"matched", "not_matched"} and raw_l["decision"] in {"matched", "not_matched"} and raw_s["decision"] != raw_l["decision"]
        effective_diff = s["decision"] in {"matched", "not_matched"} and l["decision"] in {"matched", "not_matched"} and s["decision"] != l["decision"]
        raw_evidence_diff = (raw_s["decision"] == raw_l["decision"] == "matched"
                             and {(e["block_id"], e["quote"]) for e in raw_s["report_evidence"]}
                             != {(e["block_id"], e["quote"]) for e in raw_l["report_evidence"]})
        effective_evidence_diff = (s["decision"] == l["decision"] == "matched"
                                   and {(e["block_id"], e["quote"]) for e in s["report_evidence"]}
                                   != {(e["block_id"], e["quote"]) for e in l["report_evidence"]})
        operational = s["decision"] not in {"matched", "not_matched"} or l["decision"] not in {"matched", "not_matched"}
        if not raw_diff and not effective_diff and not raw_evidence_diff and not effective_evidence_diff and not operational:
            continue
        if operational:
            kind = "operational_incomplete"
            status = "unresolved"
        else:
            if effective_evidence_diff or (raw_evidence_diff and not effective_diff and not raw_diff):
                kind = "evidence_set_difference"
            else:
                direction = s if effective_diff else raw_s
                kind = "strict_only" if direction["decision"] == "matched" else "lenient_only"
            current_digest = disagreement_digest(s, l)
            resolution = resolved.get(rid)
            status = "reviewed" if resolution and resolution["digest"] == current_digest else "pending"
        differences.append({"reference_id": rid, "kind": kind, "raw": {"strict": deepcopy(raw_s), "lenient": deepcopy(raw_l)},
                            "effective": {"strict": deepcopy(s), "lenient": deepcopy(l)},
                            "digest": disagreement_digest(s, l), "review_status": status})
    result["disagreements"] = differences


def _metric(rows: list[dict]) -> dict:
    tp = sum(row["decision"] == "matched" for row in rows)
    fn = sum(row["decision"] == "not_matched" for row in rows)
    unresolved = len(rows) - tp - fn
    complete = unresolved == 0
    return {"detected": tp, "missed": fn, "total": len(rows), "unresolved": unresolved,
            "complete": complete, "recall": tp / len(rows) if rows and complete else None}


def summarize(result: dict) -> dict:
    strict = result["references"]
    lenient = result["lenient_references"]
    raw = result["raw_matching"]
    strict_raw = _metric(raw["strict"])
    lenient_raw = _metric(raw["lenient"])
    strict_metric = _metric(strict)
    lenient_metric = _metric(lenient)
    conflicts = result.get("counting_conflicts", [])
    gaps = result.get("extraction_coverage_gaps", [])
    errors = result.get("errors", [])
    findings = result.get("findings", [])
    counts = Counter(f.get("status", "evaluation_incomplete") for f in findings)
    known_tp = strict_metric["detected"]
    known_fn = strict_metric["missed"]
    strict_complete = strict_metric["complete"] and not conflicts
    lenient_complete = lenient_metric["complete"]

    extra_rows = [f for f in findings if f.get("in_scope") and f.get("status") != "known_tp"]
    extra_unadjudicated = sum(f.get("status") not in FINAL_EXTRA_REVIEW for f in extra_rows)
    unresolved_extra = sum(f.get("status") == "unresolved" for f in extra_rows)
    extraction_ok = result.get("extraction_status") == "complete"
    alignment_ok = result.get("alignment_status") == "complete"
    has_unresolved_alignment = any(row["relation"] in {"mixed", "unresolved"} for row in result.get("alignment", []))
    all_screened = all(f.get("status") not in {"screening_required", "evaluation_incomplete", "alignment_unresolved"}
                       for f in extra_rows)
    extra_complete = extraction_ok and alignment_ok and not has_unresolved_alignment and not gaps and all_screened
    if not strict_complete:
        extra_status = "incomplete_known_matching"
    elif not extraction_ok:
        extra_status = "incomplete_extraction"
    elif not alignment_ok:
        extra_status = "incomplete_alignment"
    elif has_unresolved_alignment:
        extra_status = "incomplete_alignment"
    elif gaps:
        extra_status = "incomplete_coverage_gaps"
    elif not all_screened:
        extra_status = "incomplete_screening"
    elif extra_unadjudicated or unresolved_extra:
        extra_status = "awaiting_human_review"
    else:
        extra_status = "complete"

    extra_tp = counts["extra_tp"]
    fp = counts["fp"]
    precision_denominator = known_tp + extra_tp + fp
    precision = (known_tp + extra_tp) / precision_denominator if precision_denominator else None
    precision_complete = (precision_denominator > 0 and strict_complete and extra_complete
                          and extra_unadjudicated == 0 and unresolved_extra == 0)
    if precision_denominator == 0 and extra_unadjudicated == 0 and unresolved_extra == 0:
        precision_status = "undefined_no_findings"
    else:
        precision_status = "complete" if precision_complete else (
            "incomplete_known_matching" if not strict_complete else
            "incomplete_extra_findings" if not extra_complete else "awaiting_human_review")
    raw_known_matches = sum(r["decision"] == "matched" for r in raw["strict"])
    raw_known_misses = sum(r["decision"] == "not_matched" for r in raw["strict"])
    _refresh_disagreements(result)
    pending_disagreements = sum(d["review_status"] != "reviewed" for d in result["disagreements"])
    semantic_disagreements_pending = sum(
        d["review_status"] != "reviewed" and d["kind"] in {"strict_only", "lenient_only", "evidence_set_difference"}
        for d in result["disagreements"])
    extra_attribution_final = (
        result.get("extraction_status") == "complete"
        and result.get("alignment_status") == "complete"
        and not gaps
        and not any(row["relation"] in {"mixed", "unresolved"} for row in result.get("alignment", []))
    )
    if pending_disagreements:
        precision_complete = False
        if precision_status == "complete":
            precision_status = "unresolved_scale_disagreements"
    result["matching_metrics"] = {
        "strict_raw": strict_raw, "lenient_raw": lenient_raw,
        "strict": strict_metric, "lenient": lenient_metric,
    }
    summary = {
        "primary_rubric": "strict", "auxiliary_rubric": "lenient",
        "known_tp": known_tp, "known_fn": known_fn, "known_reference_total": len(strict),
        "known_reference_unresolved": len(strict) - known_tp - known_fn,
        "known_recall": strict_metric["recall"] if strict_complete else None,
        "known_recall_effective_candidate": strict_metric["recall"],
        "known_recall_raw": raw_known_matches / len(strict) if strict and raw_known_matches + raw_known_misses == len(strict) else None,
        "known_recall_status": "complete" if strict_complete else "incomplete",
        "strict_matching_status": "complete" if strict_complete else "incomplete_or_counting_conflict",
        "strict_matching_final": strict_complete and semantic_disagreements_pending == 0,
        "extra_attribution_final": extra_attribution_final,
        "lenient_matching_status": "complete" if lenient_complete else "incomplete",
        "lenient_recall": lenient_metric["recall"],
        "counting_conflict_count": len(conflicts),
        "extraction_coverage_gap_count": len(gaps),
        "extra_findings_status": extra_status,
        "extra_tp": extra_tp, "fp": fp,
        "extra_unadjudicated": extra_unadjudicated,
        "extra_unresolved": unresolved_extra,
        "precision": precision if precision_complete else None,
        "precision_raw_adjudicated_subset": precision,
        "precision_status": precision_status,
        "precision_is_final": precision_complete,
        "evaluation_error_count": len(errors),
        "error_count_by_stage": dict(Counter(e["stage"] for e in errors)),
        "disagreement_count": len(result["disagreements"]),
        "disagreements_pending": pending_disagreements,
        "status": "completed" if strict_complete and lenient_complete and extra_complete and not pending_disagreements else "evaluation_incomplete",
    }
    return summary


def _ask_one_match(ask, stage: str, reference: dict, report_blocks: list, examples: list) -> dict:
    raw = ask(stage, {"report_blocks": deepcopy(report_blocks), "reference": deepcopy(reference),
                      "calibration_examples": deepcopy(examples)})
    return validate_raw_matching(raw, reference, report_blocks)


def evaluate(bundle: dict, ask) -> dict:
    """Run v6 stages. Match calls are per-reference and independent of extraction."""
    report_blocks = deepcopy(bundle["report_blocks"])
    references = deepcopy(bundle["references"])
    calibration = deepcopy(bundle.get("calibration", {"version": "none", "examples": []}))
    result = {
        "schema_version": 3, "protocol_id": PROTOCOL_ID,
        "case_id": bundle["case_id"], "detector_run_id": bundle["detector_run_id"],
        "identity": deepcopy(bundle.get("identity", {})),
        "report_blocks": report_blocks, "sources": deepcopy(bundle["sources"]),
        "reference_context": references,
        "matching_context": {"report_blocks": deepcopy(report_blocks), "references": deepcopy(references),
                             "sources": deepcopy(bundle["sources"])},
        "findings": [], "alignment": [], "references": [], "lenient_references": [],
        "raw_matching": {"strict": [], "lenient": []}, "errors": [],
        "extraction_status": "not_started", "alignment_status": "not_started",
        "calibration": calibration, "counting_conflicts": [], "extraction_coverage_gaps": [],
        "disagreement_resolutions": [], "finding_review_history": [], "matching_review_history": [],
    }
    examples = calibration.get("examples", [])
    if not report_blocks:
        for reference in references:
            for bucket in ("strict", "lenient"):
                row = {"reference_id": reference["id"], "decision": "not_matched",
                       "reason": "Completed detector run contains no final report blocks.",
                       "report_evidence": []}
                (result["references"] if bucket == "strict" else result["lenient_references"]).append(row)
                result["raw_matching"][bucket].append(deepcopy(row))
    else:
        for reference in references:
            for stage, rubric, bucket in (("match", "strict", "strict"),
                                          ("match_lenient", "lenient", "lenient")):
                rubric_examples = [e for e in examples if e.get("rubric") == rubric]
                try:
                    row = _ask_one_match(ask, stage, reference, report_blocks, rubric_examples)
                except Exception as error:
                    row = {"reference_id": reference["id"], "decision": "evaluation_incomplete",
                           "reason": "Matching stage failed validation or transport", "report_evidence": []}
                    result["errors"].append({"stage": stage, "reference_id": reference["id"],
                                             "error_type": type(error).__name__, "message": str(error)})
                (result["references"] if bucket == "strict" else result["lenient_references"]).append(deepcopy(row))
                result["raw_matching"][bucket].append(deepcopy(row))

    strict_hits = [r for r in result["references"] if r["decision"] == "matched"]
    result["counting_conflicts"] = _known_evidence_conflicts(strict_hits, report_blocks)

    extraction = None
    result["extraction_status"] = "failed"
    if report_blocks:
        try:
            extraction = ask("normalize", {"report_blocks": deepcopy(report_blocks)})
            findings = validate_extraction(extraction, report_blocks)
            result["extraction"] = deepcopy(extraction)
            result["findings"] = deepcopy(findings)
            result["extraction_status"] = "complete"
        except Exception as error:
            result["errors"].append({"stage": "normalize", "error_type": type(error).__name__, "message": str(error)})
    else:
        result["extraction"] = {"findings": [], "blocks": []}
        result["findings"] = []
        result["extraction_status"] = "complete"

    for finding in result["findings"]:
        finding["status"] = "out_of_scope" if not finding["in_scope"] else "alignment_unresolved"

    in_scope = [f for f in result["findings"] if f["in_scope"]]
    if result["extraction_status"] == "complete":
        if in_scope:
            known_matches = [{"reference_id": row["reference_id"],
                              "report_evidence": deepcopy(row["report_evidence"])}
                             for row in result["references"] if row["decision"] == "matched"]
            try:
                aligned = ask("align", {"report_blocks": deepcopy(report_blocks),
                                         "findings": deepcopy(in_scope),
                                         "known_matches": known_matches})
                result["alignment"] = validate_alignment(aligned, result["findings"],
                                                         result["references"], report_blocks)
                result["alignment_status"] = "complete"
            except Exception as error:
                result["alignment_status"] = "failed"
                result["errors"].append({"stage": "align", "error_type": type(error).__name__, "message": str(error)})
        else:
            result["alignment"] = []
            result["alignment_status"] = "complete"

    alignment_by_id = {r["finding_id"]: r for r in result["alignment"]}
    aligned_refs = {rid for row in result["alignment"] if row["relation"] == "known" for rid in row["reference_ids"]}
    result["extraction_coverage_gaps"] = [
        {"reference_id": row["reference_id"], "report_evidence": deepcopy(row["report_evidence"])}
        for row in result["references"] if row["decision"] == "matched"
        and row["reference_id"] not in aligned_refs
    ]
    _set_finding_statuses(result)
    strict_ready = all(row["decision"] in {"matched", "not_matched"} for row in result["references"])
    strict_ready = strict_ready and not result["counting_conflicts"]
    if not strict_ready:
        for finding in result["findings"]:
            alignment = alignment_by_id.get(finding["id"])
            if finding["in_scope"] and alignment and alignment["relation"] == "unmatched":
                finding["status"] = "alignment_unresolved"

    if result["alignment_status"] == "complete" and strict_ready:
        numbered_sources = _source_lines(bundle["sources"])
        for finding in result["findings"]:
            alignment = alignment_by_id.get(finding["id"])
            if not finding["in_scope"] or not alignment or alignment["relation"] != "unmatched":
                continue
            try:
                screening = ask("screen", {
                    "finding": {k: deepcopy(v) for k, v in finding.items() if k != "status"},
                    "sources": numbered_sources,
                    "neutral_context": bundle.get("neutral_context", ""),
                })
                finding["screening"] = validate_screening(screening, bundle["sources"])
                finding["screening_status"] = SCREEN_STATUSES[screening["decision"]]
                finding["status"] = finding["screening_status"]
            except Exception as error:
                finding["status"] = "evaluation_incomplete"
                finding["screening_status"] = "evaluation_incomplete"
                result["errors"].append({"stage": "screen", "finding_id": finding["id"],
                                         "error_type": type(error).__name__, "message": str(error)})
    result["summary"] = summarize(result)
    return result


def apply_reviews(result: dict, review: dict) -> dict:
    """Apply human decisions to screened unmatched findings, preserving history."""
    require(result.get("protocol_id") == PROTOCOL_ID, "Extra review requires a v6 result")
    keys(review, "review_type reviewer decisions")
    require(review["review_type"] == "human", "Only explicit human reviews may adjudicate extras")
    text(review["reviewer"])
    decisions = unique_ids(review["decisions"], "finding_id")
    require(bool(decisions), "Empty human review")
    updated = deepcopy(result)
    if any(row["decision"] not in {"matched", "not_matched"} for row in updated["references"]):
        require(not decisions, "Resolve strict matching before reviewing extra findings")
    findings = {f["id"]: f for f in updated["findings"]}
    attribution = {row["finding_id"]: row["relation"] for row in updated.get("alignment", [])}
    for fid, row in decisions.items():
        keys(row, "finding_id decision reason")
        text(row["reason"])
        require(row["decision"] in FINAL_EXTRA_REVIEW, "Invalid extra-finding decision")
        require(fid in findings, "Review cites an unknown finding")
        finding = findings[fid]
        require(finding["in_scope"] and finding["status"] in SCREEN_STATUS_NAMES,
                "Review applies only to in-scope findings that are not known TPs")
        require(finding["status"] != "known_tp", "A known TP cannot be reviewed as an extra")
        require(attribution.get(fid) == "unmatched" and not updated.get("counting_conflicts"),
                "Resolve attribution and counting conflicts before adjudicating an extra root")
        finding["human_review"] = {**deepcopy(row), "reviewer": review["reviewer"]}
        finding["status"] = row["decision"]
    updated.setdefault("extra_review_history", []).append(deepcopy(review))
    updated["summary"] = summarize(updated)
    return updated


def apply_matching_reviews(result: dict, review: dict) -> dict:
    """Review per-reference outcomes; matching rows intentionally have no finding IDs."""
    require(result.get("protocol_id") == PROTOCOL_ID, "Matching review requires a v6 result")
    keys(review, "review_type reviewer decisions")
    require(review["review_type"] == "human", "Only explicit human reviews may update matching")
    text(review["reviewer"])
    array(review["decisions"])
    require(bool(review["decisions"]), "Empty matching review")
    updated = deepcopy(result)
    references = {r["id"]: r for r in updated["reference_context"]}
    seen = set()
    for row in review["decisions"]:
        keys(row, "reference_id rubric decision reason report_evidence source_evidence category")
        rid, rubric = row["reference_id"], row["rubric"]
        require(rid in references and rubric in {"strict", "lenient"}, "Invalid review reference or rubric")
        require((rid, rubric) not in seen, "Duplicate reference/rubric review")
        seen.add((rid, rubric))
        text(row["reason"])
        require(row["category"] in REVIEW_CATEGORIES, "Invalid matching-review category")
        decision = row["decision"]
        require(decision in {"matched", "not_matched", "unresolved"}, "Invalid human matching decision")
        require(not (row["category"] == "gt_issue" and decision != "unresolved"),
                "GT issues remain unresolved until a new reference version")
        validate_source_evidence(row["source_evidence"], updated["sources"])
        blocks = _block_map(updated["report_blocks"])
        if decision == "matched":
            evidence = _validate_report_evidence(row["report_evidence"], blocks)
            require(bool(row["source_evidence"]), "Resolved matching review requires source citations")
        else:
            require(not row["report_evidence"], "Non-match/unresolved review cannot claim report evidence")
            if decision == "not_matched":
                require(bool(row["source_evidence"]), "Resolved non-match review requires source citations")
            evidence = []
        target = updated["references"] if rubric == "strict" else updated["lenient_references"]
        new_row = {"reference_id": rid,
                   "decision": "human_unresolved" if decision == "unresolved" else decision,
                   "reason": row["reason"], "report_evidence": evidence}
        target[:] = [new_row if old["reference_id"] == rid else old for old in target]
    updated.setdefault("matching_review_history", []).append(deepcopy(review))
    # Recheck exact-evidence collisions after human updates.
    updated["counting_conflicts"] = _known_evidence_conflicts(
        [row for row in updated["references"] if row["decision"] == "matched"], updated["report_blocks"])
    strict_hits = {row["reference_id"] for row in updated["references"] if row["decision"] == "matched"}
    strict_evidence = [(evidence["block_id"], evidence["quote"])
                       for row in updated["references"] if row["decision"] == "matched"
                       for evidence in row["report_evidence"]]
    finding_map = {finding["id"]: finding for finding in updated["findings"]}
    for alignment in updated.get("alignment", []):
        finding = finding_map[alignment["finding_id"]]
        if alignment["relation"] == "known" and not set(alignment["reference_ids"]) <= strict_hits:
            alignment["relation"] = "unresolved"
            alignment["reason"] += " Human matching review changed a referenced strict outcome; realignment is required."
        elif alignment["relation"] == "unmatched":
            reused = any(ev["block_id"] == block_id and
                         (quote in ev["quote"] or ev["quote"] in quote)
                         for block_id, quote in strict_evidence for ev in finding["evidence"])
            if reused:
                alignment["relation"] = "unresolved"
                alignment["reason"] += " Human matching review made this report evidence a strict-known match; realignment is required."
    _set_finding_statuses(updated)
    aligned_refs = {rid for row in updated.get("alignment", []) if row["relation"] == "known"
                    for rid in row["reference_ids"]}
    updated["extraction_coverage_gaps"] = [
        {"reference_id": row["reference_id"], "report_evidence": deepcopy(row["report_evidence"])}
        for row in updated["references"] if row["decision"] == "matched"
        and row["reference_id"] not in aligned_refs
    ]
    updated["summary"] = summarize(updated)
    return updated


def resolve_disagreements(result: dict, review: dict) -> dict:
    """Explicitly close strict/lenient differences against a digest of both sides."""
    require(result.get("protocol_id") == PROTOCOL_ID, "Disagreement resolution requires a v6 result")
    keys(review, "review_type reviewer decisions")
    require(review["review_type"] == "human", "Only explicit human reviews may resolve disagreements")
    text(review["reviewer"])
    rows = unique_ids(review["decisions"], "reference_id")
    require(bool(rows), "Empty disagreement resolution")
    updated = deepcopy(result)
    strict = {r["reference_id"]: r for r in updated["references"]}
    lenient = {r["reference_id"]: r for r in updated["lenient_references"]}
    by_id = {d["reference_id"]: d for d in updated.get("disagreements", [])}
    for rid, row in rows.items():
        keys(row, "reference_id digest reason category")
        require(rid in by_id, "Reference has no current disagreement")
        text(row["reason"])
        require(row["category"] in REVIEW_CATEGORIES, "Invalid disagreement category")
        require(row["category"] != "gt_issue", "GT issue cannot be closed without a new reference version")
        require(strict[rid]["decision"] in {"matched", "not_matched"}
                and lenient[rid]["decision"] in {"matched", "not_matched"},
                "Both effective judgments must be resolved")
        current = disagreement_digest(strict[rid], lenient[rid])
        require(row["digest"] == current, "Disagreement digest is stale; review current effective judgments")
    for rid, row in rows.items():
        updated.setdefault("disagreement_resolutions", [])
        updated["disagreement_resolutions"] = [old for old in updated["disagreement_resolutions"]
                                                if old["reference_id"] != rid]
        updated["disagreement_resolutions"].append({
            "reference_id": rid, "digest": row["digest"], "reason": row["reason"],
            "category": row["category"], "reviewer": review["reviewer"],
        })
    updated.setdefault("disagreement_review_history", []).append(deepcopy(review))
    updated["summary"] = summarize(updated)
    return updated


def apply_findings_review(result: dict, review: dict) -> dict:
    """Replace extraction and alignment after a human repairs missed/split claims.

    Existing source screens and extra decisions survive only for byte-identical
    finding identities. New or edited roots must be screened/reviewed afresh.
    """
    require(result.get("protocol_id") == PROTOCOL_ID, "Finding review requires a v6 result")
    keys(review, "review_type reviewer extraction alignment reason")
    require(review["review_type"] == "human", "Only explicit human reviews may replace extraction/alignment")
    text(review["reviewer"])
    text(review["reason"])
    context = {"report_blocks": result["report_blocks"], "sources": result["sources"]}
    new_findings = validate_extraction(review["extraction"], context["report_blocks"])
    strict = result["references"]
    new_alignment = validate_alignment(review["alignment"], new_findings, strict, context["report_blocks"])
    updated = deepcopy(result)
    old = {f["id"]: f for f in result["findings"]}
    for finding in new_findings:
        previous = old.get(finding["id"])
        new_relation = next((row["relation"] for row in new_alignment if row["finding_id"] == finding["id"]),
                            "out_of_scope")
        if previous and new_relation == "unmatched" and _finding_identity(previous) == _finding_identity(finding):
            for key in ("screening", "screening_status", "human_review"):
                if key in previous:
                    finding[key] = deepcopy(previous[key])
    updated["findings"] = deepcopy(new_findings)
    updated["extraction"] = deepcopy(review["extraction"])
    updated["alignment"] = deepcopy(new_alignment)
    updated["extraction_status"] = "complete"
    updated["alignment_status"] = "complete"
    updated.setdefault("finding_review_history", []).append(deepcopy(review))
    _set_finding_statuses(updated)
    for finding in updated["findings"]:
        align = next((a for a in updated["alignment"] if a["finding_id"] == finding["id"]), None)
        if finding["in_scope"] and align and align["relation"] == "unmatched" and "screening_status" not in finding:
            finding["status"] = "screening_required"
    aligned_refs = {rid for row in new_alignment if row["relation"] == "known" for rid in row["reference_ids"]}
    updated["extraction_coverage_gaps"] = [
        {"reference_id": row["reference_id"], "report_evidence": deepcopy(row["report_evidence"])}
        for row in updated["references"] if row["decision"] == "matched" and row["reference_id"] not in aligned_refs
    ]
    updated["counting_conflicts"] = _known_evidence_conflicts(
        [row for row in updated["references"] if row["decision"] == "matched"], updated["report_blocks"])
    updated["summary"] = summarize(updated)
    return updated
