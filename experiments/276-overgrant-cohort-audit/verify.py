"""按冻结的定义复核重建逐项筛选表。默认只读，--write 更新本实验附表。"""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "experiments/_shared"))
from src.registry_inputs import registry_input
PREVIOUS = HERE.parent / "273-authorization-definition-review"
DETAIL_LABELS = {
    "source": "缺少漏洞版本的关键源码",
    "other": "其他业务或计算根因",
    "denial": "仅有授权误拒",
    "policy": "符合对应版本的授权政策",
    "path": "被指控的路径未产生所称越权",
    "open": "政策、实例或事件归因待证",
    "threat": "超出既定威胁模型",
}
REASONS = {"定义外": "other", "误拒": "denial", "条件成立": "open",
           "符合既有政策": "policy", "所称偏差未成立或未证实": "path",
           "威胁模型外": "threat", "材料不足": "source"}


def table(path):
    for line in path.read_text().splitlines():
        if line.startswith("| ") and "](../../datasets/" in line:
            yield line.strip("|").strip().split(" | ", 3)


def build(plan):
    for rel, digest in plan["inputs"].items():
        path = registry_input(ROOT, plan["registry_version"], ROOT / rel)
        assert sha256(path.read_bytes()).hexdigest() == digest, rel
    snapshot = gzip.decompress((ROOT / plan["registry_snapshot"]).read_bytes())
    assert sha256(snapshot).hexdigest() == plan["registry_uncompressed_sha256"]
    registry = json.loads(snapshot)
    assert registry["registry_version"] == plan["registry_version"]
    excluded = {c["case_id"] for c in registry["cases"] if c["status"] == "excluded"}
    active = [c for c in registry["cases"] if c["status"] == "classified"]
    finding_keys = set()
    for case in active:
        data = (ROOT / case["case_json"]).read_bytes()
        assert sha256(data).hexdigest() == case["case_json_sha256"]
        for f in json.loads(data)["evaluation_reference"]["judge"]:
            finding_keys.add((case["case_id"], f["id"]))
    registered_rows, historical_rows = [], []
    seen_findings, seen_cases, roots = [], set(), set()
    retained = Counter()
    for label, entries, decision, reason in table(PREVIOUS / "included.md"):
        pairs = re.findall(r"\[([^\[\]]+) / ([^\[\]]+)\]\(\.\./\.\./datasets/test_cases/", entries)
        root = label[1:] if label.startswith("#") else "/".join(pairs[0])
        assert pairs and root not in roots
        roots.add(root)
        seen_findings.extend(pairs)
        if decision in {"过授", "双向"}:
            retained[decision] += 1
            continue
        category = REASONS[decision]
        registered_rows.append((category, f"{label} · {entries}", decision, reason))
    assert len(seen_findings) == len(finding_keys) == 193 and set(seen_findings) == finding_keys
    assert len(roots) == 173 and retained == {"过授": 148, "双向": 8}

    for entry, decision, old_reason, reason in table(PREVIOUS / "excluded.md"):
        case = re.search(r"/excluded_cases/([^/]+)/description/index.html\)", entry)[1]
        assert case not in seen_cases
        seen_cases.add(case)
        if case in plan["historical_exceptions"]:
            category = plan["historical_exceptions"][case]
        else:
            category = REASONS[decision]
        historical_rows.append((category, entry, f"{old_reason}（语义复核为{decision}）", reason))
    assert seen_cases == excluded and len(seen_cases) == 53
    assert set(plan["historical_exceptions"]) <= seen_cases
    sections = [
        ("已登记根因中移出的 17 项", "registered", registered_rows),
        ("历史排除目录的 53 个候选案例", "historical", historical_rows),
    ]
    groups = plan["exclusion_reasons"]
    details = [detail for group in groups.values() for detail in group["details"]]
    assert len(groups) == 2 and Counter(details) == Counter(DETAIL_LABELS.keys())
    lines = ["# 越权研究范围逐项筛选记录", "",
             "registry_version 256。排除项按「评测所需材料不足」和「不符合本文的越权研究范围」归类。"
             "每项的具体原因及原裁决见表内记录。建议恢复准入的案例另列。"
             "汇总及边界规则见[研究报告](REPORT.md)。", ""]
    for title, key, rows in sections:
        counts = Counter(row[0] for row in rows)
        assert counts == plan["counts"][key]
        lines += [f"## {title}", ""]
        for code, group in groups.items():
            selected = [row for row in rows if row[0] in group["details"]]
            assert len(selected) == plan["exclusion_counts"][key][code]
            lines += [f"### {group['label']}（{len(selected)} 项）", "",
                      "| 登记身份 | 具体原因 | 此前裁决 | 判断依据 |", "|---|---|---|---|"]
            for detail, entry, previous, reason in selected:
                lines.append(f"| {entry} | {DETAIL_LABELS[detail]} | {previous} | {reason} |")
            lines.append("")
        recommended = [row for row in rows if row[0] == "admit"]
        assert sum(plan["exclusion_counts"][key].values()) + len(recommended) == len(rows)
        if recommended:
            lines += [f"### 建议恢复准入（{len(recommended)} 案）", "",
                      "| 登记身份 | 此前裁决 | 建议恢复的依据 |", "|---|---|---|"]
            for _, entry, previous, reason in recommended:
                lines.append(f"| {entry} | {previous} | {reason} |")
            lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    expected = build(json.loads((HERE / "manifest.json").read_text()))
    result = HERE / "screening.md"
    if args.write:
        result.write_text(expected)
    else:
        assert result.read_text() == expected
    print("已核对 193 条登记、173 个独立根因、17 项移出理由和历史排除目录的全部 53 案。")
