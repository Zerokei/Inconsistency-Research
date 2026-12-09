"""Prepare an offline, fixed corpus of compiled ASTs for a descriptive census."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REG = ROOT / "datasets/manifest.json"
CTX = next(ROOT.glob("experiments/11-*/.runtime/compiler-context-index-173.json"))
X17 = next(ROOT.glob("experiments/17-*"))
EVAL = next(ROOT.glob("experiments/64-*/results.json"))
ADAPTER = X17 / "tools/solcjs_ast_standard_json_compat.js"
NAMES = {3:"WellUpgradeable",5:"BurnFlashStakeDeposit",9:"FeeSplitter",20:"AISPACE",
         21:"AurumNodePool",32:"Reward",37:"SimplePriceOracle",39:"MintableAutoCompundRelockBonus",
         45:"DVM",59:"EtherCartel",136:"Pools",139:"Utils",140:"Vader",155:"Router"}

def read(p):
    return json.loads(p.read_bytes())

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def dump(p, value):
    p.write_text(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True)+"\n")

def focal():
    items = [m for m in read(EVAL)["mechanisms"] if m["primary"]=="config"]
    records = []
    assert {m["mechanism"] for m in items}==set(NAMES)
    for m in items:
        records.append((m["source_refs"][0]["path"],NAMES[m["mechanism"]],m["identity"]))
    return records

def compiler(version):
    if version == "0.8.1":
        return X17/"environment/solcjs-exact/0.8.1"
    for exp in ("17-*","16-*","15-*"):
        module = next(ROOT.glob("experiments/"+exp))/"environment/solcjs/node_modules"/("solc-"+version.replace(".","-"))
        if module.is_dir():
            return module
    return None

def compile_unit(unit, cache):
    module = compiler(unit["version"])
    if not module:
        return "compiler unavailable"
    src = (ROOT/unit["path"]).read_bytes()
    assert sha256(src).hexdigest()==unit["sha"]
    key = unit["sha"]
    req = {"language":"Solidity","sources":{"Input.sol":{"content":src.decode()}},
           "settings":{"outputSelection":{"*":{"":["ast"]}}}}
    proc = subprocess.run(["node",str(ADAPTER),"--standard-json"],cwd=cache,
        env={**os.environ,"EXP15_SOLCJS_MODULE":str(module)},input=json.dumps(req),
        capture_output=True,text=True,timeout=90)
    if proc.returncode:
        return "compiler process failure"
    out = json.loads(proc.stdout)
    errs = [e for e in out.get("errors",[]) if e.get("severity")=="error"]
    ast = out.get("sources",{}).get("Input.sol",{}).get("ast")
    if errs or not ast or ast.get("nodeType")!="SourceUnit":
        return errs[0].get("type","error") if errs else "no compact AST"
    (cache/(key+".json")).write_text(json.dumps(ast,separators=(",",":")))
    return "ok"

def prepare(cache):
    registry = read(REG)
    assert digest(REG)=="05eaa9e570c2808dcfffa402e8d2dafb760c5b1e4529d5480d571c01683564f9"
    versions = {c["files"][0]["sha256"]:c["previous_candidate"] for c in read(CTX)["contexts"]
                if c["closure_status"]=="no_imports_confirmed" and len(c["files"])==1}
    cases = [c for c in registry["cases"] if c["directory"].startswith("datasets/test_cases/")]
    focal_names = defaultdict(set)
    for path,name,_ in focal():
        focal_names[path].add(name)
    focus_projects = {c["project"] for c in cases if any(f["path"] in focal_names for f in c["source_files"])}
    units = {}
    all_sha = set()
    eligible = set()
    for c in cases:
        for f in c["source_files"]:
            p = ROOT/f["path"]
            key = f["sha256"]
            all_sha.add(key)
            data = p.read_bytes()
            assert sha256(data).hexdigest()==key
            code = data.decode()
            code = re.sub(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'"""," ",code)
            if re.search(r"\bimport\s",code):
                continue
            pinned = set(re.findall(r"\bpragma\s+solidity\s+=?\s*(\d+\.\d+\.\d+)\s*;",code))
            version = next(iter(pinned)) if len(pinned)==1 else versions.get(key)
            if not version:
                continue
            eligible.add(key)
            declarations = set(re.findall(r'(?m)^\s*(?:abstract\s+)?contract\s+(\w+)',code))
            if c["project"] in focus_projects:
                names = focal_names[f["path"]]
            else:
                tokens = re.split(r'\s*[·/]\s*',c["project"])+[p.name.split(".")[0]]
                names = {n for n in declarations if n.lower() in {t.lower() for t in tokens}}
            names = set(names) & declarations
            forbidden = {n for s in (f.get("target_scope") or {}).get("dependency_only_sections",[]) for n in s["contracts"]}
            names = {n for n in names-forbidden if not re.search("mock|harness|^test|test$",n,re.I)}
            if names:
                u = units.setdefault(key,dict(sha=key,path=f["path"],project=c["project"],
                    group="focus" if c["project"] in focus_projects else "other",version=version,names=[]))
                u["names"]=sorted(set(u["names"])|names)
    cache.mkdir(parents=True,exist_ok=True)
    rows = list(units.values())
    with ThreadPoolExecutor(max_workers=3) as pool:
        for u,status in zip(rows,pool.map(lambda u:compile_unit(u,cache),rows),strict=True):
            u["status"]=status
    manifest = dict(question="共享单变量写入在公开函数中的出现频率与筛选负担",registry_sha256=digest(REG),
        selection="无 import 且有唯一精确 pragma 或有同 SHA 历史编译版本。已知组为14项所在合约；其他项目精确匹配文件主名或项目名分段；结论限于入样合约。",
        budget="离线编译及统计，零模型、零网络、无提示词",evaluation="按声明的入口计数；函数与目标写入分开核对，未登记入口不当作负例。",
        inputs={str(p.relative_to(ROOT)):digest(p) for p in (CTX,EVAL,ADAPTER)},registered_cases=len(cases),
        registered_sources=len(all_sha),self_contained_sources=len(eligible),units=rows)
    dump(HERE/"manifest.json",manifest)
    print("Compiled",sum(u["status"]=="ok" for u in rows),"/",len(rows),flush=True)

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("cache",type=Path)
    prepare(parser.parse_args().cache.resolve())
