"""Freeze, run or verify bounded pair-specific Taint requests."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import subprocess
import sys

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "200-taint-orphan-recovery"))
from recovery import submit
from review_taint import classify_attempt, transport
from e2e import SCHEMA

BASE = HERE.parent / "203-guarded-write-pair-volume"
QUEUE = HERE.parent / "205-all-pair-review/queue.json"
CFG = dict(model="gpt-6-luna", effort="high", max_output_tokens=8000)


def materials():
    parent = transport.read(BASE / "manifest.json")
    assert transport.sha(gzip.decompress((BASE / "registry.json.gz").read_bytes())) == parent["registry_sha256"]
    packets = json.loads(subprocess.check_output(["node", HERE / "packets.cjs"]))
    prompt = (HERE / "prompt.txt").read_text()
    bodies = [transport.encode(transport.payload(p, prompt, CFG, SCHEMA)) for p in packets]
    assert len(packets) == len(set(map(transport.sha, bodies))) == 17
    for p in packets:
        assert set(p) == {"entry", "reference", "contract", "observations", "traces", "documents"}
    manifest = dict(experiment=207, question="B 的具体授权谓词能否适用于 A 的效果",
                    selection="205 完整有向队列，203 冻结的全部非零批次，按原顺序 1–17",
                    source_manifest="../203-guarded-write-pair-volume/manifest.json",
                    registry_version=parent["registry_version"], registry_sha256=parent["registry_sha256"],
                    source_manifest_sha256=transport.digest(BASE / "manifest.json"),
                    queue_sha256=transport.digest(QUEUE), **CFG,
                    budget="17 distinct source-only requests, no semantic retries, tools disabled, store=false",
                    scoring="confirmed 为报警；以 A、指定 B 谓词和登记根因三者匹配计对级 TP，另报入口和机制去重、未决和开发集外命中",
                    implementation={n: transport.digest(HERE / n) for n in ("packets.cjs","prompt.txt","review.py")},
                    requests=[transport.sha(body) for body in bodies])
    return packets, bodies, manifest


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=["freeze", "run", "verify"])
    args = cli.parse_args()
    packets, bodies, manifest = materials()
    path = HERE / "manifest.json"
    if args.action == "freeze":
        transport.write_once(path, manifest)
        return
    assert transport.read(path) == manifest
    journal = HERE / "receipts"

    def review(i):
        body = bodies[i]
        digest = transport.sha(body)
        if args.action == "run":
            with httpx.Client(timeout=httpx.Timeout(360, connect=20), follow_redirects=False) as client:
                attempt = submit(body, journal, client, transport.api_key)
        else:
            record = transport.read(journal / (digest + "-taint.json"))
            assert record["request_sha256"] == digest
            attempt = record["attempts"][-1]
        result = classify_attempt(attempt, packets[i])
        print(i+1, result["status"], result.get("verdict",""), flush=True)
        return dict(pair=i+1, request=digest, **result)

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(review, range(len(packets))))
    if any(r["status"] != "completed" for r in rows):
        raise SystemExit("Incomplete reviews: original receipts retained.")
    output = HERE / "results.json"
    if args.action == "run" and not output.exists():
        transport.write_once(output, rows)
    assert transport.read(output) == rows


if __name__ == "__main__":
    main()
