"""Offline engineering comparison against the source-bound frozen experiments.

Run with uv from Scanner. The repository is an explicit verifier input. Scanner never
imports this module. A missing compiler or file stays in the denominator.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HOME_DIR=Path(__file__).resolve().parents[1]


def read(path):
    raw=path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix==".gz" else raw)


def inventory(repo):
    exp=repo/"experiments"
    def data(pattern): return read(next(exp.glob(pattern)))
    units={x["sha"]:x for x in data("183-*/units.json")}
    paths={h:u["path"] for h,u in units.items()}
    files=data("208-*/r247/manifest.json")["cases"]
    for c in files:
        for f in c["source_files"]: paths.setdefault(f["sha256"],f["path"])
    sha_by_path={p:h for h,p in paths.items()}
    sha_by_path.update({f["path"]:f["sha256"] for c in files for f in c["source_files"]})
    expected=defaultdict(lambda:defaultdict(set))
    def add(key,h,line,name):
        if h: expected[h][key].add((int(line),name))
    for r in data("208-*/r247/inventory.json").values():
        for x in r["occurrences"]: add("A1",sha_by_path.get(x["path"]),x["line"],r["name"])
    for r in data("206-*/inventory.json"): add("B3",r["source"],r["entryLine"],r["entry"])
    legacy={"role":"B2","forward":"C1","identity":"C2"}
    for r in data("86-*/inventory.json").values():
        if r["family"] in legacy: add(legacy[r["family"]],r["source"],r["line"],r["name"])
    for p in data("138-*/candidates.json.gz"):
        for t in p["tasks"]:
            x=t["origin"];add("D1",sha_by_path.get(x["path"]),x["start"],x["declaration"])
    for s in data("220-*/manifest.json")["samples"]:
        paths.setdefault(s["sha256"],s["source"])
    for x in data("234-economic*/inventory.json"):
        if x["family"]=="debit" and x["task"]:
            for r in data("220-*/manifest.json")["samples"]:
                if (r["sha256"],r["signature"])==(x["sha256"],x["entry"]):
                    # Use the actual entry position from the archived model packet.
                    task=data("234-economic*/inputs.json")[x["task"]]
                    add("E1",r["sha256"],task["observations"]["entry"][1],x["entry"])
                    break
    for key,pattern in [("E2","251-*/comparison.json"),("E3","248-*/comparison.json")]:
        for r in data(pattern)["entries"]:
            if r.get("new"): add(key,r.get("declaring_source") or r["source"],r["line"],r["entry"])
    return expected,paths,units


def compilers(repo):
    paths={}
    for p in sorted((repo/"experiments").glob("1[67]-*/environment/solcjs/node_modules/solc-*")):
        if p.is_dir() and (p/"package.json").is_file():
            v=read(p/"package.json").get("version","").split("-")[0]
            paths[v]=p
    return paths


def check(job):
    h,selected,path,unit,modules,repo=job
    source=repo/path if path else None
    result={"source_sha256":h,"source":path,"detectors":{}}
    if not source or not source.is_file() or hashlib.sha256(source.read_bytes()).hexdigest()!=h:
        result["error"]="missing exact source";return result
    if not unit or unit["version"] not in modules:
        result["error"]="missing pinned compiler";return result
    with TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        # Some historical selectors enumerate all concrete hosts, others use the frozen
        # production-host list. Run both scopes separately to avoid changing either.
        sets=[[k for k in selected if k not in ("B3","E1","E2","E3")],
              [k for k in selected if k in ("B3","E1","E2","E3")]]
        for i,ids in enumerate(sets):
            if not ids: continue
            sections=(unit.get("target_scope") or {}).get("dependency_only_sections",[])
            conf={"dependency_only_sections":{source.name:[dict(s,sha256=h) for s in sections]}}
            if i: conf["contracts"]={source.name:unit["production"]}
            cfg=tmp/f"{i}.json";cfg.write_text(json.dumps(conf))
            out=tmp/f"run{i}"
            run=subprocess.run([sys.executable,"-m","scanner","scan",str(source),"--config",str(cfg),
                "--detectors",",".join(ids),"--output",str(out),"--static-only","--solc-js",str(modules[unit["version"]])],
                capture_output=True,cwd=HOME_DIR)
            if not (out/"report.json").is_file():
                result["error"]=run.stderr.decode()[-300:];continue
            report=read(out/"report.json")
            for k in ids:
                d=report["detectors"][k]
                found={(r["line"],r["entry"]) for r in d["items"] if r.get("disposition")!="unresolved_smt"}
                want=selected[k]
                result["detectors"][k]=dict(expected=len(want),matched=len(want&found),missing=sorted(want-found),
                    additional=sorted(found-want),issues=d["issues"],compile_errors=[x["errors"][0].splitlines()[0] for x in report["diagnostics"]])
    return result


def main():
    p=argparse.ArgumentParser()
    p.add_argument("research_repository",type=Path);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--workers",type=int,default=2);p.add_argument("--limit",type=int)
    args=p.parse_args()
    repo=args.research_repository.resolve()
    inputs,paths,units=inventory(repo);modules=compilers(repo)
    jobs=[(h,entries,paths.get(h),units.get(h),modules,repo) for h,entries in sorted(inputs.items())]
    if args.limit: jobs=jobs[:args.limit]
    args.output.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(args.workers) as pool:
        for i,r in enumerate(pool.map(check,jobs),1):
            (args.output/(r["source_sha256"]+".json")).write_text(json.dumps(r,ensure_ascii=False,indent=2)+"\n")
            if i%10==0: print(i,"/",len(jobs),flush=True)
    summary={}
    for key in sorted({k for _,sel,*_ in jobs for k in sel}):
        n=Counter()
        for h,sel,*_ in jobs:
            if key not in sel: continue
            v=read(args.output/(h+".json")).get("detectors",{}).get(key,{})
            n["expected"]+=len(sel[key]);n["matched"]+=v.get("matched",0)
            n["incomplete_sources"]+=int(not v or bool(v.get("issues") or v.get("compile_errors")))
        summary[key]=dict(n)
    (args.output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary))

if __name__=="__main__": main()
