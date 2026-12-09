"""Run or verify only the 32 fixed experiment-134 Taint requests."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "116-cross-contract-source-authorization"))
import taint


def inputs():
    cfg = json.loads((HERE / "manifest.json").read_bytes())
    for name, digest in cfg["reference_sha256"].items():
        if taint.transport.sha((HERE / name).read_bytes()) != digest:
            raise ValueError(f"Changed frozen input: {name}")
    packets = json.loads(gzip.decompress((HERE / "packets.json.gz").read_bytes()))
    jobs = [(p, taint.make_request(p)) for p in packets]
    observed = {p["id"]: taint.transport.sha(body) for p, body in jobs}
    if len(jobs) != 32 or observed != cfg["requests"]:
        raise ValueError("Changed request identities or payloads")
    return jobs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["run", "verify"])
    parser.add_argument("--first", action="store_true")
    args = parser.parse_args()
    jobs = inputs()
    live = args.action == "run"
    if args.first:
        jobs = jobs[:1]

    def review(job):
        task, body = job
        try:
            res = taint.decide(task, body, HERE, live)
            status = res["status"]
        except FileNotFoundError:
            if live:
                raise
            status = "not_attempted"
        print(task["id"], status, flush=True)
        return status

    def run():
        with ThreadPoolExecutor(max_workers=4) as pool:
            counts = Counter(pool.map(review, jobs))
        print(json.dumps(counts, sort_keys=True))
        return counts["completed"] == len(jobs)

    if live:
        (HERE / "receipts").mkdir(exist_ok=True)
        # Serialize concurrent runs while preserving each exact-once receipt.
        with (HERE / "receipts" / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            ok = run()
    else:
        ok = run()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
