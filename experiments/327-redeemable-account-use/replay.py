"""Run the normal Scanner CLI on all 324 regression and 325 target profiles."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
EX=HERE.parent
sys.path.insert(0,str(EX/"325-direct-root-baseline"))
from scan_missing import PREV, profiles, unpack, execute
from run_scope import scan

def run(folder):
    existing=unpack(PREV/"runs.json.gz")
    def original(name):
        scan("deployment-20bc06646f3298d6" if name=="with-observer" else name,folder/name,name=="with-observer")
    supplement=[(p,folder/f"{job}--{i}") for (job,i),p in profiles().items() if i!=1 or job not in existing]
    with ThreadPoolExecutor(max_workers=4) as jobs:
        list(jobs.map(original,sorted(existing)))
        list(jobs.map(lambda row:execute(*row),supplement))

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("output",type=Path)
    folder=ap.parse_args().output
    folder.mkdir(parents=True,exist_ok=False)
    run(folder)
