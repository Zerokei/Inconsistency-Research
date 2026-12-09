"""Recompile and scan the union of the pinned positive, source-semantic and control panels."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

from run_scope import EX,ROOT,scan
sys.path.insert(0,str(ROOT/"Scanner"))


def jobs():
    get=lambda name:json.loads((EX/name).read_text())
    cases=get("311-production-role-graphs/manifest.json")["development_cases"]
    return sorted({x["job"] for x in cases.values()}|{"signed-control"}
                  |{x["key"][0] for x in get("315-role-graph-regression/positive-reference.json")["evidence"].values()}
                  |{x["job"] for x in get("315-role-graph-regression/legal-sources.json")}
                  |{x["job"] for x in get("317-credit-decider-panel/sites.json")}
                  |set(get("320-credit-bound-payee-regression/manifest.json")["project_configurations"]))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("output",type=Path)
    ap.add_argument("--workers",type=int,default=3)
    args=ap.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    def run(job):
        scan(job,args.output/job)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(run,jobs()))
    scan("deployment-20bc06646f3298d6",args.output/"with-observer",True)
