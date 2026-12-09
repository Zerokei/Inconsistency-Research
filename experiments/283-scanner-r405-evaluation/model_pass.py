"""Apply the unmodified Scanner review pipeline to current, offline model tasks."""
import argparse
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from hashlib import sha256
import json
from pathlib import Path
import re
import threading

from run import CACHE, HERE, ROOT, RUNS, SCANNER, read, write
import sys
sys.path.insert(0, str(SCANNER))
from scanner import review as engine
from scanner.routing_review import request_bytes
from scanner.source import canonical, digest

ORIGINAL_ASK = engine.ask


def index_history():
    # Only paths with an actual receipt schema are considered; candidate hits are
    # rechecked against the entire newly built request before a response can be used.
    found = {}
    paths = __import__("subprocess").check_output(["rg", "--files", "experiments"], cwd=ROOT, text=True)
    for name in paths.splitlines():
        path = Path(name)
        if path.suffix != ".json" or path.parts[1].startswith("283-"):
            continue
        if not set(path.parts) & {"receipts","journals","decider","responses","taint","routing"}:
            continue
        with (ROOT/path).open("rb") as f:
            head = f.read(6000)
        match = re.search(rb'"request_sha256"\s*:\s*"([a-f0-9]{64})"',head)
        if match and re.search(rb'"(?:response|attempts)"\s*:',head):
            found.setdefault(match[1].decode(),[]).append(name)
    write(HERE/"historical-receipts.json",found)
    print("Indexed",len(found),"request hashes",flush=True)


def tasks(cohort=None, reverse=False):
    seen = set()
    for path in sorted(RUNS.glob((cohort or "*") + "/*/*/report.json"), reverse=reverse):
        if path.parent.name.startswith("."):
            continue
        for key, detector in read(path)["detectors"].items():
            for item in detector["items"]:
                if item["status"] != "missing_receipt" or not item["review_task_id"]:
                    continue
                identity = (key,item["review_task_id"])
                if identity not in seen:
                    seen.add(identity)
                    yield key, item


def apply(args):
    hist = read(HERE/"historical-receipts.json")
    stages = set(args.stage or ("taint","decider"))
    retry_files = {"initial":"authorized-retry.json","remaining":"authorized-retry-remaining.json"}
    retry = read(HERE/retry_files[args.retry_group])["requests"] if args.authorized_retry else None
    send = ORIGINAL_ASK
    if args.curl:
        from transport import submit
        send = submit
    lock = threading.Lock()
    locks = {}
    counts = Counter()
    admitted = set()
    blocked = {}
    logdir = HERE / "model-passes" / args.label
    logdir.mkdir(parents=True,exist_ok=False)

    def ask(stage, body, cache, live):
        raw = request_bytes(stage,body)
        wire = sha256(raw).hexdigest()
        with lock:
            guard = locks.setdefault(wire,threading.Lock())
        with guard:
            response, trail = ORIGINAL_ASK(stage,body,cache,False)
            if response is None:
                for origin in hist.get(wire,[]):
                    try:
                        engine.import_receipt(cache,raw,read(ROOT/origin))
                        response,trail = ORIGINAL_ASK(stage,body,cache,False)
                        trail["archive"] = origin
                        break
                    except (ValueError,KeyError,TypeError):
                        continue
            if response is None:
                if retry is not None and wire not in retry:
                    return None, trail
                if retry is None and (cache/digest(canonical(body))/(wire+".pending")).is_file():
                    return None, dict(trail,status="awaiting_receipt")
                with lock:
                    permitted = (args.live and stage in stages and stage not in blocked
                                 and wire not in admitted and (not args.limit or len(admitted)<args.limit))
                    if permitted:
                        admitted.add(wire)
                if not permitted:
                    return response, trail
                if retry is not None:
                    pin = retry[wire]
                    assert (pin["stage"],pin["cache_key"]) == (stage,digest(canonical(body)))
                    sent = HERE/"authorized-retry-attempts"/wire
                    sent.parent.mkdir(parents=True,exist_ok=True)
                    try:
                        sent.touch(exist_ok=False)
                    except FileExistsError:
                        return None, trail
                    response,trail = send(stage,body,HERE/"retry-receipts",True)
                    if response is not None:
                        engine.import_receipt(cache,raw,{"request_sha256":wire,"response":response})
                    trail["authorized_retry_of"] = pin["original_trace"]
                else:
                    response,trail = send(stage,body,cache,True)
                if trail.get("http_status") in (401,402,403,404,429) or trail.get("status") in ("not_sent","missing_credentials") or (not args.curl and trail.get("status")=="transport_unknown"):
                    with lock:
                        blocked[stage] = trail
            if response is not None or wire in admitted:
                write(logdir/(wire+".json"),trail)
                with lock:
                    counts[(stage,trail.get("source",trail.get("status")))] += 1
            return response,trail

    engine.ask = ask
    def process(entry):
        key,item = entry
        if args.limit:
            with lock:
                if len(admitted)>=args.limit:
                    return
        engine.review(key,item,CACHE,args.live)
    # Stream tasks: avoid retaining every report and evidence packet in memory.
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        items = iter(tasks(args.cohort,args.reverse))
        pending = set()
        exhausted = False
        while pending or not exhausted:
            with lock:
                paused = (args.limit and len(admitted)>=args.limit) or stages <= blocked.keys()
            while not exhausted and not paused and len(pending)<args.workers*2:
                item = next(items,None)
                if item is None:
                    exhausted = True
                else:
                    pending.add(pool.submit(process,item))
            if not pending:
                break
            done, pending = wait(pending,return_when=FIRST_COMPLETED)
            for future in done:
                future.result()
    summary = {"live_requests_attempted":len(admitted),"stage_outcomes":{f"{a}/{b}":n for (a,b),n in counts.items()},"blocked":blocked}
    write(logdir/"summary.json",summary)
    print(json.dumps(summary),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("index")
    s=sub.add_parser("apply")
    s.add_argument("--live",action="store_true")
    s.add_argument("--stage",choices=["taint","decider"],action="append")
    s.add_argument("--cohort",choices=["test_cases","pending_review"])
    s.add_argument("--reverse",action="store_true")
    s.add_argument("--authorized-retry",action="store_true")
    s.add_argument("--retry-group",choices=["initial","remaining"],default="initial")
    s.add_argument("--curl",action="store_true",help="Keep Scanner request bytes; record upload status per attempt")
    s.add_argument("--limit",type=int)
    s.add_argument("--workers",type=int,default=8)
    s.add_argument("--label",required=True)
    a=p.parse_args()
    index_history() if a.cmd=="index" else apply(a)
