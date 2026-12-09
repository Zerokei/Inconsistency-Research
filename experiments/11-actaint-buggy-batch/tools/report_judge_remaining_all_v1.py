"""Read-only terminal-run audit and Chinese report; never calls a model."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import shutil


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def audit(run):
    seal = read(run / "finalization.json")
    if seal["status"] not in {"completed", "completed_with_reviews", "stopped"}:
        raise ValueError("Run is not terminal")
    expected = seal["files_sha256"]
    actual = {p.relative_to(run).as_posix() for p in run.rglob("*") if p.is_file()}
    if actual != set(expected) | {"finalization.json"}:
        raise ValueError("Terminal-run inventory changed")
    for rel, digest in expected.items():
        if sha(run / rel) != digest:
            raise ValueError(f"Terminal-run evidence changed: {rel}")
    return {"status": "verified", "raw_file_count": len(expected),
            "seal_sha256": sha(run / "finalization.json"), "model_calls": 0}


def apply_projection(summary, projection, run, prepared):
    import judge_offline_source_recovery_v1 as recovery
    index = read(projection / "index.json")
    if Path(index["run"]).resolve() != run or index["run_seal_sha256"] != sha(run / "finalization.json") \
            or index.get("new_model_calls") != 0:
        raise ValueError("Offline projection belongs to another run or used inference")
    for relative, digest in read(projection / "seal.json").items():
        if sha(projection / relative) != digest:
            raise ValueError("Offline projection changed")
    overrides = {r["sample_id"]: r for r in index["recovered_cases"]}
    for case in summary["cases"]:
        if case["sample_id"] not in overrides:
            continue
        effective = overrides[case["sample_id"]]
        original = read(Path(case["result_path"]))
        result_path = Path(effective["result"])
        if sha(Path(case["result_path"])) != effective["original_result_sha256"] \
                or sha(result_path) != effective["result_sha256"]:
            raise ValueError("Projection source/result binding differs")
        result = read(result_path)
        if result["matching_metrics"] != original["matching_metrics"]:
            raise ValueError("A source-format projection changed GT matching")
        case.update(raw_status=case["status"], status=effective["status"], result_path=str(result_path),
                    summary=result["summary"], included_in_metrics=effective["status"] == "completed")
    totals = Counter()
    for case in summary["cases"]:
        if case["included_in_metrics"]:
            totals.update({k: case["summary"].get(k, 0) for k in ("known_tp", "known_fn", "fp", "possible_tp")})
    parent = read(prepared / "parent-summary.json")
    summary["new_metrics"] = dict(totals)
    combined = summary["combined_with_prior_seven"]
    combined.update(completed_cases=parent["completed_cases"] + sum(c["included_in_metrics"] for c in summary["cases"]),
        tp=parent["expanded_gt"]["tp"]+totals["known_tp"], fn=parent["expanded_gt"]["fn"]+totals["known_fn"],
        fp=parent["fp"]+totals["fp"], possible_tp=parent["possible_tp"]+totals["possible_tp"],
        judge_only_fp=parent["judge_only_fp"]+totals["fp"])
    summary["new_nonempty_completed"] = sum(c["kind"] == "model" and c["included_in_metrics"] for c in summary["cases"])
    summary["new_nonempty_pending_matching_review"] = sum(c["status"] == "evaluated_pending_matching_review" for c in summary["cases"])
    summary["new_nonempty_with_operational_errors"] = sum(c["status"] == "evaluated_with_operational_errors" for c in summary["cases"])
    summary["offline_source_recovery"] = {"path": str(projection), "recovered_cases": len(overrides), "new_model_calls": 0}
    for row in summary["queue"]:
        if row["sample_id"] in overrides:
            row.update(raw_status=row["status"], status=overrides[row["sample_id"]]["status"])
    binary = recovery.load_runtime(prepared)[1]
    queues = {"possible_tp": [], "fp": []}
    for case in summary["cases"]:
        result = read(Path(case["result_path"]))
        for kind, findings in binary.queues(result).items():
            queues[kind].extend({"case_id": case["case_id"], "sample_id": case["sample_id"],
                "matching_review_pending": any(d.get("review_status") != "reviewed" for d in result.get("disagreements", [])),
                **finding} for finding in findings)
    return summary, queues


def report(run, output, projection=None):
    run, output = run.resolve(strict=True), output.resolve()
    verification = audit(run)
    manifest = read(run / "run-manifest.json")
    prepared = Path(manifest["prepared"])
    if sha(prepared / "plan.json") != manifest["plan_sha256"]:
        raise ValueError("Prepared plan changed")
    summary = read(run / "summary.json")
    progress = read(run / "progress.json")
    effective_queues = None
    if projection is not None:
        projection = projection.resolve(strict=True)
        summary, effective_queues = apply_projection(summary, projection, run, prepared)
    stages = defaultdict(Counter)
    case_usage = defaultdict(Counter)
    records = []
    for path in sorted(run.glob("cases/*/calls/*.cli-meta.json")):
        meta = read(path)
        usage = meta.get("usage")
        stage = meta.get("stage", "unknown")
        sid = path.parent.parent.name
        counts = {"started": int(meta.get("cli_process_started") is True),
                  "unknown": int(meta.get("cli_process_started") is True and not isinstance(usage, dict))}
        if isinstance(usage, dict):
            inp = usage.get("input_tokens", usage.get("prompt_tokens", 0))
            out = usage.get("output_tokens", usage.get("completion_tokens", 0))
            counts.update(input_tokens=inp, output_tokens=out,
                          cached_input_tokens=usage.get("cached_input_tokens", 0),
                          total_tokens=usage.get("total_tokens", inp + out))
        stages[stage].update(counts)
        case_usage[sid].update(counts)
        records.append({"sample_id": sid, "stage": stage, "meta_path": str(path),
                        "meta_sha256": sha(path), "status": meta.get("status"), **counts})
    costs = {"per_stage": {s: dict(c) for s, c in stages.items()},
             "per_case": {s: dict(c) for s, c in case_usage.items()}, "tasks": records,
             "counting": "input includes cached input; cached tokens and reasoning output are subsets, never added twice"}
    if sum(r.get("total_tokens", 0) for r in records) != summary["usage"]["tokens_observed"]:
        raise ValueError("Stage tokens disagree with the frozen budget ledger")
    if output.exists():
        raise ValueError("Report destination must be new")
    output.mkdir(parents=True)
    shutil.copyfile(Path(__file__), output / "report-code.snapshot.py")
    for name in ("summary.json", "possible_tp.json", "fp.json", "usage-ledger.json", "run-manifest.json"):
        shutil.copyfile(run / name, output / name)
    if projection is not None:
        shutil.copyfile(run / "summary.json", output / "raw-summary.json")
        shutil.copytree(projection, output / "offline-source-recovery")
        write(output / "effective-summary.json", summary)
        (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n')
        for kind in ("possible_tp", "fp"):
            (output / f"{kind}.json").write_text(json.dumps({"findings": effective_queues[kind]}, ensure_ascii=False, indent=2)+'\n')
    write(output / "verification.json", verification)
    write(output / "cost-by-stage.json", costs)
    rows = []
    for case in summary["cases"]:
        if case["kind"] != "model":
            continue
        counts = case["summary"]
        ref = read(prepared / "inputs" / case["sample_id"] / "reference-snapshot.json")
        rows.append({"case_id": case["case_id"], "sample_id": case["sample_id"],
            "project": ref["snapshot_case"]["project"],
            "included_in_metrics": case.get("included_in_metrics", True), "status": case["status"],
            **{k: counts.get(k, 0) for k in ("known_tp", "known_fn", "fp", "possible_tp")},
            "usage": dict(case_usage[case["sample_id"]]), "result_path": case["result_path"]})
    write(output / "case-metrics.json", {"cases": rows,
        "totals": {k: sum(r[k] for r in rows if r["included_in_metrics"])
                   for k in ("known_tp", "known_fn", "fp", "possible_tp")}})
    empty = [c for c in summary["cases"] if c["kind"] == "empty"]
    write(output / "zero-finding-metrics.json", {"model_calls": 0, "case_count": len(empty),
        "tp": 0, "fp": 0, "fn": sum(c["summary"]["known_fn"] for c in empty), "cases": empty})
    candidates = read(output / "possible_tp.json")["findings"]
    by_case = defaultdict(list)
    for candidate in candidates:
        by_case[candidate["case_id"]].append(candidate)
    review_cases = []
    parent_metrics = read(prepared / "parent-summary.json")["expanded_gt"]
    raw = {rubric: Counter(detected=parent_metrics["tp"], missed=parent_metrics["fn"],
                          total=parent_metrics["reference_count"], unresolved=0)
           for rubric in ("strict", "lenient")}
    final_gt = Counter(tp=parent_metrics["tp"], fn=parent_metrics["fn"],
                       final_references=parent_metrics["reference_count"])
    for case in summary["cases"]:
        result = read(Path(case["result_path"]))
        for rubric in raw:
            metric = result.get("matching_metrics", {}).get(rubric + "_raw", {})
            raw[rubric].update({k: metric.get(k, 0) for k in ("detected", "missed", "total", "unresolved")})
        # Matching an existing GT is independent of whether every extra report
        # has passed screening. Do not discard a valid TP/FN for an unrelated
        # screen failure; unresolved strict/lenient differences stay pending.
        rs = result["summary"]
        if rs.get("strict_matching_final") is True and rs.get("known_recall_status") == "complete":
            final_gt.update(tp=rs.get("known_tp", 0), fn=rs.get("known_fn", 0),
                            final_references=rs.get("known_reference_total", 0))
        pending = [d for d in result.get("disagreements", []) if d.get("review_status") != "reviewed"]
        errors = result.get("errors", [])
        unknown_findings = [f for f in result.get("findings", [])
                            if f.get("status") in {"evaluation_incomplete", "alignment_unresolved"}]
        reasons = []
        if by_case[case["case_id"]]: reasons.append("potential_new_tp")
        if pending: reasons.append("strict_lenient_matching_disagreement")
        if errors or unknown_findings or case["status"] == "evaluated_with_operational_errors":
            reasons.append("operational_or_evidence_review")
        if reasons:
            ref = read(prepared / "inputs" / case["sample_id"] / "reference-snapshot.json")
            bundle = read(prepared / "inputs" / case["sample_id"] / "bundle.json")
            review_cases.append({"review_id": f"R-{len(review_cases) + 1:03d}", "case_id": case["case_id"], "sample_id": case["sample_id"],
                "project": ref["snapshot_case"]["project"], "reasons": reasons,
                "matching_review_kinds": sorted({d["kind"] for d in pending}),
                "matching_review_note": ("Both rubrics matched; only cited evidence fragments differ"
                    if pending and all(d["kind"] == "evidence_set_difference" for d in pending)
                    else "Different matching decisions require review" if pending else "No matching disagreement"),
                "possible_tp": by_case[case["case_id"]], "matching_disagreements": pending,
                "errors": errors, "unresolved_findings": unknown_findings,
                "references": bundle["references"], "result_path": case["result_path"]})
    labels = {"potential_new_tp": "GT 外可能 TP",
              "strict_lenient_matching_disagreement": "GT 匹配或引文差异待核",
              "operational_or_evidence_review": "报告归因、工具或证据核验待复核"}
    counts = Counter(reason for case in review_cases for reason in case["reasons"])
    review_summary = {"case_count": len(review_cases), "reason_case_counts": dict(counts),
        "possible_tp_finding_count": len(candidates),
        "matching_decision_disagreement_cases": sum(any(d["kind"] != "evidence_set_difference"
            for d in c["matching_disagreements"]) for c in review_cases),
        "matching_evidence_only_difference_cases": sum(bool(c["matching_disagreements"]) and all(
            d["kind"] == "evidence_set_difference" for d in c["matching_disagreements"]) for c in review_cases),
        "unattempted_case_count": sum(q["status"] == "pending" for q in summary["queue"]),
        "note": "Categories may overlap; only human-confirmed candidates enter GT. Judge FP is supplied separately for optional review."}
    write(output / "human-review.json", {"summary": review_summary, "cases": review_cases})
    write(output / "raw-matching-diagnostics.json", {k: dict(v) for k, v in raw.items()} | {
        "note": "Unadjudicated raw strict/lenient diagnostics, including four prior human-confirmed GT additions; disagreements are not silently resolved"})
    plan = read(prepared / "plan.json")
    reference_total = parent_metrics["reference_count"] + sum(
        r["gt_readiness"]["accepted"] for r in plan["selected_cases"] + plan["empty_cases"])
    write(output / "reference-metrics.json", {**dict(final_gt), "reference_total": reference_total,
        "references_not_final": reference_total - final_gt["final_references"],
        "basis": "Strict matching finalized independently of extra-finding screening; strict/lenient disagreements and incomplete matching are not silently classified",
        "precision": None, "source_format_projection": str(projection) if projection else None})
    (output / "HUMAN-REVIEW.txt").write_text("\n".join([
        "ACTaint：需要二次人工判断的案例", "", json.dumps(review_summary, ensure_ascii=False, indent=2), "",
        *[f"{c['review_id']}. {c['case_id']} / {c['project']}\n   原因：{'、'.join(labels[r] for r in c['reasons'])}\n   可能 TP：{len(c['possible_tp'])} 项；匹配/引文待核：{len(c['matching_disagreements'])} 条；运行错误：{len(c['errors'])} 条\n   匹配情况：{'两种尺度均认为命中，仅引用片段不同' if c['matching_review_kinds']==['evidence_set_difference'] else '匹配结论有分歧' if c['matching_disagreements'] else '无匹配分歧'}\n   详细结果：{c['result_path']}"
          for i, c in enumerate(review_cases, 1)], "",
        "完整主张、Judge 理由、源码证据与 GT 参考均见同目录 human-review.json。", ""]))
    text = ["ACTaint：全部剩余案例 Judge 评估", "",
        f"运行状态：{summary['status']}。新评估有报告案例 {len(rows)}/85；另有空报告案例 {len(empty)}/28 离线完成。",
        "本轮模型：6.1 Sol High；v9 strict/lenient 双尺度匹配 + binary/local-read v5。",
        "检测器是冻结的 ACTaint + Luna High + Codex harness；历史七案沿用原 Astra/Sol 评估与人工裁决，本轮不重评。",
        "用户已取消 token 上限；串行运行，每任务 300 秒，不自动重试已调用模型阶段。显式请求防失控门槛：每案 64 / 全部 5440。",
        "历史 31 CLI / 1,265,021 known tokens + 1 unknown 单独保留，不被本轮重置或覆盖。", "",
        f"本轮实际 CLI：{summary['usage']['cli_tasks_started']}；已记录 tokens：{summary['usage']['tokens_observed']:,}。",
        f"本轮用量完整：{summary['usage']['token_usage_complete']}。", "",
        "全部剩余案例指标（可能 TP 尚未人工确认；匹配或运行待复核案例暂不计入正式指标）：",
        "案例 | 项目 | TP | FN | Judge FP | 可能 TP | CLI | tokens"]
    for row in rows:
        c = row["usage"]
        mark = "（有待复核项，暂不计入正式指标）" if not row["included_in_metrics"] else ""
        text.append(f"{row['case_id']}{mark} | {row['project']} | {row['known_tp']} | {row['known_fn']} | {row['fp']} | {row['possible_tp']} | {c.get('started', 0)} | {c.get('total_tokens', 0):,}")
    text.extend(["", "空报告案例：" + f"{len(empty)} 案，新增 FN {sum(c['summary']['known_fn'] for c in empty)}，0 模型调用。",
        "", "与此前七案人工裁决合并：", json.dumps(summary["combined_with_prior_seven"], ensure_ascii=False),
        "合并正式指标仅覆盖已定稿子集；待复核案例另列，不伪装成已经解决。Judge FP 可被人工纠正。", "",
        "分环节 token 消耗：", "环节 | CLI | 输入（含缓存） | 缓存子集 | 输出 | 合计"])
    for stage, c in stages.items():
        text.append(f"{stage} | {c['started']} | {c['input_tokens']:,} | {c['cached_input_tokens']:,} | {c['output_tokens']:,} | {c['total_tokens']:,}")
    text.extend(["", f"待人工确认的可能 TP：{len(candidates)} 项；需人工研判共 {len(review_cases)} 案。",
                 "人工清单：" + str(output / "HUMAN-REVIEW.txt")])
    for candidate in candidates:
        text.extend(["", f"{candidate['case_id']} / {candidate.get('finding_id', candidate.get('id', '?'))}",
                     json.dumps(candidate, ensure_ascii=False, indent=2)])
    if progress.get("stop_reason"):
        text.extend(["", "停止原因：" + progress["stop_reason"]])
    text.extend(["", "原始运行目录：" + str(run), "冻结输入与执行代码：" + str(prepared)])
    (output / "REPORT.txt").write_text("\n".join(text) + "\n")
    write(output / "report-seal.json", {p.relative_to(output).as_posix(): sha(p)
        for p in output.rglob("*") if p.is_file()})
    return {"status": "reported", "output": str(output), "nonempty_cases": len(rows),
            "empty_cases": len(empty), "usage": summary["usage"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--projection", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.run, args.output, args.projection), ensure_ascii=False, indent=2))
