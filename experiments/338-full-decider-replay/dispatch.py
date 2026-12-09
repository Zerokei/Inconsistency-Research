"""Complete the frozen missing requests. Only their original single-statement question goes to Decisions."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Event, Lock
import argparse
import fcntl
import json
import os

import httpx
from dotenv import dotenv_values
from pack import HERE, ROOT, body_for, read, write, digest, canonical, request_bytes
from scanner import review
from scanner.authorization.decider import CreditDecider, QUESTION


def cached_choice(key, target):
    result = CreditDecider(HERE/"cache",False,False).choose(target)
    assert result["request_sha256"] == key
    return result["choice"]


def run(workers, limit):
    lock = read(HERE/"manifest.json")
    assert digest((HERE/"requests.json").read_bytes()) == lock["request_file_sha256"]
    packets = read(HERE/"requests.json")
    endpoint, keyname = review.ENDPOINTS["decider"]
    assert (lock["endpoint"], lock["model"], lock["response_model"]) == (endpoint, review.DEC_MODEL, review.DEC_VERSION)
    assert endpoint == "https://openrouter.ai/api/alpha/decisions"
    assert len(packets) == lock["budget_unique_missing"] == 656
    assert digest(canonical(QUESTION)) == lock["prompt_sha256"]
    for key,target in packets.items():
        assert digest(request_bytes("decider",body_for(target))) == key
    credential = os.getenv(keyname) or dotenv_values(ROOT/".env",interpolate=False).get(keyname)
    if not credential:
        raise RuntimeError("Decisions credential missing")
    missing = [(key,t) for key,t in packets.items() if cached_choice(key,t) is None]
    completed = len(packets)-len(missing)
    mutex, stop = Lock(), Event()
    def record(event):
        with mutex, (HERE/"attempts.jsonl").open("a") as f:
            print(json.dumps(event,ensure_ascii=False),file=f)

    def send(item):
        key, target = item
        raw = request_bytes("decider",body_for(target))
        for attempt in range(4):
            if stop.is_set():
                return False
            try:
                response = client.post(endpoint, content=raw)
            except httpx.TransportError as err:
                record(dict(key=key,state="transport_error", error=type(err).__name__,detail=str(err)[:180]))
                stop.set()
                return False
            if response.status_code != 200:
                status = response.status_code
                retry = response.headers.get("retry-after","")
                record(dict(key=key,state="http_error",status=status,retry_after=retry))
                if status in (408,429,500,502,503,504) and attempt<3:
                    delay = int(retry) if retry.isdigit() else 2**(attempt+1)
                    if delay < 120:
                        if stop.wait(max(1,delay)):
                            return False
                        continue
                stop.set()
                return False
            try:
                doc=response.json()
                review.import_receipt(HERE/"cache",raw,dict(request_sha256=key,response=doc))
                answer=cached_choice(key,target)
            except (ValueError,TypeError,KeyError):
                answer=None
            record(dict(key=key,state="received" if answer else "invalid_receipt",choice=answer))
            if answer is None:
                stop.set()
                return False
            return True

    with httpx.Client(timeout=80, follow_redirects=False, headers={
            "Authorization":"Bearer "+credential,"Content-Type":"application/json"}) as client:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures=[pool.submit(send,row) for row in missing[:limit]]
            for f in as_completed(futures):
                if f.result():
                    completed+=1
                    if completed%20==0 or limit==1:
                        print("received",completed,"/ 656",flush=True)
                        write(HERE/"checkpoint.json",dict(stage="deciding",expected=656,completed=completed))
    stage = "receipts_complete" if completed==656 else "dispatch_interrupted" if stop.is_set() else "deciding"
    write(HERE/"checkpoint.json",dict(stage=stage,expected=656,completed=completed))
    print(stage,completed,flush=True)
    if stop.is_set():
        raise SystemExit(2)


if __name__ == "__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--workers",type=int,default=5)
    ap.add_argument("--limit",type=int,default=656)
    args=ap.parse_args()
    with (HERE/"requests.json").open("rb") as gate:
        fcntl.flock(gate,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run(args.workers,args.limit)
