#!/usr/bin/env python3
"""Prepare anonymous pilot judge requests and ingest responses without model calls."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import random
import re
import sys
from typing import Any

REPO = Path(__file__).resolve().parents[3]
EXPERIMENT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.artifacts import read_json, translate_paths, write_json as write_artifact_json
from src.detection.batch import parse_ground_truth  # noqa: E402
from src.eval.judge import EXTRACT_PROMPT  # noqa: E402
from src.prompts import (  # noqa: E402
    ASTRA_PILOT_EVAL_BATCH_TEMPLATE,
    ASTRA_PILOT_EVAL_INSTRUCTIONS,
    LENIENT_JUDGE_PROMPT,
    STRICT_JUDGE_PROMPT,
)

OLD_MODELS = ("claude-opus-4.7", "gpt-codex-5.3", "glm-5.1")
NEW_MODEL = "gpt-6-astra-medium"
MODELS = (*OLD_MODELS, NEW_MODEL)
RUBRICS = ("lenient", "strict")
LIMITATIONS = [
    "One independent Astra medium judge session per audit jointly sees anonymous reports and both rubrics. Shared context can induce cross-report and cross-rubric dependence.",
    "The detector and judge use the same model family/configuration for the new report; anonymous labels do not remove correlated errors or self-preference.",
    "Extraction and matching occur in the same response with GT visible; GT-independent extraction is an instruction, not a separate blinded extraction pass.",
    "All four reports are rejudged with the same pilot procedure; these scores are not directly interchangeable with the original per-GT GPT-5.4 judgments.",
    "An unmatched finding is not necessarily false: the ground truth is finite and may omit valid additional findings.",
    "All-output recall includes unavailable/failed reports as full FN; completed-output recall excludes those reports. Pending judge responses are excluded from both until available.",
]


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_json(path: Path, data: Any) -> None:
    write_artifact_json(path, data, REPO)


def load_json(path: Path) -> Any:
    return read_json(path, REPO)


def save_request(path: Path, request: dict) -> None:
    write_artifact_json(path, request, REPO, immutable=True)
    prompt_path = path.with_suffix(".prompt.txt")
    if not prompt_path.exists():
        prompt_path.write_text(request["prompt"], encoding="utf-8")


def safe_name(audit_id: str) -> str:
    parts = audit_id.split("/")
    if len(parts) != 2 or any(not p or p in {".", ".."} for p in parts):
        raise ValueError(f"Invalid dataset/audit ID: {audit_id!r}")
    if any(not re.fullmatch(r"[A-Za-z0-9_@.+-]+", p) for p in parts):
        raise ValueError(f"Unsafe dataset/audit ID: {audit_id!r}")
    return "__".join(parts)


def object_schema(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def output_schema(audit_id: str, report_ids: list[str], gt_ids: list[str]) -> dict[str, Any]:
    text = {"type": "string"}
    decision = object_schema({
        "detected": {"type": "boolean"},
        "matched_finding_ids": {"type": "array", "items": text},
        "reasoning": text,
    })
    finding = object_schema({"id": text, "summary": text, "full_text": text})
    verdict = object_schema({
        "vuln_id": {"type": "string", "enum": gt_ids},
        "lenient": decision, "strict": decision,
    })
    report = object_schema({
        "report_id": {"type": "string", "enum": report_ids},
        "findings": {"type": "array", "items": finding},
        "vulnerabilities": {"type": "array", "items": verdict,
                            "minItems": len(gt_ids), "maxItems": len(gt_ids)},
    })
    return object_schema({
        "audit_id": {"type": "string", "enum": [audit_id]},
        "reports": {"type": "array", "items": report,
                    "minItems": len(report_ids), "maxItems": len(report_ids)},
    })


def load_sample(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data if isinstance(data, list) else data["audits"]
    ids = [x if isinstance(x, str) else x["audit_id"] for x in items]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Sample must have nonempty, unique audit IDs")
    names = [safe_name(x) for x in ids]
    if len(names) != len(set(names)):
        raise ValueError("Audit IDs collide after safe-name conversion")
    return ids


def report_status(path: Path) -> tuple[str, str]:
    if not path.is_file():
        return "missing", ""
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return "empty", text
    if re.search(r"<RUN FAILED(?:\s*:|\s*>)", text, flags=re.IGNORECASE):
        return "run_failed", text
    return "ok", text


def prepare(args: argparse.Namespace) -> dict[str, Any]:
    audit_ids = load_sample(args.sample)
    request_root = args.output_root.resolve() / "requests" / "eval"
    template = ASTRA_PILOT_EVAL_BATCH_TEMPLATE
    template = template.replace("{{EXTRACT_PROMPT}}", EXTRACT_PROMPT)
    template = template.replace("{{LENIENT_JUDGE_PROMPT}}", LENIENT_JUDGE_PROMPT)
    template = template.replace("{{STRICT_JUDGE_PROMPT}}", STRICT_JUDGE_PROMPT)
    index = {"format_version": 1, "sample_path": str(args.sample.resolve()),
             "judge_model": "gpt-6-astra", "reasoning_effort": "medium",
             "models": list(MODELS), "limitations": LIMITATIONS, "audits": []}
    for audit_id in audit_ids:
        name = safe_name(audit_id)
        gt_path = (args.dataset_root / audit_id / "ground_truth" / "ground_truth.md").resolve()
        gt = parse_ground_truth(gt_path)
        gt_ids = [v.id for v in gt]
        if not gt_ids or len(gt_ids) != len(set(gt_ids)):
            raise ValueError(f"Invalid or duplicate GT IDs in {gt_path}")
        records, payload_reports = [], []
        shuffled_models = list(MODELS)
        random.Random(f"astra-pilot-eval-v1:{args.seed}:{audit_id}").shuffle(shuffled_models)
        for model in shuffled_models:
            raw_root = args.raw_root if model == NEW_MODEL else args.baseline_root
            report_path = (raw_root / audit_id / f"{model}.txt").resolve()
            status, body = report_status(report_path)
            record = {"model": model, "status": status, "path": str(report_path),
                      "sha256": digest(body), "report_id": None}
            if status == "ok":
                report_id = f"R-{chr(65 + len(payload_reports))}"
                record["report_id"] = report_id
                payload_reports.append({"report_id": report_id, "audit_report": body})
            records.append(record)
        if not payload_reports:
            raise ValueError(f"No usable reports for {audit_id}; no judge request generated")
        payload = {"audit_id": audit_id,
                   "ground_truth": [{"vuln_id": v.id, "description": v.description} for v in gt],
                   "reports": payload_reports}
        prompt = template.replace("{{PAYLOAD}}", json.dumps(payload, ensure_ascii=False, indent=2))
        out_path = (args.output_root.resolve() / "responses" / "eval" / f"{name}.json")
        request = {
            "format_version": 1, "audit_id": audit_id, "prompt": prompt,
            "instructions": ASTRA_PILOT_EVAL_INSTRUCTIONS,
            "output_schema": output_schema(audit_id, [r["report_id"] for r in payload_reports], gt_ids),
            "output_path": str(out_path), "model": "gpt-6-astra", "reasoning_effort": "medium",
            "private_metadata": {"reports": records, "ground_truth_path": str(gt_path),
                                 "ground_truth_sha256": digest(gt_path.read_text(encoding="utf-8")),
                                 "gt_ids": gt_ids, "prompt_sha256": digest(prompt),
                                 "instructions_sha256": digest(ASTRA_PILOT_EVAL_INSTRUCTIONS),
                                 "seed": args.seed, "limitations": LIMITATIONS},
        }
        request_path = request_root / f"{name}.json"
        save_request(request_path, request)
        index["audits"].append({"audit_id": audit_id, "request_path": str(request_path),
                                "output_path": str(out_path), "gt_count": len(gt_ids),
                                "valid_reports": len(payload_reports),
                                "excluded_reports": [r for r in records if r["status"] != "ok"]})
    write_json(request_root / "index.json", index)
    return index


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def exact_keys(value: Any, names: set[str], context: str) -> None:
    require(isinstance(value, dict) and set(value) == names, f"{context}: expected keys {sorted(names)}")


def normalized(text: str) -> str:
    return " ".join(text.split())


def validate_response(request: dict[str, Any], response: Any) -> tuple[list[dict[str, Any]], list[str]]:
    request = translate_paths(request, REPO)
    audit_id = request["audit_id"]
    exact_keys(response, {"audit_id", "reports"}, audit_id)
    require(response["audit_id"] == audit_id, f"{audit_id}: response audit_id mismatch")
    require(isinstance(response["reports"], list), f"{audit_id}: reports must be a list")
    meta = request["private_metadata"]
    mapping = {r["report_id"]: r for r in meta["reports"] if r["status"] == "ok"}
    gt_ids = set(meta["gt_ids"])
    seen_reports: set[str] = set()
    records, warnings = [], []
    for report in response["reports"]:
        exact_keys(report, {"report_id", "findings", "vulnerabilities"}, audit_id)
        report_id = report["report_id"]
        require(isinstance(report_id, str) and report_id in mapping and report_id not in seen_reports,
                f"{audit_id}: unexpected or duplicate report ID {report_id!r}")
        seen_reports.add(report_id)
        context = f"{audit_id}/{report_id}"
        original = Path(mapping[report_id]["path"]).read_text(encoding="utf-8")
        require(digest(original) == mapping[report_id]["sha256"], f"{context}: report changed after preparation")
        findings = report["findings"]
        require(isinstance(findings, list), f"{context}: findings must be a list")
        for i, finding in enumerate(findings, 1):
            exact_keys(finding, {"id", "summary", "full_text"}, context)
            require(finding["id"] == f"F-{i}", f"{context}: findings must have contiguous F-1..N IDs")
            require(all(isinstance(finding[k], str) and finding[k].strip() for k in ("summary", "full_text")),
                    f"{context}: finding summary/full_text must be nonempty strings")
            require(normalized(finding["full_text"]) in normalized(original),
                    f"{context}/{finding['id']}: full_text is not a verbatim report excerpt")
        fids = {f["id"] for f in findings}
        verdicts = report["vulnerabilities"]
        require(isinstance(verdicts, list), f"{context}: vulnerabilities must be a list")
        seen_gt: set[str] = set()
        counters = {rubric: {"detected": 0, "matched": set()} for rubric in RUBRICS}
        for verdict in verdicts:
            exact_keys(verdict, {"vuln_id", "lenient", "strict"}, context)
            vid = verdict["vuln_id"]
            require(isinstance(vid, str) and vid in gt_ids and vid not in seen_gt,
                    f"{context}: unexpected or duplicate GT ID {vid!r}")
            seen_gt.add(vid)
            for rubric in RUBRICS:
                decision = verdict[rubric]
                exact_keys(decision, {"detected", "matched_finding_ids", "reasoning"}, f"{context}/{vid}/{rubric}")
                matched = decision["matched_finding_ids"]
                require(type(decision["detected"]) is bool, f"{context}: detected must be bool")
                require(isinstance(matched, list) and all(isinstance(fid, str) for fid in matched),
                        f"{context}: matched_finding_ids must be string array")
                require(len(matched) == len(set(matched)) and set(matched) <= fids,
                        f"{context}/{vid}/{rubric}: invalid or duplicate finding reference")
                require(decision["detected"] == bool(matched),
                        f"{context}/{vid}/{rubric}: detected disagrees with finding references")
                require(isinstance(decision["reasoning"], str) and decision["reasoning"].strip(),
                        f"{context}: reasoning must be nonempty text")
                counters[rubric]["detected"] += int(decision["detected"])
                counters[rubric]["matched"].update(matched)
            if verdict["strict"]["detected"] and not verdict["lenient"]["detected"]:
                warnings.append(f"{context}/{vid}: strict=true but lenient=false; retained for manual review")
        require(seen_gt == gt_ids, f"{context}: missing GT IDs: {sorted(gt_ids - seen_gt)}")
        for rubric in RUBRICS:
            matched = counters[rubric]["matched"]
            records.append({"audit_id": audit_id, "model": mapping[report_id]["model"],
                            "report_id": report_id, "rubric": rubric, "status": "ok",
                            "gt_detected": counters[rubric]["detected"], "gt_total": len(gt_ids),
                            "findings_total": len(findings), "matched_findings": len(matched),
                            "unmatched_findings": len(fids - matched),
                            "unmatched_finding_ids": sorted(fids - matched, key=lambda x: int(x[2:]))})
    require(seen_reports == set(mapping), f"{audit_id}: missing reports: {sorted(set(mapping) - seen_reports)}")
    for excluded in meta["reports"]:
        if excluded["status"] == "ok":
            continue
        for rubric in RUBRICS:
            records.append({"audit_id": audit_id, "model": excluded["model"], "report_id": None,
                            "rubric": rubric, "status": excluded["status"], "gt_detected": 0,
                            "gt_total": len(gt_ids), "findings_total": 0, "matched_findings": 0,
                            "unmatched_findings": 0, "unmatched_finding_ids": []})
    return records, warnings


def ratio(numerator: int, denominator: int) -> float | None:
    return round(100 * numerator / denominator, 4) if denominator else None


def aggregate(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        groups[record["model"], record["rubric"]].append(record)
    rows = []
    for (model, rubric), group in sorted(groups.items()):
        completed = [r for r in group if r["status"] == "ok"]
        detected = sum(r["gt_detected"] for r in group)
        total = sum(r["gt_total"] for r in group)
        completed_gt = sum(r["gt_total"] for r in completed)
        n_findings = sum(r["findings_total"] for r in group)
        matched = sum(r["matched_findings"] for r in group)
        rows.append({"model": model, "rubric": rubric, "audits": len(group),
                     "completed_outputs": len(completed), "failed_or_unavailable_outputs": len(group) - len(completed),
                     "completion_pct": ratio(len(completed), len(group)),
                     "recall_detected": detected, "recall_total": total,
                     "recall_micro_pct": ratio(detected, total),
                     "completed_output_recall_total": completed_gt,
                     "completed_output_recall_micro_pct": ratio(detected, completed_gt),
                     "precision_matched": matched, "precision_total": n_findings,
                     "precision_micro_pct": ratio(matched, n_findings),
                     "unmatched_findings": n_findings - matched})
    return rows


def ingest(args: argparse.Namespace) -> dict[str, Any]:
    index = load_json(args.requests / "index.json")
    records, warnings, pending, sources = [], [], [], []
    for entry in index["audits"]:
        request_path = Path(entry["request_path"])
        request = load_json(request_path)
        response_path = args.responses / f"{safe_name(request['audit_id'])}.json"
        if not response_path.is_file():
            pending.append(request["audit_id"])
            continue
        gt_path = Path(request["private_metadata"]["ground_truth_path"])
        require(digest(gt_path.read_text(encoding="utf-8")) == request["private_metadata"]["ground_truth_sha256"],
                f"{request['audit_id']}: GT changed after request preparation")
        require(digest(request["prompt"]) == request["private_metadata"]["prompt_sha256"],
                f"{request['audit_id']}: prompt changed after request preparation")
        require(digest(request["instructions"]) == request["private_metadata"]["instructions_sha256"],
                f"{request['audit_id']}: evaluator instructions changed after request preparation")
        response_text = response_path.read_text(encoding="utf-8")
        rows, alerts = validate_response(request, json.loads(response_text))
        records.extend(rows)
        warnings.extend(alerts)
        sources.append({"audit_id": request["audit_id"], "request_path": str(request_path.resolve()),
                        "response_path": str(response_path.resolve()), "response_sha256": digest(response_text)})
    if pending and not args.allow_partial:
        raise ValueError(f"Missing {len(pending)} judge responses; use --allow-partial for an explicitly partial summary: {pending}")
    summary = {"format_version": 1, "judge_model": index["judge_model"],
               "reasoning_effort": index["reasoning_effort"], "requested_audits": len(index["audits"]),
               "evaluated_audits": len(sources), "complete": not pending, "pending_audits": pending,
               "rows": aggregate(records), "per_audit": records, "warnings": warnings,
               "response_sources": sources, "limitations": LIMITATIONS}
    write_json(args.output, summary)
    lines = ["# Astra medium pilot — common-judge evaluation", "",
             f"Evaluated {len(sources)}/{len(index['audits'])} audits. Complete: {not pending}.", "",
             "| Model | Rubric | Outputs | Recall (all) | Recall (completed outputs) | Precision | Unmatched findings |",
             "|---|---|---:|---:|---:|---:|---:|"]
    def pct(value: float | None) -> str:
        return "n/a" if value is None else f"{value:.2f}%"
    for row in summary["rows"]:
        lines.append(f"| {row['model']} | {row['rubric']} | {row['completed_outputs']}/{row['audits']} | "
                     f"{row['recall_detected']}/{row['recall_total']} ({pct(row['recall_micro_pct'])}) | "
                     f"{row['recall_detected']}/{row['completed_output_recall_total']} ({pct(row['completed_output_recall_micro_pct'])}) | "
                     f"{row['precision_matched']}/{row['precision_total']} ({pct(row['precision_micro_pct'])}) | "
                     f"{row['unmatched_findings']} |")
    lines.extend(["", "## Interpretation limits", "", *[f"- {x}" for x in LIMITATIONS]])
    if warnings:
        lines.extend(["", "## Manual review flags", "", *[f"- {x}" for x in warnings]])
    args.output.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    prepare_p = sub.add_parser("prepare", help="Write requests; never calls a model")
    prepare_p.add_argument("--sample", type=Path, default=EXPERIMENT / "sample.json")
    prepare_p.add_argument("--dataset-root", type=Path, default=REPO / "datasets")
    prepare_p.add_argument("--raw-root", type=Path, default=EXPERIMENT / "results" / "raw")
    prepare_p.add_argument("--baseline-root", type=Path, default=REPO / "experiments" / "01-baseline" / "results" / "raw")
    prepare_p.add_argument("--new-model-label", choices=[NEW_MODEL], default=NEW_MODEL)
    prepare_p.add_argument("--output-root", type=Path, default=EXPERIMENT)
    prepare_p.add_argument("--seed", type=int, default=20261004)
    ingest_p = sub.add_parser("ingest", help="Validate responses and summarize; never calls a model")
    ingest_p.add_argument("--requests", type=Path, default=EXPERIMENT / "requests" / "eval")
    ingest_p.add_argument("--responses", type=Path, default=EXPERIMENT / "responses" / "eval")
    ingest_p.add_argument("--output", type=Path, default=EXPERIMENT / "results" / "eval" / "pilot_summary.json")
    ingest_p.add_argument("--allow-partial", action="store_true")
    return p


def main() -> None:
    args = parser().parse_args()
    try:
        result = prepare(args) if args.command == "prepare" else ingest(args)
    except (ValueError, KeyError, OSError, TypeError) as exc:
        raise SystemExit(f"ERROR: {exc}") from exc
    if args.command == "prepare":
        print(f"Prepared {len(result['audits'])} offline judge requests under {args.output_root.resolve() / 'requests' / 'eval'}")
    else:
        print(f"Validated {result['evaluated_audits']}/{result['requested_audits']} responses; summary: {args.output.resolve()}")


if __name__ == "__main__":
    main()
