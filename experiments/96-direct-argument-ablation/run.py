"""Freeze, dispatch and read only the enumerated source-only judgments."""
import argparse
import gzip
import hashlib
import importlib.util
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from design import ETHENA, HERE, PAIRS, REAL, ROOT, SOURCES, TRUTH

EXP = HERE.parent
V26 = EXP / "94-taint-prompt-calibration/v26"
HOLDOUT = EXP / "95-identity-prompt-holdout"
sys.path.insert(0, str(EXP / "90-entry-parameter-taint"))
from builder import digest, freeze
from entry_review import request, send_once, summarize

def read(p):
    return json.loads(p.read_bytes())

def immutable(p, data):
    if p.exists():
        if p.read_bytes() != data:
            raise ValueError(f"Frozen file changed: {p.name}")
    else:
        with p.open("xb") as fp:
            fp.write(data)

def uncomment(code):
    return re.sub(r'''(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|//[^\n]*|/\*[\s\S]*?\*/''',
                  lambda m: "\n" * m[0].count("\n") if m[0].startswith("/") else m[0], code)

def doc(path, ranges):
    lines = uncomment(path.read_text()).splitlines()
    selected = sorted({n for lo,hi in ranges for n in range(lo, hi+1) if lines[n-1].strip()})
    return dict(file=digest(path.read_bytes())[:10], lines=[f"{n} {lines[n-1].strip()}" for n in selected])

def check_holdout():
    old = read(EXP / "94-taint-prompt-calibration/v28/full-scores.json")
    packets = read(EXP / "86-full-detector-e2e/inputs.json")
    fids = {d["file"] for k in old for d in packets[k]["documents"]}
    files = read(EXP / "86-full-detector-e2e/manifest.json")["source_hashes"]
    catalog = read(HOLDOUT / "manifest.json")
    assert len(catalog["calibration_projects"]) == 40
    assert not any(re.search(r'ethena|sushi|uniswap',p,re.I) for p in catalog["calibration_projects"])
    assert not ({"ethena","sushi","uniswap"} & read(HOLDOUT/"sources.json").keys())
    code = []
    for sha, rel in files.items():
        if sha[:10] in fids:
            raw = (ROOT / rel).read_bytes()
            assert digest(raw) == sha
            code.append(re.sub(r"\s+", "", uncomment(raw.decode())))
    assert len(code) == len(fids)
    for p,name,line,*_ in REAL.values():
        lines = uncomment(p.read_text()).splitlines()
        assert "function "+name+"(" in lines[line-1]
        start = "\n".join(lines[line-1:])
        level = 0
        for i in range(start.index("{"),len(start)):
            level += (start[i]=="{") - (start[i]=="}")
            if level==0:
                break
        body = re.sub(r"\s+", "", start[start.index("{"):i+1])
        assert all(body not in previous for previous in code),name

def prepare():
    registry = (ROOT/"datasets/manifest.json").read_bytes()
    assert digest(registry) == read(HOLDOUT/"arms.json")["registry_sha256"]
    immutable(HERE/"registry.json.gz",gzip.compress(registry,mtime=0))
    ethena, = [x for x in json.loads(registry)["cases"] if x["case_id"]=="ethena-m1"]
    assert any(x["sha256"]==digest(ETHENA.read_bytes()) for x in ethena["source_files"])
    check_holdout()
    spec = importlib.util.spec_from_file_location("v26",V26/"render.py")
    v26 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(v26)
    base = (V26/"prompt.txt").read_text()
    extra = v26.QUESTIONS["direct-argument"]
    immutable(HERE/"base.txt",base.encode())
    immutable(HERE/"followup.txt",extra.encode())
    settings = read(V26/"manifest.json")
    question = read(HOLDOUT/"tasks.json")["A1"]["question"]
    cases = dict(REAL)
    sources = {p for p,*_ in REAL.values()} | {SOURCES/"Position.sol"}
    for ids, name, good, bad, template, addr, fn, op, slot in PAIRS:
        variants = []
        for key, guard in zip(ids,(good,bad)):
            source = "// SPDX-License-Identifier: CC0-1.0\npragma solidity ^0.8.0;\n" + template.replace("GUARD",guard) + "\n"
            path = SOURCES/(key+".sol")
            immutable(path, source.encode())
            sources.add(path)
            lines = source.splitlines()
            entry, = [n for n,s in enumerate(lines,1) if "function "+fn+"(" in s]
            effect, = [n for n,s in enumerate(lines,1) if "."+op+"(" in s]
            cases[key] = (path,fn,entry,addr,[(1,len(lines))],[(effect,op,slot)])
            variants.append(lines)
        assert len(variants[0])==len(variants[1]) and sum(a!=b for a,b in zip(*variants))==1
    tasks, bodies, jobs = {}, {}, {}
    for k,(p,fn,line,addr,ranges,ops) in cases.items():
        docs = [doc(p,ranges)]
        if k=="R2":
            docs.append(doc(SOURCES/"Position.sol", [(12,22),(30,37)]))
        fid = docs[0]["file"]
        sites = []
        for n,op,slot in ops:
            s = p.read_text().splitlines()[n-1]
            assert ("."+op+"(") in s and re.search(r'\b'+re.escape(addr)+r'\b',s)
            sites.append(dict(line=n,observations=[dict(kind="direct-argument",evidence_lines=[n],
                       operands=[dict(operation=op,explicit_argument_index=slot)])]))
        task = dict(question=question,entry=[fid,line,fn],parameters=[dict(id="p1",file=fid,address=addr,sites=sites,sequence_context=[])],documents=docs)
        tasks[k] = task
        shared = base + "\np1 文件 "+fid+" 行 "+"、".join(f"{n}（实参 {slot}）" for n,op,slot in ops)
        for arm,prompt in [("A",shared),("B",shared+"\n"+extra)]:
            body = json.dumps(request(settings,prompt,task),ensure_ascii=False).encode()
            for repeat in (1,2):
                job = digest(body+bytes([repeat]))[:18]
                jobs[job] = dict(case=k,arm=arm,repeat=repeat,sha256=digest(body))
                bodies[job] = body
    freeze(HERE/"tasks.json",tasks)
    freeze(HERE/"oracle.json",TRUTH)
    pins = {str(p.relative_to(ROOT)):digest(p.read_bytes()) for p in sources | {HERE/x for x in
            ["base.txt","followup.txt","tasks.json","oracle.json","protocol.md","design.py","run.py"]}}
    freeze(HERE/"manifest.json",dict(experiment=96,registry_version=207,registry_sha256=digest(registry),
        source_urls={"RouteProcessor2.sol":"https://eth.blockscout.com/api/v2/smart-contracts/0x044b75f554b886a065b9567891e45c79542d7357",
        "UniswapV3Pool.sol":"https://raw.githubusercontent.com/Uniswap/v3-core/v1.0.0/contracts/UniswapV3Pool.sol",
        "Position.sol":"https://raw.githubusercontent.com/Uniswap/v3-core/v1.0.0/contracts/libraries/Position.sol",
        "historical_positive":"https://www.sushi.com/blog/routeprocessor2-post-mortem"},
        hashes=pins,model=settings["model"],effort=settings["effort"],output_limit=settings["max_output_tokens"],
        selector="Three one-guard synthetic pairs; historical callback, position collection, role-scoped rescue and reward funding. Manual review of direct slots; Taint only.",
        budget=len(jobs),jobs=jobs))
    return tasks,bodies,jobs

def collect(tasks,jobs):
    blinded = {}
    for job,meta in jobs.items():
        rec = read(HERE/"receipts"/(job+".json"))
        assert rec["request_sha256"]==meta["sha256"]
        response = rec.get("response",{})
        parts = [c["text"] for m in response.get("output",[]) for c in m.get("content",[]) if c["type"]=="output_text"]
        rows = json.loads(parts[0])["decisions"] if rec["status"]=="completed" and len(parts)==1 else []
        blinded[job] = dict(case=meta["case"],service=rec["status"],usage=response.get("usage"),**summarize(tasks[meta["case"]],rows))
    freeze(HERE/"blind-answers.json",dict(sorted(blinded.items())))

if __name__=="__main__":
    action = argparse.ArgumentParser()
    action.add_argument("action",choices=["freeze","run","collect"])
    args = action.parse_args()
    tasks,bodies,jobs = prepare()
    print(len(tasks),"entries",len(jobs),"calls",flush=True)
    if args.action=="run":
        def dispatch(job):
            path = HERE/"receipts"/(job+".json")
            if not path.exists():
                send_once(path,bodies[job])
            print(job,read(path)["status"],flush=True)
        with ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(dispatch,sorted(jobs)))
    elif args.action=="collect":
        collect(tasks,jobs)
