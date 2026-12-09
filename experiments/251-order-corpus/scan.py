"""Replay the two frozen IR adapters over the paired production census."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import importlib.util
import json
import os
import subprocess

HERE = Path(__file__).resolve().parent
EXP, ROOT = HERE.parent, HERE.parents[1]
CACHE = Path(os.environ.get("E2_CACHE", "/private/tmp/e2-scan251"))
read = lambda p: json.loads(p.read_bytes())
sha = lambda b: hashlib.sha256(b).hexdigest()
encode = lambda v: (json.dumps(v, ensure_ascii=False, indent=2) + "\n").encode()
cfg = read(HERE/"manifest.json")


def inventory():
    for p,digest in read(HERE/"source-pins.json").items():
        assert sha((ROOT/p).read_bytes())==digest, p
    script = EXP/"248-economic-credit-corpus/scan.py"
    spec = importlib.util.spec_from_file_location("prior_census", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    units,cases = module.inventory()
    raw = (ROOT/cfg["catalog"]).read_bytes()
    assert sha(raw) == cfg["catalog_sha256"]
    return json.loads(raw),cases


def run(job):
    i,u = job
    d = CACHE/str(i)
    d.mkdir(parents=True,exist_ok=True)
    if (d/"entries.json").exists():
        return
    prior = read(EXP/"223-order-ir-shared-taint/order-cohort.json")
    supplements = [r for r in prior if r["sha256"] == u["sha"] and r["host"] not in u["production"]]
    subprocess.run(["node","--require",EXP/"248-economic-credit-corpus/capture.cjs",HERE/"scan.cjs"],
                   cwd=ROOT,input=encode(dict(unit=u,dir=str(d),supplements=supplements)),
                   env={**os.environ,"E3_CAPTURE":str(d),"NODE_NO_WARNINGS":"1"},check=True)


if __name__ == "__main__":
    units,_ = inventory()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i,_ in enumerate(pool.map(run,enumerate(units)),1):
            if i%20==0 or i==len(units): print(i,flush=True)
