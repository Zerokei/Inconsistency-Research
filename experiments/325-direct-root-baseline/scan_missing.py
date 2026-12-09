"""Compile only profiles missing from the unchanged Scanner 324 archive."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
EX = HERE.parent
ROOT = EX.parent
PREV = EX / "324-scanner-authorization-graph"
BUILD = EX / "313-role-graph-project-solve"
sys.path[:0] = [str(PREV), str(ROOT/"Scanner")]
from scanner.review import import_receipt

def read(path):
    return json.loads(path.read_bytes())

def unpack(path):
    return json.loads(gzip.decompress(path.read_bytes()))

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def targets():
    return {k:v for k,v in read(BUILD/"evaluation/roots.json").items() if v["fit"]=="direct"}

def execute(profile, output):
    compiler = ROOT/profile["compiler"]["path"]
    assert sha(compiler.read_bytes())==profile["compiler"]["sha256"]
    with TemporaryDirectory() as tmp:
        work=Path(tmp)
        root=work/"src"
        settings=profile["settings"].copy()
        config=dict(production=[],dependencies=[],remappings=settings.pop("remappings",[]),
                    compiler_settings=settings,dependency_only_sections=profile["sections"])
        for u in profile["sources"]:
            h=u["sha256"]
            raw=(ROOT/u["source_path"]).read_bytes() if u.get("source_path") else gzip.decompress(
                (EX/"303-scanner-037-full-rescan/sources"/h[:2]/(h+".gz")).read_bytes())
            assert sha(raw)==h
            dest=root/u["path"]
            assert dest.resolve().is_relative_to(root.resolve())
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(raw)
            config["production" if u["role"]=="production" else "dependencies"].append(u["path"])
        build=work/"config.json"
        build.write_text(json.dumps(config))
        package=compiler.parent
        if not (package/"index.js").exists():
            package=work/"compiler.cjs"
            wrapper=ROOT/"Scanner/node_modules/solc/wrapper"
            package.write_text("module.exports=require("+json.dumps(str(wrapper))+")(require("+json.dumps(str(compiler))+"));")
        panel=EX/"317-credit-decider-panel"
        for key,body in read(panel/"requests.json").items():
            raw=(json.dumps(body,ensure_ascii=False,indent=2)+"\n").encode()
            import_receipt(work/"cache",raw,read(panel/"receipts"/(key+".json")))
        proc=subprocess.run([sys.executable,"-m","scanner","scan",str(root),"--config",str(build),
                             "--solc-js",str(package),"--detectors","C1,C2,E1,E2,E3","--cache",str(work/"cache"),
                             "--output",str(output.resolve())],cwd=ROOT/"Scanner")
        if proc.returncode not in (0,2) or not (output/"authorization-graphs.json").exists():
            raise RuntimeError(f"scan failed for {output}")

def profiles():
    builds=unpack(BUILD/"inputs.json.gz")
    return {(job,i):p for job in sorted({j for v in targets().values() for j in v["scenarios"]})
            for i,p in enumerate(builds[job]["profiles"],1)}

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("output",type=Path)
    args=ap.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    prior=unpack(PREV/"runs.json.gz")
    missing=[(p,args.output/f"{job}--{i}") for (job,i),p in profiles().items() if i!=1 or job not in prior]
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda row:execute(*row),missing))
