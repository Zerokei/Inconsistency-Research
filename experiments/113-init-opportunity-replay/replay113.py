"""Paired evaluation on the 118 fixed offline audit packets from experiment 112."""
import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
sys.path.insert(0, str(EXP / "103-init-full-replay"))
import replay as transport

BASE = EXP / "110-init-review-principles"
PACKETS = HERE / "packets.json"
MODEL = dict(model="gpt-6-luna", effort="high", max_output_tokens=10000)


def mask(value):
    if isinstance(value, list):
        return [mask(item) for item in value]
    if isinstance(value, dict):
        return {key: mask(item) for key, item in value.items()}
    if isinstance(value, str):
        return re.sub(r"datasets/test_cases/[^/\s]+/buggy/", "source/", value)
    return value


def frozen():
    parent = transport.read(EXP / "112-init-opportunity-review/manifest.json")
    assert transport.digest(PACKETS) == parent["review_inputs_sha256"]
    reviews = transport.read(PACKETS)
    jobs = {}
    for review in reviews:
        packet = mask(review["input"])
        body = transport.payload(packet, review["instructions"], MODEL, review["schema"])
        assert "datasets/test_cases/" not in body["input"]
        jobs[packet["opportunity_id"]] = transport.encode(body)
    assert len(jobs) == len(reviews) == 118
    reference = BASE / "finding-rescore-r231.json"
    pins = [reference, BASE / "v2/matrix.json", EXP / "112-init-opportunity-review/manifest.json",
            EXP / "112-init-opportunity-review/review.cjs", HERE / "export.cjs", Path(__file__)]
    manifest = dict(experiment=113, selection="118 frozen opportunities / 119 original source-bound anchors",
                    registry_version=213, registry_sha256=parent["registry_sha256"], evaluation_registry=231,
                    evaluation_registry_sha256=transport.digest(EXP.parent / "datasets/manifest.json"),
                    scoring="51 canonical findings, established source root and effect matching, refuted in-scope creation path excluded; incomplete or invalid verdicts cannot confirm a finding. Count unmatched roots once per project; unknown historical window accepted.",
                    budget="118 single-turn source-only reviews. First response checks connectivity. No semantic retries.",
                    source_inputs_sha256=parent["review_inputs_sha256"], prompt_sha256=parent["prompt_sha256"],
                    exposure="Only repository case directory names replaced by source/. Labels and reports are evaluation only.",
                    **MODEL, files={str(p.relative_to(EXP)): transport.digest(p) for p in pins},
                    requests={k: transport.sha(b) for k, b in jobs.items()})
    assert manifest["evaluation_registry_sha256"] == "c067984ce4536b666e601eeea05b17d4b0badc4a3fa99dda245ab138534d0606"
    return manifest, jobs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["freeze", "run", "verify"])
    args = parser.parse_args()
    cfg, jobs = frozen()
    dest = HERE / "manifest.json"
    if args.action == "freeze" and not dest.exists():
        transport.write_once(dest, cfg)
    assert transport.read(dest) == cfg
    if args.action == "freeze":
        print(f"{len(jobs)} requests frozen")
        return
    transport.HERE = HERE
    if args.action == "run":
        (HERE / "receipts").mkdir(exist_ok=True)

    def decide(item):
        key, body = item
        rec = transport.request(key, "review", body, args.action == "verify")
        print(key[:12], rec["status"], flush=True)
        return rec

    first, *rest = jobs.items()
    record = decide(first)
    if record["status"] in ("dns_failure", "http_error", "started", "unknown"):
        raise SystemExit(f"Provider check stopped at {record['status']}, HTTP {record.get('code')}.")
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(decide, rest))


if __name__ == "__main__":
    main()
