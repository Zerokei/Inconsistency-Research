"""Freeze the offline evaluation key and hash-bound inputs before model execution."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
def read(p):
    return json.loads(p.read_bytes())
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p, obj):
    raw = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()
    if p.exists() and p.read_bytes() != raw:
        raise ValueError(f"Already frozen: {p.name}")
    p.write_bytes(raw)

if __name__ == "__main__":
    archive = HERE.parent / "62-protected-object-role-contrast-audit/results/object-role-audit-v1.json"
    group = HERE.parent / "84-family-taint-replay/coverage.json"
    ordinals = set(read(group)["initialization_classified"])
    cases = {c["case_id"]: c for c in read(ROOT / "datasets/manifest.json")["cases"]}
    oracle = []
    for r in read(archive)["records"]:
        o = r["canonical_projection"]["canonical_ordinal"]
        if o not in ordinals:
            continue
        c = cases[r["identity"]["case_id"]]
        assert "/test_cases/" in c["directory"]
        oracle.append(dict(mechanism=o, **r["identity"], project=c["project"],
                           anchor=r["object_anchor"], transition=r["transition"], refs=r["source_refs"]))
    assert len(oracle) == 49 and len(ordinals) == 33
    save(HERE / "oracle.json", oracle)
    tasks = read(HERE / "inputs.json")
    save(HERE / "manifest.json", dict(experiment=99, question="首次共享配置者是否被绑定，部署窗口是否有独立证据？",
         registry_version=213, registry_sha256=digest(ROOT/"datasets/manifest.json"), model="gpt-6-luna",
         effort="high", output_cap=2200, workers=6, budget=len(tasks), tools=[], chain_requests=0,
         unit="每个项目、源码版本和入口声明一次判断；相同源码别名复用",
         selection="全部 test_cases 的登记 Solidity，排除 public-reproduction/reconstructed 和仅依赖入口；一次性修饰器/初始化入口命名或同一状态的空值检测与写入",
         scoring="源码根因与登记 finding 对齐；同一 case 的同根因报警合并，部署窗口另列，unknown 单列",
         artifacts={p.name:digest(p) for p in [HERE / x for x in ("scope.json","entries.json","inputs.json","prompt.txt","oracle.json","build.cjs","taint.py")]},
         evaluation_inputs={str(p.relative_to(ROOT)):digest(p) for p in [archive,group]}))
