"""Submit the pinned OpenRouter packets serially; never retry an uncertain model turn."""
import fcntl
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import httpx
from dotenv import dotenv_values

HERE = Path(__file__).resolve().parent
ENDPOINT = "https://openrouter.ai/api/alpha/decisions"
MODEL = "perplexity/pplx-decider-v1.3:free"


def record(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def main():
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    frozen = (HERE / "requests.json").read_bytes()
    assert hashlib.sha256(frozen).hexdigest() == manifest["requests_sha256"]
    packets = json.loads(frozen)
    assert len(packets) == manifest["budget"]["unique_requests"] == 380
    assert manifest["model"] == MODEL and manifest["endpoint"] == ENDPOINT
    keyname = "OPENROUTER_DECISION_MODEL_API_KEY"
    key = os.getenv(keyname) or dotenv_values(HERE.parents[1] / ".env", interpolate=False).get(keyname)
    if not key:
        sys.exit("Missing OpenRouter credential")
    dest = HERE / "responses"
    dest.mkdir(exist_ok=True)
    with (dest / ".lock").open("a") as lock, httpx.Client(timeout=60, follow_redirects=False) as client:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for i, (item, packet) in enumerate(sorted(packets.items()), 1):
            file = dest / (item + ".json")
            if file.exists():
                continue
            raw = (json.dumps(packet, ensure_ascii=False, indent=2) + "\n").encode()
            assert hashlib.sha256(raw).hexdigest() == item and packet["model"] == MODEL
            assert set(packet) == {"model", "state", "questions"}
            refusals = 0
            while True:
                start = time.monotonic()
                record(file, {"request_sha256":item, "status":"dispatch_started"})
                try:
                    r = client.post(ENDPOINT, content=raw, headers={"Authorization":"Bearer "+key, "Content-Type":"application/json"})
                except httpx.ConnectError as exc:
                    file.unlink()
                    sys.exit(f"Connection failed before response: {exc}")
                except httpx.TransportError as exc:
                    record(file, {"request_sha256":item,"status":"unknown","error":type(exc).__name__})
                    break
                if r.status_code in (401,402,403,429):
                    file.unlink()
                    info = {k:v for k,v in r.headers.items() if k in ('retry-after','x-ratelimit-remaining','x-ratelimit-reset','x-ratelimit-limit')}
                    print("Service returned",r.status_code,info,r.text[:350],flush=True)
                    with (dest / "service-errors.jsonl").open("a") as log:
                        log.write(json.dumps({"item":item,"status":r.status_code,"headers":info,"body":r.text[:600],"time":time.time()})+"\n")
                    refusals += 1
                    if r.status_code != 429 or refusals >= 3:
                        sys.exit("Dispatch stopped at service limit")
                    time.sleep(min(60,max(10,int(float(info.get('retry-after', 35))))))
                    continue
                try:
                    data=r.json()
                except ValueError:
                    data={"non_json_response":r.text[:500]}
                record(file, {"request_sha256":item,"status":r.status_code,"elapsed_seconds":round(time.monotonic()-start,3),"response":data})
                if r.status_code!=200:
                    sys.exit(f"HTTP {r.status_code}. Inspect archived response")
                break
            if i%25==0 or i==len(packets):
                print(f"{i}/{len(packets)}",flush=True)


if __name__ == "__main__":
    main()
