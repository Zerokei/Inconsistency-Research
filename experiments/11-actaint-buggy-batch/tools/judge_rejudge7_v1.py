"""Explicit seven-case retry with new rules and hash-bound successful-stage reuse."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time

sys.dont_write_bytecode = True
import judge_rules_v1 as rules
import judge_local_read_v6 as local
import judge_matching_consensus_v1 as consensus
import judge_offline_source_recovery_v1 as recovery
import judge_pilot_runner_v1 as stats
from judge_remaining_all_v1 import BatchStop, global_case_block
from llm_judge_v9 import verify_prepared

PROTOCOL = "actaint-rejudge7-rules-v1"
ORDER = ["sample-ba7de7f5ece2b3211eca", "sample-19d071c0f95b347c1c62",
         "sample-9082a7aebb3f95ea227c", "sample-dd367c4148f010f66fd1",
         "sample-473ac5573bb5ebcda86c", "sample-172d6eedd4f989c82a37",
         "sample-2d4c7953cec60102b02e"]
RENORMALIZE = {"sample-172d6eedd4f989c82a37", "sample-2d4c7953cec60102b02e"}


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".tmp-{os.getpid()}")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(temporary, path)


def inventory(root):
    return {str(p.relative_to(root)): sha(p) for p in sorted(root.rglob("*")) if p.is_file()}


def key(stage, payload):
    return stats.canonical_payload_hash(stage, payload)


def valid_completed_call(prefix, sources, *, allow_line_recovery=False):
    """Validate actual completed transport/read events; never rerun the model."""
    meta = read(prefix.with_suffix(".cli-meta.json"))
    envelope = read(prefix.with_suffix(".codex-reply.json"))
    stage = read(prefix.with_suffix(".stage.json"))["stage"]
    events, errors = local.parent.transport._read_events(prefix.with_suffix(".cli-events.jsonl"))
    analysis = local.parent.transport._analyze(events)
    if errors or meta.get("exit_code") != 0 or analysis["completed_turns"] != 1 \
            or analysis["failed_turns"] or (stage == "screen" and analysis["startup_notices"]) \
            or (stage != "screen" and analysis["mcp_calls"]) or any(analysis[k] for k in (
                "disallowed_activity", "unexplained_item_errors", "transport_errors")):
        raise ValueError("Completed call failed transport/event integrity")
    format_changes, recovered_parameters = [], []
    if envelope.get("ok") is True and meta.get("status") == "completed":
        response = json.loads(envelope["content"])
    elif allow_line_recovery and stage == "screen" and meta.get("error_category") == "mcp_tool_failed":
        recovered_parameters = recovery.recovered_line_limit(events,
            local.parent.read_audit(prefix.with_suffix(".source-reads.jsonl")), sources)
        response = local.parent.transport._validate_final(prefix.with_suffix(".cli-final.txt").read_text())
    else:
        raise ValueError("Call is not completed; failed response cannot be reused")
    if stage == "screen":
        response, format_changes = recovery.canonical_quotes(response, sources,
            prefix.with_suffix(".source-reads.jsonl"), local.validate_read_screening)
    return response, {"format_changes": format_changes, "recovered_parameters": recovered_parameters}


class RetryJudge(local.LocalReadJudge):
    """Retain the already adopted literal citation/read-limit compatibility."""
    def __call__(self, stage, payload):
        try:
            return super().__call__(stage, payload)
        except ValueError as error:
            if stage != "screen" or str(error) not in {
                    "Citation quote does not occur in the claimed source lines",
                    "Judge transport failed; original diagnostics retained"}:
                raise
            prefix = self.output / "calls" / f"{self.attempted:04d}"
            reply, proof = valid_completed_call(prefix, self.sources, allow_line_recovery=True)
            local.parent._new_json(prefix.with_suffix(".effective-recovery.json"), {
                "protocol_id": recovery.PROTOCOL, "new_model_calls": 0,
                "raw_reply_sha256": sha(prefix.with_suffix(".codex-reply.json")), **proof})
            local.parent._new_json(prefix.with_suffix(".parsed.json"), reply)
            return reply


def build_replay(old_case, bundle, renormalize):
    cache, proof = {}, []
    for job in sorted((old_case / "calls").glob("*.codex-job.json")):
        prefix = job.with_name(job.name.replace(".codex-job.json", ""))
        stage = read(prefix.with_suffix(".stage.json"))["stage"]
        if stage == "align" or (stage == "normalize" and renormalize):
            continue
        envelope = read(prefix.with_suffix(".codex-reply.json"))
        if envelope.get("ok") is not True:
            continue
        response, audit = valid_completed_call(prefix, bundle["sources"])
        payload = json.loads(read(job)["payload"]["messages"][1]["content"])
        if stage in {"match", "match_lenient"}:
            rules.v6.validate_raw_matching(response, payload["reference"], payload["report_blocks"])
        elif stage == "normalize":
            rules.validate_extraction(response, bundle["report_blocks"])
        elif stage != "screen":
            raise ValueError("Unexpected saved stage")
        stage_key = key(stage, payload)
        if stage_key in cache:
            raise ValueError("Ambiguous cached stage")
        artifacts = {str(p): sha(p) for p in prefix.parent.glob(prefix.name + ".*") if p.is_file()}
        cache[stage_key] = {"stage": stage, "payload": payload, "response": response,
                            "artifacts": artifacts, "audit": audit}
        proof.append({"stage": stage, "key": stage_key, "job": str(job)})
    if sum(r["stage"] in {"match", "match_lenient"} for r in cache.values()) != 2 * len(bundle["references"]):
        raise ValueError("Every already-valid reference match must be reusable")
    return cache, proof


def prepare(repo, destination):
    repo, destination = repo.resolve(), destination.resolve()
    exp = repo / "experiments/11-actaint-buggy-batch"
    parent = exp / "results/20261031-matching-consensus-v1"
    entries = read(parent / "remaining-no-candidate-cases.json")["cases"]
    by_sample = {r["sample_id"]: r for r in entries}
    if set(by_sample) != set(ORDER) or destination.exists():
        raise ValueError("Unexpected seven-case scope or existing preparation directory")
    destination.mkdir(parents=True)
    original_inputs = exp / "evaluation/judge-tranches/20261031-remaining-all-v1-prepared/inputs"
    original_run = exp / "evaluation/judge-tranches/20261031-remaining-all-v1-run/cases"
    rows, historical_files = [], {}
    for sid in ORDER:
        entry = by_sample[sid]
        bundle = verify_prepared(original_inputs / sid)
        old_case = original_run / sid
        cache, proof = build_replay(old_case, bundle, sid in RENORMALIZE)
        effective = read(Path(entry["result_path"]))
        if effective["report_blocks"] != bundle["report_blocks"] or effective["case_id"] != bundle["case_id"]:
            raise ValueError("Effective result and frozen detector identity differ")
        if effective.get("matching_review_history") or effective.get("finding_review_history") \
                or any(f.get("human_review") for f in effective.get("findings", [])):
            raise ValueError("Explicit human decision requires dedicated preservation")
        for name in ("sources", "reference_context"):
            expected = bundle["sources"] if name == "sources" else rules.v9._validate_bundle(bundle)[0]
            if effective[name] != expected:
                raise ValueError("Frozen sources or admitted references differ")
        old_usage = stats.summarize_cli_meta(old_case)
        if not old_usage["token_usage_complete"]:
            raise ValueError("Selected parent case has unaccounted usage")
        shutil.copytree(original_inputs / sid, destination / "inputs" / sid)
        write(destination / "replay" / f"{sid}.json", cache)
        write(destination / "parents" / f"{sid}.json", effective)
        historical_files[str(Path(entry["result_path"]))] = sha(Path(entry["result_path"]))
        historical_files.update({str(old_case / rel): digest for rel, digest in inventory(old_case).items()})
        rows.append({"sample_id": sid, "case_id": bundle["case_id"], "review_id": entry["review_id"],
                     "project": entry["project"], "renormalize": sid in RENORMALIZE,
                     "parent_result": entry["result_path"], "reused_stages": proof,
                     "parent_cli_tasks": old_usage["cli_tasks_started_upper_bound"],
                     "parent_tokens": old_usage["tokens_observed"]})
    for name in ("10-actaint-baseline", "11-actaint-buggy-batch"):
        src = repo / "experiments" / name
        dst = destination / "runtime" / name
        shutil.copytree(src / "tools", dst / "tools", ignore=shutil.ignore_patterns("__pycache__", "test_*"))
        (dst / "evaluation").mkdir()
        for path in (src / "evaluation").iterdir():
            if path.is_file() and path.suffix == ".json":
                shutil.copyfile(path, dst / "evaluation" / path.name)
            elif path.is_dir() and (path.name == "prompts" or path.name.startswith("schemas")):
                shutil.copytree(path, dst / "evaluation" / path.name)
    # Preserve the complete latest human state; authoritative raw parents stay in place.
    shutil.copytree(parent, destination / "parent-review")
    write(destination / "historical-files.json", historical_files)
    plan = {"protocol_id": PROTOCOL, "repo": str(repo), "selected_cases": rows,
            "model": {"name": "gpt-6.1-sol", "reasoning_effort": "high"},
            "limits": {"per_case_cumulative_cli_cap": 64, "max_new_cli_tasks": 448 - sum(r["parent_cli_tasks"] for r in rows),
                       "request_timeout_seconds": 300, "token_soft_stop": None},
            "authorization": {"live_execution_authorized": True,
                "user_request": "重新进行几个失败 Judge 案例，把失败的记录删除，重新进行判断。",
                "scope": "Only the seven just-discussed incomplete cases; replace failed states in the effective report. Keep raw old evidence for traceability.",
                "model_and_limits_basis": "Retain chosen Sol High, serial 300-second tasks and prior 64-task per-case guard; previous all-case instruction removed token limit. No automatic retries."},
            "rules_protocol_id": rules.PROTOCOL_ID, "parent_review": str(parent),
            "files_sha256": inventory(destination)}
    write(destination / "plan.json", plan)
    return {"cases": len(rows), "max_new_cli_tasks": plan["limits"]["max_new_cli_tasks"],
            "reused_stages": sum(len(r["reused_stages"]) for r in rows)}


def verify(prepared):
    plan = read(prepared / "plan.json")
    if plan["protocol_id"] != PROTOCOL or [r["sample_id"] for r in plan["selected_cases"]] != ORDER:
        raise ValueError("Unexpected frozen retry plan")
    for rel, digest in plan["files_sha256"].items():
        if sha(prepared / rel) != digest:
            raise ValueError("Prepared file changed: " + rel)
    if set(inventory(prepared)) != set(plan["files_sha256"]) | {"plan.json"}:
        raise ValueError("Frozen retry inventory changed")
    for path, digest in read(prepared / "historical-files.json").items():
        if sha(path) != digest:
            raise ValueError("Historical parent changed")
    return plan, {r["sample_id"]: verify_prepared(prepared / "inputs" / r["sample_id"])
                  for r in plan["selected_cases"]}


def execute(prepared, output, live=False):
    prepared, output = prepared.resolve(), output.resolve()
    plan, bundles = verify(prepared)
    if not live:
        return {"status": "verified_no_inference", "cases": len(bundles)}
    if plan["authorization"]["live_execution_authorized"] is not True:
        raise ValueError("Missing authorization")
    if not Path(__file__).resolve().is_relative_to(prepared / "runtime"):
        raise ValueError("Execute only the frozen runner copy")
    output.mkdir(parents=True, exist_ok=False)
    write(output / "run-manifest.json", {"protocol_id": PROTOCOL, "prepared": str(prepared),
          "plan_sha256": sha(prepared / "plan.json"), "model": plan["model"], "limits": plan["limits"]})
    progress = {"status": "running", "active_sample_id": None, "active_stage": None,
                "queue": [{**r, "status": "pending"} for r in plan["selected_cases"]]}

    def sync():
        usage = stats.summarize_cli_meta(output / "cases")
        progress.update(last_update_unix=time.time(), usage={k: v for k, v in usage.items() if k != "metas"})
        write(output / "progress.json", progress)
        return usage

    try:
        for row in progress["queue"]:
            sid = row["sample_id"]; bundle = bundles[sid]
            directory = output / "cases" / sid
            directory.mkdir(parents=True)
            progress.update(active_sample_id=sid, active_stage=None)
            row["status"] = "running"; sync()
            settings = {"model": plan["model"]["name"], "reasoning_effort": "high",
                "max_requests": 64 - row["parent_cli_tasks"], "request_timeout_seconds": 300,
                "max_input_chars": 500000, "max_tool_calls": 128, "max_returned_chars": 1000000,
                "max_lines_per_read": 300, "max_case_tool_calls": 2048, "max_case_returned_chars": 10000000,
                "resource_reserve_processes": 256, "resource_wait_seconds": 120,
                "_forbidden_screen_markers": [bundle["case_id"]]}
            write(directory / "settings.json", settings)
            judge = RetryJudge(bundle["sources"], directory, settings)
            cache = read(prepared / "replay" / f"{sid}.json")
            consumed, replayed, dispatched = set(), [], set()

            def ask(stage, payload):
                model_payload = local.parent.screen_input(payload, bundle["sources"], (bundle["case_id"],)) \
                    if stage == "screen" else payload
                request_key = key(stage, model_payload)
                if request_key in cache:
                    if request_key in consumed:
                        raise BatchStop("Duplicate cached-stage request")
                    cached = cache[request_key]
                    if cached["stage"] != stage or cached["payload"] != model_payload:
                        raise BatchStop("Cached payload identity differs")
                    for path, digest in cached["artifacts"].items():
                        if sha(path) != digest:
                            raise BatchStop("Cached artifact identity differs")
                    consumed.add(request_key)
                    replayed.append({"stage": stage, "key": request_key, "new_model_calls": 0})
                    write(directory / "replayed-stages.json", replayed)
                    return deepcopy(cached["response"])
                if stage in {"match", "match_lenient"} or (stage == "normalize" and not row["renormalize"]):
                    raise BatchStop("An expected successful-stage cache entry is missing")
                if request_key in dispatched:
                    raise BatchStop("No automatic repeat of model stage")
                totals = sync()
                if not totals["token_usage_complete"] or totals["cli_tasks_started_upper_bound"] >= plan["limits"]["max_new_cli_tasks"] \
                        or judge.attempted >= settings["max_requests"]:
                    raise BatchStop("Task guard or new unknown usage blocks dispatch")
                progress["active_stage"] = stage; sync()
                dispatched.add(request_key)
                write(directory / "dispatched-stages.json", sorted(dispatched))
                try:
                    return judge(stage, payload)
                finally:
                    usage = sync()
                    if not usage["token_usage_complete"]:
                        raise BatchStop("New usage unknown; preserve completed material and stop dispatch")
                    block = global_case_block(directory)
                    if block:
                        raise BatchStop("Global dispatch block: " + block)

            result = rules.evaluate(bundle, ask)
            result, audit = consensus.apply_consensus(result, read(consensus.DEFAULT_POLICY))
            previous = read(prepared / "parents" / f"{sid}.json")
            for field in ("raw_matching", "references", "lenient_references", "matching_metrics"):
                if result[field] != previous[field]:
                    raise BatchStop("Retry changed a protected valid matching field: " + field)
            result["execution"] = {"model": plan["model"], "model_requests": judge.attempted,
                "source_tool_calls": judge.case_tool_calls, "returned_source_chars": judge.case_returned_chars,
                "replayed_stages": replayed, "parent_result": row["parent_result"],
                "superseded_errors": deepcopy(previous.get("errors", [])),
                "prior_errors_are_historical_not_active": True}
            write(directory / "result.json", result)
            write(directory / "matching-consensus.json", audit)
            rules.binary.write_queues(directory, result)
            row.update(status="completed" if result["summary"]["status"] == "completed" else "completed_with_review",
                result_path=str(directory / "result.json"), result_sha256=sha(directory / "result.json"),
                summary=result["summary"], new_model_tasks=judge.attempted)
            sync()
        progress.update(status="completed_with_reviews" if any(r["status"] != "completed" for r in progress["queue"])
                        else "completed", active_sample_id=None, active_stage=None)
    except BaseException as error:
        progress.update(status="stopped", stop_reason=f"{type(error).__name__}: {error}")
        for row in progress["queue"]:
            if row["status"] == "running":
                row["status"] = "interrupted_or_incomplete"
        write(output / "stop.json", {"reason": progress["stop_reason"], "automatic_retries": 0})
    finally:
        usage = sync()
        write(output / "usage-ledger.json", usage)
        write(output / "finalization.json", {"status": progress["status"], "files_sha256": inventory(output)})
    return {"status": progress["status"], "usage": progress["usage"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", type=Path)
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--prepared", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    result = prepare(args.repo, args.prepare) if args.prepare else execute(args.prepared, args.output, args.execute)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
