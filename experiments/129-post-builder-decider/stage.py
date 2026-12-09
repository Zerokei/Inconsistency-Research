"""Route neutral TaskBuilder packets using an exact-request Decisions receipt."""
import argparse
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time

import httpx
from dotenv import dotenv_values

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "118-source-authorization-screening"
spec = importlib.util.spec_from_file_location("source_decisions_118", PREVIOUS / "decider.py")
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)
CFG = api.read(HERE / "manifest.json")
QUESTIONS = api.read(PREVIOUS / "decider-questions.json")
VERSION = CFG["response_version"]
assert CFG["endpoint"] == api.ENDPOINT and CFG["model"] == api.MODEL
assert api.digest((PREVIOUS / "decider-questions.json").read_bytes()) == api.read(PREVIOUS / "manifest.json")["artifacts_sha256"]["decider-questions.json"]


def receipt_for(task_id, request_hash, receipts):
    filename = task_id + ".json"
    local = receipts / filename
    frozen = PREVIOUS / "decider-receipts" / filename
    for file, origin in [(local, "current"), (frozen, "118")]:
        if not file.is_file():
            continue
        try:
            raw = file.read_bytes()
            if origin == "118":
                pinned = api.read(PREVIOUS / "manifest.json")["artifacts_sha256"]
                if api.digest(raw) != pinned.get("decider-receipts/" + filename):
                    continue
            row = json.loads(raw)
            if row["request_sha256"] != request_hash or row["task_id"] != task_id:
                if origin == "118":
                    continue
                return {"status": "receipt_mismatch"}, origin
            if row["status"] != "answered":
                if origin == "118":
                    continue
            else:
                api.validated_answer(row["response"], VERSION)
            return row, origin
        except (ValueError, TypeError, KeyError, OSError, AttributeError):
            if origin == "current":
                return {"status":"invalid_receipt"}, origin
    return {"status": "not_attempted"}, None


def inspect_packet(packet, receipts):
    task = packet["id"]
    if not re.fullmatch(r"xcc116-[0-9a-f]{24}", task):
        raise ValueError("Invalid task ID")
    raw = api.encoded(api.request(packet, QUESTIONS))
    rh = api.digest(raw)
    result, origin = receipt_for(task, rh, receipts)
    coverage = packet["coverage"]
    complete = coverage.get("incomplete") is False and coverage.get("truncated") is False
    row = {"task_id":task, "request_sha256":rh, "source":origin, "status":result["status"],
           "packet_complete":complete, "route":"taint"}
    if result["status"] == "answered":
        answer = api.validated_answer(result["response"], VERSION)
        row["choice"] = answer["choice"]
        row["usage"] = result["response"]["usage"]
        if complete and answer["choice"] in {"compliant","out_of_scope"}:
            row["route"] = "defer"
    elif "http_status" in result:
        row["http_status"] = result["http_status"]
    return raw, row


def submit(client, key, raw, row, receipts):
    path = receipts / (row["task_id"]+".json")
    info = {"task_id":row["task_id"],"request_sha256":row["request_sha256"]}
    # The surrounding lock serializes writers. An interrupted POST cannot be
    # replayed as though it never reached the provider.
    for attempt in range(CFG["budget"]["max_rate_limit_retries"] + 1):
        api.record(path, dict(info, status="dispatch_started"))
        try:
            response = client.post(api.ENDPOINT, content=raw,
                headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            api.record(path,dict(info,status="connect_failure",error=type(exc).__name__))
            return "connect_failure"
        except httpx.TransportError as exc:
            api.record(path,dict(info,status="uncertain_transport",error=type(exc).__name__))
            return "uncertain_transport"
        if response.status_code != 200:
            headers = {k:response.headers[k] for k in ("retry-after","x-ratelimit-remaining","x-ratelimit-reset") if k in response.headers}
            item = dict(info,status="service_failure",http_status=response.status_code,headers=headers)
            api.record(path,item)
            with (receipts/"service-events.jsonl").open("a") as stream:
                stream.write(json.dumps(dict(item,time=int(time.time())))+"\n")
            if response.status_code==429 and attempt<CFG["budget"]["max_rate_limit_retries"]:
                reset=headers.get("x-ratelimit-reset","")
                try:
                    pause = float(headers.get("retry-after","15"))
                    if reset.isdigit() and headers.get("x-ratelimit-remaining")=="0":
                        epoch = float(reset) / (1000 if len(reset)>10 else 1)
                        pause = max(pause, epoch-time.time())
                except ValueError:
                    pause=15
                if pause<=60:
                    time.sleep(max(1,pause))
                    continue
            return "service_failure"
        try:
            body=response.json()
            api.validated_answer(body,VERSION)
        except (ValueError,TypeError,KeyError,AttributeError):
            api.record(path,dict(info,status="invalid_answer"))
            return "invalid_answer"
        api.record(path,dict(info,status="answered",response=body))
        return "answered"


def decide(packets, receipts, live=False):
    def inspect_all():
        return [inspect_packet(p,receipts)[1] for p in packets]
    if not live:
        return inspect_all()
    key=os.getenv(api.KEY_NAME) or dotenv_values(HERE.parents[1]/".env",interpolate=False).get(api.KEY_NAME)
    if not key:
        print("Missing Decisions credential; remaining packets stay queued.",file=sys.stderr)
        return inspect_all()
    receipts.mkdir(parents=True,exist_ok=True)
    with (receipts/".lock").open("a") as lock, httpx.Client(timeout=60,follow_redirects=False) as client:
        fcntl.flock(lock,fcntl.LOCK_EX)
        for p in sorted(packets,key=lambda p:p["id"]):
            raw,row=inspect_packet(p,receipts)
            if row["status"]=="answered":
                continue
            if row["status"] not in {"not_attempted","connect_failure"} and not (
                    row["status"]=="service_failure" and row.get("http_status")==429):
                continue
            status=submit(client,key,raw,row,receipts)
            print(status, row["task_id"],file=sys.stderr,flush=True)
            if status!="answered":
                break
    return inspect_all()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packets",nargs="?",type=Path,help="Packet directory; omit to accept a JSON array from stdin")
    parser.add_argument("--receipts",type=Path)
    parser.add_argument("--live",action="store_true")
    parser.add_argument("--frozen",action="store_true",help="Validate all 87 packet and request hashes before dispatch")
    args=parser.parse_args()
    if args.live and args.receipts is None:
        args.receipts=Path(tempfile.mkdtemp(prefix="post-builder-decider-"))
        print(f"Recording live receipts in {args.receipts}",file=sys.stderr)
    args.receipts=args.receipts or HERE/"receipts"
    if args.live and args.receipts.resolve()==(HERE/"receipts").resolve():
        parser.error("Use a new receipt directory for live calls; the experiment snapshot is frozen")
    if args.packets:
        files=sorted(args.packets.glob("*.json"))
        raws=[f.read_bytes() for f in files]
        packets=[json.loads(b) for b in raws]
        if any(f.stem!=p["id"] for f,p in zip(files,packets)):
            raise ValueError("File names differ from packet identities")
    else:
        packets=json.load(sys.stdin)
    if len({p["id"] for p in packets})!=len(packets):
        raise ValueError("Duplicate task ID")
    if args.frozen:
        if not args.packets:
            parser.error("--frozen requires a packet directory")
        observed=[{"task_id":p["id"],"packet_sha256":api.digest(b),
                   "request_sha256":api.digest(api.encoded(api.request(p,QUESTIONS)))} for p,b in zip(packets,raws)]
        if observed!=api.read(HERE/"cohort.json"):
            raise ValueError("Changed frozen packet or request")
    print(json.dumps(decide(packets,args.receipts,args.live),ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
