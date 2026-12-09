#!/usr/bin/env python3
"""Validate manual strict adjudication and emit fixed-denominator metrics."""

from __future__ import annotations

import json
from pathlib import Path

from common46 import EXP_DIR, load_json, relative, sha256_file, write_json


EXECUTION = EXP_DIR / "results/execution-summary-v1.json"
ORACLE = EXP_DIR / "evaluation/oracle-v1.json"
ADJUDICATION = EXP_DIR / "evaluation/adjudication-v1.json"
OUTPUT = EXP_DIR / "results/evaluation-summary-v1.json"


def ratio(numerator: int, denominator: int) -> float:
    return round(numerator / denominator, 4) if denominator else 0.0


def main() -> int:
    execution = load_json(EXECUTION)
    oracle = load_json(ORACLE)
    adjudication = load_json(ADJUDICATION)
    outputs = {row["task_id"]: row for row in execution["rows"]}
    targets = {row["task_id"]: row for row in oracle["targets"]}
    reviews = {row["task_id"]: row for row in adjudication["rows"]}
    if not (set(outputs) == set(targets) == set(reviews)) or len(outputs) != 24:
        raise RuntimeError("execution, Oracle and adjudication task identities differ")
    allowed_finding = {"tp", "fn_abstain", "fn_reject"}
    allowed_control = {"tn", "control_abstain", "fp"}
    for task_id, review in reviews.items():
        output = outputs[task_id]
        target = targets[task_id]
        if review["task_kind"] != target["task_kind"] or review["case_id"] != target["case_id"]:
            raise RuntimeError(f"adjudication identity mismatch: {task_id}")
        if review["task_kind"] == "finding":
            if review["strict_result"] not in allowed_finding:
                raise RuntimeError(f"invalid finding result: {task_id}")
            if (review["strict_result"] == "tp") != bool(review["target_mechanism_match"]):
                raise RuntimeError(f"finding match/result mismatch: {task_id}")
            if review["strict_result"] == "tp" and output["verdict"] != "vulnerability_supported":
                raise RuntimeError(f"TP lacks vulnerability verdict: {task_id}")
            if review["strict_result"] == "fn_abstain" and output["verdict"] != "insufficient_evidence":
                raise RuntimeError(f"abstention mismatch: {task_id}")
            if review["strict_result"] == "fn_reject" and output["verdict"] != "no_vulnerability_supported":
                raise RuntimeError(f"rejection mismatch: {task_id}")
        else:
            if review["strict_result"] not in allowed_control:
                raise RuntimeError(f"invalid control result: {task_id}")
            expected = {
                "tn": "no_vulnerability_supported",
                "control_abstain": "insufficient_evidence",
                "fp": "vulnerability_supported",
            }[review["strict_result"]]
            if output["verdict"] != expected:
                raise RuntimeError(f"control verdict mismatch: {task_id}")

    finding_rows = [row for row in reviews.values() if row["task_kind"] == "finding"]
    control_rows = [row for row in reviews.values() if row["task_kind"] == "legal_control"]
    tp = sum(row["strict_result"] == "tp" for row in finding_rows)
    fn_abstain = sum(row["strict_result"] == "fn_abstain" for row in finding_rows)
    fn_reject = sum(row["strict_result"] == "fn_reject" for row in finding_rows)
    tn = sum(row["strict_result"] == "tn" for row in control_rows)
    control_abstain = sum(row["strict_result"] == "control_abstain" for row in control_rows)
    fp = sum(row["strict_result"] == "fp" for row in control_rows)
    sufficient = [row for row in reviews.values() if row["packet_sufficiency"] == "sufficient"]
    sufficient_correct = sum(row["strict_result"] in {"tp", "tn"} for row in sufficient)
    result = {
        "schema_version": "j-only-evaluation-summary-v1",
        "execution": {"path": relative(EXECUTION), "sha256": sha256_file(EXECUTION)},
        "oracle": {"path": relative(ORACLE), "sha256": sha256_file(ORACLE), "model_visible": False},
        "adjudication": {"path": relative(ADJUDICATION), "sha256": sha256_file(ADJUDICATION)},
        "primary": {
            "finding_denominator": len(finding_rows),
            "tp": tp,
            "fn": fn_abstain + fn_reject,
            "fn_abstain": fn_abstain,
            "fn_reject": fn_reject,
            "strict_recall": ratio(tp, len(finding_rows)),
            "control_denominator": len(control_rows),
            "tn": tn,
            "fp": fp,
            "control_abstain": control_abstain,
            "correct_rejection_rate": ratio(tn, len(control_rows)),
            "overall_expected_outcome_matches": tp + tn,
            "overall_denominator": len(reviews),
            "overall_match_rate": ratio(tp + tn, len(reviews)),
        },
        "secondary_attribution": {
            "sufficient_tasks": len(sufficient),
            "sufficient_correct": sufficient_correct,
            "sufficient_match_rate": ratio(sufficient_correct, len(sufficient)),
            "finding_packet_underclosed": sum(row["packet_sufficiency"] == "packet_underclosed" for row in finding_rows),
            "finding_source_or_policy_ceiling": sum(row["packet_sufficiency"] == "source_or_policy_ceiling" for row in finding_rows),
            "note": "This post-run attribution does not change the primary 14-finding or 10-control denominators."
        },
        "rows": sorted(adjudication["rows"], key=lambda row: row["task_id"]),
    }
    write_json(OUTPUT, result, immutable=OUTPUT.exists())
    print(json.dumps({"primary": result["primary"], "secondary_attribution": result["secondary_attribution"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

