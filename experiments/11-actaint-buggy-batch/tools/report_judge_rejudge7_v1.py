"""Replace active failed states with seven retry results; keep historical evidence."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

import judge_rejudge7_v1 as retry


def merge_entry(entry, result, path):
    row = deepcopy(entry)
    queues = retry.rules.binary.queues(result)
    pending = [r for r in result.get("disagreements", []) if r.get("review_status") != "reviewed"]
    unknown = [f for f in result["findings"] if f.get("status") in {
        "evaluation_incomplete", "alignment_unresolved", "screening_required"}]
    operational = (bool(result.get("errors") or unknown or result.get("counting_conflicts")
                         or result.get("extraction_coverage_gaps"))
                   or result["extraction_status"] != "complete" or result["alignment_status"] != "complete")
    for kind in queues:
        for finding in queues[kind]:
            finding.update(sample_id=row["sample_id"], project=row["project"],
                result_path=str(path), matching_review_pending=bool(pending), rules_protocol_id=retry.rules.PROTOCOL_ID)
    reasons = []
    if queues["possible_tp"]:
        reasons.append("potential_new_tp")
    if pending:
        reasons.append("strict_lenient_matching_disagreement")
    if operational:
        reasons.append("operational_or_evidence_review")
    row.update(reasons=reasons, possible_tp=queues["possible_tp"], errors=deepcopy(result.get("errors", [])),
               unresolved_findings=unknown, matching_disagreements=pending,
               matching_review_kinds=sorted({r["kind"] for r in pending}), result_path=str(path),
               rules_protocol_id=retry.rules.PROTOCOL_ID, retry_protocol_id=retry.PROTOCOL,
               previous_failure_state_replaced=True)
    return row, queues, operational


def report(prepared, run, output):
    prepared, run, output = [p.resolve() for p in (prepared, run, output)]
    plan = retry.read(prepared / "plan.json")
    progress = retry.read(run / "progress.json")
    if progress["status"] not in {"completed", "completed_with_reviews"}:
        raise ValueError("Seven-case run is not terminal-complete")
    seal = retry.read(run / "finalization.json")
    for name, digest in seal["files_sha256"].items():
        if retry.sha(run / name) != digest:
            raise ValueError("Retry output seal changed")
    parent = Path(plan["parent_review"])
    parent_seal = retry.read(parent / "integrity.json")
    for name, digest in parent_seal.items():
        if retry.sha(parent / name) != digest:
            raise ValueError("Parent effective review changed during retry")
    selected = {row["sample_id"]: row for row in plan["selected_cases"]}
    originals = retry.read(parent / "human-review.json")
    results = {}
    for q in progress["queue"]:
        path = Path(q["result_path"])
        if retry.sha(path) != q["result_sha256"]:
            raise ValueError("Retry case identity changed")
        result = retry.read(path)
        previous = retry.read(prepared / "parents" / f"{q['sample_id']}.json")
        for key in ("raw_matching", "references", "lenient_references", "matching_metrics"):
            if result[key] != previous[key]:
                raise ValueError("Retry changed an existing reference judgment")
        for key in ("known_tp", "known_fn", "strict_matching_final", "known_reference_total"):
            if result["summary"][key] != previous["summary"][key]:
                raise ValueError("Retry changed existing reference metrics")
        results[q["sample_id"]] = (result, path)
    if set(results) != set(selected) or output.exists():
        raise ValueError("Seven results required and output must be new")
    output.mkdir(parents=True)
    remaining, closed, records = [], [], []
    queues = {k: retry.read(parent / (k + ".json")) for k in ("possible_tp", "fp")}
    case_ids = {r["case_id"] for r in selected.values()}
    for kind in queues:
        queues[kind]["findings"] = [f for f in queues[kind]["findings"] if f["case_id"] not in case_ids]
    for original in originals["cases"]:
        sid = original["sample_id"]
        if sid not in results:
            remaining.append(original)
            continue
        result, path = results[sid]
        updated, case_queues, operational = merge_entry(original, result, path)
        for kind in queues:
            queues[kind]["findings"].extend(case_queues[kind])
        if updated["reasons"]:
            remaining.append(updated)
        else:
            closed.append({"review_id": original["review_id"], "case_id": original["case_id"],
                "sample_id": sid, "decision": "judge_retry_pipeline_complete_no_candidate",
                "individual_human_reaudit": False, "result_path": str(path),
                "previous_review_entry": original, "judge_only_fp_count": len(case_queues["fp"])})
        records.append({"review_id": original["review_id"], "sample_id": sid, "case_id": original["case_id"],
            "project": original["project"], "result_path": str(path),
            "previous_error_count": len(original["errors"]), "current_error_count": len(updated["errors"]),
            "operational_issue_remaining": operational,
            "normalized_findings": len(result["findings"]),
            "known_tp": result["summary"]["known_tp"], "known_fn": result["summary"]["known_fn"],
            "possible_tp": len(case_queues["possible_tp"]), "fp": len(case_queues["fp"]),
            "new_cli_tasks": result["execution"]["model_requests"]})
    summary = deepcopy(originals["summary"])
    summary.update(case_count=len(remaining), reason_case_counts=dict(Counter(r for c in remaining for r in c["reasons"])),
        possible_tp_finding_count=len(queues["possible_tp"]["findings"]),
        matching_decision_disagreement_cases=sum(any(d["kind"] != "evidence_set_difference" for d in c["matching_disagreements"]) for c in remaining),
        matching_evidence_only_difference_cases=sum(bool(c["matching_disagreements"]) and all(d["kind"] == "evidence_set_difference" for d in c["matching_disagreements"]) for c in remaining),
        note="Seven failed/incomplete case states replaced by versioned real Judge retry results; historical failures remain provenance only. Candidates need human confirmation.")
    retry.write(output / "human-review.json", {"summary": summary, "cases": remaining})
    retry.write(output / "remaining-no-candidate-cases.json", {"cases": [r for r in remaining if not r["possible_tp"]]})
    history = retry.read(parent / "closed-reviews.json"); history["cases"].extend(closed)
    retry.write(output / "closed-reviews.json", history)
    retry.write(output / "retry-cases.json", {"cases": records})
    retry.write(output / "closed-by-retry.json", {"cases": closed})
    for kind, value in queues.items():
        value["latest_stage_retry"] = str(run)
        retry.write(output / (kind + ".json"), value)
    metrics = retry.read(parent / "reference-metrics.json")
    retry.write(output / "reference-metrics.json", metrics)
    usage = retry.read(run / "usage-ledger.json")
    retry.write(output / "usage-ledger.json", usage)
    aggregate = {"schema_version": 1, "kind": "seven_case_judge_retry_projection", "retry_protocol_id": retry.PROTOCOL,
        "parent_review": str(parent), "run": str(run), "prepared": str(prepared),
        "retried_cases": len(records), "operational_issues_resolved": sum(not r["operational_issue_remaining"] for r in records),
        "operational_issues_remaining": sum(r["operational_issue_remaining"] for r in records),
        "closed_cases": len(closed), "pending_review": summary, "reference_metrics": metrics,
        "new_tranche_finding_queue": {k: len(v["findings"]) for k, v in queues.items()},
        "new_usage": {k: v for k, v in usage.items() if k != "metas"},
        "gt_or_categories_modified": False, "raw_matching_modified": False,
        "failed_states_removed_from_effective_results_only_when_resolved": True}
    retry.write(output / "summary.json", aggregate)
    lines = ["ACTaint：七案失败/未完成 Judge 复跑", "", f"完成复跑 {len(records)}/7 案；流程问题解决 {aggregate['operational_issues_resolved']} 案，仍需处理 {aggregate['operational_issues_remaining']} 案。",
        f"新增 CLI {usage['cli_tasks_started']}，tokens {usage['tokens_observed']:,}，用量完整：{usage['token_usage_complete']}。",
        "原有效匹配已复用，GT 参考级总计仍 TP 51 / FN 70 / 待定 4；可能 TP 等待用户确认。", "",
        "案例 | GT TP/FN | 可能 TP | FP | 剩余流程问题 | 新 CLI"]
    for r in records:
        lines.append(f"{r['review_id']} {r['project']} | {r['known_tp']}/{r['known_fn']} | {r['possible_tp']} | {r['fp']} | {r['operational_issue_remaining']} | {r['new_cli_tasks']}")
    lines += ["", f"当前待人工复核 {len(remaining)} 案；可能 TP {summary['possible_tp_finding_count']} 条。",
        "已解决的旧失败状态从当前结果/待办中移除，历史原始失败保留在旧目录和追溯字段；本次新调用单独计费统计。",
        "模型判断不是人工确认；不自动新增 GT，不将 FP 冒充人工裁决。详见 retry-cases.json、human-review.json、possible_tp.json、fp.json。", ""]
    (output / "REPORT.txt").write_text("\n".join(lines))
    (output / "HUMAN-REVIEW.txt").write_text("\n".join(["ACTaint：最新人工复核清单", "", *[
        f"{r['review_id']} {r['project']} / {r['case_id']}\n可能 TP {len(r['possible_tp'])}；流程错误 {len(r['errors'])}；结果 {r['result_path']}"
        for r in remaining], ""]))
    for path, digest in retry.read(prepared / "historical-files.json").items():
        if retry.sha(path) != digest:
            raise ValueError("Historical evidence changed")
    retry.write(output / "verification.json", {"historical_files_unchanged": True,
        "protected_matching_unchanged": True, "reference_metrics_unchanged": True,
        "old_failure_counts_not_added_to_new_errors": True, "run_seal_verified": True,
        "parent_review_seal_verified": True, "new_model_tasks": usage["cli_tasks_started"]})
    retry.write(output / "integrity.json", retry.inventory(output))
    return aggregate


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepared", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(report(args.prepared, args.run, args.output), ensure_ascii=False))
