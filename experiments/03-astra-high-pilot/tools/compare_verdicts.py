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

spec = importlib.util.spec_from_file_location("high_eval_for_transitions", Path(__file__).with_name("evaluate_high.py"))
high = importlib.util.module_from_spec(spec)
spec.loader.exec_module(high)
base = high.base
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
            "report_status": item["status"]} for rubric in high.RUBRICS}
            for vid in request["private_metadata"]["gt_ids"]}
    report = next(r for r in response["reports"] if r["report_id"] == item["report_id"])
    return {v["vuln_id"]: {rubric: {**v[rubric], "report_status": "ok"} for rubric in high.RUBRICS}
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
        base.require(aid in old_sources, f"{aid}: no previous Medium response for per-GT drift")
        old_source = old_sources[aid]
        old_request = base.load_json(Path(old_source["request_path"]))
        old_response = validate_saved(old_request, old_source)
        new_meta, old_meta = request["private_metadata"], old_request["private_metadata"]
        base.require(set(new_meta["gt_ids"]) == set(old_meta["gt_ids"]), f"{aid}: historical GT ID set differs")
        base.require(new_meta["ground_truth_sha256"] == old_meta["ground_truth_sha256"], f"{aid}: historical GT differs")
        medium_meta = next(r for r in new_meta["reports"] if r["model"] == high.MEDIUM_MODEL)
        old_medium_meta = next(r for r in old_meta["reports"] if r["model"] == high.MEDIUM_MODEL)
        base.require(medium_meta["sha256"] == old_medium_meta["sha256"], f"{aid}: historical Medium report differs")
        medium = decisions(request, response, high.MEDIUM_MODEL)
        larger = decisions(request, response, high.NEW_MODEL)
        old_medium = decisions(old_request, old_response, high.MEDIUM_MODEL)
        for vid in new_meta["gt_ids"]:
            rubrics = {}
            for rubric in high.RUBRICS:
                before, now, after = old_medium[vid][rubric], medium[vid][rubric], larger[vid][rubric]
                rubrics[rubric] = {"old_medium": before, "new_medium": now, "high": after,
                    "medium_to_high": transition(now["detected"], after["detected"]),
                    "old_to_new_medium": transition(before["detected"], now["detected"])}
            items.append({"audit_id": aid, "dataset": aid.split("/", 1)[0], "vuln_id": vid, **rubrics})
        sources.append({"audit_id": aid, "new": source, "old_medium": old_source})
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
        for rubric in high.RUBRICS:
            pair = Counter(x[rubric]["medium_to_high"] for x in cohort)
            drift = Counter(x[rubric]["old_to_new_medium"] for x in cohort)
            counts = {model: sum(x[rubric][model]["detected"] for x in cohort)
                      for model in ("old_medium", "new_medium", "high")}
            totals.append({"dataset": dataset, "rubric": rubric, "gt_total": len(cohort),
                "detected_counts": counts, "medium_to_high": {s: pair[s] for s in STATES},
                "old_to_new_medium": {s: drift[s] for s in STATES},
                "high_operational_failure_gt": sum(x[rubric]["high"]["report_status"] != "ok" for x in cohort)})
    for row in summary["rows"]:
        key = "high" if row["model"] == high.NEW_MODEL else "new_medium"
        detected = sum(x[row["rubric"]][key]["detected"] for x in items)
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
        "notes": ["Medium-to-High compares the newly rejudged pair; historical Medium is used only for separate judge-drift analysis.",
                  "Gains and losses are per-GT verdict transitions, not proof that every model finding is correct.",
                  "Operational High failures contribute false decisions for all-output recall and are explicitly marked.",
                  "Matched finding IDs are local to each report and each judging round; do not compare IDs across rounds."]}


def render_markdown(result: dict) -> str:
    lines = ["# Astra reasoning-effort comparison — per-GT verdict transitions", "",
             f"Complete: {result['complete']}. Evaluated {result['evaluated_audits']}/{result['expected_audits']} audits and {result['evaluated_gt_total']}/{result['expected_gt_total']} GT vulnerabilities.", "",
             "Both detectors use the same new Astra Medium judgments; old Medium judgments appear only in the drift columns.", "",
             "| Dataset | Rubric | GT | New Medium | High | High gains | High losses | Medium judge gains | Medium judge losses |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for row in result["totals"]:
        count, pair, drift = row["detected_counts"], row["medium_to_high"], row["old_to_new_medium"]
        lines.append(f"| {row['dataset']} | {row['rubric']} | {row['gt_total']} | {count['new_medium']} | {count['high']} | {pair['gain']} | {pair['loss']} | {drift['gain']} | {drift['loss']} |")
    lines.extend(["", "## All evaluated GT verdicts", "", "1 = detected; 0 = missed. An asterisk marks an operational failure rather than a completed report.", "",
                  "| Audit / GT | Old M lenient | New M lenient | High lenient | Old M strict | New M strict | High strict |",
                  "|---|---:|---:|---:|---:|---:|---:|"])
    for item in result["per_gt"]:
        cells = []
        for rubric in high.RUBRICS:
            for model in ("old_medium", "new_medium", "high"):
                decision = item[rubric][model]
                cells.append(str(int(decision["detected"])) + ("*" if decision["report_status"] != "ok" else ""))
        lines.append(f"| {item['audit_id']} / {item['vuln_id']} | " + " | ".join(cells) + " |")
    lines.extend(["", "## Interpretation", "", *[f"- {note}" for note in result["notes"]]])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=Path, default=high.EXPERIMENT / "requests/eval")
    parser.add_argument("--responses", type=Path, default=high.EXPERIMENT / "responses/eval")
    parser.add_argument("--previous-summary", type=Path, default=high.MEDIUM_EXPERIMENT / "results/eval/pilot_summary.json")
    parser.add_argument("--output", type=Path, default=high.EXPERIMENT / "results/eval/verdict_transitions.json")
    parser.add_argument("--allow-partial", action="store_true")
    args = parser.parse_args()
    try:
        with TemporaryDirectory(prefix="astra-verdict-validation-") as temp:
            summary = high.ingest(SimpleNamespace(requests=args.requests, responses=args.responses,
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
