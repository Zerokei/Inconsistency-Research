"""Separate completion arm for new 10k truncations, following experiment 142."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import sys

from experiment import HERE, api, decide, inputs

DIRECTORY = HERE / "completion"


def plan():
    rows = []
    prior_hashes = {}
    for task, body in inputs():
        digest = api.sha(body)
        path = HERE / "receipts" / (digest + "-taint.json")
        raw = path.read_bytes()
        receipt = json.loads(raw)
        if receipt["status"] == "started" or receipt["request_sha256"] != digest:
            raise ValueError("Paired run has not finished")
        prior_hashes[path.name] = api.sha(raw)
        detail = receipt.get("response", {}).get("incomplete_details") or {}
        payload = json.loads(body)
        if (receipt["status"] == "incomplete" and detail.get("reason") == "max_output_tokens"
                and payload["max_output_tokens"] == 10_000):
            payload["max_output_tokens"] = 20_000
            rows.append((task, api.encode(payload), DIRECTORY))
        else:
            rows.append((task, body, HERE))
    return rows, prior_hashes


def cfg_for(rows, hashes):
    return dict(question="仅将配对主实验中发生输出截断的 10k 请求补至 20k，观察补全答复后的整队列表现。",
                selection="按首次服务端截断原因选样；所有已作出的决定均复用。每项最多补一次。",
                model="gpt-6-luna", effort="high", max_output_tokens=20_000,
                paired_receipts=hashes,
                requests={p["id"]: api.sha(b) for p,b,d in rows if d == DIRECTORY})


def jobs():
    rows, hashes = plan()
    if cfg_for(rows, hashes) != api.read(DIRECTORY/"manifest.json"):
        raise ValueError("Completion scope changed")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "verify"))
    action = parser.parse_args().action
    if action == "freeze":
        rows, hashes = plan()
        DIRECTORY.mkdir(exist_ok=True)
        api.write_once(DIRECTORY/"manifest.json", cfg_for(rows, hashes))
        return
    selected = [(p,b) for p,b,d in jobs() if d == DIRECTORY]
    live = action == "run"

    def review(job):
        packet, body = job
        status = decide(packet, body, DIRECTORY, live)["status"]
        print(packet["id"], status, flush=True)
        return status

    if live:
        receipts = DIRECTORY / "receipts"
        receipts.mkdir(exist_ok=True)
        with (receipts/".lock").open("a") as lock, ThreadPoolExecutor(max_workers=4) as pool:
            fcntl.flock(lock, fcntl.LOCK_EX)
            statuses = list(pool.map(review, selected))
    else:
        statuses = list(map(review, selected))
    return int(any(s != "completed" for s in statuses))


if __name__ == "__main__":
    sys.exit(main())
