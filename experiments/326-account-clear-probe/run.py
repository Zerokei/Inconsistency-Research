"""Compile the source scenario and structural controls; enumerate additional candidate sites in frozen IR."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

HERE=Path(__file__).resolve().parent
EX=HERE.parent
ROOT=EX.parent
sys.path[:0]=[str(ROOT/"Scanner"),str(EX/"324-scanner-authorization-graph")]
from run_scope import materialize
from scanner.source import read_project
from scanner.authorization.accounts import Projection
from scanner.authorization.rule import classify
from probe import observations


def read(path):
    return json.loads(path.read_bytes())


def compile_project(source,config,compiler):
    _,files,settings,_=read_project(str(source),str(config) if config else None,None)
    proc=subprocess.run(["node",str(HERE/"frontend.cjs")],input=json.dumps(dict(files=files,settings=settings,compiler=str(compiler))),
                        text=True,capture_output=True,check=True)
    return json.loads(proc.stdout)


def evaluate(ir,entry,state):
    model=Projection(ir,entry,state)
    for effect,graph in observations(model):
        g=graph.export()
        yield dict(entry=entry["signature"],host=entry["host"],at=effect["at"],roles=graph.operands,
                   bases=graph.provenance,graph=g,**classify(g))


def run():
    with TemporaryDirectory() as tmp:
        work=Path(tmp)
        src,compiler=materialize("deployment-cc67fa8645d21fcd",work,work/"cache")
        projects={"source":compile_project(src,work/"config.json",compiler),
                  "controls":compile_project(HERE/"Control.sol",None,ROOT/"Scanner/node_modules/solc")}
    results={}
    for key,group in projects.items():
        assert all("ir" in r for r in group["rows"])
        results[key]=[d for r in group["rows"] for d in evaluate(r["ir"],r["entry"],group["state"])]
    # Inspect every unique archived IR. Retain a cheap necessary condition before reconstructing models.
    candidates={}
    with zipfile.ZipFile(EX/"315-role-graph-regression/ir.zip") as z:
        for h in z.namelist():
            raw=z.read(h)
            assert sha256(raw).hexdigest()==h
            ir=json.loads(raw)
            effects=[e for e in ir["effects"] if e["k"]!="event"]
            if len(effects)==2 and effects[0].get("op") in ("set","delete") and effects[1].get("op")=="subtract":
                candidates[h]=ir
        results["archived_ir"]=len(z.namelist())
    hits=[]
    for p in sorted((EX/"313-role-graph-project-solve/runs").glob("*/*-graph.json.gz")):
        for group in json.loads(gzip.decompress(p.read_bytes()))["groups"]:
            for row in group["entries"]:
                h=row.get("ir")
                if h not in candidates:continue
                for d in evaluate(candidates[h],row,group["state"]):
                    hits.append(dict(job=p.parent.name,profile=p.name.split("-")[0],ir=h,**d))
    results["archived_matches"]=hits
    return results


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--freeze",action="store_true")
    a=p.parse_args()
    result=run()
    if a.freeze:
        (HERE/"results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    else:
        assert result==read(HERE/"results.json")
        for f,h in read(HERE/"manifest.json")["sha256"].items():
            assert sha256((ROOT/f).read_bytes()).hexdigest()==h,f
    for key in ("source","controls","archived_matches"):
        print(key,[(d["host"],d["entry"],d["at"][1],d["risk"]) for d in result[key]])
