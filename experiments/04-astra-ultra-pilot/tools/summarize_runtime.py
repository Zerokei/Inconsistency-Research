"""Offline, integrity-checked runtime comparison of the frozen three-effort cohort.

Only run after evaluate_ultra.py ingest has produced a complete summary. Report
the CLI's usage verbatim; its coverage of delegated child usage is unverified.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP.parents[1]))
from src.artifacts import read_json
REPO = EXP.parents[1]
MEDIUM = EXP.parent / "02-astra-medium-pilot"
HIGH = EXP.parent / "03-astra-high-pilot"
MODEL = "gpt-6-astra"
EFFORTS = ("medium", "high", "ultra")
COLLAB_TYPES = {"collab_tool_call", "collab_agent_tool_call"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return read_json(path, EXP.parents[1])


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def file_digest(path):
    # Hash the saved bytes, including final newlines and trailing whitespace.
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cohort(sample):
    audits = sample["audits"]
    ids = [a["audit_id"] for a in audits]
    require(len(ids) == 11 and len(set(ids)) == 11, "Expected exactly 11 unique frozen audits")
    return {a["audit_id"]: a for a in audits}


def normalized_args(meta, judge=False):
    """Remove only the declared effort/delegation differences; reject others."""
    effort = meta["reasoning_effort"]
    args, result, seen = meta["cli_arguments"], [], Counter()
    i = 0
    while i < len(args):
        token = args[i]
        value = args[i + 1] if i + 1 < len(args) else None
        if token == "-c" and value and value.startswith("model_reasoning_effort="):
            require(value == "model_reasoning_effort=" + json.dumps(effort), "CLI effort differs from metadata")
            result.extend([token, 'model_reasoning_effort="medium"'])
            seen["effort"] += 1
            i += 2
        elif token == "-c" and value and value.startswith("agents.max_concurrent_threads_per_session="):
            require(effort == "ultra" and value == "agents.max_concurrent_threads_per_session=3",
                    "Unexpected agent concurrency configuration")
            seen["agent_limit"] += 1
            i += 2
        elif token in {"--enable", "--disable"} and value == "multi_agent":
            require(token == ("--enable" if effort == "ultra" else "--disable"), "Incorrect multi_agent setting")
            seen["delegation"] += 1
            i += 2
        elif token == "--output-schema":
            require(judge and value == "<isolated-temp-dir>/schema.json", "Unexpected schema configuration")
            seen["schema"] += 1
            i += 2
        else:
            result.append(token)
            i += 1
    require(seen == Counter(effort=1, delegation=1, agent_limit=int(effort == "ultra"), schema=int(judge)),
            "Missing or repeated effort, delegation, agent limit or schema configuration")
    return result


def aggregate(metas):
    counters = Counter()
    for meta in metas:
        for key, value in meta.get("usage", {}).items():
            require(isinstance(value, (int, float)) and not isinstance(value, bool)
                    and math.isfinite(value) and value >= 0, f"Invalid usage counter: {key}")
            counters[key] += value
    latencies = [m["latency_seconds"] for m in metas if m.get("latency_seconds") is not None]
    report_lengths = [m["output_chars"] for m in metas if m["status"] == "ok" and m.get("output_chars") is not None]
    require(all(isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in report_lengths),
            "Invalid successful final report character count")
    return {
        "attempts": len(metas), "status_counts": dict(Counter(m["status"] for m in metas)),
        "usage_reporting_attempts": sum(bool(m.get("usage")) for m in metas),
        "usage_as_reported": dict(counters),
        "final_report_chars_sum": sum(report_lengths),
        "final_report_chars_reporting_successes": len(report_lengths),
        "final_report_chars_scope": "Unicode characters in successful saved final text only; judge final text is JSON. Separate from CLI output_tokens.",
        "latency_reporting_attempts": len(latencies),
        "latency_sum_seconds": round(sum(latencies), 2),
        "latency_median_seconds": statistics.median(latencies) if latencies else None,
        "first_started_at": min((m["started_at"] for m in metas if m.get("started_at")), default=None),
        "last_completed_at": max((m["completed_at"] for m in metas if m.get("completed_at")), default=None),
        "tool_activity_events": sum(len(m.get("tool_events", [])) for m in metas),
        "collaboration_event_observations": sum(len(m.get("collaboration_events", [])) for m in metas),
        "audits_with_observed_collaboration": sorted({m["audit_id"] for m in metas if m.get("collaboration_events")}),
    }


def ratio(numerator, denominator):
    usage_complete = all(a["usage_reporting_attempts"] == a["attempts"] for a in (numerator, denominator))
    values = {"usage_available_for_all_current_attempts": usage_complete}
    for key in ("input_tokens", "output_tokens", "reasoning_output_tokens"):
        den = denominator["usage_as_reported"].get(key, 0)
        values[key] = round(numerator["usage_as_reported"].get(key, 0) / den, 4) if den and usage_complete else None
    den = denominator["latency_sum_seconds"]
    values["latency_sum"] = round(numerator["latency_sum_seconds"] / den, 4) if den else None
    values["usage_ratio_scope"] = "Reported CLI counters only; total child usage inclusion is unknown."
    return values


def inspect_events(path, meta):
    """Count event observations, not presumed child tasks or duplicated usage."""
    events, invalid_lines = [], 0
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            invalid_lines += 1
    items = [e.get("item", {}) for e in events]
    collaboration = [i for i in items if i.get("type") in COLLAB_TYPES]
    tools = [i for i in items if i.get("type") not in {None, "agent_message", "reasoning", "error", *COLLAB_TYPES}]
    usage_events = [e for e in events if e.get("type") == "turn.completed"]
    matches = {"collaboration": collaboration == meta.get("collaboration_events", []),
               "tools": tools == meta.get("tool_events", []),
               "usage": (usage_events[-1].get("usage", {}) if usage_events else {}) == meta.get("usage", {})}
    if meta["status"] == "ok":
        require(all(matches.values()), f"Successful metadata differs from event log: {path}")
        require(bool(usage_events) and bool(meta.get("usage")) and not tools
                and not any(e.get("type") == "turn.failed" for e in events),
                f"Successful metadata lacks a successful terminal event: {path}")
    identified = {(i["type"], str(i["id"])) for i in collaboration if i.get("id") is not None}
    return {
        "event_type_counts": dict(Counter(e.get("type", "unknown") for e in events)),
        "unparseable_event_lines": invalid_lines,
        "metadata_matches_parsed_log": matches,
        "external_tool_event_observations": len(tools),
        "collaboration_item_type_counts": dict(Counter(i["type"] for i in collaboration)),
        "collaboration_event_observations": len(collaboration),
        "unique_identified_collaboration_items": len(identified),
        "collaboration_observations_without_item_id": sum(i.get("id") is None for i in collaboration),
        "turn_completed_usage_events": len(usage_events),
        "usage_selection": "Runner metadata retains the last turn.completed usage; events are not added together.",
    }


def read_attempt(path, aid, effort, paths, judge=False):
    meta_path = path.with_suffix(".meta.json")
    meta = read(meta_path)
    require(meta.get("audit_id") == aid and meta.get("model_id") == MODEL
            and meta.get("reasoning_effort") == effort, f"Attempt identity mismatch: {meta_path}")
    require(meta.get("status") in {"ok", "failed"} and meta.get("completed_at") and meta.get("started_at"),
            f"Attempt is not finalized: {meta_path}")
    require(isinstance(meta.get("latency_seconds"), (int, float))
            and math.isfinite(meta["latency_seconds"]) and meta["latency_seconds"] >= 0,
            f"Invalid attempt latency: {meta_path}")
    require(datetime.fromisoformat(meta["completed_at"]) >= datetime.fromisoformat(meta["started_at"]),
            f"Invalid attempt timestamps: {meta_path}")
    normalized_args(meta, judge)
    if effort == "ultra" or judge:
        require(meta.get("delegation_enabled") is (effort == "ultra"), f"Delegation declaration mismatch: {meta_path}")
    else:
        require(meta.get("delegation_enabled", False) is False, f"Unexpected delegation: {meta_path}")
    if meta["status"] == "ok":
        require(not meta.get("tool_events"), f"Forbidden external tool activity in successful output: {meta_path}")
    if effort != "ultra":
        require(not meta.get("collaboration_events"), f"Unexpected collaboration: {meta_path}")
    if meta["status"] == "ok":
        require(path.is_file() and file_digest(path) == meta["output_sha256"], f"Report bytes changed: {path}")
        require(meta.get("output_chars") == len(path.read_text(encoding="utf-8")),
                f"Final report character count differs from saved text: {path}")
        paths.add(path)
    elif path.exists():
        # A terminal failure may preserve text; the evaluator excludes it by
        # finalized metadata status regardless of the report's contents.
        paths.add(path)
    paths.add(meta_path)
    events_path = path.with_suffix(".events.jsonl")
    event_info = inspect_events(events_path, meta)
    paths.add(events_path)
    for optional in (path.with_suffix(".stderr.log"), path.with_suffix(".candidate.txt")):
        if optional.is_file():
            paths.add(optional)
    return meta, event_info


def build_summary():
    paths = {EXP / "sample.json", MEDIUM / "sample.json", HIGH / "sample.json"}
    selected = cohort(read(EXP / "sample.json"))
    high_sample = cohort(read(HIGH / "sample.json"))
    medium_sample = {a["audit_id"]: a for a in read(MEDIUM / "sample.json")["audits"]}
    require(set(selected) == set(high_sample) and set(selected) <= set(medium_sample), "Frozen cohorts differ")
    for aid, audit in selected.items():
        require(all(audit[k] == high_sample[aid][k] == medium_sample[aid][k]
                    for k in ("source_bundle_sha256", "source_bundle_chars", "gt_count")), f"Frozen sample changed: {aid}")
    score_path = EXP / "results/eval/pilot_summary.json"
    scores = read(score_path)
    sources = scores["response_sources"]
    require(scores.get("complete") is True and scores.get("judge_model") == MODEL
            and scores.get("reasoning_effort") == "medium" and scores.get("requested_audits") == len(selected)
            and scores.get("evaluated_audits") == len(selected) and not scores.get("pending_audits")
            and not scores.get("pending_detection_audits") and not scores.get("pending_judge_audits")
            and len(sources) == len(selected) and {s["audit_id"] for s in sources} == set(selected),
            "Runtime summary requires complete validated evaluation of exactly the frozen cohort")
    expected_rows = {(aid, f"{MODEL}-{effort}", rubric) for aid in selected
                     for effort in EFFORTS for rubric in ("lenient", "strict")}
    rows = scores["per_audit"]
    require(len(rows) == len(expected_rows) and {(r["audit_id"], r["model"], r["rubric"]) for r in rows} == expected_rows
            and all(r["gt_total"] == selected[r["audit_id"]]["gt_count"] for r in rows), "Evaluation denominators differ")
    paths.add(score_path)
    metas = {effort: [] for effort in EFFORTS}
    checks, event_details, baseline_args = [], [], None
    detector_outputs, detector_metas = {}, {}
    for aid, audit in selected.items():
        attempts = {}
        for effort, root in zip(EFFORTS, (MEDIUM, HIGH, EXP)):
            output = root / "results/raw" / aid / f"{MODEL}-{effort}.txt"
            meta, events = read_attempt(output, aid, effort, paths)
            require(effort == "ultra" or meta["status"] == "ok", f"Original {effort} report must have succeeded: {aid}")
            request_path = root / "requests/detection" / (aid.replace("/", "__") + ".json")
            request = read(request_path)
            require(request["audit_id"] == aid and Path(request["output_path"]).resolve() == output.resolve()
                    and not request.get("output_schema")
                    and (effort == "medium" or (request.get("model") == MODEL and request.get("reasoning_effort") == effort))
                    and (effort != "ultra" or request.get("delegation_enabled") is True)
                    and digest(request["prompt"]) == meta["prompt_sha256"] == audit["source_bundle_sha256"]
                    and digest(request["instructions"]) == meta["instructions_sha256"]
                    and len(request["prompt"]) == audit["source_bundle_chars"]
                    and meta["schema_sha256"] == digest("null"), f"Frozen detector request mismatch: {aid}/{effort}")
            paths.add(request_path)
            detector_outputs[aid, effort] = output
            detector_metas[aid, effort] = meta
            attempts[effort] = meta
            metas[effort].append(meta)
            event_details.append({"audit_id": aid, "role": "detection", "effort": effort, **events})
        mm, hm, um = (attempts[e] for e in EFFORTS)
        baseline_args = normalized_args(mm)
        valid = {
            "same_prompt": mm["prompt_sha256"] == hm["prompt_sha256"] == um["prompt_sha256"],
            "same_instructions": mm["instructions_sha256"] == hm["instructions_sha256"] == um["instructions_sha256"],
            "same_cli_version": mm["cli_version"] == hm["cli_version"] == um["cli_version"],
            "same_arguments_except_effort_and_declared_delegation": baseline_args == normalized_args(hm) == normalized_args(um),
            "same_external_tool_disables": mm["disabled_features"] == hm["disabled_features"]
                and [f for f in mm["disabled_features"] if f != "multi_agent"] == um["disabled_features"],
            "isolated_context": all(m.get("fresh_session") is True and m.get("network_tools") == "disabled"
                                    and m.get("project_doc_max_bytes") == 0 and m.get("auth") == "chatgpt"
                                    for m in attempts.values()),
        }
        checks.append({"audit_id": aid, "checks": valid, "passed": all(valid.values())})
    require(all(c["passed"] for c in checks), "Detector comparability checks failed: " + json.dumps(checks))
    require(set((EXP / "results/raw").rglob(f"{MODEL}-ultra.meta.json")) ==
            {detector_outputs[aid, "ultra"].with_suffix(".meta.json") for aid in selected},
            "Extra or missing current Ultra detector attempts")
    require(set(scores["completed_triplet_audit_ids"]) ==
            {aid for aid in selected if detector_metas[aid, "ultra"]["status"] == "ok"},
            "Completed-triplet score cohort differs from detector statuses")
    judges = []
    judge_meta_paths = set()
    for source in sources:
        aid = source["audit_id"]
        safe = aid.replace("/", "__")
        output = EXP / "responses/eval" / f"{safe}.json"
        request_path = EXP / "requests/eval" / f"{safe}.json"
        require(Path(source["response_path"]).resolve() == output.resolve()
                and Path(source["request_path"]).resolve() == request_path.resolve()
                and file_digest(output) == source["response_sha256"], f"Scored response provenance changed: {aid}")
        meta, events = read_attempt(output, aid, "medium", paths, judge=True)
        request = read(request_path)
        require(meta["status"] == "ok" and request["audit_id"] == aid and request["model"] == MODEL
                and request["reasoning_effort"] == "medium" and request.get("delegation_enabled") is False
                and Path(request["output_path"]).resolve() == output.resolve()
                and digest(request["prompt"]) == meta["prompt_sha256"]
                and digest(request["instructions"]) == meta["instructions_sha256"]
                and digest(json.dumps(request["output_schema"], sort_keys=True)) == meta["schema_sha256"]
                and normalized_args(meta, judge=True) == normalized_args(detector_metas[aid, "medium"])
                and meta["cli_version"] == detector_metas[aid, "medium"]["cli_version"],
                f"Judge identity or configuration changed: {aid}")
        private = request["private_metadata"]
        reports = private["reports"]
        require(len(reports) == 3 and {r["model"] for r in reports} == {f"{MODEL}-{e}" for e in EFFORTS}
                and len(private["gt_ids"]) == selected[aid]["gt_count"], f"Judge report/GT cohort changed: {aid}")
        gt_path = Path(private["ground_truth_path"])
        require(digest(gt_path.read_text(encoding="utf-8")) == private["ground_truth_sha256"], f"Judged ground truth changed: {aid}")
        paths.add(gt_path)
        for report in reports:
            effort = report["model"].removeprefix(MODEL + "-")
            detector = detector_metas[aid, effort]
            report_path = detector_outputs[aid, effort]
            require(Path(report["path"]).resolve() == report_path.resolve()
                    and report["status"] == ("ok" if detector["status"] == "ok" else "run_failed")
                    and report["sha256"] == (file_digest(report_path) if report_path.is_file() else digest("")),
                    f"Judged report provenance changed: {aid}/{effort}")
            if detector["status"] == "failed":
                require(report.get("metadata_sha256") == file_digest(report_path.with_suffix(".meta.json")),
                        f"Judged failure provenance changed: {aid}/{effort}")
        paths.add(request_path)
        judges.append(meta)
        judge_meta_paths.add(output.with_suffix(".meta.json"))
        event_details.append({"audit_id": aid, "role": "evaluation", "effort": "medium", **events})
    require(set((EXP / "responses/eval").glob("*.meta.json")) == judge_meta_paths, "Extra or missing current judge attempts")
    summaries = {effort: aggregate(values) for effort, values in metas.items()}
    summary = {
        "format_version": 1, "cohort_audit_ids": list(selected), "audits": len(selected),
        "gt_total": sum(a["gt_count"] for a in selected.values()),
        "medium_detection_same_11": summaries["medium"], "high_detection_same_11": summaries["high"],
        "ultra_detection": summaries["ultra"], "evaluation": aggregate(judges),
        "high_over_medium_detector_ratio": ratio(summaries["high"], summaries["medium"]),
        "ultra_over_medium_detector_ratio": ratio(summaries["ultra"], summaries["medium"]),
        "ultra_over_high_detector_ratio": ratio(summaries["ultra"], summaries["high"]),
        "artifact_checks": checks, "all_checks_passed": True, "event_details": event_details,
        "delegation": {"ultra_enabled": True, "max_concurrent_threads_per_session": 3,
            "observed_collaboration_event_count": sum(e["collaboration_event_observations"] for e in event_details if e["effort"] == "ultra"),
            "unique_identified_collaboration_items": sum(e["unique_identified_collaboration_items"] for e in event_details if e["effort"] == "ultra"),
            "child_usage_included_in_parent_counters": "unknown", "total_child_usage": None,
            "total_usage_including_children_verified": False,
            "event_count_note": "Started/completed observations may share one item ID. Item counts do not establish child count or child usage; zero visible events does not independently verify absence of delegated work."},
        "caveats": [
            "Ultra changes effort and enables automatic delegation. This is not a pure effort-only comparison.",
            "One run per audit and configuration; latency and reported usage include service and cache variability.",
            "CLI turn.completed usage is reported as saved, with unknown inclusion of delegated child usage. It is not a verified total or a bill.",
            "Cached input and reasoning output are subsets of input and output respectively; do not add them again.",
            "Final report characters measure successful saved text; CLI output_tokens may also cover reasoning and other generated output, so they do not measure final report length.",
            "CLI arguments attest requested settings, not independent server model identity.",
            "Primary ratios use the final attempt for each frozen audit, including terminal failures; archived attempts are separately accounted below.",
        ],
    }
    archived = []
    for directory in (EXP / "results/raw", EXP / "responses/eval"):
        for path in sorted(directory.rglob("*.meta.json.failed-*")):
            archived.append(read(path))
            paths.add(path)
    summary["archived_current_experiment_attempts"] = aggregate(archived)
    summary["archived_attempts_incomplete_accounting"] = any(not m.get("completed_at") or not m.get("usage") for m in archived)
    current = metas["ultra"] + judges + archived
    summary["current_experiment_all_observed_attempts"] = aggregate(current)
    starts = [m["started_at"] for m in current if m.get("started_at")]
    ends = [m["completed_at"] for m in current if m.get("completed_at")]
    summary["elapsed_wall_seconds"] = round((max(map(datetime.fromisoformat, ends)) - min(map(datetime.fromisoformat, starts))).total_seconds(), 2)
    summary["quota"] = {"note": "Shared account use includes this chat and other activity; not an isolated experiment bill."}
    before_path, after_path = EXP / "results/usage-before.json", EXP / "results/usage-after.json"
    for path in (before_path, after_path):
        if path.is_file():
            paths.add(path)
    if before_path.is_file() and after_path.is_file():
        before = read(before_path)["rateLimitsByLimitId"]["codex"]["primary"]
        after = read(after_path)["rateLimitsByLimitId"]["codex"]["primary"]
        same_window = before["resetsAt"] == after["resetsAt"]
        summary["quota"].update(before_used_percent=before["usedPercent"], after_used_percent=after["usedPercent"],
            same_reset_window=same_window,
            change_percentage_points=after["usedPercent"] - before["usedPercent"] if same_window else None)
    source_paths = {*(EXP / "tools").glob("*.py"), MEDIUM / "tools/run_codex.py",
                    MEDIUM / "tools/evaluate_pilot.py", HIGH / "tools/run_codex.py",
                    HIGH / "tools/evaluate_high.py", REPO / "src/detection/input_builder.py",
                    REPO / "src/prompts/baseline_v1.py", REPO / "src/prompts/astra_medium_pilot_v1.py"}
    summary["source_sha256"] = {str(p.relative_to(REPO)): file_digest(p) for p in sorted(source_paths)}
    summary["artifact_sha256"] = {str(p.relative_to(REPO)): file_digest(p) for p in sorted(paths)}
    return summary


def main():
    try:
        summary = build_summary()
    except (ValueError, KeyError, OSError, TypeError) as exc:
        raise SystemExit(f"Runtime summary not produced: {exc}") from exc
    (EXP / "results/runtime_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items()
                      if k not in {"artifact_checks", "event_details", "source_sha256", "artifact_sha256"}}, indent=2))


if __name__ == "__main__":
    main()
