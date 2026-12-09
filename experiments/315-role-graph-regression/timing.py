"""Measure the iteration path and a matched source-versus-IR comparison, sequentially."""
import argparse
import json
from pathlib import Path
import platform
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
import time

from inputs import HERE, PARENT, ROOT, read


def timed_cli(script, args):
    start = time.perf_counter()
    subprocess.run(["uv","run","--offline","python",str(script),*args],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    return time.perf_counter()-start


def measure(repeats):
    jobs = ["formal-c4-curves","formal-c4-vader-2021-04-production-v2"]
    wall = {"source":[],"cached":[],"quick":[]}
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        for i in range(repeats):
            for mode in (("source","cached") if i % 2 == 0 else ("cached","source")):
                if mode == "source":
                    dest = folder/str(i)
                    wall[mode].append(timed_cli(PARENT/"detect.py",["--workers","1","--jobs",*jobs,"--output",str(dest)]))
                    for p in dest.glob("*/*-solve.json.gz"):
                        assert read(p) == read(PARENT/"runs"/p.relative_to(dest))
                else:
                    dest = folder/"partial.json"
                    wall[mode].append(timed_cli(HERE/"bench.py",["all","--workers","1","--jobs",*jobs,"--output",str(dest)]))
                    partial = read(dest)
            dest = folder/"quick.json"
            wall["quick"].append(timed_cli(HERE/"bench.py",["quick","--output",str(dest)]))
            quick = read(dest)
        full = timed_cli(HERE/"bench.py",["all","--parity"])
    med = {k:median(v) for k,v in wall.items()}
    return dict(repeats=repeats,platform=platform.machine(),jobs=jobs,matched_workers=1,quick_workers=4,
                timer="wall clock including uv and Python startup",full_cached_cli_seconds=full,
                matched_entries=partial["metrics"]["entries"],matched_checks=partial["metrics"]["checks"],
                quick_entries=quick["metrics"]["entries"],wall_seconds=wall,median_seconds=med,
                matched_speedup=med["source"]/med["cached"])


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repeats",type=int,default=3)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    if args.repeats < 1:
        p.error("--repeats must be positive")
    result=measure(args.repeats)
    args.output.write_text(json.dumps(result,indent=2)+"\n")
    print(result["median_seconds"],"matched speedup",round(result["matched_speedup"],1))
