"""Run the 20k treatment only for receipts truncated in experiment 139."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "139-receiver-effect-verdict"
sys.path.insert(0, str(PREVIOUS))
import paired

api = paired.api


def jobs():
    prior = api.read(PREVIOUS / "manifest.json")
    result = []
    for task, old_body in paired.inputs():
        digest = api.sha(old_body)
        filename = digest + "-taint.json"
        data = (PREVIOUS / "receipts" / filename).read_bytes()
        if api.sha(data) != prior["receipt_sha256"][filename]:
            raise ValueError(f"Changed original receipt: {filename}")
        receipt = json.loads(data)
        assert receipt["request_sha256"] == digest
        if receipt["status"] == "completed":
            result.append((task, old_body, PREVIOUS))
            continue
        if (receipt["status"] != "incomplete" or
                receipt["response"]["incomplete_details"]["reason"] != "max_output_tokens"):
            raise ValueError(f"Unexpected baseline status for {task['id']}")
        payload = json.loads(old_body)
        assert payload["max_output_tokens"] == 10_000
        payload["max_output_tokens"] = 20_000
        result.append((task, api.encode(payload), HERE))
    assert len(result) == 32 and sum(source == HERE for _, _, source in result) == 10
    return result


def inputs():
    config = api.read(HERE / "manifest.json")
    for file, digest in config["reference_sha256"].items():
        assert api.sha((HERE / file).read_bytes()) == digest, file
    rows = jobs()
    assert {p["id"]: api.sha(b) for p, b, source in rows if source == HERE} == config["rerun_requests"]
    assert {p["id"]: api.sha(b) for p, b, source in rows if source == PREVIOUS} == config["reused_requests"]
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "verify"))
    parser.add_argument("--first", action="store_true")
    args = parser.parse_args()
    live = args.action == "run"
    selected = [(task, body) for task, body, source in inputs() if source == HERE]
    if args.first:
        selected = selected[:1]

    def review(job):
        task, body = job
        status = paired.taint.decide(task, body, HERE, live)["status"]
        print(task["id"], status, flush=True)
        return status

    if live:
        (HERE / "receipts").mkdir(exist_ok=True)
        with (HERE / "receipts/.lock").open("a") as lock, ThreadPoolExecutor(max_workers=4) as pool:
            fcntl.flock(lock, fcntl.LOCK_EX)
            counts = Counter(pool.map(review, selected))
    else:
        counts = Counter(map(review, selected))
    print(json.dumps(counts, sort_keys=True))
