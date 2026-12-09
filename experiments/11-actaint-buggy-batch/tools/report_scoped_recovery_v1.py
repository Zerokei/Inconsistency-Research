"""Verify a terminal scoped recovery and compose the current effective review."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

import judge_scoped_recovery_v1 as runner
import judge_scoped_screen_v1 as core
import judge_local_read_v7 as local
import judge_effective_review_v2 as view

read, sha, require = runner.read, runner.sha, core.legacy.require


def protected(parent, result, selected):
    for key in ("sources", "report_blocks", "identity", "raw_matching", "references", "lenient_references",
                "matching_metrics", "alignment", "matching_review_history", "finding_review_history",
                "disagreement_resolutions", "binary_review_history"):
        require(parent.get(key) == result.get(key), "Protected field changed: " + key)
    before = {f["id"]: f for f in parent["findings"]}
    after = {f["id"]: f for f in result["findings"]}
    require(before.keys() == after.keys(), "Finding identities changed")
    require(all(before[fid] == after[fid] for fid in before if fid not in selected), "Completed finding changed")
    for fid in selected:
        require(before[fid].get("human_review") == after[fid].get("human_review"), "Human review changed")
        require(after[fid].get("status") != "extra_tp", "Recovery cannot confirm an extra TP")
        require({k: before[fid][k] for k in core.rules.FINDING_FIELDS}
                == {k: after[fid][k] for k in core.rules.FINDING_FIELDS}, "Reported claim changed")
    for key in ("known_tp", "known_fn", "known_reference_total"):
        require(parent["summary"][key] == result["summary"][key], "Known GT metrics changed")


def report(prepared, parent_review, output):
    prepared, parent_review, output = [Path(p).resolve() for p in (prepared, parent_review, output)]
    plan, parent = runner.verify(prepared)
    run = Path(plan["run_output"])
    final = read(run / "finalization.json")
    require(final["status"] in {"completed", "completed_with_failures", "stopped"}, "Run is not terminal")
    require(not output.exists(), "Use a new finalization directory")
    for rel, digest in final["files_sha256"].items():
        require(sha(run / rel) == digest, "Terminal run artifact changed: " + rel)
    result = read(run / "result.json")
    protected(parent, result, set(plan["finding_ids"]))
    require(result["summary"] == core.summarize(result), "Result summary is inconsistent")
    findings = {f["id"]: f for f in result["findings"]}
    verified = []
    for fid in plan["finding_ids"]:
        f = findings[fid]
        if f.get("screen_scope_protocol_id") != core.PROTOCOL_ID:
            continue
        matches = []
        for p in (run / "calls").glob("*.cli-prompt.txt"):
            job = read(p.with_name(p.name.replace(".cli-prompt.txt", ".codex-job.json")))
            payload = json.loads(job["payload"]["messages"][1]["content"])
            if payload["finding"]["id"] == fid:
                matches.append((p.with_name(p.name.replace(".cli-prompt.txt", "")), payload))
        require(len(matches) == 1, "Need exactly one source task for selected finding")
        prefix, payload = matches[0]
        expected = local.screen_input(core.screen_payload(parent, findings[fid]), parent["sources"], (parent["case_id"],))
        require(payload == expected, "Actual scoped request differs from the original report")
        reply, _ = local.completed_screen_response(prefix, result["sources"])
        local.validate_read_screening(reply, result["sources"], prefix.with_suffix(".source-reads.jsonl"), payload["report_scope"])
        require(f["screening"] == core.base_reply(reply) and f["screen_target_checks"] == reply["target_checks"]
                and f["screen_scope"] == payload["report_scope"], "Effective result differs from verified model answer")
        verified.append(fid)
    progress = read(run / "progress.json")
    require(set(verified) == set(progress["completed"]), "Progress and verified screens differ")
    usage = runner.stats.summarize_cli_meta(run)
    require(usage == read(run / "usage-ledger.json"), "Usage ledger differs")
    inherited = plan["inherited_budget"]
    new_calls = usage["cli_tasks_started_upper_bound"]
    require(new_calls <= plan["limits"]["max_new_cli_tasks"]
            and inherited["already_used_case_cli"] + new_calls <= inherited["case_cli_cap"]
            and inherited["already_used_new_cli"] + new_calls <= inherited["new_cli_cap"], "Inherited budget exceeded")
    output.mkdir(parents=True)
    aggregate = view.compose(parent_review, {plan["sample_id"]: {
        "result_path": str(run / "result.json"), "expected_parent_sha256": sha(prepared / "parent-result.json")}},
        output / "effective-review", protocol=core.PROTOCOL_ID,
        provenance={"prepared": str(prepared), "run": str(run), "selected_findings": plan["finding_ids"],
                    "source_validity_does_not_resolve_gt_attribution": True},
        new_usage={k: v for k, v in usage.items() if k != "metas"})
    counts = Counter(findings[fid]["status"] for fid in verified)
    summary = {"protocol_id": core.PROTOCOL_ID, "run_status": final["status"],
        "selected_findings": len(plan["finding_ids"]), "verified_screens": len(verified),
        "failed_findings": progress["failed"], "pending_findings": progress["pending"],
        "new_screen_verdicts": dict(counts), "case_summary": result["summary"],
        "new_usage": {k: v for k, v in usage.items() if k != "metas"},
        "attribution_pending": result["summary"]["attribution_pending_finding_ids"],
        "effective_review": str(output / "effective-review"), "aggregate": aggregate}
    view.write(output / "summary.json", summary)
    view.write(output / "verification.json", {"verified_source_screens": verified,
        "history_unchanged": True, "nonselected_findings_unchanged": True,
        "matching_and_gt_unchanged": True, "all_selected_have_at_most_one_new_task": True,
        "new_model_calls_in_finalization": 0})
    notes = ["Vader：限定目标的 Judge 恢复", "",
        f"选定 {len(plan['finding_ids'])} 条；源码核查完成 {len(verified)}，失败 {len(progress['failed'])}，未启动 {len(progress['pending'])}。",
        f"新增核查结论：可能 TP {counts['possible_tp']}，FP {counts['fp']}。可能 TP 仍需人工确认。",
        f"本案当前：已有 GT TP {result['summary']['known_tp']} / FN {result['summary']['known_fn']}；可能 TP {result['summary']['possible_tp']}，FP {result['summary']['fp']}。",
        f"源码核查与 GT 归因分开：仍待确认归属的可能 TP {len(summary['attribution_pending'])} 条，ID {summary['attribution_pending']}。未改写原 alignment 或自动宣称额外 GT 命中。",
        f"新增 CLI {new_calls}；已记录 tokens {usage['tokens_observed']}；用量完整：{usage['token_usage_complete']}。",
        "原有已完成 25 条保持原样，原始失败、请求、响应、哈希及历史用量保留；未改检测器或新增 GT。",
        f"有效人工队列：{output / 'effective-review/HUMAN-REVIEW.txt'}", ""]
    (output / "REPORT.txt").write_text("\n".join(notes))
    view.seal(output)
    return summary


def activate(repo, output):
    """Move only the current report pointer after successful offline validation."""
    repo, output = Path(repo).resolve(), Path(output).resolve()
    view.verify(output)
    summary = read(output / "summary.json")
    exp = repo / "experiments/11-actaint-buggy-batch"
    path = exp / "manifest.json"
    manifest = read(path)
    previous = deepcopy(manifest["evaluation"]["latest_human_review"])
    require((exp / previous["path"]).resolve() == Path(summary["aggregate"]["parent_review"]),
            "Current review changed; merge into the latest view before activation")
    snapshot = exp / "provenance" / ("manifest.before-" + output.name + ".json")
    require(not snapshot.exists(), "Activation already attempted")
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    snapshot.write_bytes(path.read_bytes())
    pending = summary["aggregate"]["pending_review"]
    pointer = {**previous, "path": str((output / "effective-review").relative_to(exp)),
        "kind": "vader_scoped_source_recovery", "parent_human_review": previous["path"],
        "pending_cases": pending["case_count"], "pending_possible_tp_findings": pending["possible_tp_finding_count"],
        "operational_review_cases": pending["reason_case_counts"].get("operational_or_evidence_review", 0),
        "new_model_calls": summary["new_usage"]["cli_tasks_started_upper_bound"],
        "new_tokens_observed": summary["new_usage"]["tokens_observed"],
        "completion_report": str((output / "REPORT.txt").relative_to(exp))}
    manifest["evaluation"]["latest_human_review"] = pointer
    manifest["evaluation"]["vader_scoped_screen_v1"] = {k: v for k, v in summary.items() if k != "aggregate"}
    runner.write(path, manifest)
    return pointer


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prepared", "parent-review", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--activate-repo", type=Path)
    args = parser.parse_args()
    outcome = report(args.prepared, args.parent_review, args.output)
    if args.activate_repo:
        activate(args.activate_repo, args.output)
    print(json.dumps({k: v for k, v in outcome.items() if k != "aggregate"}, ensure_ascii=False))
