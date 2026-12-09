"""Prepare/verify selected source checks; --live explicitly dispatches frozen work."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import time

import judge_scoped_screen_v1 as core
import judge_local_read_v7 as local
import judge_rejudge7_v1 as previous
from judge_remaining_all_v1 import global_case_block

PROTOCOL = "actaint-scoped-recovery-v1"
read, sha, write, inventory = previous.read, previous.sha, previous.write, previous.inventory
stats = previous.stats


def prepare(parent_path, budget_plan, budget_run, destination, finding_ids):
    parent_path, budget_plan, budget_run, destination = [Path(p).resolve() for p in
                                                       (parent_path, budget_plan, budget_run, destination)]
    parent, budget = read(parent_path), read(budget_plan)
    core.legacy.require(not destination.exists(), "Preparation must use a new directory")
    core.legacy.require(budget.get("authorization", {}).get("live_execution_authorized") is True,
                        "Missing inherited explicit Judge authorization")
    core.legacy.require(budget["limits"]["token_soft_stop"] is None,
                        "A token-limited parent requires a separately bound cumulative token ledger")
    eligible = [r for r in budget["selected_cases"] if r["case_id"] == parent["case_id"]]
    core.legacy.require(len(eligible) == 1, "Case is outside inherited authorized scope")
    row = eligible[0]
    core.legacy.require(read(budget_run / "progress.json")["status"].startswith("completed"),
                        "Do not overlap an active parent run")
    all_usage = stats.summarize_cli_meta(budget_run / "cases")
    case_usage = stats.summarize_cli_meta(budget_run / "cases" / row["sample_id"])
    core.legacy.require(all_usage["token_usage_complete"] and case_usage["token_usage_complete"],
                        "Parent usage is not fully accounted")
    case_used = row["parent_cli_tasks"] + case_usage["cli_tasks_started_upper_bound"]
    remaining = min(budget["limits"]["max_new_cli_tasks"] - all_usage["cli_tasks_started_upper_bound"],
                    budget["limits"]["per_case_cumulative_cli_cap"] - case_used)
    core.legacy.require(0 < len(finding_ids) <= remaining, "Selected recovery exceeds inherited budget")
    # Exercise eligibility and all provenance validation, with no model callback.
    payloads = core.recovery_payloads(parent, finding_ids)
    scopes = {}
    for fid in finding_ids:
        scopes[fid] = local.screen_input(payloads[fid], parent["sources"], (parent["case_id"],))
    destination.mkdir(parents=True)
    shutil.copyfile(parent_path, destination / "parent-result.json")
    write(destination / "requests.json", scopes)
    for name in ("10-actaint-baseline", "11-actaint-buggy-batch"):
        src = local.parent.EXPERIMENT.parent / name
        dst = destination / "runtime" / name
        shutil.copytree(src / "tools", dst / "tools", ignore=shutil.ignore_patterns("__pycache__", "test_*"))
        (dst / "evaluation").mkdir()
        for path in (src / "evaluation").iterdir():
            if path.is_file() and path.suffix == ".json":
                shutil.copyfile(path, dst / "evaluation" / path.name)
            elif path.is_dir() and (path.name == "prompts" or path.name.startswith("schemas")):
                shutil.copytree(path, dst / "evaluation" / path.name)
    historical = {str(parent_path): sha(parent_path), str(budget_plan): sha(budget_plan)}
    historical.update({str(budget_run / rel): digest for rel, digest in inventory(budget_run).items()})
    write(destination / "historical-files.json", historical)
    plan = {"protocol_id": PROTOCOL, "case_id": parent["case_id"], "sample_id": row["sample_id"],
            "parent_result": str(parent_path), "finding_ids": finding_ids,
            "model": budget["model"], "limits": {"max_new_cli_tasks": len(finding_ids),
                "request_timeout_seconds": budget["limits"]["request_timeout_seconds"],
                "token_soft_stop": budget["limits"]["token_soft_stop"], "concurrency": 1},
            "inherited_budget": {"plan": str(budget_plan), "run": str(budget_run),
                "new_cli_cap": budget["limits"]["max_new_cli_tasks"],
                "already_used_new_cli": all_usage["cli_tasks_started_upper_bound"],
                "case_cli_cap": budget["limits"]["per_case_cumulative_cli_cap"],
                "already_used_case_cli": case_used},
            "authorization": {"parent": budget["authorization"],
                "current_user_request": "是的，进行对应的修复。",
                "scope": "Only selected incomplete source screens; no detector/GT/matching/full-case rerun.",
                "automatic_retries": 0, "default_dispatch": False},
            "run_output": str(destination.with_name(destination.name + "-run")),
            "files_sha256": inventory(destination)}
    write(destination / "plan.json", plan)
    return plan


def verify(prepared):
    prepared = Path(prepared).resolve()
    plan = read(prepared / "plan.json")
    core.legacy.require(plan["protocol_id"] == PROTOCOL, "Unexpected recovery protocol")
    core.legacy.require(set(inventory(prepared)) == set(plan["files_sha256"]) | {"plan.json"},
                        "Frozen preparation inventory changed")
    for rel, digest in plan["files_sha256"].items():
        core.legacy.require(sha(prepared / rel) == digest, "Prepared artifact changed: " + rel)
    for path, digest in read(prepared / "historical-files.json").items():
        core.legacy.require(sha(path) == digest, "Historical evidence changed: " + path)
    return plan, read(prepared / "parent-result.json")


def execute(prepared, live=False):
    prepared = Path(prepared).resolve()
    plan, result = verify(prepared)
    if not live:
        return {"status": "verified_no_inference", "selected_findings": len(plan["finding_ids"]), "model_calls": 0}
    core.legacy.require(Path(__file__).resolve().is_relative_to(prepared / "runtime"),
                        "Execute only the frozen runner copy")
    output = Path(plan["run_output"])
    output.mkdir(parents=True, exist_ok=False)
    settings = {"model": plan["model"]["name"], "reasoning_effort": plan["model"]["reasoning_effort"],
                "max_requests": plan["limits"]["max_new_cli_tasks"],
                "request_timeout_seconds": plan["limits"]["request_timeout_seconds"],
                "max_input_chars": 500000, "max_tool_calls": 128, "max_returned_chars": 1000000,
                "max_lines_per_read": 300, "max_case_tool_calls": 2048, "max_case_returned_chars": 10000000,
                "resource_reserve_processes": 256, "resource_wait_seconds": 120,
                "_forbidden_screen_markers": [result["case_id"]]}
    write(output / "settings.json", settings)
    write(output / "run-manifest.json", {"protocol_id": PROTOCOL, "prepared": str(prepared),
                                        "plan_sha256": sha(prepared / "plan.json")})
    progress = {"status": "running", "active_finding_id": None, "completed": [], "failed": [],
                "pending": deepcopy(plan["finding_ids"])}
    def sync():
        usage = stats.summarize_cli_meta(output)
        # An interrupted spawn may have a job but no accounting file.
        if len(list((output / "calls").glob("*.codex-job.json"))) > usage["cli_task_attempts"]:
            usage["token_usage_complete"] = False
        progress.update(last_update_unix=time.time(), usage={k: v for k, v in usage.items() if k != "metas"})
        write(output / "progress.json", progress)
        return usage
    judge = local.LocalReadJudge(result["sources"], output, settings)
    class GuardedAsk:
        blocked_reason = None
        def __call__(self, stage, payload):
            usage = sync()
            if self.blocked_reason or not usage["token_usage_complete"]:
                self.blocked_reason = self.blocked_reason or "unknown_usage"
                raise RuntimeError(self.blocked_reason)
            if judge.attempted >= settings["max_requests"]:
                self.blocked_reason = "authorized_task_cap"
                raise RuntimeError(self.blocked_reason)
            try:
                return judge(stage, payload)
            finally:
                usage = sync()
                self.blocked_reason = judge.blocked_reason or global_case_block(output)
                if not usage["token_usage_complete"]:
                    self.blocked_reason = "unknown_usage"
                if self.blocked_reason:
                    raise RuntimeError(self.blocked_reason)
    ask = GuardedAsk()
    try:
        for fid in plan["finding_ids"]:
            progress["active_finding_id"] = fid
            sync()
            result = core.recover_findings(result, [fid], ask)
            history = result["screen_recovery_history"][-1]
            progress["completed"].extend(history["succeeded"])
            progress["failed"].extend(history["failed"])
            progress["pending"].remove(fid)
            write(output / "current-result.json", result)
            sync()
            if ask.blocked_reason:
                progress.update(status="stopped", stop_reason=ask.blocked_reason)
                break
        else:
            progress["status"] = "completed_with_failures" if progress["failed"] else "completed"
        verify(prepared)
    except BaseException as error:
        progress.update(status="stopped", stop_reason=f"{type(error).__name__}: {error}")
    finally:
        progress["active_finding_id"] = None
        usage = sync()
        result["scoped_recovery_execution"] = {"protocol_id": PROTOCOL, "model": plan["model"],
            "new_cli_tasks_attempted": judge.attempted, "parent_result": plan["parent_result"],
            "automatic_retries": 0, "status": progress["status"]}
        write(output / "result.json", result)
        core.binary.write_queues(output, result)
        write(output / "usage-ledger.json", usage)
        write(output / "finalization.json", {"status": progress["status"], "files_sha256": inventory(output)})
    return progress


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    for arg in ("parent", "budget-plan", "budget-run", "output"):
        p.add_argument("--" + arg, type=Path, required=True)
    p.add_argument("--finding-ids", nargs="+", required=True)
    p = sub.add_parser("execute")
    p.add_argument("--prepared", type=Path, required=True)
    p.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.command == "prepare":
        result = prepare(args.parent, args.budget_plan, args.budget_run, args.output, args.finding_ids)
        print(json.dumps({"prepared": str(args.output), "selected_findings": len(result["finding_ids"]),
                          "new_model_calls": 0}, ensure_ascii=False))
    else:
        print(json.dumps(execute(args.prepared, args.live), ensure_ascii=False))


if __name__ == "__main__":
    main()
