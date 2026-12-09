#!/usr/bin/env python3
"""Offline paired High/Medium evaluation with the unchanged Astra Medium judge."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import random
from typing import Any

REPO = Path(__file__).resolve().parents[3]
EXPERIMENT = Path(__file__).resolve().parents[1]
MEDIUM_EXPERIMENT = REPO / "experiments/02-astra-medium-pilot"
spec = importlib.util.spec_from_file_location("medium_eval_primitives", MEDIUM_EXPERIMENT / "tools/evaluate_pilot.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

MEDIUM_MODEL = "gpt-6-astra-medium"
NEW_MODEL = "gpt-6-astra-high"
MODELS = (MEDIUM_MODEL, NEW_MODEL)
RUBRICS = base.RUBRICS
LIMITATIONS = [
    "Exploratory paired comparison on 11 successful Medium pilot audits; the earlier safeguard-refused audit is excluded before High execution and must not be retried.",
    "Primary scores rejudge both reports together with Astra Medium under the unchanged pilot extraction and matching rubrics; old Medium scores are not the primary comparator.",
    "A single judge session jointly sees both anonymous reports, both rubrics and GT. Anonymization does not eliminate correlated errors or same-family preferences.",
    "Historical outcome-balanced selection and conditioning on Medium completion limit generalization to the full benchmark.",
    "All-output recall counts terminal High failures as FN on the same evaluated audit cohort for both models; pending detection or judgment is excluded until completed and reported explicitly.",
    "Completed-pair scores restrict both models to the same jointly completed audits; findings unmatched to the finite GT are not necessarily false vulnerabilities.",
    "Medium judge drift is a separate count-level comparison on identical reports and GT; context changes from four reports to two and judge variability can both affect it.",
]


def report_evidence(path: Path) -> tuple[str, str, dict[str, str]]:
    """Distinguish terminal metadata-only failures from pending detector output."""
    status, body = base.report_status(path)
    meta_path = path.with_suffix(".meta.json")
    if not meta_path.is_file():
        return status, body, {}
    meta_text = meta_path.read_text(encoding="utf-8")
    meta = json.loads(meta_text)
    if meta.get("status") in {"pending", "running"}:
        return "pending", body, {}
    if meta.get("status") == "failed" or meta.get("terminal_failure") is True:
        return "run_failed", body, {"metadata_path": str(meta_path),
                                    "metadata_sha256": base.digest(meta_text)}
    return status, body, {}


def prepare(args: argparse.Namespace) -> dict[str, Any]:
    audit_ids = base.load_sample(args.sample)
    request_root = args.output_root.resolve() / "requests/eval"
    template = base.ASTRA_PILOT_EVAL_BATCH_TEMPLATE
    for marker, value in (("EXTRACT_PROMPT", base.EXTRACT_PROMPT),
                          ("LENIENT_JUDGE_PROMPT", base.LENIENT_JUDGE_PROMPT),
                          ("STRICT_JUDGE_PROMPT", base.STRICT_JUDGE_PROMPT)):
        template = template.replace("{{" + marker + "}}", value)
    index = {"format_version": 1, "sample_path": str(args.sample.resolve()),
             "sample_audit_ids": audit_ids, "judge_model": "gpt-6-astra",
             "reasoning_effort": "medium", "models": list(MODELS),
             "limitations": LIMITATIONS, "audits": [], "pending_detection_audits": []}
    for audit_id in audit_ids:
        name = base.safe_name(audit_id)
        medium_path = (args.baseline_root / audit_id / f"{MEDIUM_MODEL}.txt").resolve()
        base.require(report_evidence(medium_path)[0] == "ok",
                     f"{audit_id}: cohort requires an existing successful Medium report")
        high_path = (args.raw_root / audit_id / f"{NEW_MODEL}.txt").resolve()
        high_status, _, _ = report_evidence(high_path)
        if high_status in {"missing", "pending"}:
            index["pending_detection_audits"].append(audit_id)
            continue
        gt_path = (args.dataset_root / audit_id / "ground_truth/ground_truth.md").resolve()
        gt = base.parse_ground_truth(gt_path)
        gt_ids = [v.id for v in gt]
        base.require(bool(gt_ids) and len(gt_ids) == len(set(gt_ids)), f"Invalid GT IDs: {gt_path}")
        records, payload_reports = [], []
        order = list(MODELS)
        random.Random(f"astra-effort-eval-v1:{args.seed}:{audit_id}").shuffle(order)
        for model in order:
            path = high_path if model == NEW_MODEL else medium_path
            status, body, extra_evidence = report_evidence(path)
            record = {"model": model, "status": status, "path": str(path),
                      "sha256": base.digest(body), "report_id": None, **extra_evidence}
            if status == "ok":
                record["report_id"] = f"R-{chr(65 + len(payload_reports))}"
                payload_reports.append({"report_id": record["report_id"], "audit_report": body})
            records.append(record)
        payload = {"audit_id": audit_id,
                   "ground_truth": [{"vuln_id": v.id, "description": v.description} for v in gt],
                   "reports": payload_reports}
        prompt = template.replace("{{PAYLOAD}}", json.dumps(payload, ensure_ascii=False, indent=2))
        output_path = args.output_root.resolve() / "responses/eval" / f"{name}.json"
        request = {"format_version": 1, "audit_id": audit_id, "prompt": prompt,
                   "instructions": base.ASTRA_PILOT_EVAL_INSTRUCTIONS,
                   "output_schema": base.output_schema(audit_id, [r["report_id"] for r in payload_reports], gt_ids),
                   "output_path": str(output_path), "model": "gpt-6-astra", "reasoning_effort": "medium",
                   "private_metadata": {"reports": records, "ground_truth_path": str(gt_path),
                       "ground_truth_sha256": base.digest(gt_path.read_text(encoding="utf-8")),
                       "gt_ids": gt_ids, "prompt_sha256": base.digest(prompt),
                       "instructions_sha256": base.digest(base.ASTRA_PILOT_EVAL_INSTRUCTIONS),
                       "seed": args.seed, "limitations": LIMITATIONS}}
        request_path = request_root / f"{name}.json"
        base.save_request(request_path, request)
        index["audits"].append({"audit_id": audit_id, "request_path": str(request_path),
            "output_path": str(output_path), "gt_count": len(gt_ids), "valid_reports": len(payload_reports),
            "excluded_reports": [r for r in records if r["status"] != "ok"]})
    base.write_json(request_root / "index.json", index)
    return index


def paired_deltas(rows: list[dict]) -> list[dict]:
    lookup = {(r["model"], r["rubric"]): r for r in rows}
    result = []
    for rubric in RUBRICS:
        medium, high = lookup.get((MEDIUM_MODEL, rubric)), lookup.get((NEW_MODEL, rubric))
        if medium is None or high is None:
            continue
        base.require((medium["audits"], medium["recall_total"]) == (high["audits"], high["recall_total"]),
                     "Paired models must have identical audit and GT denominators")
        result.append({"rubric": rubric, "audits": medium["audits"], "gt_total": medium["recall_total"],
            "high_minus_medium_detected": high["recall_detected"] - medium["recall_detected"],
            "high_minus_medium_recall_pp": round(high["recall_micro_pct"] - medium["recall_micro_pct"], 4),
            "high_minus_medium_precision_pp": (round(high["precision_micro_pct"] - medium["precision_micro_pct"], 4)
                if high["precision_micro_pct"] is not None and medium["precision_micro_pct"] is not None else None)})
    return result


def medium_drift(records: list[dict], requests: list[dict], old_path: Path) -> dict:
    if not old_path.is_file():
        return {"available": False, "reason": "Previous Medium summary not found", "path": str(old_path)}
    old = base.load_json(old_path)
    old_lookup = {(r["audit_id"], r["rubric"]): r for r in old["per_audit"] if r["model"] == MEDIUM_MODEL}
    sources = {r["audit_id"]: r for r in old["response_sources"]}
    comparable = {r["audit_id"] for r in records if r["model"] == MEDIUM_MODEL}
    for request in requests:
        aid = request["audit_id"]
        if aid not in comparable or aid not in sources:
            continue
        previous = base.load_json(Path(sources[aid]["request_path"]))
        before = next(r for r in previous["private_metadata"]["reports"] if r["model"] == MEDIUM_MODEL)
        after = next(r for r in request["private_metadata"]["reports"] if r["model"] == MEDIUM_MODEL)
        base.require(before["sha256"] == after["sha256"], f"{aid}: Medium report changed since old judging")
        base.require(previous["private_metadata"]["ground_truth_sha256"] == request["private_metadata"]["ground_truth_sha256"],
                     f"{aid}: GT changed since old judging")
    before_rows, after_rows, per_audit, missing = [], [], [], []
    for row in records:
        if row["model"] != MEDIUM_MODEL:
            continue
        previous = old_lookup.get((row["audit_id"], row["rubric"]))
        if previous is None or row["audit_id"] not in sources:
            missing.append({"audit_id": row["audit_id"], "rubric": row["rubric"]})
            continue
        base.require(previous["gt_total"] == row["gt_total"], "Medium drift GT denominator changed")
        before_rows.append(previous)
        after_rows.append(row)
        per_audit.append({"audit_id": row["audit_id"], "rubric": row["rubric"],
            "new_minus_old_detected": row["gt_detected"] - previous["gt_detected"],
            "new_minus_old_matched_findings": row["matched_findings"] - previous["matched_findings"],
            "new_minus_old_total_findings": row["findings_total"] - previous["findings_total"]})
    return {"available": True, "previous_summary_path": str(old_path.resolve()),
            "previous_summary_sha256": base.digest(old_path.read_text()),
            "old_rows_same_cohort": base.aggregate(before_rows), "new_rows_same_cohort": base.aggregate(after_rows),
            "per_audit_count_drift": per_audit, "missing_previous_scores": missing}


def ingest(args: argparse.Namespace) -> dict[str, Any]:
    index = base.load_json(args.requests / "index.json")
    base.require(index["judge_model"] == "gpt-6-astra" and index["reasoning_effort"] == "medium",
                 "Judge configuration must remain Astra Medium")
    cohort = index["sample_audit_ids"]
    base.require(len(cohort) == len(set(cohort)), "Duplicate sample audit IDs")
    records, warnings, sources, evaluated_requests = [], [], [], []
    ready_ids = [entry["audit_id"] for entry in index["audits"]]
    base.require(len(ready_ids) == len(set(ready_ids)) and set(ready_ids) <= set(cohort), "Invalid request cohort")
    pending_detection = [aid for aid in cohort if aid not in ready_ids]
    pending_judge = []
    for entry in index["audits"]:
        request_path = Path(entry["request_path"])
        request = base.load_json(request_path)
        aid, meta = request["audit_id"], request["private_metadata"]
        base.require(aid == entry["audit_id"], "Index/request audit mismatch")
        base.require(request["model"] == "gpt-6-astra" and request["reasoning_effort"] == "medium", "Judge configuration changed")
        base.require(sorted(r["model"] for r in meta["reports"]) == sorted(MODELS), "Paired report coverage changed")
        response_path = args.responses / f"{base.safe_name(aid)}.json"
        if not response_path.is_file():
            pending_judge.append(aid)
            continue
        base.require(base.digest(Path(meta["ground_truth_path"]).read_text()) == meta["ground_truth_sha256"], f"{aid}: GT changed")
        base.require(base.digest(request["prompt"]) == meta["prompt_sha256"], f"{aid}: prompt changed")
        base.require(request["instructions"] == base.ASTRA_PILOT_EVAL_INSTRUCTIONS and
                     base.digest(request["instructions"]) == meta["instructions_sha256"], f"{aid}: instructions changed")
        for report in meta["reports"]:
            status, body, extra_evidence = report_evidence(Path(report["path"]))
            base.require(status == report["status"] and base.digest(body) == report["sha256"], f"{aid}: report changed")
            for key in ("metadata_path", "metadata_sha256"):
                base.require(extra_evidence.get(key) == report.get(key), f"{aid}: terminal failure metadata changed")
        response_text = response_path.read_text()
        rows, alerts = base.validate_response(request, json.loads(response_text))
        records.extend(rows)
        warnings.extend(alerts)
        evaluated_requests.append(request)
        sources.append({"audit_id": aid, "request_path": str(request_path.resolve()),
                        "response_path": str(response_path.resolve()), "response_sha256": base.digest(response_text)})
    pending = pending_detection + pending_judge
    if pending and not args.allow_partial:
        raise ValueError(f"Pending {len(pending)} audits; use --allow-partial for an explicitly partial summary: {pending}")
    complete_pairs = {request["audit_id"] for request in evaluated_requests
                      if all(r["status"] == "ok" for r in request["private_metadata"]["reports"])}
    rows = base.aggregate(records)
    completed_rows = base.aggregate([r for r in records if r["audit_id"] in complete_pairs])
    old_summary = getattr(args, "previous_summary", MEDIUM_EXPERIMENT / "results/eval/pilot_summary.json")
    summary = {"format_version": 1, "judge_model": "gpt-6-astra", "reasoning_effort": "medium",
        "requested_audits": len(cohort), "evaluated_audits": len(sources), "complete": not pending,
        "pending_audits": pending, "pending_detection_audits": pending_detection, "pending_judge_audits": pending_judge,
        "rows": rows, "per_audit": records, "paired_deltas": paired_deltas(rows),
        "completed_pair_audit_ids": sorted(complete_pairs), "completed_pair_rows": completed_rows,
        "completed_pair_deltas": paired_deltas(completed_rows), "warnings": warnings,
        "medium_judge_drift": medium_drift(records, evaluated_requests, old_summary),
        "response_sources": sources, "limitations": LIMITATIONS}
    base.write_json(args.output, summary)
    lines = ["# Astra High vs Medium — paired common-judge evaluation", "",
             f"Evaluated {len(sources)}/{len(cohort)} audits. Complete: {not pending}. Judge: Astra Medium.", "",
             "Both rows below use the new uniform judgments on the same evaluated audits.", "",
             "| Model | Rubric | Outputs | Recall | Precision | Unmatched findings |",
             "|---|---|---:|---:|---:|---:|"]
    for row in rows:
        lines.append(f"| {row['model']} | {row['rubric']} | {row['completed_outputs']}/{row['audits']} | "
                     f"{row['recall_detected']}/{row['recall_total']} | {row['precision_matched']}/{row['precision_total']} | {row['unmatched_findings']} |")
    lines.extend(["", "## High minus Medium", "", *[f"- {r['rubric']}: recall {r['high_minus_medium_recall_pp']:+.2f} percentage points; detected {r['high_minus_medium_detected']:+d}." for r in summary["paired_deltas"]]])
    drift = summary["medium_judge_drift"]
    if drift["available"]:
        lines.extend(["", "## Medium judge drift (same evaluated cohort)", "",
                      "These historical comparisons are separate from the primary High/Medium comparison.", "",
                      "| Rubric | Previous recall | New recall | Previous precision | New precision |", "|---|---:|---:|---:|---:|"])
        old_by_rubric = {r["rubric"]: r for r in drift["old_rows_same_cohort"]}
        for new in drift["new_rows_same_cohort"]:
            old = old_by_rubric[new["rubric"]]
            lines.append(f"| {new['rubric']} | {old['recall_detected']}/{old['recall_total']} | {new['recall_detected']}/{new['recall_total']} | {old['precision_matched']}/{old['precision_total']} | {new['precision_matched']}/{new['precision_total']} |")
    lines.extend(["", "## Interpretation limits", "", *[f"- {item}" for item in LIMITATIONS]])
    if warnings:
        lines.extend(["", "## Manual review flags", "", *[f"- {item}" for item in warnings]])
    args.output.with_suffix(".md").write_text("\n".join(lines) + "\n")
    return summary


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--sample", type=Path, default=EXPERIMENT / "sample.json")
    prep.add_argument("--dataset-root", type=Path, default=REPO / "datasets")
    prep.add_argument("--raw-root", type=Path, default=EXPERIMENT / "results/raw")
    prep.add_argument("--baseline-root", type=Path, default=MEDIUM_EXPERIMENT / "results/raw")
    prep.add_argument("--new-model-label", choices=[NEW_MODEL], default=NEW_MODEL)
    prep.add_argument("--output-root", type=Path, default=EXPERIMENT)
    prep.add_argument("--seed", type=int, default=20261004)
    ing = sub.add_parser("ingest")
    ing.add_argument("--requests", type=Path, default=EXPERIMENT / "requests/eval")
    ing.add_argument("--responses", type=Path, default=EXPERIMENT / "responses/eval")
    ing.add_argument("--output", type=Path, default=EXPERIMENT / "results/eval/pilot_summary.json")
    ing.add_argument("--previous-summary", type=Path, default=MEDIUM_EXPERIMENT / "results/eval/pilot_summary.json")
    ing.add_argument("--allow-partial", action="store_true")
    return p


def main() -> None:
    args = parser().parse_args()
    try:
        result = prepare(args) if args.command == "prepare" else ingest(args)
    except (ValueError, KeyError, OSError, TypeError) as exc:
        raise SystemExit(f"ERROR: {exc}") from exc
    if args.command == "prepare":
        print(f"Prepared {len(result['audits'])}/{len(result['sample_audit_ids'])} requests; pending detections: {len(result['pending_detection_audits'])}")
    else:
        print(f"Validated {result['evaluated_audits']}/{result['requested_audits']} responses; summary: {args.output.resolve()}")


if __name__ == "__main__":
    main()
