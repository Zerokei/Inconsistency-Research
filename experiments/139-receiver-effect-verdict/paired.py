"""Prepare, dispatch or replay the frozen prompt-only comparison."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "136-receiver-taint-evaluation"
sys.path.insert(0, str(HERE.parent / "116-cross-contract-source-authorization"))
import taint

api = taint.transport


def requests():
    baseline = api.read(BASE / "manifest.json")
    packets = json.loads(gzip.decompress((BASE / "packets.json.gz").read_bytes()))
    old_prompt = (HERE.parents[1] / "misc/planning/cross-contract-public-substep-v2.prompt.txt").read_text()
    new_prompt = (HERE / "prompt.txt").read_text()
    jobs = []
    for task in packets:
        original = taint.make_request(task)
        if api.sha(original) != baseline["requests"][task["id"]]:
            raise ValueError(f"Baseline request changed: {task['id']}")
        payload = json.loads(original)
        if not payload["instructions"].startswith(old_prompt):
            raise ValueError("Baseline instructions changed")
        suffix = payload["instructions"][len(old_prompt):]
        payload["instructions"] = new_prompt + suffix
        jobs.append((task, api.encode(payload)))
    return jobs


def inputs():
    cfg = api.read(HERE / "manifest.json")
    for name, digest in cfg["reference_sha256"].items():
        if api.sha((HERE / name).read_bytes()) != digest:
            raise ValueError(f"Changed reference: {name}")
    jobs = requests()
    if len(jobs) != 32 or {p["id"]: api.sha(body) for p, body in jobs} != cfg["requests"]:
        raise ValueError("Request identities differ from frozen manifest")
    return jobs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "verify"))
    parser.add_argument("--first", action="store_true")
    args = parser.parse_args()
    jobs = inputs()
    live = args.action == "run"
    if args.first:
        jobs = jobs[:1]

    def review(job):
        task, body = job
        res = taint.decide(task, body, HERE, live)
        print(task["id"], res["status"], flush=True)
        return res["status"]

    if live:
        receipts = HERE / "receipts"
        receipts.mkdir(exist_ok=True)
        with (receipts / ".lock").open("a") as lock, ThreadPoolExecutor(max_workers=4) as pool:
            fcntl.flock(lock, fcntl.LOCK_EX)
            counts = Counter(pool.map(review, jobs))
    else:
        counts = Counter(map(review, jobs))
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()
