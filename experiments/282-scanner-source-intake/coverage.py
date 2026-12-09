"""Reconcile acquisition records, checked scopes and cases. Print the per-case index."""
from collections import Counter, defaultdict
import json
from pathlib import Path

from pack import HERE, ROOT, STORE, digest

def load(p):
    return json.loads(p.read_bytes())

def key(path):
    return (ROOT/path).relative_to(STORE).as_posix()

def inventory():
    index = load(STORE/"index.json")["packages"]
    cases = defaultdict(dict)
    formal = load(HERE/"formal-result.json")
    groups = defaultdict(list)
    for r in formal["bundles"]:
        groups[r["case_id"]].append(key(r["bundle"]))
    def register(layer, case, packages, description=None, missing=False):
        receipts = [index[p] for p in packages]
        for p,r in zip(packages,receipts):
            assert digest((STORE/p).read_bytes()) == r["descriptor_sha256"], p
        states={v["status"] for v in receipts}
        if missing:
            status = "partial" if "ready" in states else "missing"
        elif receipts and states <= {"ready","context_only"} and "ready" in states:
            status = "ready"
        elif states == {"context_only"}:
            status = "context_only"
        elif "scope_review" in states:
            status = "scope_review"
        else:
            status = "compile_pending"
        cases[layer][case] = {"status":status, "packages":packages, "detail":description or ""}
    for c,ps in groups.items():
        register("formal",c,ps)
    for r in formal["unrecovered_contexts"]:
        cases["formal"][r["case_id"]]={"status":"original_missing", "packages":[], "detail":r["component"]}
    for c,groups in load(HERE/"c4-result.json").items():
        paths = [key(g[k]) for g in groups for k in ("bundle","closed_subset") if g.get(k)]
        missing = sorted({m["import"] for g in groups for m in g["missing"]})
        register("code4rena",c,paths,", ".join(missing),bool(missing))
    for c,r in load(HERE/"events-result.json")["cases"].items():
        register("incidents",c,[key(b["descriptor"]) for b in r["bundles"]])
    assert {p for group in cases.values() for row in group.values() for p in row["packages"]} == set(index)
    return cases,index

def main():
    cases,index=inventory()
    labels={"ready":"已通过","missing":"依赖待补","partial":"仅局部可用","context_only":"仅上下文",
            "scope_review":"范围待核","original_missing":"原始实现待补","compile_pending":"编译待补"}
    print("# 逐案补源与 Scanner 范围验收\n")
    print("表中的“已通过”指本次取得的编译上下文通过 Scanner 的类型和目标声明核验。单独的部署关系、外部业务操作及限制见[报告](REPORT.md)。点击包名可查看原始文件哈希、生产声明、依赖与来源。\n")
    for group,name in (("formal","正式库，本次涉及的案例"),("code4rena","待复核区，Code4rena"),("incidents","待复核区，历史事件")):
        rows=cases[group]
        print(f"## {name}\n")
        print("，".join(f"{labels[k]} {n}" for k,n in Counter(r["status"] for r in rows.values()).items())+"。\n")
        print("| 案例 | 结论 | 源码包 |")
        print("|---|---|---|")
        for c,row in sorted(rows.items()):
            ps = []
            for p in row["packages"]:
                label = p.split("/")[-1].removesuffix(".json")
                status = index[p]["status"]
                ps.append(f"[{label}](../../datasets/scanner_inputs/r405/{p})（{status}）")
            print(f"| {c} | {labels[row['status']]} | "+("、".join(ps) or row["detail"])+" |")
        print()
if __name__ == "__main__":
    main()
