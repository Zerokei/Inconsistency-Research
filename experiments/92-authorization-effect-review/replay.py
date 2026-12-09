"""Paired, prompt-only regression replay on the frozen 91 archive."""
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASELINE = HERE.parent / "91-full-entry-parameter-taint"
sys.path.insert(0, str(BASELINE))
from census import digest, freeze, packets, read, send_once, summarize, verified_json
from score import outcome

RECEIPTS = HERE / "receipts"


def packet_requests():
    parent = read(BASELINE / "manifest.json")
    instructions = (HERE / "prompt.txt").read_text()
    context = read(HERE / "modifiers.json") if HERE.name == "v2" else None
    for key, task, original in packets():
        assert digest(original) == parent["requests"][key]
        payload = json.loads(original)
        payload["instructions"] = instructions
        if context is not None and context[key]:
            task = {**task, "modifier_context": context[key]}
            payload["input"] = json.dumps(task, ensure_ascii=False)
        yield key, task, json.dumps(payload, ensure_ascii=False).encode()


def requests():
    rows = read(BASELINE / "scores.json")
    for key, task, body in packet_requests():
        if rows[key]["entry_verdict"] == "confirmed" or rows[key]["gt"]:
            yield key, task, body


def prepare():
    parent = read(BASELINE / "manifest.json")
    hashes = {k: digest(b) for k, _, b in requests()}
    assert len(hashes) == 31
    freeze(HERE / "manifest.json", {
        "experiment": 92, "registry_version": parent["registry_version"],
        "registry_sha256": parent["registry_sha256"], "source_hashes": parent["source_hashes"],
        "parent_sha256": digest((BASELINE / "manifest.json").read_bytes()),
        "selection_source_sha256": digest((BASELINE / "scores.json").read_bytes()),
        "question": "Can the confirmation rule distinguish delegated choice from additional authority?",
        **({"version": 2, "modifiers_sha256": digest((HERE / "modifiers.json").read_bytes())}
           if HERE.name == "v2" else {}),
        "selection": "All 30 previous alerts and all frozen family target entries (9 entries, 8 mechanisms); union 31.",
        "evaluation": "Compare per-entry paired verdicts, four prior alerted controls, 8 GT by root; no relabeling.",
        "model": parent["model"], "effort": parent["effort"], "max_output_tokens": parent["max_output_tokens"],
        "prompt_sha256": digest((HERE / "prompt.txt").read_bytes()),
        "budget": "One tool-free request per entry; no semantic retries.",
        "requests": hashes})


def frozen():
    m = read(HERE / "manifest.json")
    assert digest((BASELINE / "manifest.json").read_bytes()) == m["parent_sha256"]
    verified_json(BASELINE / "scores.json", m["selection_source_sha256"])
    items = list(requests())
    assert {k: digest(b) for k, _, b in items} == m["requests"]
    return items


def run():
    def one(item):
        key, _, body = item
        p = RECEIPTS / (key + ".json")
        if not p.exists():
            send_once(p, body)
        rec = read(p)
        assert rec["request_sha256"] == digest(body)
        return rec["status"]
    with ThreadPoolExecutor(max_workers=10) as pool:
        print(dict(Counter(pool.map(one, frozen()))))


def score(write=False):
    baseline = read(BASELINE / "scores.json")
    rows = {}
    for key, task, body in frozen():
        p = RECEIPTS / (key + ".json")
        rec = read(p)
        assert rec["request_sha256"] == digest(body)
        assert rec["status"] != "started"
        result = summarize(task, outcome(rec).get("decisions", []))
        old = baseline[key]
        rows[key] = {**{f:old[f] for f in ("project","entry","gt","control")}, "before":old["entry_verdict"],
                     **result, "response_status":rec["status"], "usage":rec.get("response",{}).get("usage")}
    if write:
        freeze(HERE / "scores.json", rows)
    else:
        assert rows == read(HERE / "scores.json")
    print(dict(Counter(r["entry_verdict"] for r in rows.values())))


if __name__ == "__main__":
    if "--v2" in sys.argv:
        sys.argv.remove("--v2")
        HERE = HERE / "v2"
        RECEIPTS = HERE / "receipts"
    if sys.argv[1] == "show":
        key = sys.argv[2]
        for entry, _, body in packet_requests():
            if entry == key:
                print(body.decode())
                break
        else:
            raise SystemExit("Unknown entry")
    else:
        {"prepare":prepare, "run":run, "write-scores":lambda:score(True), "verify":score}[sys.argv[1]]()
