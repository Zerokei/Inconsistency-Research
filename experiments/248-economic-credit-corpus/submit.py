"""Submit exactly the frozen differential, at most one physical request per hash."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import os

import httpx
from dotenv import load_dotenv
from compare import HERE, ROOT, frozen, read, sha


def dispatch(expected):
    path = HERE/"comparison.json"
    assert sha(path.read_bytes()) == expected
    details = read(path)
    queue = details["queue"]
    eligible = {r["new"]["request"] for r in details["entries"] if r["comparison"] in
                {"added","changed","restored"} and r.get("new",{}).get("request") and "identical_receipt" not in r}
    assert set(queue) == eligible
    wires = []
    for h,p in queue.items():
        assert p == f"requests/{h}.json.gz"
        wire = gzip.decompress((HERE/p).read_bytes())
        frozen.taint_budget.check_request(wire,h)
        wires.append((h,wire))
    load_dotenv(ROOT/".env")
    frozen.recovery.MAX_ATTEMPTS = 1
    def send(job):
        h,wire = job
        with httpx.Client(timeout=httpx.Timeout(420,connect=20),follow_redirects=False) as client:
            turn = frozen.submit(wire,HERE/"receipts",client,lambda:os.getenv("OPENAI_API_KEY"))
        print(h[:12],turn["state"],turn.get("http_status"),flush=True)
        return turn["state"] == "received"
    with ThreadPoolExecutor(max_workers=4) as pool:
        complete = list(pool.map(send,wires))
    return all(complete)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("comparison_sha256")
    raise SystemExit(int(not dispatch(parser.parse_args().comparison_sha256)))
