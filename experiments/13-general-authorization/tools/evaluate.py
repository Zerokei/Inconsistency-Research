#!/usr/bin/env python3
"""Offline canonical-GT evaluation with explicit, provenance-labelled decisions.

No model or semantic string matcher is called. Failed/incomplete pipelines keep
the entire sample's GT denominator as unknown. An extra report is never FP by
default, and an agent review is never represented as a human decision.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
_schema_spec = importlib.util.spec_from_file_location("ac13_evaluation_schema", HERE / "tools/schema.py")
assert _schema_spec and _schema_spec.loader
schema = importlib.util.module_from_spec(_schema_spec)
_schema_spec.loader.exec_module(schema)

GT_DECISIONS = {"hit", "miss", "unknown"}
BASES = {"agent_source_review", "human_review", "frozen_rule"}
DISPOSITIONS = {"matched_gt", "duplicate_of", "confirmed_fp", "out_of_scope_non_ac", "unresolved_extra"}


class EvaluationError(ValueError):
    """Malformed identities, frozen evidence or explicit adjudications."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise EvaluationError(f"cannot read JSON {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise EvaluationError(f"expected a JSON object: {path}")
    return value


def _unique(items: list[dict[str, Any]], key: str, label: str) -> dict[str, dict[str, Any]]:
    if not isinstance(items, list):
        raise EvaluationError(f"{label} must be a list")
    result = {}
    for item in items:
        if not isinstance(item, dict):
            raise EvaluationError(f"{label} must contain objects")
        identity = item.get(key)
        if not isinstance(identity, str) or not identity.strip() or identity in result:
            raise EvaluationError(f"missing or duplicate {key} in {label}: {identity!r}")
        result[identity] = item
    return result


def _groups(spec: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if spec.get("schema_version") != 1 or spec.get("counting_unit") != "canonical_ground_truth":
        raise EvaluationError("unsupported canonical-GT spec")
    groups = _unique(spec.get("groups", []), "sample_id", "spec groups")
    ids = []
    for group in groups.values():
        ids.extend(_unique(group.get("ground_truth", []), "gt_id", "canonical GT"))
    if len(ids) != len(set(ids)):
        raise EvaluationError("canonical GT identity appears in multiple sample groups")
    return groups


def _review_provenance(item: dict[str, Any], adjudication: dict[str, Any]) -> dict[str, Any]:
    basis = item.get("basis")
    reviewer = item.get("reviewer", adjudication.get("reviewer"))
    rationale = item.get("rationale")
    if basis not in BASES or not isinstance(reviewer, str) or not reviewer.strip() or not isinstance(rationale, str) or not rationale.strip():
        raise EvaluationError("explicit supported basis, reviewer and rationale are required")
    kind = item.get("reviewer_kind", adjudication.get("reviewer_kind"))
    if basis == "agent_source_review":
        if kind not in {None, "agent"}:
            raise EvaluationError("agent_source_review cannot be labelled as a human/rule review")
        kind = "agent"
    elif basis == "human_review":
        reference = item.get("human_decision_reference", adjudication.get("human_decision_reference"))
        if kind != "human" or not isinstance(reference, str) or not reference.strip():
            raise EvaluationError("human_review requires human reviewer_kind and an explicit human decision reference")
        if any(word in reviewer.lower() for word in ("codex", "gpt-", "agent", "model")):
            raise EvaluationError("an agent/model reviewer cannot be labelled human_review")
    else:
        if kind not in {None, "rule"}:
            raise EvaluationError("frozen_rule cannot be labelled as a human/agent review")
        kind = "rule"
        reference = item.get("rule_reference", adjudication.get("rule_reference"))
        if not isinstance(reference, str) or not reference.strip():
            raise EvaluationError("frozen_rule requires a versioned rule_reference")
    result = {"basis": basis, "reviewer": reviewer, "reviewer_kind": kind, "rationale": rationale}
    for key in ("human_decision_reference", "rule_reference"):
        value = item.get(key, adjudication.get(key))
        if value is not None:
            result[key] = value
    return result


def _sources(index: dict[str, Any], sample_id: str, facts: dict[str, Any] | None = None) -> dict[str, str]:
    groups = _unique(index.get("groups", []), "sample_id", "input groups")
    if sample_id not in groups:
        raise EvaluationError(f"input index has no {sample_id}")
    result = {}
    for source in groups[sample_id].get("sources", []):
        display_name = source.get("display_name")
        identity = source.get("source_id")
        if identity is None and isinstance(display_name, str) and isinstance(source.get("sha256"), str):
            # Same content/name identity as the frozen facts-v1 source index.
            identity = "source-" + sha256((display_name + chr(0) + source["sha256"]).encode())[:16]
        if facts is not None:
            registered_ids = {item.get("source_id") for item in facts.get("sources", [])
                              if item.get("file") == display_name and item.get("source_sha256") == source.get("sha256")}
            if registered_ids and registered_ids != {identity}:
                raise EvaluationError("input/facts source identity mismatch")
        relative = source.get("registered_path", source.get("path"))
        if not isinstance(identity, str) or identity in result or not isinstance(relative, str) or Path(relative).is_absolute():
            raise EvaluationError("invalid/duplicate source identity or repository-relative path")
        path = (ROOT / relative).resolve()
        try:
            path.relative_to(ROOT.resolve())
        except ValueError as exc:
            raise EvaluationError("source path escapes repository") from exc
        raw = path.read_bytes()
        if sha256(raw) != source.get("sha256"):
            raise EvaluationError(f"source SHA-256 drift: {relative}")
        text = raw.decode("utf-8", errors="strict")
        if source.get("line_count") is not None and len(text.splitlines()) != source["line_count"]:
            raise EvaluationError(f"source line-count drift: {relative}")
        result[identity] = text
    return result


def _controls(group: dict[str, Any], adjudication: dict[str, Any]) -> list[dict[str, Any]]:
    controls = {}
    for position, item in enumerate(group.get("negative_controls", []), 1):
        if isinstance(item, str):
            control_id, text = f"{group['sample_id']}/NC-{position:03d}", item
        elif isinstance(item, dict):
            control_id, text = item.get("control_id"), item.get("claim", item.get("text"))
        else:
            raise EvaluationError("invalid registered negative control")
        if not isinstance(control_id, str) or control_id in controls or not isinstance(text, str) or not text.strip():
            raise EvaluationError("missing/duplicate registered control identity or text")
        controls[control_id] = text
    reviews = _unique(adjudication.get("negative_control_reviews", []), "control_id", "negative-control reviews")
    if not set(reviews) <= set(controls):
        raise EvaluationError("negative-control review references an unregistered control")
    result = []
    for control_id, text in controls.items():
        review = reviews.get(control_id)
        if review is None:
            result.append({"control_id": control_id, "claim": text, "decision": "unknown", "basis": "not_adjudicated"})
            continue
        if review.get("decision") not in {"held", "violated", "unknown"}:
            raise EvaluationError("invalid negative-control decision")
        result.append({"control_id": control_id, "claim": text, "decision": review["decision"], **_review_provenance(review, adjudication)})
    return result


def evaluate(sample_id: str, validation: dict[str, Any] | None, adjudication: dict[str, Any] | None = None, *,
             spec: dict[str, Any] | None = None, hypotheses: dict[str, Any] | None = None,
             facts: dict[str, Any] | None = None, execution: dict[str, Any] | None = None,
             input_index: dict[str, Any] | None = None, sources: dict[str, Any] | None = None,
             validation_sha256: str | None = None) -> dict[str, Any]:
    spec = spec if spec is not None else read_json(HERE / "evaluation/quickset-v1.json")
    groups = _groups(spec)
    if sample_id not in groups:
        raise EvaluationError(f"unknown sample_id: {sample_id}")
    group = groups[sample_id]
    gt_by_id = _unique(group["ground_truth"], "gt_id", "canonical GT")
    adjudication = adjudication if adjudication is not None else {"schema_version": 1, "sample_id": sample_id}
    if adjudication.get("schema_version") != 1 or adjudication.get("sample_id") != sample_id:
        raise EvaluationError("adjudication schema/sample identity mismatch")
    has_decisions = any(adjudication.get(key) for key in ("gt_decisions", "finding_dispositions", "negative_control_reviews"))
    if validation_sha256 is not None and has_decisions and adjudication.get("validation_sha256") != validation_sha256:
        raise EvaluationError("adjudication is not bound to the exact validation bytes")

    pipeline_status = "completed"
    contract_errors = []
    source_quotes_checked = False
    execution_status = execution.get("status") if execution is not None else None
    if validation is None or validation.get("status") != "completed" or (execution is not None and execution_status not in {"ok", "completed"}):
        pipeline_status = "unknown"
    else:
        try:
            if hypotheses is None:
                raise schema.SchemaError("completed validation requires its frozen hypothesis document")
            if sources is None and input_index is None:
                input_index = read_json(HERE / "inputs/index.json")
            source_texts = sources if sources is not None else (_sources(input_index, sample_id, facts) if input_index is not None else None)
            schema.validate_stage_output("validation", validation, facts if facts is not None else {"operations": [], "effects": [], "parser_facts": []},
                                         hypotheses=hypotheses, sources=source_texts)
            source_quotes_checked = source_texts is not None
        except schema.SchemaError as exc:
            pipeline_status = "unknown"
            contract_errors.append(str(exc))
    draft_reviews = validation.get("hypothesis_reviews", []) if isinstance(validation, dict) else []
    draft_reviews = [item for item in draft_reviews if isinstance(item, dict)] if isinstance(draft_reviews, list) else []
    reports = {review["hypothesis_id"]: review for review in draft_reviews if review.get("disposition") == "supported"} if pipeline_status == "completed" else {}
    gt_decisions, dispositions = {}, {}

    if pipeline_status == "completed":
        for gt_id, item in _unique(adjudication.get("gt_decisions", []), "gt_id", "GT decisions").items():
            if gt_id not in gt_by_id or item.get("decision") not in GT_DECISIONS:
                raise EvaluationError(f"unknown GT or invalid decision: {gt_id}")
            linked = item.get("finding_ids", [])
            if not isinstance(linked, list) or any(not isinstance(x, str) for x in linked) or len(linked) != len(set(linked)) or not set(linked) <= set(reports):
                raise EvaluationError(f"GT links must name unique supported hypothesis IDs: {gt_id}")
            if (item["decision"] == "hit" and not linked) or (item["decision"] != "hit" and linked):
                raise EvaluationError("only GT hits may list matched reports, and hits require one")
            gt_decisions[gt_id] = {"decision": item["decision"], "finding_ids": linked, **_review_provenance(item, adjudication)}
        for finding_id, item in _unique(adjudication.get("finding_dispositions", []), "finding_id", "finding dispositions").items():
            disposition = item.get("disposition")
            if finding_id not in reports or disposition not in DISPOSITIONS:
                raise EvaluationError(f"unknown supported report or disposition: {finding_id}")
            provenance = _review_provenance(item, adjudication)
            if disposition == "confirmed_fp" and provenance["basis"] != "human_review":
                raise EvaluationError("confirmed_fp requires an explicit human review")
            gt_id, target = item.get("gt_id"), item.get("duplicate_finding_id")
            if disposition == "matched_gt":
                decision = gt_decisions.get(gt_id, {})
                if decision.get("decision") != "hit" or finding_id not in decision.get("finding_ids", []):
                    raise EvaluationError("matched_gt must agree with canonical hit attribution")
            elif gt_id is not None:
                raise EvaluationError("gt_id is valid only for matched_gt")
            if disposition == "duplicate_of":
                if target not in reports or target == finding_id:
                    raise EvaluationError("duplicate_of requires another supported report")
            elif target is not None:
                raise EvaluationError("duplicate_finding_id is valid only for duplicate_of")
            dispositions[finding_id] = {"disposition": disposition, "gt_id": gt_id, "duplicate_finding_id": target, **provenance}

    for gt_id in gt_by_id:
        gt_decisions.setdefault(gt_id, {"decision": "unknown", "finding_ids": [], "basis": "pipeline_incomplete" if pipeline_status != "completed" else "not_adjudicated", "reviewer": None, "reviewer_kind": None, "rationale": "No scored, explicit canonical decision is available."})
    for finding_id in reports:
        dispositions.setdefault(finding_id, {"disposition": "unresolved_extra", "gt_id": None, "duplicate_finding_id": None, "basis": "not_adjudicated", "reviewer": None, "reviewer_kind": None, "rationale": "No explicit report disposition; not automatically FP."})
    for gt_id, item in gt_decisions.items():
        if item["decision"] == "hit":
            for finding_id in item["finding_ids"]:
                if dispositions[finding_id]["disposition"] != "matched_gt" or dispositions[finding_id]["gt_id"] != gt_id:
                    raise EvaluationError("GT hit lacks the reverse matched_gt attribution")
    for finding_id in dispositions:
        seen, current = set(), finding_id
        while dispositions[current]["disposition"] == "duplicate_of":
            if current in seen:
                raise EvaluationError("duplicate_of cycle")
            seen.add(current)
            current = dispositions[current]["duplicate_finding_id"]

    controls = _controls(group, adjudication if pipeline_status == "completed" else {})
    counts = Counter(item["decision"] for item in gt_decisions.values())
    finding_counts = Counter(item["disposition"] for item in dispositions.values())
    assert counts["hit"] + counts["miss"] + counts["unknown"] == len(gt_by_id)
    return {
        "schema_version": 1, "sample_id": sample_id, "counting_unit": "canonical_ground_truth",
        "pipeline_status": pipeline_status, "execution_status": execution_status,
        "canonical_gt_total": len(gt_by_id),
        "canonical_gt": {"tp": counts["hit"], "fn": counts["miss"], "unknown": counts["unknown"],
                         "invariant": f"{counts['hit']} + {counts['miss']} + {counts['unknown']} = {len(gt_by_id)}", "decisions": gt_decisions},
        "findings": {"reported": len(reports), "dispositions": dict(sorted(finding_counts.items())),
                     "false_positives": finding_counts["confirmed_fp"], "unresolved_extra": finding_counts["unresolved_extra"],
                     "redundant_gt_reports": sum(max(0, len(item["finding_ids"]) - 1) for item in gt_decisions.values()), "items": dispositions},
        "negative_control_reviews": controls,
        "diagnostics": {"validation_contract_errors": contract_errors,
                        "unscored_hypotheses": [review.get("hypothesis_id") for review in draft_reviews] if pipeline_status != "completed" else [],
                        "unresolved_hypotheses": [review["hypothesis_id"] for review in draft_reviews if review.get("disposition", "").startswith("unresolved")],
                        "source_quotes_checked": source_quotes_checked,
                        "note": "Structural proof obligations and explicit attribution do not substitute for independent semantic review."},
        "provenance": {"validation_sha256": validation_sha256},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", required=True)
    parser.add_argument("--validation", type=Path)
    parser.add_argument("--hypotheses", type=Path)
    parser.add_argument("--facts", type=Path)
    parser.add_argument("--execution", type=Path)
    parser.add_argument("--adjudication", type=Path)
    parser.add_argument("--spec", type=Path, default=HERE / "evaluation/quickset-v1.json")
    parser.add_argument("--input-index", type=Path, default=HERE / "inputs/index.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.validation is None and args.execution is None:
        raise EvaluationError("provide a validation artifact or a failed/incomplete execution record")
    result = evaluate(args.sample, read_json(args.validation) if args.validation else None,
                      read_json(args.adjudication) if args.adjudication else None,
                      spec=read_json(args.spec), hypotheses=read_json(args.hypotheses) if args.hypotheses else None,
                      facts=read_json(args.facts) if args.facts else None,
                      execution=read_json(args.execution) if args.execution else None,
                      input_index=read_json(args.input_index) if args.input_index else None,
                      validation_sha256=sha256(args.validation.read_bytes()) if args.validation else None)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as handle:
        handle.write((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode())
    print(json.dumps({"sample_id": args.sample, "pipeline_status": result["pipeline_status"], "canonical_gt": result["canonical_gt"], "findings": result["findings"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
