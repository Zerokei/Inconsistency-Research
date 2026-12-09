#!/usr/bin/env python3
"""Validate saved judgments and compare individual GT verdicts; no model calls."""
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location("ultra_eval_for_transitions", Path(__file__).with_name("evaluate_ultra.py"))
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)
base = pilot.base
STATES = ("both_detected", "gain", "loss", "both_missed")


def transition(before: bool, after: bool) -> str:
    return "both_detected" if before and after else "loss" if before else "gain" if after else "both_missed"


def validate_saved(request: dict, source: dict) -> dict:
    """Validate historical response, underlying reports, GT and request hashes."""
    aid, meta = request["audit_id"], request["private_metadata"]
    base.require(base.digest(Path(meta["ground_truth_path"]).read_text()) == meta["ground_truth_sha256"], f"{aid}: saved GT changed")
    base.require(base.digest(request["prompt"]) == meta["prompt_sha256"], f"{aid}: saved prompt changed")
    base.require(base.digest(request["instructions"]) == meta["instructions_sha256"], f"{aid}: saved instructions changed")
    text = Path(source["response_path"]).read_text()
    base.require(base.digest(text) == source["response_sha256"], f"{aid}: saved response changed")
    response = json.loads(text)
    base.validate_response(request, response)
    return response


def decisions(request: dict, response: dict, model: str) -> dict:
    item = next(r for r in request["private_metadata"]["reports"] if r["model"] == model)
    if item["status"] != "ok":
        return {vid: {rubric: {"detected": False, "matched_finding_ids": [],
            "reasoning": "Operational detection failure; counted as FN in all-output recall.",
            "report_status": item["status"]} for rubric in pilot.RUBRICS}
            for vid in request["private_metadata"]["gt_ids"]}
    report = next(r for r in response["reports"] if r["report_id"] == item["report_id"])
    return {v["vuln_id"]: {rubric: {**v[rubric], "report_status": "ok"} for rubric in pilot.RUBRICS}
            for v in report["vulnerabilities"]}


def build_transitions(summary: dict, previous_summary: Path, expected_audits: int = 11,
                      expected_gt: int = 15) -> dict:
    summary = base.translate_paths(summary, base.REPO)
    old_summary_text = previous_summary.read_text()
    old_summary = base.load_json(previous_summary)
    old_sources = {source["audit_id"]: source for source in old_summary["response_sources"]}
    items, sources = [], []
    for source in summary["response_sources"]:
        aid = source["audit_id"]
        request = base.load_json(Path(source["request_path"]))
        response = validate_saved(request, source)
        base.require(aid in old_sources, f"{aid}: missing experiment 03 source for judge drift")
        old_source = old_sources[aid]
        old_request = base.load_json(Path(old_source["request_path"]))
        old_response = validate_saved(old_request, old_source)
        current, previous = request["private_metadata"], old_request["private_metadata"]
        base.require(set(current["gt_ids"]) == set(previous["gt_ids"]), f"{aid}: historical GT IDs differ")
        base.require(current["ground_truth_sha256"] == previous["ground_truth_sha256"], f"{aid}: historical GT differs")
        for model in (pilot.MEDIUM_MODEL, pilot.HIGH_MODEL):
            before = next(r for r in previous["reports"] if r["model"] == model)
            after = next(r for r in current["reports"] if r["model"] == model)
            base.require(before["sha256"] == after["sha256"], f"{aid}/{model}: historical report differs")
        model_decisions = {
            "old_medium": decisions(old_request, old_response, pilot.MEDIUM_MODEL),
            "old_high": decisions(old_request, old_response, pilot.HIGH_MODEL),
            "new_medium": decisions(request, response, pilot.MEDIUM_MODEL),
            "new_high": decisions(request, response, pilot.HIGH_MODEL),
            "ultra": decisions(request, response, pilot.NEW_MODEL),
        }
        for vid in current["gt_ids"]:
            rubrics = {}
            for rubric in pilot.RUBRICS:
                cells = {model: verdicts[vid][rubric] for model, verdicts in model_decisions.items()}
                pairs = {"ultra_vs_medium": ("new_medium", "ultra"),
                         "ultra_vs_high": ("new_high", "ultra"),
                         "medium_judge_drift": ("old_medium", "new_medium"),
                         "high_judge_drift": ("old_high", "new_high")}
                rubrics[rubric] = {**cells, "transitions": {
                    name: transition(cells[before]["detected"], cells[after]["detected"])
                    for name, (before, after) in pairs.items()}}
            items.append({"audit_id": aid, "dataset": aid.split("/", 1)[0], "vuln_id": vid, **rubrics})
        sources.append({"audit_id": aid, "new": source, "previous_experiment_03": old_source})
    base.require(len(items) == len({(x["audit_id"], x["vuln_id"]) for x in items}), "Duplicate per-GT transition")
    audits = {x["audit_id"] for x in items}
    base.require(len(audits) == summary["evaluated_audits"], "Audit count disagrees with validated summary")
    if summary["complete"]:
        base.require(summary["requested_audits"] == len(audits) == expected_audits,
                     f"Complete comparison must contain {expected_audits} paired audits")
        base.require(len(items) == expected_gt, f"Complete comparison must contain the same {expected_gt} GT vulnerabilities")
    totals = []
    for dataset in ("all", "Code4rena", "DeFiHackLabsCVEs"):
        cohort = [x for x in items if dataset == "all" or x["dataset"] == dataset]
        for rubric in pilot.RUBRICS:
            transitions = {}
            for name in ("ultra_vs_medium", "ultra_vs_high", "medium_judge_drift", "high_judge_drift"):
                counts = Counter(x[rubric]["transitions"][name] for x in cohort)
                transitions[name] = {state: counts[state] for state in STATES}
            totals.append({"dataset": dataset, "rubric": rubric, "gt_total": len(cohort),
                "detected_counts": {key: sum(x[rubric][key]["detected"] for x in cohort)
                    for key in ("old_medium", "new_medium", "old_high", "new_high", "ultra")},
                "transitions": transitions,
                "ultra_operational_failure_gt": sum(x[rubric]["ultra"]["report_status"] != "ok" for x in cohort)})
    keys = {pilot.MEDIUM_MODEL: "new_medium", pilot.HIGH_MODEL: "new_high", pilot.NEW_MODEL: "ultra"}
    for row in summary["rows"]:
        detected = sum(x[row["rubric"]][keys[row["model"]]]["detected"] for x in items)
        base.require((detected, len(items)) == (row["recall_detected"], row["recall_total"]),
                     f"{row['model']}/{row['rubric']}: per-GT counts disagree with primary summary")
    return {"format_version": 1, "complete": summary["complete"],
        "expected_audits": expected_audits, "expected_gt_total": expected_gt,
        "evaluated_audits": len(audits), "evaluated_gt_total": len(items),
        "pending_audits": summary["pending_audits"], "judge_model": "gpt-6-astra", "judge_reasoning_effort": "medium",
        "transition_definitions": {"both_detected": "true -> true", "gain": "false -> true",
                                   "loss": "true -> false", "both_missed": "false -> false"},
        "totals": totals, "per_gt": items, "response_sources": sources,
        "previous_summary_path": str(previous_summary.resolve()),
        "previous_summary_sha256": base.digest(old_summary_text),
        "notes": ["Primary Ultra comparisons use newly rejudged Medium/High/Ultra reports; experiment 03 scores are used only for separate judge drift.",
                  "Ultra detection also enables automatic delegation. Differences are not attributable solely to reasoning intensity; the judge remains tool-free Astra Medium.",
                  "Operational Ultra failures contribute false decisions for all-output recall and are explicitly marked.",
                  "Matched finding IDs are local to each report and round. Gains/losses are GT verdict changes, not independent confirmation that claims are correct."]}


def render_markdown(result: dict) -> str:
    lines = ["# Astra Ultra / High / Medium — per-GT verdict transitions", "",
        f"Complete: {result['complete']}. Evaluated {result['evaluated_audits']}/{result['expected_audits']} audits and {result['evaluated_gt_total']}/{result['expected_gt_total']} GT vulnerabilities.", "",
        "The primary comparison uses the three newly judged reports. Judge drift is measured separately against experiment 03.", "",
        "| Dataset | Rubric | GT | Medium | High | Ultra | Ultra−Medium gains/losses | Ultra−High gains/losses | Medium judge gains/losses | High judge gains/losses |",
        "|---|---|---:|---:|---:|---:|---|---|---|---|"]
    for row in result["totals"]:
        count, trans = row["detected_counts"], row["transitions"]
        changes = [f"{trans[key]['gain']} / {trans[key]['loss']}" for key in
                   ("ultra_vs_medium", "ultra_vs_high", "medium_judge_drift", "high_judge_drift")]
        lines.append(f"| {row['dataset']} | {row['rubric']} | {row['gt_total']} | {count['new_medium']} | {count['new_high']} | {count['ultra']} | " + " | ".join(changes) + " |")
    lines.extend(["", "## All GT verdicts", "", "1 = detected; 0 = missed; * = operational failure. Previous columns are experiment 03 judgments.", "",
                  "| Audit / GT | Rubric | Previous Medium | New Medium | Previous High | New High | Ultra |",
                  "|---|---|---:|---:|---:|---:|---:|"])
    for item in result["per_gt"]:
        for rubric in pilot.RUBRICS:
            cells = []
            for key in ("old_medium", "new_medium", "old_high", "new_high", "ultra"):
                decision = item[rubric][key]
                cells.append(str(int(decision["detected"])) + ("*" if decision["report_status"] != "ok" else ""))
            lines.append(f"| {item['audit_id']} / {item['vuln_id']} | {rubric} | " + " | ".join(cells) + " |")
    lines.extend(["", "## Interpretation", "", *[f"- {note}" for note in result["notes"]]])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=Path, default=pilot.EXPERIMENT / "requests/eval")
    parser.add_argument("--responses", type=Path, default=pilot.EXPERIMENT / "responses/eval")
    parser.add_argument("--previous-summary", type=Path, default=pilot.HIGH_EXPERIMENT / "results/eval/pilot_summary.json")
    parser.add_argument("--output", type=Path, default=pilot.EXPERIMENT / "results/eval/verdict_transitions.json")
    parser.add_argument("--allow-partial", action="store_true")
    args = parser.parse_args()
    try:
        with TemporaryDirectory(prefix="astra-verdict-validation-") as temp:
            summary = pilot.ingest(SimpleNamespace(requests=args.requests, responses=args.responses,
                previous_summary=args.previous_summary, allow_partial=args.allow_partial,
                output=Path(temp) / "validated_summary.json"))
        result = build_transitions(summary, args.previous_summary)
        base.write_json(args.output, result)
        args.output.with_suffix(".md").write_text(render_markdown(result))
    except (ValueError, KeyError, OSError, TypeError) as exc:
        raise SystemExit(f"ERROR: {exc}") from exc
    print(f"Validated per-GT comparison: {result['evaluated_audits']}/11 audits, {result['evaluated_gt_total']}/15 GT; complete={result['complete']}")


if __name__ == "__main__":
    main()
