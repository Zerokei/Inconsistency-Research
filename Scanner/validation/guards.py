"""Recompile the frozen D1 project inputs and replay only byte-identical tasks."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

PACKAGE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PACKAGE))
from scanner.review import guard_request, import_receipt, load, request_bytes


def read(p):
    raw=p.read_bytes()
    return json.loads(gzip.decompress(raw) if p.suffix==".gz" else raw)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("repository",type=Path);parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--all",action="store_true",help="包括冻结的零候选项目")
    args=parser.parse_args()
    repo=args.repository.resolve();exp=repo/"experiments"
    d=next(exp.glob("138-*"));base=next(exp.glob("135-*"));manifest=read(d/"manifest.json")
    scopes=read(d/manifest["inventory"])["projects"]
    groups={g["project"]:g for g in read(d/"candidates.json.gz")}
    locks=read(d/"lock.json")
    compilers=sorted({*exp.glob("1[67]-*/environment/solcjs/node_modules/solc-*"),*exp.glob("17-*/environment/solcjs-exact/*")})
    with TemporaryDirectory() as temporary:
        temp=Path(temporary);cache=temp/"cache"
        for group in groups.values():
            for item in group["tasks"]:
                key=item["key"]
                raw=request_bytes("taint",guard_request(item["packet"],load("D1.json")))
                assert sha256(raw).hexdigest()==locks["requests"][key]
                receipt=next(p for folder in (d,base) if (p:=folder/"receipts"/(key+"-taint.json")).is_file())
                import_receipt(cache,raw,read(receipt))
        def compare(spec):
            pid=spec["project_id"];expected={t["key"]:t for t in groups[pid]["tasks"]}
            # Use the frozen file identities, including project-relative origins, to regenerate task IDs.
            fs=spec["source_files"]
            paths=[f["path"] for f in fs]
            for f in fs:
                if sha256((repo/f["path"]).read_bytes()).hexdigest()!=f["sha256"]: raise ValueError(f["path"])
            conf={"production":paths,"dependency_only_sections":{f["path"]:[dict(s,sha256=f["sha256"])
                for s in (f.get("target_scope") or {}).get("dependency_only_sections",[])] for f in fs}}
            folder=temp/pid;folder.mkdir()
            cfg=folder/"input.json";cfg.write_text(json.dumps(conf))
            command=[sys.executable,"-m","scanner","scan",str(repo),"--config",str(cfg),"--output",str(folder/"run"),
                     "--scope-id",pid,"--cache",str(cache),"--detectors","D1","--replay-frozen"]
            for module in compilers: command.extend(["--fallback-solc-js",str(module)])
            run=subprocess.run(command,cwd=PACKAGE,capture_output=True,text=True)
            if not (folder/"run/report.json").exists(): raise ValueError(run.stderr)
            r=read(folder/"run/report.json")["detectors"]["D1"]
            actual={x["task"]["task_id"]:x for x in r["items"]}
            shared=set(actual)&set(expected)
            return dict(project=pid,expected=len(expected),found=len(actual),exact=sum(actual[k]["task"]==expected[k]["packet"] for k in shared),
                  missing=sorted(set(expected)-actual.keys()),additional=sorted(actual.keys()-expected.keys()),issues=r["issues"],
                  replayed=[dict(id=k,path=actual[k]["path"],line=actual[k]["line"],status=actual[k]["status"]) for k in sorted(shared)
                            if actual[k]["stages"] and actual[k]["stages"][0].get("source")=="cache"])
        with ThreadPoolExecutor(3) as pool:
            rows=list(pool.map(compare,[s for s in scopes if args.all or groups[s["project_id"]]["tasks"]]))
    summary=dict(projects=len(rows),expected=sum(r["expected"] for r in rows),exact=sum(r["exact"] for r in rows),
                 replayed=sum(len(r["replayed"]) for r in rows),additional=sum(len(r["additional"]) for r in rows))
    args.output.write_text(json.dumps(dict(summary=summary,projects=rows),ensure_ascii=False,indent=2)+"\n")
    print(summary)
    if summary["exact"]!=summary["expected"] or summary["replayed"]!=summary["expected"] or summary["additional"]:
        raise SystemExit(1)

if __name__=="__main__": main()
