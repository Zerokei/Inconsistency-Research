#!/usr/bin/env python3
"""Combine experiment 49 outputs with strict decisions and experiment 48."""

from __future__ import annotations

import json

from common49 import EXP_DIR, REPO_ROOT, load_json, sha256_file, write_json


MODEL_SUMMARY = EXP_DIR / "results/model-summary-v1.json"
DECISIONS = EXP_DIR / "evaluation/manual-decisions-v1.json"
FOCUS_SPEC = EXP_DIR / "config/focus-spec-v1.json"
INPUT_AUDIT = EXP_DIR / "results/input-audit-v1.json"
P48_ADJUDICATION = REPO_ROOT / "experiments/48-oracle-focused-two-stage/evaluation/adjudication-v1.json"
OUTPUT = EXP_DIR / "evaluation/adjudication-v1.json"


def main() -> int:
    model = load_json(MODEL_SUMMARY)
    decisions = load_json(DECISIONS)
    focus = load_json(FOCUS_SPEC)
    audit = load_json(INPUT_AUDIT)
    previous = load_json(P48_ADJUDICATION)
    if len(model["rows"]) != 28 or len(decisions["rows"]) != 28:
        raise RuntimeError("evaluation cardinality changed")
    by_task = {row["task_id"]: row for row in decisions["rows"]}
    evidence_class = {}
    opaque = load_json(EXP_DIR / "config/opaque-map-v1.json")
    for row in opaque["rows"]:
        evidence_class[row["task_id"]] = row["evidence_class"]
    rows = []
    for result in model["rows"]:
        decision = by_task[result["task_id"]]
        if decision["case_id"] != result["case_id"] or decision["task_kind"] != result["task_kind"]:
            raise RuntimeError("manual decision identity mismatch")
        verdict = None if result["taint"] is None else result["taint"]["verdict"]
        strict = decision["strict_result"]
        finding_fn = strict.startswith("fn_") and result["task_kind"] == "finding"
        valid = (
            (strict == "tp" and verdict == "vulnerability_supported")
            or finding_fn
            or (strict == "tn" and verdict == "no_vulnerability_supported")
            or (strict == "tn" and verdict is None and result["sink"]["status"] == "no_sink")
            or (strict == "control_abstain" and verdict == "insufficient_evidence")
            or (strict == "fp" and verdict == "vulnerability_supported")
        )
        if not valid:
            raise RuntimeError(f"strict decision conflicts with model output: {result['case_id']} {strict} {verdict}")
        rows.append({
            "order": result["order"],
            "pipeline_id": result["pipeline_id"],
            "task_id": result["task_id"],
            "case_id": result["case_id"],
            "control_id": result.get("control_id"),
            "task_kind": result["task_kind"],
            "evidence_class": evidence_class[result["task_id"]],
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
    positive_findings = [row for row in findings if row["verdict"] == "vulnerability_supported"]
    input_tokens = model["summary"]["sink_usage"]["input_tokens"] + model["summary"]["taint_usage"]["input_tokens"]
    summary = {
        "finding_strict_tp": sum(row["strict_result"] == "tp" for row in findings),
        "finding_total": len(findings),
        "finding_fn": sum(row["strict_result"] != "tp" for row in findings),
        "finding_sink_target_covered": sum(bool(row["sink_target_covered"]) for row in findings),
        "finding_complete_paths": sum(row["path_status"] == "complete" for row in findings),
        "finding_partial_paths": sum(row["path_status"] == "partial" for row in findings),
        "finding_failure_modes": {
            key: sum(row["strict_result"] == key for row in findings)
            for key in ("fn_sink_filtered", "fn_abstain", "fn_reject", "fn_wrong_mechanism")
        },
        "finding_positive_verdicts": len(positive_findings),
        "finding_positive_strict_precision": round(
            sum(row["strict_result"] == "tp" for row in positive_findings) / len(positive_findings), 4
        ),
        "focus_solvable_strict_tp": sum(row["strict_result"] == "tp" for row in solvable),
        "focus_solvable_total": len(solvable),
        "evidence_ceiling_strict_tp": sum(row["strict_result"] == "tp" for row in ceiling),
        "evidence_ceiling_total": len(ceiling),
        "control_tn": sum(row["strict_result"] == "tn" for row in controls),
        "control_abstain": sum(row["strict_result"] == "control_abstain" for row in controls),
        "control_fp": sum(row["strict_result"] == "fp" for row in controls),
        "control_total": len(controls),
        "input_tokens": input_tokens,
    }
    p48 = previous["summary"]
    aggregate = {
        "finding_strict_tp": p48["finding_strict_tp"] + summary["finding_strict_tp"],
        "finding_total": p48["finding_total"] + summary["finding_total"],
        "finding_fn": p48["finding_fn"] + summary["finding_fn"],
        "finding_sink_target_covered": p48["finding_sink_target_covered"] + summary["finding_sink_target_covered"],
        "finding_complete_paths": p48["finding_complete_paths"] + summary["finding_complete_paths"],
        "control_tn": p48["control_tn"] + summary["control_tn"],
        "control_abstain": p48["control_abstain"] + summary["control_abstain"],
        "control_fp": p48["control_fp"] + summary["control_fp"],
        "control_total": p48["control_total"] + summary["control_total"],
        "input_tokens": p48["input_tokens"] + summary["input_tokens"],
        "actaint_strict_hits": 0,
        "actaint_strict_total": 32,
    }
    aggregate["finding_strict_recall"] = round(aggregate["finding_strict_tp"] / aggregate["finding_total"], 4)
    gates = {
        "new_finding_sink_target_covered_at_least_17_of_18": {
            "pass": summary["finding_sink_target_covered"] >= 17,
            "actual": f"{summary['finding_sink_target_covered']}/18",
        },
        "new_finding_strict_tp_at_least_10_of_18": {
            "pass": summary["finding_strict_tp"] >= 10,
            "actual": f"{summary['finding_strict_tp']}/18",
        },
        "new_control_fp_at_most_2_of_10": {
            "pass": summary["control_fp"] <= 2,
            "actual": f"{summary['control_fp']}/10",
        },
        "aggregate_strict_tp_at_least_19_of_32": {
            "pass": aggregate["finding_strict_tp"] >= 19,
            "actual": f"{aggregate['finding_strict_tp']}/32",
        },
        "zero_model_input_integrity": {
            "pass": audit["status"] == "pass",
            "actual": audit["status"],
        },
    }
    result = {
        "schema_version": "expanded-oracle-focused-adjudication-v1",
        "status": "complete",
        "primary_rule": decisions["rule"],
        "new_sample_summary": summary,
        "aggregate_with_experiment48": aggregate,
        "acceptance": {
            "status": "pass" if all(value["pass"] for value in gates.values()) else "fail",
            "gates": gates,
        },
        "bindings": {
            "model_summary": {"path": "experiments/49-expanded-oracle-focused-two-stage/results/model-summary-v1.json", "sha256": sha256_file(MODEL_SUMMARY)},
            "manual_decisions": {"path": "experiments/49-expanded-oracle-focused-two-stage/evaluation/manual-decisions-v1.json", "sha256": sha256_file(DECISIONS)},
            "experiment48_adjudication": {"path": "experiments/48-oracle-focused-two-stage/evaluation/adjudication-v1.json", "sha256": sha256_file(P48_ADJUDICATION)},
        },
        "rows": rows,
        "claim_boundary": (
            "Both experiments use GT-guided manual focus and therefore measure a perfect-organizer upper bound. "
            "The model received no evaluator identity, report, expected verdict, policy conclusion, or manual reason. "
            "All 32 findings were selected because ACTaint had strictly missed them; the ACTaint count is a cohort property, "
            "not a fresh ACTaint rerun."
        ),
    }
    write_json(OUTPUT, result, immutable=OUTPUT.exists())
    print(json.dumps({
        "new_sample_summary": summary,
        "aggregate_with_experiment48": aggregate,
        "acceptance": result["acceptance"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
