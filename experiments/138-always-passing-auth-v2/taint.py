"""Freeze v2 requests and reuse only byte-identical v1 provider receipts."""
import argparse
import gzip
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "135-always-passing-auth"
sys.path.insert(0, str(OLD))
from importlib.util import module_from_spec, spec_from_file_location

spec = spec_from_file_location("frozen_guard_review", OLD / "taint.py")
v1 = module_from_spec(spec)
spec.loader.exec_module(v1)
transport = v1.transport


def jobs():
    cfg = transport.read(HERE / "manifest.json")
    original_jobs, original_lock = v1.jobs()
    if original_lock != transport.read(OLD / "lock.json"):
        raise ValueError("v1 request pins changed")
    old_answers = {r["task"]: r for r in transport.read(OLD / "taint-results.json")}
    prompt = (HERE / cfg["prompt"]).read_text()
    tasks = {}
    reused = {}
    reports = json.loads(gzip.decompress((HERE / "candidates.json.gz").read_bytes()))
    for project in reports:
        for row in project["tasks"]:
            packet = row["packet"]
            key = row["key"]
            body = transport.encode(transport.payload(packet, prompt, cfg, v1.SCHEMA))
            if key != packet["task_id"] or key in tasks or b"datasets/test_cases/" in body:
                raise ValueError("Invalid task identity or payload")
            tasks[key] = body, {s["id"] for s in packet["source"]}
            if key in original_jobs and original_jobs[key][0] == body:
                transport.HERE = OLD
                result = v1.review((key, tasks[key]), True)
                if result != old_answers[key]:
                    raise ValueError("Cached response mismatch")
                reused[key] = result
    pins = ["manifest.json", "proof.cjs", "detector.cjs", "build.cjs", "taint.py", "candidates.json.gz",
            "../137-smt-encoding-gaps/classify.cjs", "../135-always-passing-auth/prompt.txt"]
    lock = {"files": {p: transport.digest(HERE / p) for p in pins},
            "requests": {k: transport.sha(b) for k, (b, _) in tasks.items()},
            "reused": list(reused)}
    return tasks, reused, lock


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=["freeze", "run", "verify"])
    args = ap.parse_args()
    tasks, reused, lock = jobs()
    lockfile = HERE / "lock.json"
    if args.action == "freeze" and not lockfile.exists():
        transport.write_once(lockfile, lock)
    if transport.read(lockfile) != lock:
        raise ValueError("Frozen v2 requests or implementation changed")
    fresh = [(k, v) for k, v in tasks.items() if k not in reused]
    print(f"{len(tasks)} candidates, {len(reused)} exact receipts reused, {len(fresh)} new requests", flush=True)
    if args.action == "freeze":
        return
    transport.HERE = HERE
    offline = args.action == "verify"
    if not offline and fresh:
        (HERE / "receipts").mkdir(exist_ok=True)
    # Serial first request avoids a batch of errors for an unavailable provider.
    new_results = [v1.review(fresh[0], offline)] if fresh else []
    if new_results and not offline and new_results[0]["status"] in ("dns_failure", "http_error", "unknown", "started"):
        raise SystemExit("Provider check: " + new_results[0]["status"])
    with ThreadPoolExecutor(max_workers=6) as pool:
        new_results.extend(pool.map(lambda item: v1.review(item, offline), fresh[1:]))
    answers = {**reused, **{r["task"]: r for r in new_results}}
    rows = [answers[k] for k in tasks]
    output = HERE / "taint-results.json"
    if offline or output.exists():
        if transport.read(output) != rows:
            raise ValueError("Taint replay differs")
    else:
        transport.write_once(output, rows)
    print(dict(Counter(r.get("answer", {}).get("verdict", r["status"]) for r in rows)))


if __name__ == "__main__":
    main()
