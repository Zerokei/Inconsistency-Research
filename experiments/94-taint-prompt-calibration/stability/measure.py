import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from trial import requests, read, digest, freeze, send_once, summarize, outcome

CASES = ("0102b2e5e5cd03888699","80907581bfb71de9a142","2eddbfddc48bdc0aaa74","f6aba21d7a464517fc16")


def measure(mode):
    jobs = []
    for version in ("v3","v6"):
        d = HERE.parent / version
        known = read(d / "manifest.json")["requests"]
        for key, task, body in requests():
            if key not in CASES:
                continue
            payload = json.loads(body)
            payload["instructions"] = (d/"prompt.txt").read_text()
            wire = json.dumps(payload,ensure_ascii=False).encode()
            assert digest(wire) == known[key]
            for repeat in range(3):
                target = d/"receipts"/(key+".json") if repeat == 0 else HERE/"receipts"/f"{version}-{key}-{repeat}.json"
                jobs.append((f"{version}-{key}-{repeat}", repeat, target, task, wire))
    assert len(jobs) == 24
    manifest = {"registry_version":204, "origin":"../v3/manifest.json and ../v6/manifest.json",
                "protocol_sha256":digest((HERE/"PROTOCOL.md").read_bytes()),
                "requests":{name:digest(wire) for name,_,_,_,wire in jobs}, "new_requests":16}
    if mode == "prepare":
        freeze(HERE/"manifest.json", manifest)
        return
    assert read(HERE/"manifest.json") == manifest

    def one(job):
        name, repeat, target, task, wire = job
        if mode == "run" and repeat and not target.exists():
            send_once(target, wire)
        rec = read(target)
        assert rec["request_sha256"] == digest(wire) and rec["status"] != "started"
        result = summarize(task,outcome(rec).get("decisions", []))
        return name, {**result,"service":rec["status"],"usage":rec.get("response",{}).get("usage"),
                      "receipt_sha256":digest(target.read_bytes())}
    with ThreadPoolExecutor(max_workers=8) as pool:
        result = dict(pool.map(one,jobs))
    if mode == "run":
        freeze(HERE/"scores.json", result)
    else:
        assert read(HERE/"scores.json") == result
    for name, row in result.items():
        print(name, [p["verdict"] for p in row["parameters"].values()])


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=("prepare","run","verify"))
    measure(parser.parse_args().mode)
