"""Paired replay on the frozen 215 census. Intermediate compiler material stays local."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import importlib.util
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
ROOT = EXP.parent
CACHE = Path(os.getenv("E3_CACHE", "/private/tmp/e3-scan248"))
spec = importlib.util.spec_from_file_location("original_census", EXP/"215-entitlement-credit/prepare.py")
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
SELECTORS = {"old": EXP/"215-entitlement-credit/detector.cjs", "new": EXP/"247-economic-credit-targets/detector.cjs"}


def run_unit(job):
    i, unit = job
    d = CACHE / str(i)
    d.mkdir(parents=True,exist_ok=True)
    for side,path in SELECTORS.items():
        dest = d / (side+".json.gz")
        if dest.exists():
            continue
        command = ["node"]
        if side == "new":
            command.extend(["--require", str(HERE/"capture.cjs")])
        command.append(str(path))
        error = None
        for contexts in (True,False):
            proc = subprocess.run(command, cwd=ROOT, input=json.dumps(dict(units=[unit],contexts=contexts)).encode(),
                                  capture_output=True,env={**os.environ,"E3_CAPTURE":str(d)})
            if not proc.returncode:
                result, = json.loads(proc.stdout)
                result["context_error"] = error
                temp = dest.with_suffix(".tmp")
                temp.write_bytes(gzip.compress(json.dumps(result).encode(),mtime=0))
                temp.replace(dest)
                break
            error = proc.stderr.decode()[:2500]
        else:
            raise RuntimeError((i,side,error))
    return i


def inventory():
    cfg = json.loads((HERE/"manifest.json").read_bytes())
    for name,digest in cfg["pins"].items():
        assert prior.sha((ROOT/name).read_bytes()) == digest, name
    assert prior.sha((ROOT/cfg["catalog"]).read_bytes()) == cfg["catalog_sha256"]
    units,cases = prior.inventory()
    recorded = json.loads((ROOT/cfg["catalog"]).read_bytes())
    assert len(units) == len(recorded) == 162
    for u,r in zip(units,recorded,strict=True):
        assert all(u[k] == r[k] for k in ("sha","production","path","aliases","target_scope","project"))
    return units,cases


if __name__ == "__main__":
    units,_ = inventory()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i in pool.map(run_unit,enumerate(units)):
            if (i+1)%20 == 0 or i+1 == len(units):
                print(i+1,flush=True)
