"""Run the byte-identical experiment 90 requests on its entire frozen cohort."""
import sys
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from shutil import copyfile

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / "90-entry-parameter-taint"
BASE = HERE.parent / "86-full-detector-e2e"
sys.path.insert(0, str(PREV))
from builder import digest, freeze, verified_json
from entry_review import request, send_once, summarize

PILOT = "80907581bfb71de9a142"
RECEIPTS = HERE / "receipts"


def read(path):
    return json.loads(path.read_bytes())


def packets():
    m = read(PREV / "manifest.json")
    groups = verified_json(PREV / "groups.json", m["groups_sha256"])
    originals = verified_json(BASE / "inputs.json", m["packets_sha256"])
    prompt = (PREV / "prompt.txt").read_bytes()
    assert digest(prompt) == m["prompt_sha256"]
    for k, group in groups.items():
        src = originals[k]
        task = {"question": src["question"], "entry": src["observations"]["entry"],
                "parameters": group, "documents": src["documents"]}
        yield k, task, json.dumps(request(m, prompt.decode(), task), ensure_ascii=False).encode()


def prepare():
    rows = {k: digest(body) for k, _, body in packets()}
    parent = read(PREV / "manifest.json")
    assert len(rows) == parent["entries"] == 126
    pilot = PREV / "receipts" / (PILOT + ".json")
    assert read(pilot)["request_sha256"] == rows[PILOT] and read(pilot)["status"] == "completed"
    RECEIPTS.mkdir(exist_ok=True)
    dest = RECEIPTS / pilot.name
    if not dest.exists():
        copyfile(pilot, dest)
    assert dest.read_bytes() == pilot.read_bytes()
    freeze(HERE / "manifest.json", {**parent, "experiment": 91,
           "selection": "All 126 frozen identity entries, 138 addresses; reuse verified 056.",
           "question": "Full paired entry precision and mechanism recall for the parameter review",
           "model_protocol": "../90-entry-parameter-taint/manifest.json",
           "parent_sha256": digest((PREV / "manifest.json").read_bytes()),
           "budget": "125 new requests, no semantic retries; same model, prompt and output cap as 90",
           "evaluation": "86 frozen 8 mechanisms / 9 entries, strict root match; 82 frozen controls separately",
           "reference_sha256": digest((BASE / "reference.json").read_bytes()),
           "control_sha256": digest((HERE.parent / "82-external-identity-taint/evaluation.json").read_bytes()),
           "reused": PILOT, "requests": rows})


def run():
    manifest = read(HERE / "manifest.json")
    bodies = {k: b for k, _, b in packets()}
    assert {k: digest(b) for k, b in bodies.items()} == manifest["requests"]
    def one(k):
        dest = RECEIPTS / (k + ".json")
        if not dest.exists():
            send_once(dest, bodies[k])
        r = read(dest)
        assert r["request_sha256"] == manifest["requests"][k]
        return r["status"]
    counts = Counter()
    with ThreadPoolExecutor(max_workers=16) as pool:
        futures = [pool.submit(one,k) for k in bodies]
        for future in as_completed(futures):
            counts[future.result()] += 1
            if sum(counts.values()) % 10 == 0:
                print(dict(counts), flush=True)
    print(dict(counts), flush=True)


if __name__ == "__main__":
    {"prepare": prepare, "run": run}[sys.argv[1]]()
