"""Run all remaining ACTaint judgments with no token stopping threshold.

Existing v9 matching and binary/local-read v5 screening are reused unchanged.
Empty completed detector reports are scored offline; prior judgments are reused.
An execution is single-use: interrupted or failed stages are never auto-retried.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import time

sys.dont_write_bytecode = True
EXPERIMENT = Path(__file__).resolve().parents[1]
REPO = EXPERIMENT.parents[1]
PROTOCOL = "actaint-judge-remaining-all-v1"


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
    if limits != {"max_cli_tasks": 5440, "per_case_cli_cap": 64,
                  "request_timeout_seconds": 300, "token_soft_stop": None}:
        raise ValueError("Limits differ from the authorized all-remaining run")
    for rel, digest in plan["files_sha256"].items():
        path = (prepared / rel).resolve(strict=True)
        if not path.is_relative_to(prepared) or path.is_symlink() or sha(path) != digest:
            raise ValueError(f"Frozen input/runtime changed: {rel}")
    actual = set(inventory(prepared)) - {"plan.json", "verification.json"}
    if actual != set(plan["files_sha256"]):
        raise ValueError("Unexpected or missing preparation file")
    v9, binary, local, stats = load_runtime(prepared)
    selected, empty = plan["selected_cases"], plan["empty_cases"]
    if len(selected) != 85 or len(empty) != 28:
        raise ValueError("Expected all 85 previously unevaluated nonempty cases and 28 offline empty cases")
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




def budget_gate(totals, case_totals, limits):
    if totals["token_usage_complete"] is not True or case_totals["token_usage_complete"] is not True:
        raise BatchStop("New task usage is missing or malformed; no further dispatch")
    if totals["cli_tasks_started_upper_bound"] >= limits["max_cli_tasks"]:
        raise BatchStop("Global CLI task cap reached")
    if case_totals["cli_tasks_started_upper_bound"] >= limits["per_case_cli_cap"]:
        raise BatchStop("Per-case CLI task cap reached")
    if limits["token_soft_stop"] is not None and totals["tokens_observed"] >= limits["token_soft_stop"]:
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


def prepare_all(package, previous, parent, output):
    package, previous, parent, output = [p.resolve() for p in (package, previous, parent, output)]
    previous_tools = previous / "runtime/11-actaint-buggy-batch/tools"
    sys.path.insert(0, str(previous_tools))
    spec = importlib.util.spec_from_file_location("verified_next10_predecessor", previous_tools / "judge_next10_v1.py")
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    prior_plan, _, (_, _, _, stats) = old.verify(previous)
    verify_parent_run(parent, prior_plan["resumed_parent"]["seal_sha256"])
    if not stats.summarize_cli_meta(parent / "cases")["token_usage_complete"]:
        raise ValueError("New unknown task usage requires review before dispatch")
    if output.exists():
        raise ValueError("All-case preparation must have a new destination")
    prior_summary = read(EXPERIMENT / "results/20261031-binary-screen-v1/summary.json")
    done = {r["sample_id"] for r in prior_summary["cases"]}
    frame = read(package / "index.host-only.json")["cases"]
    remaining = [r for r in frame if r["sample_id"] not in done and r["report_block_count"] > 0]
    by_id = {r["sample_id"]: r for r in remaining}
    selected = prior_plan["selected_cases"] + [r for r in remaining if r["sample_id"] not in {
        x["sample_id"] for x in prior_plan["selected_cases"]}]
    empty = [r for r in frame if r["sample_id"] not in done and not r["report_block_count"]]
    if len(selected) != 85 or len(empty) != 28 or {r["sample_id"] for r in selected} != set(by_id):
        raise ValueError("All remaining cases are not exactly covered")
    shutil.copytree(previous, output)
    for name in ("plan.json", "verification.json"):
        (output / name).unlink()
    shutil.copyfile(Path(__file__), output / "runtime/11-actaint-buggy-batch/tools/judge_remaining_all_v1.py")
    checks = []
    for row in selected + empty:
        src = package / row["prepared"]
        target = output / "inputs" / row["sample_id"]
        if not target.exists():
            shutil.copytree(src, target)
        ref = read(src / "reference-snapshot.json")
        case_path = REPO / ref["case_json"]["path"]
        current, frozen = read(case_path), json.loads(ref["case_json"]["text"])
        for key in ("case_id", "sources", "evaluation_reference"):
            if current.get(key) != frozen.get(key):
                raise ValueError(f"Current Judge reference/source identity changed: {row['case_id']} / {key}")
        details = [d for d in ref["metadata_details"] if d["path"] == current["evaluation_reference"]["details"]]
        if len(details) != 1 or sha(case_path.parent / details[0]["path"]) != details[0]["sha256"]:
            raise ValueError("Current evaluation-reference detail changed")
        for source in ref["frozen_files"]:
            if sha(case_path.parent.parent / source["path"]) != source["sha256"]:
                raise ValueError("Current registered protocol source changed")
        checks.append({"case_id": row["case_id"], "sample_id": row["sample_id"],
            "current_judge_reference_and_protocol_sources_equal_frozen": True,
            "unrelated_fixed_metadata_not_used": True})
    write(output / "current-reference-checks.json", checks)
    shutil.copyfile(REPO / "datasets/manifest.json", output / "dataset-manifest.snapshot.json")
    plan = {**prior_plan, "protocol_id": PROTOCOL,
        "question": "Judge all remaining cases with no token cap and produce the human-review queue",
        "selected_cases": selected, "empty_cases": empty,
        "selection_policy": "All remaining 85 nonempty cases: preserve the ten-case order, then the rest in frozen index order; 28 empty cases remain offline",
        "limits": {"max_cli_tasks": 5440, "per_case_cli_cap": 64,
                   "request_timeout_seconds": 300, "token_soft_stop": None},
        "authorization": {"user_request": "Judge 余下的所有案例，这次不设置 token 的上限，全部跑完后给我需要二次人工判断的案例。",
            "live_execution_authorized": True, "all_remaining_cases_authorized": True,
            "token_limit": None, "automatic_model_retries": 0},
        "current_manifest_sha256": sha(output / "dataset-manifest.snapshot.json"),
        "operational_policy": "Model tasks run once. A case-level tool/schema failure is retained for review while independent cases continue. Authentication/quota/resource/missing-usage blocks stop dispatch globally. Matching disagreements stay unadjudicated.",
        "files_sha256": inventory(output)}
    write(output / "plan.json", plan)
    result = {"status": "prepared_no_inference", "nonempty_cases": 85, "empty_cases": 28,
              "new_model_calls": 0, "token_limit": None,
              "inherited_tranche_usage": read(parent / "progress.json")["usage"]}
    write(output / "verification.json", result)
    return result


def matching_review_only(result):
    """A strict/lenient difference needs review, but is not a tool failure."""
    s = result["summary"]
    return (not result.get("errors") and bool(result.get("disagreements"))
        and s.get("known_recall_status") == "complete"
        and s.get("operational_incomplete_count") == 0
        and result.get("extraction_status") == result.get("alignment_status") == "complete")




def summarize(output, progress, prepared, binary, stats):
    usage = stats.summarize_cli_meta(output / "cases")
    public_usage = {k: v for k, v in usage.items() if k != "metas"}
    totals = Counter()
    rows, candidates, fp = [], [], []
    for item in progress["queue"]:
        result_path = output / "cases" / item["sample_id"] / "result.json"
        if item["status"] not in {"completed", "completed_zero_finding", "evaluated_pending_matching_review", "evaluated_with_operational_errors"}:
            continue
        operational = item["status"] == "evaluated_with_operational_errors"
        if operational:
            result_path = output / "cases" / item["sample_id"] / "result.incomplete.json"
        result = read(result_path)
        if sha(result_path) != item.get("result_incomplete_sha256" if operational else "result_sha256"):
            raise ValueError("A completed result was modified")
        summary = result["summary"]
        included = item["status"] in {"completed", "completed_zero_finding"}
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
        "new_nonempty_pending_matching_review": sum(r["status"] == "evaluated_pending_matching_review" for r in rows),
        "new_nonempty_with_operational_errors": sum(r["status"] == "evaluated_with_operational_errors" for r in rows),
        "new_empty_completed": sum(r["kind"] == "empty" for r in rows),
        "new_metrics": dict(totals), "combined_with_prior_seven": combined,
        "usage": public_usage, "cases": rows, "queue": progress["queue"],
        "precision_is_final": False,
        "note": "Possible TP requires human confirmation; Judge-only FP remains overridable; incomplete cases are excluded from metrics; this is a partial evaluated subset, not full-120 performance"}
    write(output / "summary.json", result)
    write(output / "possible_tp.json", {"findings": candidates})
    write(output / "fp.json", {"findings": fp})
    return result


def global_case_block(directory):
    for path in directory.glob("calls/*.cli-meta.json"):
        meta = read(path)
        if meta.get("error_category") == "resource_unavailable":
            return "resource_unavailable"
        if meta.get("status") != "failed":
            continue
        message = str(meta.get("error", "")).lower()
        if any(s in message for s in ("usage limit", "usage_limit", "quota", "insufficient credits",
                "authentication", "unauthorized", "rate limit", "rate_limit", "too many requests")):
            return str(meta.get("error_category", "global_model_block")) + ": " + message
    return None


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
        original = {r["sample_id"]: r for r in parent_progress["queue"]}
        expanded = {r["sample_id"]: r for r in progress["queue"]}
        if not set(original) <= set(expanded) or any(
                original[sid]["kind"] != expanded[sid]["kind"] for sid in original):
            raise ValueError("Continuation queue differs from the frozen all-case scope")
        shutil.copytree(parent / "cases", output / "cases")
        progress["queue"] = [original.get(r["sample_id"], r) for r in progress["queue"]]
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
                    "max_requests": plan["limits"]["per_case_cli_cap"], "request_timeout_seconds": 300, "max_input_chars": 500000,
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
                row.update(status="evaluated_with_operational_errors",
                           result_incomplete_sha256=sha(directory / "result.incomplete.json"))
                sync()
                summarize(output, progress, prepared, binary, stats)
                block = global_case_block(directory)
                if block:
                    raise BatchStop("Global dispatch blocked: " + block)
                continue
            write(directory / "result.json", result)
            binary.write_queues(directory, result)
            row.update(status="evaluated_pending_matching_review" if needs_matching_review else (
                           "completed_zero_finding" if judge is None else "completed"),
                       result_sha256=sha(directory / "result.json"))
            sync()
            summarize(output, progress, prepared, binary, stats)
        terminal = "completed_with_reviews" if any(r["status"] in {
            "evaluated_pending_matching_review", "evaluated_with_operational_errors"}
            for r in progress["queue"]) else "completed"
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
    parser.add_argument("mode", choices=("prepare-all", "verify", "execute"))
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--parent", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if args.mode == "prepare-all":
        result = prepare_all(args.input, args.previous, args.parent, args.output)
    elif args.mode == "verify":
        _, bundles, _ = verify(args.input)
        result = {"status": "verified", "cases": len(bundles), "model_calls": 0, "token_limit": None}
    else:
        result = execute(args.input, args.output, args.execute)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()





