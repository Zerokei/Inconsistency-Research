"""Freeze and run the next explicitly budgeted ten-case Judge tranche.

Existing v9 matching and binary/local-read v5 screening are reused unchanged.
Empty completed detector reports are scored offline, outside the ten-case quota.
An execution is single-use: interrupted or failed stages are never auto-retried.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import sys
import time

sys.dont_write_bytecode = True
EXPERIMENT = Path(__file__).resolve().parents[1]
REPO = EXPERIMENT.parents[1]
PROTOCOL = "actaint-judge-next10-v1"
OVERLAY = (
    "tools/judge_next10_v1.py", "tools/judge_pilot_runner_v1.py",
    "tools/judge_local_read_v4.py", "tools/judge_local_read_v5.py",
    "tools/judge_codex_transport_v4.py", "tools/judge_source_reader_v2.py",
    "tools/judge_binary_screen_v1.py", "tools/resource_guard.py", "tools/codex_transport_v2.py",
    "evaluation/prompts/screen-local-read-v4.txt", "evaluation/prompts/screen-local-read-v5.txt",
    "evaluation/schemas-screen-v5/screen.json",
    "evaluation/protocol-screen-local-read-v4.json", "evaluation/protocol-screen-local-read-v5.json",
)


class BatchStop(BaseException):
    """Escape the scoring core's ordinary per-stage exception handlers."""


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".tmp-{os.getpid()}")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(temp, path)


def inventory(root):
    return {p.relative_to(root).as_posix(): sha(p)
            for p in sorted(root.rglob("*")) if p.is_file()}


def select_cases(frame, completed, pending):
    by_id = {r["sample_id"]: r for r in frame}
    if len(by_id) != len(frame) or not set(pending) <= set(by_id):
        raise ValueError("Duplicate sample identity or unknown pending sample")
    remaining = [r for r in frame if r["sample_id"] not in completed and r["report_block_count"] > 0]
    remaining_ids = {r["sample_id"] for r in remaining}
    if len(pending) != len(set(pending)) or not set(pending) <= remaining_ids:
        raise ValueError("Pending samples must be unique unfinished nonempty reports")
    selected = [by_id[sid] for sid in pending]
    selected += [r for r in remaining if r["sample_id"] not in pending][:10 - len(selected)]
    if len(selected) != 10:
        raise ValueError("Exactly ten unfinished nonempty cases are required")
    empty = [r for r in frame if r["sample_id"] not in completed and not r["report_block_count"]]
    return selected, empty


def load_runtime(prepared):
    tools = prepared / "runtime/11-actaint-buggy-batch/tools"
    baseline = prepared / "runtime/10-actaint-baseline/tools"
    sys.path[:0] = [str(tools), str(baseline)]
    adapter = "judge_citation_newline_v1" if (tools / "judge_citation_newline_v1.py").exists() else "judge_local_read_v5"
    names = ("llm_judge_v9", "judge_binary_screen_v1", adapter, "judge_pilot_runner_v1")
    modules = [importlib.import_module(name) for name in names]
    for module in modules:
        if not Path(module.__file__).resolve().is_relative_to((prepared / "runtime").resolve()):
            raise ValueError("Refusing a Judge module outside the frozen runtime")
    return modules


def verify(prepared):
    prepared = prepared.resolve(strict=True)
    plan = read(prepared / "plan.json")
    if plan.get("protocol_id") != PROTOCOL or plan.get("model") != {
            "name": "gpt-6.1-sol", "reasoning_effort": "high"}:
        raise ValueError("Unexpected protocol or model")
    limits = plan["limits"]
    if limits != {"max_cli_tasks": 60, "per_case_cli_cap": 12,
                  "request_timeout_seconds": 300, "token_soft_stop": 3_000_000}:
        raise ValueError("Limits differ from the user's selected next-ten budget")
    for rel, digest in plan["files_sha256"].items():
        path = (prepared / rel).resolve(strict=True)
        if not path.is_relative_to(prepared) or path.is_symlink() or sha(path) != digest:
            raise ValueError(f"Frozen input/runtime changed: {rel}")
    actual = set(inventory(prepared)) - {"plan.json", "verification.json"}
    if actual != set(plan["files_sha256"]):
        raise ValueError("Unexpected or missing preparation file")
    v9, binary, local, stats = load_runtime(prepared)
    selected, empty = plan["selected_cases"], plan["empty_cases"]
    if len(selected) != 10 or len(empty) != 28:
        raise ValueError("Expected ten new nonempty cases and 28 offline empty cases")
    bundles = {}
    for row in selected + empty:
        sid = row["sample_id"]
        if sid in bundles:
            raise ValueError("Duplicate sample in the run plan")
        case = prepared / "inputs" / sid
        if sha(case / "prepared.json") != row["prepared_sha256"]:
            raise ValueError("Prepared case identity changed")
        bundle = v9.verify_prepared(case)
        if bundle["sample_id"] != sid or bundle["case_id"] != row["case_id"] \
                or bundle["case_complete"] is not True or bundle["gt_readiness"]["status"] != "ready" \
                or len(bundle["report_blocks"]) != row["report_block_count"]:
            raise ValueError("Case identity, detector completion, reference readiness or report count differs")
        bundles[sid] = bundle
    return plan, bundles, (v9, binary, local, stats)


def prepare(package, output):
    package, output = package.resolve(strict=True), output.resolve()
    if output.exists():
        raise ValueError("Preparation must use a new destination")
    prior = EXPERIMENT / "results/20261031-expanded-gt-v5"
    prior_binary = read(EXPERIMENT / "results/20261031-binary-screen-v1/summary.json")
    completed = {r["sample_id"] for r in prior_binary["cases"]}
    pending = [r["sample_id"] for r in prior_binary["unstarted_or_incomplete_cases"]]
    if len(completed) != 7 or len(pending) != 3:
        raise ValueError("Prior seven-completed/three-unstarted lineage changed")
    index = read(package / "index.host-only.json")
    selected, empty = select_cases(index["cases"], completed, pending)
    output.mkdir(parents=True)
    shutil.copytree(package / "runtime", output / "runtime")
    for relative in OVERLAY:
        target = output / "runtime/11-actaint-buggy-batch" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(EXPERIMENT / relative, target)
    for name in ("summary.json", "confirmed_tp.json", "fp.json", "possible_tp.json", "reference-decisions.json"):
        shutil.copyfile(prior / name, output / ("parent-" + name))
    shutil.copyfile(REPO / "datasets/manifest.json", output / "dataset-manifest.snapshot.json")
    shutil.copyfile(package / "index.host-only.json", output / "input-index.snapshot.json")
    current_checks = []
    for row in selected + empty:
        src = package / row["prepared"]
        ref = read(src / "reference-snapshot.json")
        meta = ref["case_json"]
        base = (REPO / meta["path"]).parent
        # Fixed-version research is mutable and outside this buggy-only Judge
        # input. Compare the exact Judge reference and registered buggy source
        # facts, rather than treating unrelated fixed metadata as a GT change.
        current_case = read(REPO / meta["path"])
        frozen_case = json.loads(meta["text"])
        for field in ("case_id", "sources", "evaluation_reference"):
            if current_case.get(field) != frozen_case.get(field):
                raise ValueError(f"Current Judge/source field changed: {meta['path']} / {field}")
        reference_path = current_case["evaluation_reference"]["details"]
        reference_details = [d for d in ref["metadata_details"] if d["path"] == reference_path]
        if len(reference_details) != 1:
            raise ValueError("No unique frozen evaluation-reference detail")
        checks = [(base / d["path"], d["sha256"]) for d in reference_details]
        checks += [(base.parent / source["path"], source["sha256"]) for source in ref["frozen_files"]]
        for path, expected in checks:
            if sha(path) != expected:
                raise ValueError(f"Current case/reference differs from the frozen selected input: {path}")
        current_checks.append({"sample_id": row["sample_id"], "case_id": row["case_id"],
                               "current_judge_reference_and_protocol_sources_equal_frozen": True,
                               "unrelated_fixed_metadata_not_used": True})
        shutil.copytree(src, output / "inputs" / row["sample_id"])
    write(output / "current-reference-checks.json", current_checks)
    plan = {"schema_version": 1, "protocol_id": PROTOCOL,
        "question": "Continue ACTaint result evaluation with ten previously unfinished nonempty cases",
        "selection_policy": "Three unstarted pilot cases first; then the first seven remaining nonempty cases in frozen index order; no selection on GT outcomes",
        "selected_cases": selected, "empty_cases": empty,
        "model": {"name": "gpt-6.1-sol", "reasoning_effort": "high"},
        "limits": {"max_cli_tasks": 60, "per_case_cli_cap": 12,
                   "request_timeout_seconds": 300, "token_soft_stop": 3_000_000},
        "authorization": {"user_request": "继续评估剩下的结果，先再评估十个",
            "budget_reply": "本轮新增最多 300 万 tokens（推荐，较有机会完成十案）",
            "live_execution_authorized": True, "other_nonempty_cases_authorized": False},
        "historical_usage": {"cli_tasks": 31, "known_tokens": 1265021, "unknown_usage_tasks": 1,
            "note": "Historical usage and accepted unknown remain separate; the user authorized the new tranche budget"},
        "parent_completed_cases": 7, "package": str(package),
        "package_prepared_sha256": sha(package / "prepared.json"),
        "current_manifest_sha256": sha(output / "dataset-manifest.snapshot.json"),
        "automatic_model_retries": 0, "detector_calls": 0,
        "files_sha256": inventory(output)}
    write(output / "plan.json", plan)
    plan, bundles, _ = verify(output)
    result = {"status": "verified_no_inference", "selected_case_count": len(selected),
              "empty_case_count": len(empty), "plan_sha256": sha(output / "plan.json"),
              "reference_count": sum(len(b["references"]) for b in bundles.values()), "model_calls": 0}
    write(output / "verification.json", result)
    return result


def budget_gate(totals, case_totals, limits):
    if totals["token_usage_complete"] is not True or case_totals["token_usage_complete"] is not True:
        raise BatchStop("New task usage is missing or malformed; no further dispatch")
    if totals["cli_tasks_started_upper_bound"] >= limits["max_cli_tasks"]:
        raise BatchStop("Global CLI task cap reached")
    if case_totals["cli_tasks_started_upper_bound"] >= limits["per_case_cli_cap"]:
        raise BatchStop("Per-case CLI task cap reached")
    if totals["tokens_observed"] >= limits["token_soft_stop"]:
        raise BatchStop("New-token soft checkpoint reached")


def verify_parent_run(parent, seal_sha256=None):
    seal_path = parent / "finalization.json"
    if seal_sha256 is not None and sha(seal_path) != seal_sha256:
        raise ValueError("Parent finalization seal changed")
    seal = read(seal_path)
    if seal.get("status") != "stopped":
        raise ValueError("Only a sealed stopped parent can be continued")
    expected = seal["files_sha256"]
    if set(inventory(parent)) != set(expected) | {"finalization.json"}:
        raise ValueError("Parent file inventory changed")
    for relative, digest in expected.items():
        if sha(parent / relative) != digest:
            raise ValueError(f"Parent artifact changed: {relative}")
    return seal


def matching_review_only(result):
    """A strict/lenient difference needs review, but is not a tool failure."""
    s = result["summary"]
    return (not result.get("errors") and bool(result.get("disagreements"))
        and s.get("known_recall_status") == "complete"
        and s.get("operational_incomplete_count") == 0
        and result.get("extraction_status") == result.get("alignment_status") == "complete")


def prepare_resume(previous, parent, output):
    """Replay saved responses, correcting only audited terminal newlines."""
    previous, parent, output = previous.resolve(), parent.resolve(), output.resolve()
    verify_parent_run(parent)
    old_plan, bundles, (_, binary, _, stats) = verify(previous)
    if stats.summarize_cli_meta(parent / "cases")["token_usage_complete"] is not True:
        raise ValueError("A new unknown usage cannot be adopted automatically")
    if output.exists():
        raise ValueError("Resume preparation must use a new destination")
    shutil.copytree(previous, output)
    for name in ("plan.json", "verification.json"):
        (output / name).unlink()
    runtime = output / "runtime/11-actaint-buggy-batch/tools"
    for name in ("judge_next10_v1.py", "judge_citation_newline_v1.py"):
        shutil.copyfile(EXPERIMENT / "tools" / name, runtime / name)
    # Import the exact operational adapter being frozen. Matching/scoring still
    # uses the verified parent's byte-identical v9/binary modules.
    sys.path.insert(0, str(EXPERIMENT / "tools"))
    adapter = importlib.import_module("judge_citation_newline_v1")
    progress = read(parent / "progress.json")
    recovered = []
    for row in progress["queue"]:
        if row["status"] in {"completed", "completed_zero_finding", "pending"}:
            continue
        sid = row["sample_id"]
        bundle = bundles[sid]
        calls = parent / "cases" / sid / "calls"
        saved = {}
        for path in sorted(calls.glob("*.codex-job.json")):
            prefix = path.with_name(path.name.replace(".codex-job.json", ""))
            meta = read(prefix.with_suffix(".cli-meta.json"))
            if meta.get("status") != "completed":
                raise ValueError("Offline recovery will not invent a failed model response")
            job = read(path)
            stage = read(prefix.with_suffix(".stage.json"))["stage"]
            envelope = read(prefix.with_suffix(".codex-reply.json"))
            if envelope.get("ok") is not True:
                raise ValueError("Saved model envelope did not complete")
            payload = json.loads(job["payload"]["messages"][1]["content"])
            key = stage + ":" + adapter.response_sha(payload)
            if key in saved:
                raise ValueError("Duplicate stage payload in the parent; no silent selection")
            response = json.loads(envelope["content"])
            changes = []
            if stage == "screen":
                response, changes = adapter.normalize(response, bundle["sources"],
                    prefix.with_suffix(".source-reads.jsonl"))
            saved[key] = {"response": response, "job_path": str(path), "job_sha256": sha(path),
                "raw_reply_sha256": sha(prefix.with_suffix(".codex-reply.json")),
                "changes": changes, "stage": stage, "consumed": False}
        def replay(stage, payload):
            effective = adapter.parent.parent.screen_input(payload, bundle["sources"], (bundle["case_id"],)) \
                if stage == "screen" else payload
            key = stage + ":" + adapter.response_sha(effective)
            if key not in saved or saved[key]["consumed"]:
                raise BatchStop("Offline stage identity differs or replayed twice")
            saved[key]["consumed"] = True
            return saved[key]["response"]
        result = binary.evaluate(bundle, replay)
        if (result["summary"]["status"] != "completed" and not matching_review_only(result)) or result.get("errors") \
                or not all(v["consumed"] for v in saved.values()):
            raise ValueError("Saved responses do not produce a complete, exact offline recovery")
        recovered_dir = output / "recovered" / sid
        recovered_dir.mkdir(parents=True)
        result["execution"] = {"new_model_calls": 0, "saved_stage_count": len(saved),
            "citation_compatibility": "actaint-citation-newline-v1"}
        write(recovered_dir / "result.json", result)
        binary.write_queues(recovered_dir, result)
        write(recovered_dir / "stage-recovery.json", {"new_model_calls": 0, "stages": saved})
        recovered.append({"sample_id": sid, "result_sha256": sha(recovered_dir / "result.json"),
            "status": "evaluated_pending_matching_review" if matching_review_only(result) else "completed"})
    plan = {**old_plan, "citation_format_adapter": "actaint-citation-newline-v1",
        "resumed_parent": {"path": str(parent), "seal_sha256": sha(parent / "finalization.json"),
            "recovered_cases": recovered,
            "accounting": "All parent CLI metadata copied once and counted toward the same 60 tasks/3M tokens; no budget reset"},
        "files_sha256": inventory(output)}
    write(output / "plan.json", plan)
    result = {"status": "prepared_resume_no_inference", "new_model_calls": 0,
              "recovered_cases": recovered, "parent_usage": read(parent / "progress.json")["usage"]}
    write(output / "verification.json", result)
    return result


def summarize(output, progress, prepared, binary, stats):
    usage = stats.summarize_cli_meta(output / "cases")
    public_usage = {k: v for k, v in usage.items() if k != "metas"}
    totals = Counter()
    rows, candidates, fp = [], [], []
    for item in progress["queue"]:
        result_path = output / "cases" / item["sample_id"] / "result.json"
        if item["status"] not in {"completed", "completed_zero_finding", "evaluated_pending_matching_review"}:
            continue
        result = read(result_path)
        if sha(result_path) != item["result_sha256"]:
            raise ValueError("A completed result was modified")
        summary = result["summary"]
        included = item["status"] != "evaluated_pending_matching_review"
        if included:
            totals.update({k: summary.get(k, 0) for k in ("known_tp", "known_fn", "fp", "possible_tp")})
        rows.append({**item, "summary": summary, "included_in_metrics": included,
                     "result_path": str(result_path)})
        queues = binary.queues(result)
        for source, target in ((queues["possible_tp"], candidates), (queues["fp"], fp)):
            target.extend({"case_id": result["case_id"], "sample_id": item["sample_id"],
                           "matching_review_pending": not included, **finding}
                          for finding in source)
    parent = read(prepared / "parent-summary.json")
    combined = {"completed_cases": parent["completed_cases"] + sum(r["included_in_metrics"] for r in rows),
        "tp": parent["expanded_gt"]["tp"] + totals["known_tp"],
        "fn": parent["expanded_gt"]["fn"] + totals["known_fn"],
        "fp": parent["fp"] + totals["fp"], "possible_tp": parent["possible_tp"] + totals["possible_tp"],
        "historical_human_confirmed_additions": parent["human_confirmed_additions"],
        "human_confirmed_fp": parent["human_confirmed_fp"],
        "judge_only_fp": parent["judge_only_fp"] + totals["fp"]}
    write(output / "usage-ledger.json", {**public_usage, "tasks": usage["metas"]})
    result = {"protocol_id": PROTOCOL, "status": progress["status"],
        "new_nonempty_evaluated": sum(r["kind"] == "model" for r in rows),
        "new_nonempty_completed": sum(r["kind"] == "model" and r["included_in_metrics"] for r in rows),
        "new_nonempty_pending_matching_review": sum(not r["included_in_metrics"] for r in rows),
        "new_empty_completed": sum(r["kind"] == "empty" for r in rows),
        "new_metrics": dict(totals), "combined_with_prior_seven": combined,
        "usage": public_usage, "cases": rows, "queue": progress["queue"],
        "precision_is_final": False,
        "note": "Possible TP requires human confirmation; Judge-only FP remains overridable; incomplete cases are excluded from metrics; this is a partial evaluated subset, not full-120 performance"}
    write(output / "summary.json", result)
    write(output / "possible_tp.json", {"findings": candidates})
    write(output / "fp.json", {"findings": fp})
    return result


def execute(prepared, output, live=False):
    prepared, output = prepared.resolve(strict=True), output.resolve()
    plan, bundles, (v9, binary, local, stats) = verify(prepared)
    if not live or plan["authorization"].get("live_execution_authorized") is not True:
        return {"status": "verified_no_inference", "model_calls": 0}
    output.mkdir(parents=True, exist_ok=False)
    write(output / "run-manifest.json", {"protocol_id": PROTOCOL, "prepared": str(prepared),
        "plan_sha256": sha(prepared / "plan.json"), "model": plan["model"],
        "limits": plan["limits"], "automatic_model_retries": 0})
    progress = {"protocol_id": PROTOCOL, "status": "running", "active_sample_id": None,
        "active_stage": None, "queue": [{"sample_id": r["sample_id"], "case_id": r["case_id"],
            "kind": kind, "status": "pending"} for kind, rows in (
                ("empty", plan["empty_cases"]), ("model", plan["selected_cases"])) for r in rows]}
    if "resumed_parent" in plan:
        parent_ref = plan["resumed_parent"]
        parent = Path(parent_ref["path"])
        verify_parent_run(parent, parent_ref["seal_sha256"])
        parent_progress = read(parent / "progress.json")
        if [(r["sample_id"], r["kind"]) for r in parent_progress["queue"]] != [
                (r["sample_id"], r["kind"]) for r in progress["queue"]]:
            raise ValueError("Continuation queue differs from the original ten-case scope")
        shutil.copytree(parent / "cases", output / "cases")
        progress["queue"] = parent_progress["queue"]
        recovered = {r["sample_id"]: r for r in parent_ref["recovered_cases"]}
        for row in progress["queue"]:
            sid = row["sample_id"]
            if sid in recovered:
                target = output / "cases" / sid
                shutil.copytree(prepared / "recovered" / sid, target / "offline-recovery")
                for name in ("result.json", "possible_tp.json", "fp.json"):
                    shutil.copyfile(prepared / "recovered" / sid / name, target / name)
                row.update(status=recovered[sid]["status"], result_sha256=sha(target / "result.json"),
                           offline_recovery=True)
            elif row["status"] not in {"completed", "completed_zero_finding", "pending", "evaluated_pending_matching_review"}:
                raise ValueError("Parent case needs manual recovery before any continuation")
        write(output / "resumed-parent.json", parent_ref)

    def sync():
        usage = stats.summarize_cli_meta(output / "cases")
        progress.update(last_update_unix=time.time(), usage={k: v for k, v in usage.items() if k != "metas"})
        write(output / "progress.json", progress)
        return usage

    try:
        for row in progress["queue"]:
            sid = row["sample_id"]
            if row["status"] in {"completed", "completed_zero_finding", "evaluated_pending_matching_review"}:
                if sha(output / "cases" / sid / "result.json") != row["result_sha256"]:
                    raise ValueError("Inherited completed result changed")
                continue
            bundle = bundles[sid]
            directory = output / "cases" / sid
            directory.mkdir(parents=True)
            progress.update(active_sample_id=sid, active_stage=None)
            row["status"] = "running"
            sync()
            judge = None
            if row["kind"] == "model":
                budget_gate(stats.summarize_cli_meta(output / "cases"),
                            stats.summarize_cli_meta(directory), plan["limits"])
                settings = {"model": plan["model"]["name"], "reasoning_effort": "high",
                    "max_requests": 12, "request_timeout_seconds": 300, "max_input_chars": 500000,
                    "max_tool_calls": 128, "max_returned_chars": 1000000, "max_lines_per_read": 300,
                    "max_case_tool_calls": 2048, "max_case_returned_chars": 10000000,
                    "resource_reserve_processes": 256, "resource_wait_seconds": 120,
                    "_forbidden_screen_markers": (bundle["case_id"],)}
                write(directory / "settings.json", settings)
                judge = local.LocalReadJudge(bundle["sources"], directory, settings)

            def ask(stage, payload):
                if judge is None:
                    raise BatchStop("An empty final report unexpectedly requested a model")
                budget_gate(sync(), stats.summarize_cli_meta(directory), plan["limits"])
                if judge.attempted >= plan["limits"]["per_case_cli_cap"]:
                    raise BatchStop("Per-case request cap reached")
                progress["active_stage"] = stage
                sync()
                try:
                    response = judge(stage, payload)
                finally:
                    sync()
                if stats.summarize_cli_meta(output / "cases")["token_usage_complete"] is not True:
                    raise BatchStop("New task usage missing; response retained but no further dispatch")
                return response

            result = binary.evaluate(bundle, ask)
            result["execution"] = {"model": plan["model"], "model_requests": judge.attempted if judge else 0,
                "source_tool_calls": judge.case_tool_calls if judge else 0,
                "returned_source_chars": judge.case_returned_chars if judge else 0}
            needs_matching_review = matching_review_only(result)
            if (result["summary"]["status"] != "completed" and not needs_matching_review) or result.get("errors"):
                write(directory / "result.incomplete.json", result)
                row["status"] = "evaluation_incomplete"
                raise BatchStop("Case evaluation incomplete; preserve all stages without automatic retry")
            write(directory / "result.json", result)
            binary.write_queues(directory, result)
            row.update(status="evaluated_pending_matching_review" if needs_matching_review else (
                           "completed_zero_finding" if judge is None else "completed"),
                       result_sha256=sha(directory / "result.json"))
            sync()
            summarize(output, progress, prepared, binary, stats)
        terminal = "completed_with_matching_review" if any(
            r["status"] == "evaluated_pending_matching_review" for r in progress["queue"]) else "completed"
        progress.update(status=terminal, active_sample_id=None, active_stage=None)
    except BaseException as error:
        progress.update(status="stopped", stop_reason=f"{type(error).__name__}: {error}")
        for row in progress["queue"]:
            if row["status"] == "running":
                row["status"] = "interrupted_or_incomplete"
        write(output / "stop.json", {"reason": progress["stop_reason"], "automatic_retries": 0})
    finally:
        sync()
        result = summarize(output, progress, prepared, binary, stats)
        write(output / "finalization.json", {"status": progress["status"],
            "summary_sha256": sha(output / "summary.json"),
            "progress_sha256": sha(output / "progress.json"), "files_sha256": inventory(output)})
    return {k: result[k] for k in ("status", "new_nonempty_completed", "new_empty_completed", "usage")}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("prepare", "resume-prepare", "verify", "execute"))
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--parent", type=Path)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if args.mode == "prepare":
        result = prepare(args.input, args.output)
    elif args.mode == "resume-prepare":
        result = prepare_resume(args.input, args.parent, args.output)
    elif args.mode == "verify":
        plan, bundles, _ = verify(args.input)
        result = {"status": "verified", "cases": len(bundles), "model_calls": 0}
    else:
        result = execute(args.input, args.output, args.execute)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
