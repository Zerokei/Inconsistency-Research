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
    if seal["status"] not in {"completed", "completed_with_matching_review", "stopped"}:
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


def report(run, output):
    run, output = run.resolve(strict=True), output.resolve()
    verification = audit(run)
    manifest = read(run / "run-manifest.json")
    prepared = Path(manifest["prepared"])
    if sha(prepared / "plan.json") != manifest["plan_sha256"]:
        raise ValueError("Prepared plan changed")
    summary = read(run / "summary.json")
    progress = read(run / "progress.json")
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
    write(output / "ten-case-metrics.json", {"cases": rows,
        "totals": {k: sum(r[k] for r in rows if r["included_in_metrics"])
                   for k in ("known_tp", "known_fn", "fp", "possible_tp")}})
    empty = [c for c in summary["cases"] if c["kind"] == "empty"]
    write(output / "zero-finding-metrics.json", {"model_calls": 0, "case_count": len(empty),
        "tp": 0, "fp": 0, "fn": sum(c["summary"]["known_fn"] for c in empty), "cases": empty})
    candidates = read(output / "possible_tp.json")["findings"]
    text = ["ACTaint：继续十案 Judge 评估", "",
        f"运行状态：{summary['status']}。新评估有报告案例 {len(rows)}/10；另有空报告案例 {len(empty)}/28 离线完成。",
        "模型：6.1 Sol High；v9 strict/lenient 双尺度匹配 + binary/local-read v5。",
        "本轮上限：新增 60 CLI / 3,000,000 tokens 软停止 / 每任务 300 秒 / 每案 12 / 不自动重试。",
        "历史 31 CLI / 1,265,021 known tokens + 1 unknown 单独保留，不被本轮重置或覆盖。", "",
        f"本轮实际 CLI：{summary['usage']['cli_tasks_started']}；已记录 tokens：{summary['usage']['tokens_observed']:,}。",
        f"本轮用量完整：{summary['usage']['token_usage_complete']}。", "",
        "十案指标（可能 TP 尚未人工确认，不计入 TP 或 FP）：",
        "案例 | 项目 | TP | FN | Judge FP | 可能 TP | CLI | tokens"]
    for row in rows:
        c = row["usage"]
        mark = "（匹配待复核，暂不计入正式指标）" if not row["included_in_metrics"] else ""
        text.append(f"{row['case_id']}{mark} | {row['project']} | {row['known_tp']} | {row['known_fn']} | {row['fp']} | {row['possible_tp']} | {c.get('started', 0)} | {c.get('total_tokens', 0):,}")
    text.extend(["", "空报告案例：" + f"{len(empty)} 案，新增 FN {sum(c['summary']['known_fn'] for c in empty)}，0 模型调用。",
        "", "与此前七案人工裁决合并：", json.dumps(summary["combined_with_prior_seven"], ensure_ascii=False),
        "合并结果仅覆盖已完成评估的子集，不能当作全量 120 案的效果。Judge FP 可被人工纠正。", "",
        "分环节 token 消耗：", "环节 | CLI | 输入（含缓存） | 缓存子集 | 输出 | 合计"])
    for stage, c in stages.items():
        text.append(f"{stage} | {c['started']} | {c['input_tokens']:,} | {c['cached_input_tokens']:,} | {c['output_tokens']:,} | {c['total_tokens']:,}")
    text.extend(["", f"待人工确认的可能 TP：{len(candidates)} 项。"])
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
    args = parser.parse_args()
    print(json.dumps(report(args.run, args.output), ensure_ascii=False, indent=2))
