"""Source-grounded human matching reviews and versioned calibration examples."""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import re

from judge_core import (
    SCREEN_STATUSES, array, keys, require, summarize, text, unique_ids,
    validate_matching, validate_source_evidence,
)


CATEGORIES = {
    "equivalent_analysis", "detector_reasoning_error", "judge_misjudgment",
    "gt_issue", "cross_function_reporting", "rubric_difference", "other",
}


def validate_examples(library: dict) -> dict:
    keys(library, "schema_version version examples")
    require(library["schema_version"] == 1, "Unsupported calibration schema")
    text(library["version"])
    examples = unique_ids(library["examples"], "id")
    for example in examples.values():
        keys(example, "id rubric report_text reference_text decision explanation reviewer source_evidence review_result_sha256")
        for field in ("id", "report_text", "reference_text", "explanation", "reviewer"):
            text(example[field])
        require(example["rubric"] in {"strict", "lenient"}, "Example rubric must be strict or lenient")
        require(example["decision"] in {"matched", "not_matched"}, "Only resolved human judgments become examples")
        require(isinstance(example["review_result_sha256"], str)
                and re.fullmatch(r"[0-9a-f]{64}", example["review_result_sha256"]) is not None,
                "Example needs a source review-result SHA-256")
        array(example["source_evidence"])
        require(bool(example["source_evidence"]), "Example needs human-reviewed source evidence")
        for evidence in example["source_evidence"]:
            keys(evidence, "source_path start_line end_line quote")
            text(evidence["source_path"])
            text(evidence["quote"])
            require(type(evidence["start_line"]) is int and type(evidence["end_line"]) is int
                    and 1 <= evidence["start_line"] <= evidence["end_line"], "Invalid example line range")
    return library


def refresh_finding_statuses(result: dict) -> None:
    references = result["references"]
    matches = {fid: row["reference_id"] for row in references if row["decision"] == "matched"
               for fid in row["finding_ids"]}
    incomplete = any(row["decision"] not in {"matched", "not_matched"} for row in references)
    for finding in result["findings"]:
        if not finding["in_scope"]:
            continue
        finding.pop("reference_id", None)
        if finding["id"] in matches:
            finding.update(status="known_tp", reference_id=matches[finding["id"]])
        elif incomplete:
            finding["status"] = "matching_review_unresolved"
        elif finding.get("human_review", {}).get("decision") in {"extra_tp", "fp", "out_of_scope", "unresolved"}:
            finding["status"] = finding["human_review"]["decision"]
        elif "screening_status" in finding:
            finding["status"] = finding["screening_status"]
        elif "screening" in finding:
            finding["status"] = SCREEN_STATUSES[finding["screening"]["decision"]]
        else:
            # A former known TP newly judged unmatched has not been screened.
            finding["status"] = "screening_required"


def apply_matching_reviews(result: dict, review: dict) -> dict:
    require(result.get("protocol_id") == "actaint-evaluation-v5", "Matching review requires a v5 result")
    keys(review, "reviewer decisions")
    text(review["reviewer"])
    array(review["decisions"])
    require(bool(review["decisions"]), "Empty matching review")
    updated = deepcopy(result)
    context = result["matching_context"]
    references = {r["id"]: r for r in context["references"]}
    seen = set()
    for row in review["decisions"]:
        keys(row, "reference_id rubric decision finding_ids reason report_evidence source_evidence category")
        rid, rubric = row["reference_id"], row["rubric"]
        require(rid in references and rubric in {"strict", "lenient"}, "Invalid review reference or rubric")
        require((rid, rubric) not in seen, "Duplicate reference/rubric review")
        seen.add((rid, rubric))
        text(row["reason"])
        require(row["category"] in CATEGORIES, "Invalid matching-review category")
        require(row["decision"] in {"matched", "not_matched", "unresolved"}, "Invalid human matching decision")
        if row["category"] == "gt_issue":
            require(row["decision"] == "unresolved", "GT issues remain unresolved until a new reference version")
        validate_source_evidence(row["source_evidence"], context["sources"])
        new_row = {key: deepcopy(row[key]) for key in ("reference_id", "decision", "finding_ids", "reason", "report_evidence")}
        if row["decision"] == "unresolved":
            require(row["finding_ids"] == [] and row["report_evidence"] == [], "Unresolved review cannot claim a match")
            new_row["decision"] = "human_unresolved"
        else:
            require(bool(row["source_evidence"]), "Resolved human review requires source citations")
            validate_matching({"references": [new_row]}, [references[rid]], result["findings"],
                              context["report_blocks"], rubric)
        field = "references" if rubric == "strict" else "lenient_references"
        updated[field] = [new_row if old["reference_id"] == rid else old for old in updated[field]]
    # Validate all resolved rows together, including strict root-cause uniqueness.
    for rubric, field in (("strict", "references"), ("lenient", "lenient_references")):
        rows = [row for row in updated[field] if row["decision"] in {"matched", "not_matched"}]
        validate_matching({"references": rows}, [references[row["reference_id"]] for row in rows],
                          updated["findings"], context["report_blocks"], rubric)
    updated.setdefault("matching_review_history", []).append(deepcopy(review))
    refresh_finding_statuses(updated)
    updated["summary"] = summarize(updated)
    return updated


def export_examples(result: dict, result_sha256: str, base_library: dict, version: str) -> dict:
    validate_examples(base_library)
    text(version)
    require(version != base_library["version"], "Calibration changes require a new version")
    require(bool(result.get("matching_review_history")), "Examples require explicit human matching reviews")
    context = result["matching_context"]
    references = {r["id"]: r for r in context["references"]}
    latest = {}
    for review in result["matching_review_history"]:
        for row in review["decisions"]:
            latest[row["rubric"], row["reference_id"]] = (review["reviewer"], row)
    library = deepcopy(base_library)
    library["version"] = version
    existing = {example["id"] for example in library["examples"]}
    added = 0
    for (rubric, rid), (reviewer, row) in latest.items():
        if row["decision"] not in {"matched", "not_matched"} or row["category"] == "gt_issue":
            continue
        validate_source_evidence(row["source_evidence"], context["sources"])
        identifier = "E-" + hashlib.sha256(json.dumps([result_sha256, rubric, rid]).encode()).hexdigest()[:16]
        if identifier in existing:
            continue
        library["examples"].append({
            "id": identifier, "rubric": rubric,
            "report_text": "\n\n".join(block["text"] for block in context["report_blocks"]),
            "reference_text": references[rid]["description"], "decision": row["decision"],
            "explanation": row["reason"], "reviewer": reviewer,
            "source_evidence": deepcopy(row["source_evidence"]), "review_result_sha256": result_sha256,
        })
        existing.add(identifier)
        added += 1
    require(added > 0, "No new resolved human judgments to export")
    return validate_examples(library)
