"""Refresh current reports with received responses using the released, offline CLI."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
from pathlib import Path
import subprocess
import sys
import tempfile

from run import HERE, RUNS, EXPORTS, CACHE, SCANNER, read


def refresh(path, partial):
    if path.parent.name.startswith("."):
        return
    report = read(path)
    needs = [row["stages"][-1] for det in report["detectors"].values() for row in det["items"]
             if row["status"]=="missing_receipt"]
    if not needs:
        return
    matches = [(CACHE/n["cache_key"]/(n["request_sha256"]+".json")).is_file() for n in needs]
    if not any(matches) or not partial and not all(matches):
        return
    relative = path.parent.relative_to(RUNS)
    project = EXPORTS / relative
    with tempfile.TemporaryDirectory(prefix=".replay-", dir=path.parent.parent) as scratch:
        dest = Path(scratch)
        args = [sys.executable, "-m", "scanner", "scan", str(project/"project"),
                "--config", str(project/"scope.json"), "--solc-js", str(project/"solc.cjs"),
                "--cache", str(CACHE), "--output", str(dest)]
        if (project/"fixture.json").is_file():
            args += ["--audit-fixture",str(project/"fixture.json")]
        result = subprocess.run(args,cwd=SCANNER,capture_output=True,text=True)
        if not (dest/"report.json").exists():
            raise ValueError(f"Offline replay failed: {relative} {result.stderr[-200:]}")
        revised = read(dest/"report.json")
        if (report["run_config_sha256"],report["implementation_sha256"],report["sources"]) != (
                revised["run_config_sha256"],revised["implementation_sha256"],revised["sources"]):
            raise ValueError(f"Offline replay changed input: {relative}")
        previous = HERE/"first-pass"/relative/"report.json.gz"
        if not previous.exists():
            previous.parent.mkdir(parents=True,exist_ok=True)
            previous.write_bytes(gzip.compress(path.read_bytes(),compresslevel=4,mtime=0))
        for name in ("report.md","report.json"):
            (dest/name).replace(path.parent/name)
        print(relative, revised["counts"]["confirmed_tasks"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workers",type=int,default=3)
    p.add_argument("--partial",action="store_true")
    a=p.parse_args()
    paths = list(RUNS.glob("*/*/*/report.json"))
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        list(pool.map(lambda path:refresh(path,a.partial),paths))
