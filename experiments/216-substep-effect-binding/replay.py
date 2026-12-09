"""Paired prompt replay on the frozen experiment 211 requests."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import sys

import httpx

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "211-substep-decider-e2e"
sys.path.insert(0, str(BASE))
from taint import body, props, submit, transport
from prepare import encoded, freeze, read, route, sha


def replay(stage, live):
    manifest = read(HERE / "manifest.json")
    for name, digest in manifest["baseline_files"].items():
        assert sha((BASE / name).read_bytes()) == digest
    prompt = (HERE / "prompt.txt").read_bytes()
    assert sha(prompt) == manifest["prompt_sha256"]
    config = read(BASE / "manifest.json")
    packets = json.loads(gzip.decompress((BASE / "inputs.json.gz").read_bytes()))
    _, passed = route()
    assert packets.keys() == passed.keys() == config["tasks"].keys()
    pilot = manifest["pilot"]
    keys = pilot if stage == "pilot" else sorted(packets)
    if stage == "full":
        pilot_results = read(HERE / "pilot.json")
        assert set(pilot_results) == set(pilot)
        for key in pilot:
            assert pilot_results[key]["status"] == "completed"
            assert not pilot_results[key]["unbound_citations"]

    def review(key):
        packet = packets[key]
        request = body(packet, prompt.decode(), config, config["tasks"][key]["max_output_tokens"])
        digest = sha(request)
        journal = HERE / "receipts"
        path = journal / (digest + "-taint.json")
        if live and (stage == "pilot" or key not in pilot):
            with httpx.Client(timeout=httpx.Timeout(360, connect=20), follow_redirects=False) as client:
                submit(request, journal, client, transport.api_key)
        receipt = read(path)
        assert receipt["request_sha256"] == digest
        attempt = receipt["attempts"][-1]
        row = dict(request_sha256=digest, receipt_sha256=sha(path.read_bytes()), status=attempt["state"])
        if row["status"] == "received":
            response = json.loads(attempt["raw_response"])
            assert response["model"] == config["model"] and response["reasoning"]["effort"] == config["effort"]
            row["status"] = response["status"]
            if row["status"] == "completed":
                answer = transport.unpack(response)
                assert set(answer) == set(props) and answer["verdict"] in props["verdict"]["enum"]
                available = {int(line.split(" ", 1)[0]) for doc in packet["documents"] for line in doc["lines"]}
                row.update(answer=answer, unbound_citations=sorted(set(answer["source_lines"]) - available))
        if stage == "full" and key in pilot:
            assert row == pilot_results[key]
        print(key, row["status"], row.get("answer", {}).get("verdict", ""), flush=True)
        return key, row

    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = dict(pool.map(review, keys))
    path = HERE / (stage + ".json")
    if live:
        freeze(path, encoded(rows))
    else:
        assert read(path) == rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("pilot", "full"))
    cli.add_argument("--live", action="store_true")
    args = cli.parse_args()
    replay(args.stage, args.live)
