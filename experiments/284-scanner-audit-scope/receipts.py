"""Resolve Scanner's ordinary model stages for this fixed historical benchmark."""
import argparse
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from pathlib import Path
import sys
from threading import Lock
from experiment import CACHE, HERE, OLD, ROOT, read, write
from scanner import review as engine
from scanner.routing_review import request_bytes
from scanner.source import canonical, digest
sys.path.append(str(OLD))
from transport import submit


def active_reports():
    # Consume only successfully frozen and scanned audit jobs present in the current index.
    from experiment import jobs
    for group, job in jobs():
        base = HERE/"runs"/group/job["id"]
        folders = [p for p in sorted(base.glob("*")) if (p/"initial/report.json").exists()]
        if folders:
            from experiment import freeze
            current,_ = freeze(group,job)
            folders=[p for p in folders if p==current]
        for folder in folders:
            yield group,job,folder


def tasks(only_groups=None):
    seen=set()
    for group,_,folder in active_reports():
        if only_groups and group not in only_groups: continue
        current=folder/"final/report.json"
        report=read(current if current.exists() else folder/"initial/report.json")
        for detector,stage in report["detectors"].items():
            for item in stage["items"]:
                key = (detector,item.get("review_task_id"))
                if item["status"]=="missing_receipt" and key not in seen:
                    seen.add(key)
                    yield detector,item


def resolve(args):
    if args.live:
        from dotenv import load_dotenv
        load_dotenv(ROOT/".env")
    label=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    archive=read(OLD/"historical-receipts.json")
    original=engine.ask
    register=Lock()
    locks={}
    pending=set()
    attempted=set()
    stop=set()
    counts=Counter()
    def ask(stage,body,cache,live):
        raw=request_bytes(stage,body)
        wire=digest(raw)
        with register:
            guard=locks.setdefault(wire,Lock())
        with guard:
            value,trail=original(stage,body,cache,False)
            if value is None:
                for origin in archive.get(wire,[]):
                    try:
                        engine.import_receipt(cache,raw,read(ROOT/origin))
                        value,trail=original(stage,body,cache,False)
                        if value is not None: break
                    except (ValueError,KeyError,TypeError): pass
            if value is not None: return value,trail
            with register:
                pending.add((stage,wire))
                if not live or stage in stop or wire in attempted or (args.limit and len(attempted)>=args.limit):
                    return None,trail
                attempted.add(wire)
            identity=digest(canonical(body))
            if (cache/identity/(wire+".pending")).is_file():
                trail["status"]="awaiting_receipt"
            else:
                value,trail=submit(stage,body,cache,True)
            write(HERE/"passes"/label/(wire+".json"), trail)
            with register:
                counts[stage+"/"+trail.get("source",trail.get("status","unknown"))]+=1
                if trail.get("http_status") in {401,402,403,404,429} or trail.get("status") in {"not_sent","missing_credentials"}:
                    stop.add(stage)
            return value,trail

    engine.ask=ask
    try:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            iterator=iter(tasks(args.group))
            busy=set()
            done=False
            while busy or not done:
                while not done and len(busy)<2*args.workers:
                    pair=next(iterator,None)
                    if pair is None: done=True
                    else: busy.add(pool.submit(engine.review,*pair,CACHE,args.live))
                if busy:
                    settled,busy=wait(busy,return_when=FIRST_COMPLETED)
                    for future in settled: future.result()
    finally: engine.ask=original
    summary={"attempted":len(attempted),"outcomes":dict(counts),"missing_at_lookup":dict(Counter(a for a,_ in pending)),
             "blocked_stages":sorted(stop),"mode":"live" if args.live else "offline"}
    write(HERE/"passes"/label/"summary.json",summary)
    print(summary,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live",action="store_true")
    p.add_argument("--limit",type=int)
    p.add_argument("--workers",type=int,default=4)
    p.add_argument("--group",choices=("deployments","formal-c4","pending-c4"),action="append")
    resolve(p.parse_args())
