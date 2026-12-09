"""Submit only the frozen ten anonymous packets and archive each answer before continuing."""
import fcntl
import hashlib
import json
import os
import time
from pathlib import Path

import httpx
from dotenv import dotenv_values

HERE = Path(__file__).resolve().parent
ENDPOINT = "https://openrouter.ai/api/alpha/decisions"


def main():
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    packets = json.loads((HERE / "requests.json").read_bytes())
    assert manifest["endpoint"] == ENDPOINT and len(packets) == len(manifest["items"]) == 10
    secret = "OPENROUTER_DECISION_MODEL_API_KEY"
    key = os.getenv(secret) or dotenv_values(HERE.parents[1] / ".env", interpolate=False).get(secret)
    if not key:
        raise SystemExit("No OpenRouter Decisions credential")
    dest = HERE / "responses"
    dest.mkdir(exist_ok=True)
    with (dest / ".lock").open("a") as lock, httpx.Client(timeout=60, follow_redirects=False) as client:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for i, meta in enumerate(manifest["items"], 1):
            item = meta["item"]
            packet = packets[item]
            raw = (json.dumps(packet, ensure_ascii=False, indent=2) + "\n").encode()
            assert hashlib.sha256(raw).hexdigest() == meta["request_sha256"]
            assert packet["model"] == "perplexity/pplx-decider-v1.3:free"
            receipt = dest / (item + ".json")
            if receipt.exists():
                continue
            start = time.monotonic()
            try:
                response = client.post(ENDPOINT, content=raw, headers={"Content-Type":"application/json", "Authorization": "Bearer " + key})
            except httpx.ConnectError as exc:
                raise SystemExit(f"Connection failed before response: {type(exc).__name__}: {exc}") from None
            data = response.json()
            if response.status_code != 200:
                print("API error", response.status_code, str(data.get("error", {}).get("message",""))[:240])
                raise SystemExit(1)
            record = {"item":item, "request_sha256":meta["request_sha256"], "elapsed_seconds":round(time.monotonic()-start,3), "response":data}
            with receipt.open("x") as stream:
                json.dump(record, stream, ensure_ascii=False, indent=2)
            print(i, item, response.status_code, flush=True)


if __name__ == "__main__":
    main()
