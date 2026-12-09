#!/usr/bin/env python3
"""Merge frozen model results with the manual GT/control adjudication."""

from __future__ import annotations

import argparse
from collections import Counter
import json

from common50 import EXP_DIR, load_json, relative, sha256_file, write_json


SUMMARY = EXP_DIR / "results/model-summary-v1.json"
DECISIONS = EXP_DIR / "evaluation/manual-decisions-v1.json"
OUTPUT = EXP_DIR / "evaluation/adjudication-v1.json"
PRIOR48 = EXP_DIR.parent / "48-oracle-focused-two-stage/evaluation/adjudication-v1.json"
PRIOR49 = EXP_DIR.parent / "49-expanded-oracle-focused-two-stage/evaluation/adjudication-v1.json"


def counts(rows: list[dict], field: str) -> dict[str, int]:
    return dict(sorted(Counter(row[field] for row in rows).items()))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    summary = load_json(SUMMARY)
    decisions = load_json(DECISIONS)
    model_rows = {row["task_id"]: row for row in summary["rows"]}
    decision_rows = {row["task_id"]: row for row in decisions["rows"]}
    if set(model_rows) != set(decision_rows) or len(model_rows) != 27:
        raise RuntimeError("manual decisions must cover exactly the frozen 27 pipelines")

    rows = []
    for task_id, model in sorted(model_rows.items(), key=lambda value: value[1]["order"]):
        decision = decision_rows[task_id]
        row = {**model, **decision}
        if model["task_kind"] == "finding":
            if decision["strict_result"] == "tp":
                if model["status"] != "ok" or model["final_verdict"] != "vulnerability_supported":
                    raise RuntimeError(f"TP lacks a valid positive final verdict: {task_id}")
            elif not decision["strict_result"].startswith("fn_"):
                raise RuntimeError(f"invalid finding result: {task_id}")
        else:
            allowed = {"tn", "tn_sink_filtered", "control_abstain", "fp", "off_target_registered_gt"}
            if decision["strict_result"] not in allowed:
                raise RuntimeError(f"invalid control result: {task_id}")
        rows.append(row)

    findings = [row for row in rows if row["task_kind"] == "finding"]
    controls = [row for row in rows if row["task_kind"] == "legal_control"]
    stable_controls = [row for row in controls if row["cohort"] == "stable_control"]
    prior_insufficient_controls = [row for row in controls if row["cohort"] == "insufficient"]
    scoreable_controls = [row for row in controls if row["strict_result"] != "off_target_registered_gt"]
    recovered = {"correct", "correct_with_evidence_ceiling"}
    strict_tp = sum(row["strict_result"] == "tp" for row in findings)
    official_mechanisms = sum(row["mechanism_result"] in recovered for row in findings)
    raw_invalid_matches = sum(row["mechanism_result"] == "raw_match_invalid" for row in findings)
    finding_positives = [row for row in findings if row["final_verdict"] == "vulnerability_supported"]

    output = {
        "schema_version": "taint-evidence-adjudication-v1",
        "status": "complete",
        "primary_rule": decisions["primary_rule"],
        "bindings": {
            "model_summary": {"path": relative(SUMMARY), "sha256": sha256_file(SUMMARY)},
            "manual_decisions": {"path": relative(DECISIONS), "sha256": sha256_file(DECISIONS)},
            "prior_experiment48": {"path": relative(PRIOR48), "sha256": sha256_file(PRIOR48)},
            "prior_experiment49": {"path": relative(PRIOR49), "sha256": sha256_file(PRIOR49)},
        },
        "finding_summary": {
            "total": len(findings),
            "strict_tp": strict_tp,
            "strict_fn": len(findings) - strict_tp,
            "strict_recall": strict_tp / len(findings),
            "strict_results": counts(findings, "strict_result"),
            "official_correct_mechanisms": official_mechanisms,
            "official_mechanism_recovery": official_mechanisms / len(findings),
            "raw_correct_but_invalid_outputs": raw_invalid_matches,
            "diagnostic_mechanisms_including_invalid_raw": official_mechanisms + raw_invalid_matches,
            "positive_finding_tasks": len(finding_positives),
            "positive_strict_precision": strict_tp / len(finding_positives) if finding_positives else None,
            "prior_two_stage_strict_tp_on_same_eight": 0,
            "strict_tp_delta": strict_tp,
        },
        "control_summary": {
            "all_control_relations": len(controls),
            "scoreable_control_relations": len(scoreable_controls),
            "scoreable_results": counts(scoreable_controls, "strict_result"),
            "semantic_fp": sum(row["strict_result"] == "fp" for row in scoreable_controls),
            "off_target_registered_gt": len(controls) - len(scoreable_controls),
            "naive_positive_control_tasks": sum(row["final_verdict"] == "vulnerability_supported" for row in controls),
            "stable_control_total": len(stable_controls),
            "stable_control_results": counts(stable_controls, "strict_result"),
            "prior_insufficient_control_total": len(prior_insufficient_controls),
            "prior_insufficient_control_results": counts(prior_insufficient_controls, "strict_result"),
        },
        "execution_summary": summary["summary"],
        "conclusion": {
            "implementation": "pass",
            "effectiveness": "partial",
            "statement": (
                "The query-capable Taint interface and static adaptations are reproducible and recover several "
                "previously missing mechanisms, but judgment remains the bottleneck: strict finding recall is "
                "1/8, two started turns are invalid/unknown, and several complete evidence views are still rejected."
            ),
        },
        "claim_boundary": (
            "The eight finding tasks were selected because the prior focused two-stage runs did not strictly "
            "resolve them; this is not a random GT sample or an ACTaint rerun. Control tasks are legal relations "
            "inside buggy projects, not clean-project negatives. Full-source queries can therefore discover a "
            "registered sibling GT, which is adjudicated separately from false positives."
        ),
        "rows": rows,
    }
    if output["finding_summary"]["strict_tp"] + output["finding_summary"]["strict_fn"] != len(findings):
        raise RuntimeError("TP + FN must equal the fixed finding denominator")
    write_json(OUTPUT, output, check=args.check)
    print(json.dumps({
        "finding_summary": output["finding_summary"],
        "control_summary": output["control_summary"],
        "conclusion": output["conclusion"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
