"""Pure validation, staged adjudication and counting for experiment 10."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
import re


SCREEN_STATUSES = {
    "supported_serious": "extra_pending_review",
    "apparently_invalid": "screened_rejected",
    "no_supported_serious_harm": "screened_non_serious",
    "insufficient_evidence": "screening_unresolved",
}
REVIEWABLE = set(SCREEN_STATUSES.values()) | {
    "extra_tp", "fp", "out_of_scope", "unresolved", "evaluation_incomplete", "screening_required",
}
FINAL_REVIEW = {"extra_tp", "fp", "out_of_scope", "unresolved"}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def keys(value, expected: str) -> None:
    require(isinstance(value, dict) and set(value) == set(expected.split()),
            f"Expected exact object keys: {expected}")


def text(value) -> None:
    require(isinstance(value, str) and bool(value.strip()), "Expected nonempty text")


def array(value) -> None:
    require(isinstance(value, list), "Expected a list")


def unique_ids(rows: list, field: str) -> dict:
    array(rows)
    require(all(isinstance(row, dict) and isinstance(row.get(field), str) for row in rows),
            f"Every row needs {field}")
    result = {row[field]: row for row in rows}
    require(len(result) == len(rows), f"Duplicate {field}")
    return result


def validate_extraction(data: dict, blocks: list) -> list[dict]:
    keys(data, "findings blocks")
    findings = unique_ids(data["findings"], "id")
    block_map = unique_ids(blocks, "id")
    require(list(findings) == [f"F-{n}" for n in range(1, len(findings) + 1)],
            "Finding IDs must be consecutive")
    associations = {bid: set() for bid in block_map}
    root_causes = set()
    for finding in findings.values():
        keys(finding, "id summary root_cause in_scope evidence")
        text(finding["summary"])
        text(finding["root_cause"])
        require(type(finding["in_scope"]) is bool, "in_scope must be boolean")
        root = re.sub(r"\s+", " ", finding["root_cause"]).strip().casefold()
        require(root not in root_causes, "Duplicate normalized root cause")
        root_causes.add(root)
        array(finding["evidence"])
        require(bool(finding["evidence"]), "Finding needs verbatim report evidence")
        for evidence in finding["evidence"]:
            keys(evidence, "block_id quote")
            text(evidence["quote"])
            require(evidence["block_id"] in block_map, "Unknown report block")
            require(evidence["quote"] in block_map[evidence["block_id"]]["text"],
                    "Finding evidence is not a verbatim report substring")
            associations[evidence["block_id"]].add(finding["id"])
    coverage = unique_ids(data["blocks"], "block_id")
    require(set(coverage) == set(block_map), "Extraction must account for every report block")
    for bid, item in coverage.items():
        keys(item, "block_id finding_ids reason")
        text(item["reason"])
        array(item["finding_ids"])
        require(all(isinstance(fid, str) for fid in item["finding_ids"]), "Invalid finding ID")
        require(len(set(item["finding_ids"])) == len(item["finding_ids"]), "Duplicate block finding ID")
        require(set(item["finding_ids"]) == associations[bid], "Block coverage disagrees with evidence")
    return list(findings.values())


def validate_matching(data: dict, references: list, findings: list, report_blocks: list | None = None,
                      rubric: str = "strict") -> list[dict]:
    require(rubric in {"strict", "lenient"}, "Invalid matching rubric")
    keys(data, "references")
    rows = unique_ids(data["references"], "reference_id")
    require(set(rows) == {r["id"] for r in references}, "Match must account for every known reference")
    finding_map = {f["id"]: f for f in findings if f["in_scope"]}
    blocks = {b["id"]: b["text"] for b in report_blocks} if report_blocks is not None else None
    claimed = set()
    for row in rows.values():
        keys(row, "reference_id decision finding_ids reason report_evidence")
        text(row["reason"])
        require(row["decision"] in {"matched", "not_matched"}, "Match decision must be matched or not_matched")
        array(row["finding_ids"])
        array(row["report_evidence"])
        require(all(isinstance(fid, str) for fid in row["finding_ids"]), "Invalid matched finding ID")
        fids = set(row["finding_ids"])
        require(len(fids) == len(row["finding_ids"]), "Duplicate matched finding ID")
        if row["decision"] != "matched":
            require(not fids and not row["report_evidence"], "Non-match cannot claim finding evidence")
            continue
        require(bool(fids) and fids <= set(finding_map), "Match needs existing in-scope findings")
        if rubric == "strict":
            require(not claimed.intersection(fids), "Atomic finding cannot match distinct GT root causes")
        claimed.update(fids)
        cited = set()
        for evidence in row["report_evidence"]:
            keys(evidence, "finding_id quote")
            fid = evidence["finding_id"]
            require(fid in fids, "Evidence cites an unmatched finding")
            text(evidence["quote"])
            evidence_texts = [blocks[e["block_id"]] if blocks is not None else e["quote"]
                              for e in finding_map[fid]["evidence"]]
            require(any(evidence["quote"] in value for value in evidence_texts),
                    "Match evidence is not verbatim text from a report block associated with this finding")
            cited.add(fid)
        require(cited == fids, "Each matched finding needs report evidence")
    return [rows[r["id"]] for r in references]


def validate_source_evidence(evidence_list: list, sources: list) -> None:
    array(evidence_list)
    source_map = {s["path"]: s["text"].splitlines() for s in sources}
    for evidence in evidence_list:
        keys(evidence, "source_path start_line end_line quote")
        require(evidence["source_path"] in source_map, "Citation is outside detector source snapshot")
        start, end = evidence["start_line"], evidence["end_line"]
        lines = source_map[evidence["source_path"]]
        require(type(start) is int and type(end) is int and 1 <= start <= end <= len(lines),
                "Invalid original source line range")
        text(evidence["quote"])
        require(evidence["quote"] in "\n".join(lines[start - 1:end]),
                "Citation quote does not occur in the claimed source lines")


def validate_screening(data: dict, sources: list) -> dict:
    keys(data, "decision reason authorization_boundary guard_analysis attack_path impact preconditions source_evidence")
    require(data["decision"] in SCREEN_STATUSES, "Invalid screening decision")
    for field in ("reason", "authorization_boundary", "guard_analysis", "attack_path", "impact"):
        text(data[field])
    array(data["preconditions"])
    for condition in data["preconditions"]:
        text(condition)
    array(data["source_evidence"])
    if data["decision"] != "insufficient_evidence":
        require(bool(data["source_evidence"]), "Decisive screening needs source evidence")
    validate_source_evidence(data["source_evidence"], sources)
    return data


def reference_metrics(rows: list) -> dict:
    detected = sum(r["decision"] == "matched" for r in rows)
    missed = sum(r["decision"] == "not_matched" for r in rows)
    complete = detected + missed == len(rows)
    return {"detected": detected, "missed": missed, "total": len(rows),
            "unresolved": len(rows) - detected - missed, "complete": complete,
            "recall": detected / len(rows) if rows and complete else None}


def refresh_disagreements(result: dict) -> None:
    if "raw_matching" not in result:
        return
    raw = result["raw_matching"]
    effective = {"strict": {r["reference_id"]: r for r in result["references"]},
                 "lenient": {r["reference_id"]: r for r in result["lenient_references"]}}
    reviewed = {r["reference_id"] for review in result.get("matching_review_history", [])
                for r in review["decisions"]}
    def difference(left: dict, right: dict) -> str | None:
        if any(row["decision"] not in {"matched", "not_matched"} for row in (left, right)):
            return None
        if left["decision"] != right["decision"]:
            return "strict_only" if left["decision"] == "matched" else "lenient_only"
        if set(left["finding_ids"]) != set(right["finding_ids"]):
            return "finding_set_difference"
        return None
    differences = []
    for strict, lenient in zip(raw["strict"], raw["lenient"], strict=True):
        rid = strict["reference_id"]
        current = {rubric: deepcopy(rows[rid]) for rubric, rows in effective.items()}
        raw_kind = difference(strict, lenient)
        effective_kind = difference(current["strict"], current["lenient"])
        if raw_kind is None and effective_kind is None:
            continue  # Operational failures alone are not semantic disagreements.
        unresolved = any(row["decision"] not in {"matched", "not_matched"} for row in current.values())
        differences.append({"reference_id": rid, "kind": raw_kind or effective_kind,
                            "origin": "raw_judges" if raw_kind else "human_review",
                            "effective_kind": effective_kind,
                            "raw": {"strict": deepcopy(strict), "lenient": deepcopy(lenient)},
                            "effective": current,
                            "review_status": "unresolved" if unresolved else "reviewed" if rid in reviewed else "pending"})
    result["disagreements"] = differences
    result["matching_metrics"] = {
        "strict_raw": reference_metrics(raw["strict"]), "lenient_raw": reference_metrics(raw["lenient"]),
        "strict": reference_metrics(result["references"]), "lenient": reference_metrics(result["lenient_references"]),
    }


def summarize(result: dict) -> dict:
    references, findings = result["references"], result["findings"]
    known_tp = sum(r["decision"] == "matched" for r in references)
    known_fn = sum(r["decision"] == "not_matched" for r in references)
    matching_complete = all(r["decision"] in {"matched", "not_matched"} for r in references)
    counts = Counter(f["status"] for f in findings)
    names = ("extra_pending_review", "extra_tp", "fp", "screened_rejected", "screened_non_serious",
             "screening_unresolved", "out_of_scope", "unresolved", "evaluation_incomplete",
             "screening_required", "matching_review_unresolved")
    summary = {name: counts[name] for name in names}
    summary.update(known_tp=known_tp, known_fn=known_fn,
                   known_reference_total=len(references),
                   known_reference_unresolved=len(references) - known_tp - known_fn)
    # Several reports of one GT root cause are one TP. Extra roots were deduplicated
    # before matching; user decisions do not change the frozen recall denominator.
    true_count = known_tp + counts["extra_tp"]
    denominator = true_count + counts["fp"]
    unadjudicated = sum(f["in_scope"] and f["status"] != "known_tp"
                       and f.get("human_review", {}).get("decision") not in {"extra_tp", "fp", "out_of_scope"}
                       for f in findings)
    primary_incomplete = any(e["stage"] != "match_lenient" for e in result["errors"]) or not matching_complete
    lenient_complete = all(r["decision"] in {"matched", "not_matched"}
                           for r in result.get("lenient_references", []))
    pipeline_incomplete = bool(result["errors"]) or not matching_complete or not lenient_complete
    summary.update(
        known_recall=known_tp / len(references) if references and matching_complete else None,
        adjudicated_precision=true_count / denominator if denominator and matching_complete else None,
        unadjudicated_findings=unadjudicated,
        precision_is_final=bool(denominator) and not primary_incomplete and unadjudicated == 0,
        matching_complete=matching_complete,
        evaluation_error_count=len(result["errors"]),
        status="evaluation_incomplete" if pipeline_incomplete else "completed",
    )
    if "raw_matching" in result:
        refresh_disagreements(result)
        summary.update(primary_rubric="strict", auxiliary_rubric="lenient",
                       lenient_matching_complete=lenient_complete,
                       lenient_recall=result["matching_metrics"]["lenient"]["recall"],
                       disagreement_count=len(result["disagreements"]),
                       disagreements_pending=sum(d["review_status"] != "reviewed" for d in result["disagreements"]))
        summary["strict_matching_is_final"] = matching_complete and lenient_complete and summary["disagreements_pending"] == 0
        if not summary["strict_matching_is_final"]:
            summary["precision_is_final"] = False
    return summary


def evaluate(bundle: dict, ask) -> dict:
    """ask(stage, payload) returns parsed JSON. Failures never become normal misses."""
    result = {
        "schema_version": 2, "protocol_id": "actaint-evaluation-v5",
        "case_id": bundle["case_id"], "detector_run_id": bundle["detector_run_id"],
        "findings": [], "references": [
            {"reference_id": r["id"], "decision": "evaluation_incomplete", "reason": "Not evaluated"}
            for r in bundle["references"]
        ], "errors": [],
    }
    result["lenient_references"] = deepcopy(result["references"])
    result["raw_matching"] = {"strict": deepcopy(result["references"]), "lenient": deepcopy(result["references"])}
    result["matching_context"] = {k: deepcopy(bundle[k]) for k in ("report_blocks", "references", "sources")}
    result["calibration"] = deepcopy(bundle.get("calibration", {"version": "none", "examples": []}))
    stage = "normalize"
    try:
        if bundle["report_blocks"]:
            extraction = ask(stage, {"report_blocks": bundle["report_blocks"]})
            result["extraction"] = extraction
            result["findings"] = deepcopy(validate_extraction(extraction, bundle["report_blocks"]))
        for finding in result["findings"]:
            finding["status"] = "evaluation_incomplete" if finding["in_scope"] else "out_of_scope"
        in_scope = [f for f in result["findings"] if f["in_scope"]]
    except Exception as error:
        result["errors"].append({"stage": stage, "error_type": type(error).__name__, "message": str(error)})
        result["summary"] = summarize(result)
        return result

    for rubric, stage, field in (("strict", "match", "references"), ("lenient", "match_lenient", "lenient_references")):
        try:
            if in_scope:
                payload = {
                    "report_blocks": bundle["report_blocks"], "references": bundle["references"],
                    "findings": [{k: v for k, v in f.items() if k != "status"} for f in in_scope],
                    "calibration_examples": [e for e in result["calibration"]["examples"] if e["rubric"] == rubric],
                }
                matched = ask(stage, deepcopy(payload))
                rows = validate_matching(matched, bundle["references"], in_scope, bundle["report_blocks"], rubric)
            else:
                rows = [{"reference_id": r["id"], "decision": "not_matched", "finding_ids": [],
                         "reason": "Completed report contains no final in-scope finding", "report_evidence": []}
                        for r in bundle["references"]]
            result[field] = deepcopy(rows)
            result["raw_matching"][rubric] = deepcopy(rows)
        except Exception as error:
            result["errors"].append({"stage": stage, "error_type": type(error).__name__, "message": str(error)})

    matches = {fid: r["reference_id"] for r in result["references"]
               if r["decision"] == "matched" for fid in r["finding_ids"]}
    if any(r["decision"] not in {"matched", "not_matched"} for r in result["references"]):
        result["summary"] = summarize(result)
        return result  # Lenient never substitutes for a failed primary match.
    numbered_sources = [
        {"path": s["path"], "numbered_source": "\n".join(
            f"{n}: {line}" for n, line in enumerate(s["text"].splitlines(), 1))}
        for s in bundle["sources"]
    ]
    for finding in result["findings"]:
        if not finding["in_scope"]:
            continue
        if finding["id"] in matches:
            finding.update(status="known_tp", reference_id=matches[finding["id"]])
            continue
        try:
            screening = ask("screen", {
                "finding": {k: v for k, v in finding.items() if k != "status"},
                "sources": numbered_sources,
                "neutral_context": bundle.get("neutral_context", ""),
            })
            finding["screening"] = validate_screening(screening, bundle["sources"])
            finding["status"] = SCREEN_STATUSES[screening["decision"]]
            finding["screening_status"] = finding["status"]
        except Exception as error:
            finding["status"] = "evaluation_incomplete"
            finding["screening_status"] = finding["status"]
            result["errors"].append({"stage": "screen", "finding_id": finding["id"],
                                     "error_type": type(error).__name__, "message": str(error)})
    result["summary"] = summarize(result)
    return result


def apply_reviews(result: dict, review: dict) -> dict:
    """Apply an explicitly supplied human decision file; never rewrite the base result."""
    keys(review, "reviewer decisions")
    text(review["reviewer"])
    rows = unique_ids(review["decisions"], "finding_id")
    require(bool(rows), "Empty human review")
    if "raw_matching" in result:
        require(all(r["decision"] in {"matched", "not_matched"} for r in result["references"]),
                "Resolve primary matching before adjudicating extra findings")
    updated = deepcopy(result)
    findings = {f["id"]: f for f in updated["findings"]}
    for fid, row in rows.items():
        keys(row, "finding_id decision reason")
        text(row["reason"])
        require(row["decision"] in FINAL_REVIEW, "Invalid human decision")
        require(fid in findings, "Review cites an unknown finding")
        finding = findings[fid]
        require(finding["in_scope"] and finding["status"] in REVIEWABLE,
                "Review applies only to unmatched access-control findings")
        finding["human_review"] = {**row, "reviewer": review["reviewer"]}
        finding["status"] = row["decision"]
    updated.setdefault("review_history", []).append(deepcopy(review))
    updated["summary"] = summarize(updated)
    return updated
