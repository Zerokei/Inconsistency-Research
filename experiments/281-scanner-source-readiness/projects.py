"""Print the project index from the frozen case and source audits."""
from collections import defaultdict
import gzip
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
cases = json.loads((HERE / "cases.json").read_bytes())["cases"]
with gzip.open(HERE / "pending-evidence.json.gz", "rt") as f:
    pending = json.load(f)["rows"]


def render(layer):
    projects = defaultdict(list)
    for case in cases:
        if case["layer"] != layer:
            continue
        if layer == "test_cases" and all(s["primary"] == "typed" for s in case["sources"]):
            continue
        projects[case["project_key"]].append(case)
    extra = "涉及的论文根因" if layer == "test_cases" else "有完整编译源码映射的案例数"
    print(f"| 项目（审计或事件） | 案例 | 默认 solc 的主前端 typed 文件 | 按版本选择的主前端 typed 文件 | 关系前端 typed 文件 | 缺具名导入的案例数 | {extra} |")
    print("|---|---|---:|---:|---:|---:|---|")
    for key, group in sorted(projects.items(), key=lambda item: item[1][0]["project"].casefold()):
        names = " / ".join(dict.fromkeys(r["project"] for r in group))
        ids = [r["case_id"] for r in group]
        links = "、".join(f"[{cid}](../../datasets/{layer}/{cid}/buggy)" for cid in ids)
        files = [s for r in group for s in r["sources"]]
        typed = [f"{sum(s[k] == 'typed' for s in files)}/{len(files)}"
                 for k in ("default_primary", "primary", "relation")]
        missing = sum(any(s["unresolved_imports"] for s in r["sources"]) for r in group)
        if layer == "test_cases":
            extra_value = "、".join(dict.fromkeys(v for r in group for v in r["paper_roots"])) or "—"
        else:
            extra_value = str(sum(bool(pending[i].get("source_map_verification")) for i in ids))
        print(" | ".join(["", names, links, *typed, str(missing), extra_value, ""]).strip())


print("# Scanner 源码准备情况逐项目索引\n")
print("统计单位是登记案例目录。文件列保留文件在每个案例中的引用次数。所有单项的编译器、失败诊断和未找到的具名导入见 [cases.json](cases.json)。\n")
print("## 正式库中主前端无法完全类型化的项目\n")
print("只列本项目受影响的案例；最后一列按目录关联论文根因，不能据此断定某项 GT 漏报。\n")
render("test_cases")
print("\n## 全部待复核项目\n")
print("源码映射指本机可对照历史编译元数据并闭合导入的完整合约编译输入，部分证据只存在于缓存。此列按案例去重，保留同案某个合约已有映射、其余合约尚待核查的情形。\n")
render("pending_review")
