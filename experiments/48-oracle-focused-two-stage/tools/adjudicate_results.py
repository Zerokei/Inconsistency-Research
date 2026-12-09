#!/usr/bin/env python3
"""Combine frozen model outputs with evaluator-only strict decisions."""

from __future__ import annotations

import json

from common48 import EXP_DIR, REPO_ROOT, load_json, sha256_file, write_json


MODEL_SUMMARY = EXP_DIR / "results/model-summary-v1.json"
DECISIONS = EXP_DIR / "evaluation/manual-decisions-v1.json"
FOCUS_SPEC = EXP_DIR / "config/focus-spec-v1.json"
P47_SUMMARY = REPO_ROOT / "experiments/47-actaint-closure-consumption/results/model-summary-v1.json"
P47_ADJUDICATION = REPO_ROOT / "experiments/47-actaint-closure-consumption/evaluation/adjudication-v1.json"
OUTPUT = EXP_DIR / "evaluation/adjudication-v1.json"


def main() -> int:
    model = load_json(MODEL_SUMMARY)
    decisions = load_json(DECISIONS)
    focus = load_json(FOCUS_SPEC)
    if len(model["rows"]) != 24 or len(decisions["rows"]) != 24:
        raise RuntimeError("evaluation cardinality changed")
    by_parent = {row["parent_task_id"]: row for row in decisions["rows"]}
    evidence_class = {row["parent_task_id"]: row["evidence_class"] for row in focus["tasks"]}
    rows = []
    for result in model["rows"]:
        decision = by_parent[result["parent_task_id"]]
        if decision["case_id"] != result["case_id"] or decision["task_kind"] != result["task_kind"]:
            raise RuntimeError("manual decision identity mismatch")
        verdict = result["taint"]["verdict"]
        strict = decision["strict_result"]
        valid = (
            (strict == "tp" and verdict == "vulnerability_supported")
            or (strict in {"fn_reject", "fn_wrong_mechanism", "fn_abstain"} and result["task_kind"] == "finding")
            or (strict == "tn" and verdict == "no_vulnerability_supported")
            or (strict == "control_abstain" and verdict == "insufficient_evidence")
            or (strict == "fp" and verdict == "vulnerability_supported")
        )
        if not valid:
            raise RuntimeError(f"strict decision conflicts with model verdict: {result['case_id']}")
        rows.append({
            "order": result["order"],
            "pipeline_id": result["pipeline_id"],
            "task_id": result["task_id"],
            "parent_task_id": result["parent_task_id"],
            "case_id": result["case_id"],
            "control_id": result.get("control_id"),
            "task_kind": result["task_kind"],
            "evidence_class": evidence_class[result["parent_task_id"]],
            "sink_status": result["sink"]["status"],
            "sink_count": result["sink"]["sink_count"],
            "sink_target_covered": decision.get("sink_target_covered"),
            "path_status": decision.get("path_status"),
            "verdict": verdict,
            "strict_result": strict,
            "reason": decision["reason"],
        })
    findings = [row for row in rows if row["task_kind"] == "finding"]
    controls = [row for row in rows if row["task_kind"] == "legal_control"]
    solvable = [row for row in findings if row["evidence_class"] == "focus_solvable"]
    ceiling = [row for row in findings if row["evidence_class"] == "source_or_policy_ceiling"]
    p47_adjudication = load_json(P47_ADJUDICATION)
    p47_pairs = {row["parent_task_id"]: row for row in p47_adjudication["pairs"]}
    strict_changes = []
    for row in rows:
        old = p47_pairs[row["parent_task_id"]]["closure_strict_result"]
        if old != row["strict_result"]:
            strict_changes.append({
                "case_id": row["case_id"],
                "experiment47_closure": old,
                "experiment48_focus": row["strict_result"],
            })
    current_input_tokens = (
        model["summary"]["sink_usage"]["input_tokens"]
        + model["summary"]["taint_usage"]["input_tokens"]
    )
    p47_closure_tokens = load_json(P47_SUMMARY)["usage_by_arm"]["CLOSURE"]["input_tokens"]
    summary = {
        "finding_strict_tp": sum(row["strict_result"] == "tp" for row in findings),
        "finding_total": len(findings),
        "finding_fn": sum(row["strict_result"] != "tp" for row in findings),
        "finding_sink_target_covered": sum(bool(row["sink_target_covered"]) for row in findings),
        "finding_complete_paths": sum(row["path_status"] == "complete" for row in findings),
        "focus_solvable_strict_tp": sum(row["strict_result"] == "tp" for row in solvable),
        "focus_solvable_total": len(solvable),
        "evidence_ceiling_strict_tp": sum(row["strict_result"] == "tp" for row in ceiling),
        "evidence_ceiling_total": len(ceiling),
        "control_tn": sum(row["strict_result"] == "tn" for row in controls),
        "control_abstain": sum(row["strict_result"] == "control_abstain" for row in controls),
        "control_fp": sum(row["strict_result"] == "fp" for row in controls),
        "control_total": len(controls),
        "input_tokens": current_input_tokens,
        "experiment47_closure_input_tokens": p47_closure_tokens,
        "input_token_ratio_vs_experiment47_closure": round(current_input_tokens / p47_closure_tokens, 4),
    }
    gates = {
        "focus_solvable_strict_tp_at_least_9_of_11": {
            "pass": summary["focus_solvable_strict_tp"] >= 9 and summary["focus_solvable_total"] == 11,
            "actual": f"{summary['focus_solvable_strict_tp']}/{summary['focus_solvable_total']}",
        },
        "finding_sink_coverage_14_of_14": {
            "pass": summary["finding_sink_target_covered"] == 14,
            "actual": f"{summary['finding_sink_target_covered']}/14",
        },
        "control_fp_at_most_2_of_10": {
            "pass": summary["control_fp"] <= 2 and summary["control_total"] == 10,
            "actual": f"{summary['control_fp']}/{summary['control_total']}",
        },
    }
    result = {
        "schema_version": "oracle-focused-adjudication-v1",
        "status": "complete",
        "primary_rule": decisions["rule"],
        "summary": summary,
        "acceptance": {
            "status": "pass" if all(value["pass"] for value in gates.values()) else "fail",
            "gates": gates,
        },
        "comparison_to_experiment47_closure": {
            "strict_tp_before": p47_adjudication["summary"]["CLOSURE"]["finding_strict"]["tp"],
            "strict_tp_after": summary["finding_strict_tp"],
            "strict_tp_delta": summary["finding_strict_tp"] - p47_adjudication["summary"]["CLOSURE"]["finding_strict"]["tp"],
            "control_tn_before": p47_adjudication["summary"]["CLOSURE"]["control_strict"]["tn"],
            "control_tn_after": summary["control_tn"],
            "control_fp_before": p47_adjudication["summary"]["CLOSURE"]["control_strict"]["fp"],
            "control_fp_after": summary["control_fp"],
            "input_token_ratio": summary["input_token_ratio_vs_experiment47_closure"],
            "strict_result_changes": strict_changes,
        },
        "bindings": {
            "model_summary": {"path": "experiments/48-oracle-focused-two-stage/results/model-summary-v1.json", "sha256": sha256_file(MODEL_SUMMARY)},
            "manual_decisions": {"path": "experiments/48-oracle-focused-two-stage/evaluation/manual-decisions-v1.json", "sha256": sha256_file(DECISIONS)},
            "parent_adjudication": {"path": "experiments/47-actaint-closure-consumption/evaluation/adjudication-v1.json", "sha256": sha256_file(P47_ADJUDICATION)},
        },
        "rows": rows,
        "claim_boundary": (
            "Manual focus used GT navigation and therefore measures a perfect-organizer upper bound. "
            "The model received no evaluator identity, report, expected verdict, policy conclusion, or manual reason."
        ),
    }
    write_json(OUTPUT, result, immutable=OUTPUT.exists())
    print(json.dumps({"summary": summary, "acceptance": result["acceptance"], "comparison": result["comparison_to_experiment47_closure"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
