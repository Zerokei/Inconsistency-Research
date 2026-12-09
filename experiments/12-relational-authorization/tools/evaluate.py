#!/usr/bin/env python3
"""Offline strict evaluator for experiment 12.

No model is called. Detector output is not semantically matched to a case or GT
by string similarity. A separate adjudication file must explicitly attribute
findings to canonical GTs and classify every extra report. Missing decisions
remain unknown; extra findings are never automatically false positives.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
DEFAULT_SPEC = HERE / "evaluation" / "quickset-v1.json"
DEFAULT_INPUT_INDEX = HERE / "inputs" / "index.json"

GT_DECISIONS = {"hit", "miss", "unknown"}
DECISION_BASIS = {"human_review", "frozen_rule"}
FINDING_DISPOSITIONS = {
    "matched_gt",
    "duplicate_of",
    "confirmed_fp",
    "negative_control",
    "out_of_scope_non_ac",
    "unresolved_extra",
}


class EvaluationError(ValueError):
    """Malformed or inconsistent offline evaluation input."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise EvaluationError(f"cannot read JSON {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise EvaluationError(f"expected a JSON object: {path}")
    return value


def _spec_by_sample(spec: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if spec.get("schema_version") != 1 or spec.get("counting_unit") != "canonical_ground_truth":
        raise EvaluationError("unsupported Quick-5 evaluation spec")
    groups = spec.get("groups")
    if not isinstance(groups, list):
        raise EvaluationError("Quick-5 groups must be a list")
    result: dict[str, dict[str, Any]] = {}
    gt_ids: set[str] = set()
    for group in groups:
        sample_id = group.get("sample_id")
        if not isinstance(sample_id, str) or sample_id in result:
            raise EvaluationError(f"missing or duplicate sample_id: {sample_id!r}")
        if not isinstance(group.get("ground_truth"), list):
            raise EvaluationError(f"ground_truth must be a list for {sample_id}")
        for gt in group["ground_truth"]:
            gt_id = gt.get("gt_id")
            if not isinstance(gt_id, str) or gt_id in gt_ids:
                raise EvaluationError(f"missing or duplicate canonical gt_id: {gt_id!r}")
            gt_ids.add(gt_id)
        result[sample_id] = group
    return result


def _input_source_index(index: dict[str, Any], sample_id: str) -> dict[str, dict[str, Any]]:
    groups = {item.get("sample_id"): item for item in index.get("groups", [])}
    group = groups.get(sample_id)
    if not group:
        raise EvaluationError(f"prepared input index has no sample {sample_id}")
    source_map: dict[str, dict[str, Any]] = {}
    for source in group.get("sources", []):
        display_name = source.get("display_name")
        if not isinstance(display_name, str) or display_name in source_map:
            raise EvaluationError(f"missing or duplicate display_name in {sample_id}")
        path = (ROOT / source["registered_path"]).resolve()
        allowed = (ROOT / "datasets" / "test_cases").resolve()
        try:
            path.relative_to(allowed)
        except ValueError as exc:
            raise EvaluationError(f"registered source escaped test_cases: {path}") from exc
        content = path.read_bytes()
        if sha256(content) != source.get("sha256"):
            raise EvaluationError(f"registered source hash drift: {source['registered_path']}")
        lines = content.decode("utf-8", errors="strict").splitlines()
        if len(lines) != source.get("line_count"):
            raise EvaluationError(f"registered source line-count drift: {source['registered_path']}")
        source_map[display_name] = {**source, "path": path, "lines": lines}
    return source_map


def validate_source_refs(findings: list[dict[str, Any]], sources: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Check citation shape/range and exact quote occurrence in registered source."""
    issues: list[dict[str, Any]] = []
    for finding in findings:
        finding_id = finding.get("finding_id")
        refs = finding.get("source_refs")
        if not isinstance(refs, list) or not refs:
            issues.append({"finding_id": finding_id, "issue": "missing_source_refs"})
            continue
        for index, ref in enumerate(refs):
            file_name = ref.get("file")
            source = sources.get(file_name)
            if source is None:
                issues.append({"finding_id": finding_id, "ref_index": index, "issue": "unknown_source_file", "file": file_name})
                continue
            start, end = ref.get("start_line"), ref.get("end_line")
            if (not isinstance(start, int) or isinstance(start, bool)
                    or not isinstance(end, int) or isinstance(end, bool)
                    or start < 1 or end < start or end > source["line_count"]):
                issues.append({"finding_id": finding_id, "ref_index": index, "issue": "line_range_out_of_bounds", "file": file_name})
                continue
            quote = ref.get("quote")
            if not isinstance(quote, str) or not quote.strip():
                issues.append({"finding_id": finding_id, "ref_index": index, "issue": "empty_quote", "file": file_name})
                continue
            excerpt = "\n".join(source["lines"][start - 1:end])
            if quote.strip() not in excerpt:
                issues.append({
                    "finding_id": finding_id,
                    "ref_index": index,
                    "issue": "quote_not_exactly_in_cited_lines",
                    "file": file_name,
                    "start_line": start,
                    "end_line": end,
                })
    return issues


def _required_symbols_present(gt: dict[str, Any], findings: list[dict[str, Any]], linked_ids: list[str]) -> dict[str, Any]:
    by_id = {finding.get("finding_id"): finding for finding in findings}
    text = "\n".join(
        json.dumps(by_id[finding_id], ensure_ascii=False)
        for finding_id in linked_ids if finding_id in by_id
    )
    symbols = gt.get("required_symbols", [])
    present = [symbol for symbol in symbols if symbol in text]
    missing = [symbol for symbol in symbols if symbol not in text]
    # This is a diagnostic only. Symbol mention is neither sufficient nor
    # required proof of a strict root-cause match.
    return {"present": present, "missing": missing, "diagnostic_only": True}


def evaluate(
    sample_id: str,
    detection: dict[str, Any],
    adjudication: dict[str, Any],
    *,
    spec: dict[str, Any] | None = None,
    input_index: dict[str, Any] | None = None,
) -> dict[str, Any]:
    spec = spec or _read_json(DEFAULT_SPEC)
    input_index = input_index or _read_json(DEFAULT_INPUT_INDEX)
    groups = _spec_by_sample(spec)
    if sample_id not in groups:
        raise EvaluationError(f"unknown sample_id: {sample_id}")
    if adjudication.get("schema_version") != 1 or adjudication.get("sample_id") != sample_id:
        raise EvaluationError("adjudication schema_version/sample_id mismatch")
    group = groups[sample_id]
    gt_list = group["ground_truth"]
    gt_by_id = {item["gt_id"]: item for item in gt_list}
    findings = detection.get("findings")
    if not isinstance(findings, list):
        raise EvaluationError("detection.findings must be a list")
    finding_by_id: dict[str, dict[str, Any]] = {}
    for finding in findings:
        finding_id = finding.get("finding_id")
        if not isinstance(finding_id, str) or not finding_id or finding_id in finding_by_id:
            raise EvaluationError(f"missing or duplicate finding_id: {finding_id!r}")
        finding_by_id[finding_id] = finding

    reviewer_default = adjudication.get("reviewer")
    gt_decisions: dict[str, dict[str, Any]] = {}
    for decision in adjudication.get("gt_decisions", []):
        gt_id = decision.get("gt_id")
        if gt_id not in gt_by_id:
            raise EvaluationError(f"adjudication references noncanonical GT: {gt_id!r}")
        if gt_id in gt_decisions:
            raise EvaluationError(f"duplicate GT adjudication: {gt_id}")
        status = decision.get("decision")
        if status not in GT_DECISIONS:
            raise EvaluationError(f"invalid GT decision for {gt_id}: {status!r}")
        basis = decision.get("basis")
        if basis not in DECISION_BASIS:
            raise EvaluationError(f"explicit basis required for GT decision {gt_id}")
        reviewer = decision.get("reviewer", reviewer_default)
        rationale = decision.get("rationale")
        if not isinstance(reviewer, str) or not reviewer.strip() or not isinstance(rationale, str) or not rationale.strip():
            raise EvaluationError(f"reviewer and rationale required for GT decision {gt_id}")
        linked = decision.get("finding_ids", [])
        if not isinstance(linked, list) or len(linked) != len(set(linked)):
            raise EvaluationError(f"finding_ids must be a unique list for {gt_id}")
        unknown_ids = sorted(set(linked) - set(finding_by_id))
        if unknown_ids:
            raise EvaluationError(f"unknown finding IDs for {gt_id}: {unknown_ids}")
        if status == "hit" and not linked:
            raise EvaluationError(f"hit requires at least one explicitly matched finding: {gt_id}")
        if status == "miss" and linked:
            raise EvaluationError(f"miss cannot list matched findings: {gt_id}")
        gt_decisions[gt_id] = {
            "decision": status,
            "finding_ids": linked,
            "basis": basis,
            "reviewer": reviewer,
            "rationale": rationale,
        }

    # An omitted canonical decision is explicitly retained in the unknown
    # denominator rather than inferred from absence of a model finding.
    for gt_id in gt_by_id:
        if gt_id not in gt_decisions:
            gt_decisions[gt_id] = {
                "decision": "unknown",
                "finding_ids": [],
                "basis": "not_adjudicated",
                "reviewer": None,
                "rationale": "No explicit adjudication supplied.",
            }

    dispositions: dict[str, dict[str, Any]] = {}
    for item in adjudication.get("finding_dispositions", []):
        finding_id = item.get("finding_id")
        if finding_id not in finding_by_id:
            raise EvaluationError(f"disposition references unknown finding: {finding_id!r}")
        if finding_id in dispositions:
            raise EvaluationError(f"duplicate finding disposition: {finding_id}")
        disposition = item.get("disposition")
        if disposition not in FINDING_DISPOSITIONS:
            raise EvaluationError(f"invalid disposition for {finding_id}: {disposition!r}")
        basis = item.get("basis")
        if basis not in DECISION_BASIS:
            raise EvaluationError(f"explicit basis required for disposition {finding_id}")
        reviewer = item.get("reviewer", reviewer_default)
        rationale = item.get("rationale")
        if not isinstance(reviewer, str) or not reviewer.strip() or not isinstance(rationale, str) or not rationale.strip():
            raise EvaluationError(f"reviewer and rationale required for disposition {finding_id}")
        gt_id = item.get("gt_id")
        if disposition == "matched_gt":
            if gt_id not in gt_by_id:
                raise EvaluationError(f"matched_gt requires a canonical gt_id: {finding_id}")
            linked_decision = gt_decisions[gt_id]
            if linked_decision["decision"] != "hit" or finding_id not in linked_decision["finding_ids"]:
                raise EvaluationError(f"finding disposition and GT hit attribution disagree: {finding_id} -> {gt_id}")
        elif gt_id is not None:
            raise EvaluationError(f"gt_id is only valid for matched_gt disposition: {finding_id}")
        if disposition == "duplicate_of":
            duplicate_target = item.get("duplicate_finding_id")
            if duplicate_target not in finding_by_id or duplicate_target == finding_id:
                raise EvaluationError(f"duplicate_of requires another existing finding: {finding_id}")
            item["duplicate_finding_id"] = duplicate_target
        elif item.get("duplicate_finding_id") is not None:
            raise EvaluationError(f"duplicate_finding_id only valid for duplicate_of: {finding_id}")
        if disposition == "negative_control":
            control_id = item.get("control_id")
            control_texts = group.get("negative_controls", [])
            if not isinstance(control_id, str) or not control_id.startswith(f"{sample_id}/NC-"):
                raise EvaluationError(f"negative_control needs a sample-scoped control_id: {finding_id}")
            if not isinstance(item.get("control_rationale"), str) or not item["control_rationale"].strip():
                raise EvaluationError(f"negative_control needs an explicit control_rationale: {finding_id}")
            # The free-text control is recorded for review. This does not assert
            # that the full project is a clean negative.
            if not control_texts:
                raise EvaluationError(f"sample has no registered negative-control assertions: {sample_id}")
        elif item.get("control_id") is not None or item.get("control_rationale") is not None:
            raise EvaluationError(f"control fields only valid for negative_control: {finding_id}")
        if disposition == "confirmed_fp" and basis != "human_review":
            raise EvaluationError(f"confirmed_fp must be backed by an explicit human review: {finding_id}")
        if disposition == "unresolved_extra" and gt_id is not None:
            raise EvaluationError(f"unresolved_extra cannot claim a GT: {finding_id}")
        dispositions[finding_id] = {
            "disposition": disposition,
            "gt_id": gt_id,
            "duplicate_finding_id": item.get("duplicate_finding_id"),
            "control_id": item.get("control_id"),
            "basis": basis,
            "reviewer": reviewer,
            "rationale": rationale,
        }

    # Findings without explicit dispositions are unresolved, never FP by default.
    for finding_id in finding_by_id:
        if finding_id not in dispositions:
            dispositions[finding_id] = {
                "disposition": "unresolved_extra",
                "gt_id": None,
                "duplicate_finding_id": None,
                "control_id": None,
                "basis": "not_adjudicated",
                "reviewer": None,
                "rationale": "No explicit finding disposition supplied.",
            }

    for gt_id, decision in gt_decisions.items():
        if decision["decision"] == "hit":
            for finding_id in decision["finding_ids"]:
                attribution = dispositions[finding_id]
                if attribution["disposition"] != "matched_gt" or attribution["gt_id"] != gt_id:
                    raise EvaluationError(
                        f"hit mapping must have matching matched_gt disposition: {finding_id} -> {gt_id}"
                    )
    for finding_id, disposition in dispositions.items():
        if disposition["disposition"] == "matched_gt":
            decision = gt_decisions[disposition["gt_id"]]
            if decision["decision"] != "hit" or finding_id not in decision["finding_ids"]:
                raise EvaluationError(
                    f"matched_gt disposition must appear in canonical GT hit mapping: {finding_id}"
                )

    all_sources = _input_source_index(input_index, sample_id)
    source_ref_issues = validate_source_refs(findings, all_sources)
    symbol_diagnostics = {}
    for gt_id, decision in gt_decisions.items():
        symbol_diagnostics[gt_id] = _required_symbols_present(
            gt_by_id[gt_id], findings, decision["finding_ids"]
        )

    counts = Counter(item["decision"] for item in gt_decisions.values())
    disposition_counts = Counter(item["disposition"] for item in dispositions.values())
    total_gt = len(gt_by_id)
    if counts["hit"] + counts["miss"] + counts["unknown"] != total_gt:
        raise EvaluationError("canonical GT accounting invariant failed")
    return {
        "schema_version": 1,
        "sample_id": sample_id,
        "counting_unit": "canonical_ground_truth",
        "canonical_gt_total": total_gt,
        "canonical_gt": {
            "tp": counts["hit"],
            "fn": counts["miss"],
            "unknown": counts["unknown"],
            "invariant": f"{counts['hit']} + {counts['miss']} + {counts['unknown']} = {total_gt}",
            "decisions": gt_decisions,
        },
        "findings": {
            "reported": len(findings),
            "dispositions": dict(sorted(disposition_counts.items())),
            "false_positives": disposition_counts["confirmed_fp"],
            "unresolved_extra": disposition_counts["unresolved_extra"],
            "items": dispositions,
        },
        "negative_control_reviews": adjudication.get("negative_control_reviews", []),
        "diagnostics": {
            "source_ref_issues": source_ref_issues,
            "required_symbol_mentions": symbol_diagnostics,
            "note": "Citation checks and symbol mentions do not establish semantic truth; GT attribution requires the explicit adjudication above.",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", required=True)
    parser.add_argument("--detection", required=True, type=Path)
    parser.add_argument("--adjudication", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC)
    parser.add_argument("--input-index", type=Path, default=DEFAULT_INPUT_INDEX)
    args = parser.parse_args()
    detection = _read_json(args.detection)
    adjudication = _read_json(args.adjudication)
    spec = _read_json(args.spec)
    input_index = _read_json(args.input_index)
    result = evaluate(args.sample, detection, adjudication, spec=spec, input_index=input_index)
    output = (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as handle:
        handle.write(output)
    print(json.dumps({
        "sample_id": args.sample,
        "canonical_gt_total": result["canonical_gt_total"],
        "tp": result["canonical_gt"]["tp"],
        "fn": result["canonical_gt"]["fn"],
        "unknown": result["canonical_gt"]["unknown"],
        "fp": result["findings"]["false_positives"],
        "unresolved_extra": result["findings"]["unresolved_extra"],
        "output": str(args.output),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

