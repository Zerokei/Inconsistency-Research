"""Report units and path metadata. Original cases remain the executable inputs."""

import json
from collections import defaultdict


def read(path):
    return json.loads(path.read_bytes())


def assemble_views(runs, excluded, known_ids):
    """Run: id, label, unit, paths in display order. Path: id (suite key), sample
    (stable case key), group, title, branch, actual, expected, match, optional note.
    A later run replaces every earlier path of the same sample in the latest view.
    """
    latest = {}
    views = {}
    for run in runs:
        if run["id"] in views or run["id"] == "latest":
            raise ValueError(f"Duplicate or reserved report view: {run['id']}")
        grouped = defaultdict(list)
        snapshot = []
        seen = set()
        for path in run["paths"]:
            key = path["id"]
            if key not in known_ids or key in seen:
                raise ValueError(f"Unknown or duplicate executable path {key!r}")
            seen.add(key)
            record = {**path, "run": run["id"]}
            snapshot.append({**record, "paths": [record]})
            grouped[path["sample"]].append(record)
        views[run["id"]] = {"label": run["label"], "unit": run["unit"], "cases": snapshot}
        for sample, paths in grouped.items():
            if sample in excluded:
                continue
            baseline = [{**p, "frozen_actual": p["actual"], "actual": p.get("current_actual", p["actual"]),
                         "match": p.get("current_match", p["match"])} for p in paths]
            outcomes = {p["actual"] for p in baseline}
            if "SUSPICIOUS" in outcomes:
                verdict = "SUSPICIOUS"
            elif "INCOMPLETE" in outcomes:
                verdict = "INCOMPLETE"
            elif "SAFE" in outcomes:
                verdict = "SAFE"
            else:
                verdict = "PATH_INFEASIBLE"
            latest[sample] = {**baseline[0], "id": sample, "actual": verdict,
                              "match": all(p["match"] for p in baseline), "paths": baseline}
    return {"latest": {"label": "当前最新基准", "unit": "案例", "cases": list(latest.values())}, **views}


BRANCHES = {
    "b01": ["ERC-20 等价结算", "ERC-20 退回盈余", "原生币等价结算", "原生币退回盈余"],
    "b02": ["ERC-20 等价结算", "ERC-20 退回盈余", "ERC-20 补足差额",
            "原生币等价结算", "原生币退回盈余", "原生币补足差额"],
    "b03": ["等额 ETH · 无费用", "等额 ETH · 拆分费用", "超付 ETH · 无费用", "超付 ETH · 拆分费用"],
}


def default_catalog(suite, experiments):
    """Project the three archived sources into the generic run catalog."""
    rows = {row["case_id"]: row for row in suite["cases"]}
    historical = read(experiments / "373-q1-blind-astra-eval/results/eval_summary.json")
    single = []
    for r in historical["cases"]:
        row = rows[r["case_id"]]
        single.append(dict(id=r["case_id"], sample=r["case_id"], title=row["title"], group=r["group"],
                           branch=row["case"]["branch"], actual=r["actual"], expected=r["expected"],
                           match=r["match"], checked=r["checked_edges"], current_actual=row["verdict"],
                           current_match=row["passed_expectations"]))
    cross = []
    archived = read(experiments / "374-q1-cross-contract-paths/manifest.json")["results"]["paths"]
    for r in archived:
        key = r["case_id"]
        expected = rows[key]["display_expectation"]["verdict"]
        actual = r["closed"]["verdict"]
        entry = r["entry"]
        branch = "直调仲裁器入口" if r["frame_count"] == 1 else f"经 {entry} 调用仲裁器"
        cross.append(dict(id=key, sample="C01-fixed", title="Behodler (Fixed) · 闪电治理押金", group="q1_gt_fixed",
                          scene="治理名单闭合，仅登记 Limbo",
                          branch=branch, actual=actual, expected=expected, match=actual == expected))
    full = []
    archive = read(experiments / "375-q1-blind-reval-full-context/results/round2_results.json")
    for key, r in archive.items():
        sample = r["benchmark"]
        package = r["package"]
        branch = BRANCHES[package][ord(r["raw_case_id"].removeprefix("path_")) - ord("a")]
        row = rows[sample]
        full.append(dict(id=key, sample=sample, title=row["title"], group=row["category"],
                         branch=branch, actual=r["verdict"], expected=r["reference_verdict"],
                         scene="Optimism · 区块 9175481 末" if package == "b03" else "代理模块已安装 · 到期拍卖单件交割",
                         match=r["verdict"] == r["reference_verdict"],
                         note="超付分支的金额关系尚待新版简报重跑。" if package == "b03" else ""))
    return {"excluded": ["C16", "C21"], "runs": [
        {"id": "373", "label": "Exp 373 快照", "unit": "案例", "paths": single},
        {"id": "374", "label": "Exp 374 快照", "unit": "路径", "paths": cross},
        {"id": "375", "label": "Exp 375 快照", "unit": "路径", "paths": full},
        *suite.get("report_runs", []),
    ]}
