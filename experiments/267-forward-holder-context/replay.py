"""Paired C1 review with one additional instruction on normal collection by B."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "262-forward-authority-direction"
sys.path.insert(0, str(PRIOR))
import finalize
from run import check_request, digest, encoded, freeze, pinned, prepare_request, previous

R2_HASH = "fe3e508cc32a09672e896fc6a7fa9e894e4a108d5e1ab7dc618804e9646dd804"
FINAL_HASH = "b5116fc20d7571cddf0a13d58455b88dcf86c881ff8ca5b34bd5591aa06eecea"


def setup():
    baseline, packets, old_requests = finalize.r2.setup()
    if pinned(PRIOR / "r2/manifest.json", R2_HASH) != encoded(baseline):
        raise ValueError("baseline requests differ from the frozen comparison")
    previous.cohort()  # Verify registered source, scope, fixture and registry identities.
    guidance = (HERE / "holder-guidance.txt").read_text()
    requests = {}
    for key, raw in old_requests.items():
        check_request(raw, baseline["requests"][key])
        body = json.loads(raw)
        body["instructions"] += "\n" + guidance
        requests[key] = prepare_request(json.dumps(body, ensure_ascii=False).encode())
    meta = dict(
        experiment=267, family="../../misc/planning/detector-families.md#c1-allowance-evidence",
        question="显式区分正常授权的持有人与本次提交者，能否恢复既有委托根因且保留其他目标与对照？",
        selection="262 r2 原 8 个已见开发入口。沿用相同静态候选、中性输入、结构化字段和前置授予校正。",
        evaluation="同根因去重，对比 262 final 的五个直接目标。正向与反向额度分别计；跨分支、跨入口与时间锁逐项复核。无留出项目。",
        registry_version=baseline["registry_version"], registry_sha256=baseline["registry_sha256"],
        registry_snapshot="../108-forward-recall-retest/registry-217.json.gz",
        source_manifest="../262-forward-authority-direction/manifest.json",
        source_manifest_sha256=baseline["base_manifest_sha256"],
        baseline_manifest_sha256=R2_HASH, packets_sha256=baseline["packets_sha256"],
        grant_evidence_sha256=FINAL_HASH, model=baseline["model"], effort=baseline["effort"],
        max_output_tokens=baseline["max_output_tokens"], budget=dict(unique_requests=8, workers=4, semantic_retries=0),
        files={name:digest((HERE/name).read_bytes()) for name in ("holder-guidance.txt", "replay.py")},
        normalizer_sha256=digest((PRIOR/"finalize.py").read_bytes()),
        requests={key:digest(raw) for key,raw in requests.items()},
    )
    if len(requests) != meta["budget"]["unique_requests"]:
        raise ValueError("unexpected cohort size")
    return meta, packets, requests


def dispatch(meta, requests):
    def send(key):
        body = requests[key]
        fingerprint = meta["requests"][key]
        check_request(body, fingerprint)
        cmd = [sys.executable, "-m", "src.detection.taint_budget", "submit", "--sha256",
               fingerprint, "--journal", str(HERE / "receipts")]
        env = {**os.environ, "PYTHONPATH": str(HERE.parent / "_shared")}
        return subprocess.run(cmd, input=body, env=env).returncode

    with ThreadPoolExecutor(max_workers=meta["budget"]["workers"]) as pool:
        codes = list(pool.map(send, requests))
    return int(any(codes))


def read_results(meta, packets):
    sites = json.loads(pinned(PRIOR / "final.json", FINAL_HASH))["grant_sites"]
    results = {}
    for key, fingerprint in meta["requests"].items():
        row = results[key] = dict(status="missing", verdict=None)
        path = HERE / "receipts" / (fingerprint + "-taint.json")
        if not path.exists():
            continue
        raw = path.read_bytes()
        journal = json.loads(raw)
        if journal["request_sha256"] != fingerprint:
            raise ValueError(f"receipt mismatch for {key}")
        attempt = journal["attempts"][-1]
        row.update(receipt_sha256=digest(raw), status=attempt["state"])
        if attempt["state"] != "received":
            continue
        response = json.loads(attempt["raw_response"])
        row.update(status=response["status"], incomplete_details=response.get("incomplete_details"))
        if response["status"] != "completed":
            continue
        if response["model"] != meta["model"] or response["max_output_tokens"] != meta["max_output_tokens"]:
            raise ValueError(f"unexpected model or budget for {key}")
        texts = [part["text"] for msg in response["output"] if msg["type"] == "message"
                 for part in msg["content"] if part["type"] == "output_text"]
        if len(texts) != 1:
            row["status"] = "no_structured_answer"
            continue
        row.update(finalize.normalize(packets[key], json.loads(texts[0]), sites[key]))
    return results


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["prepare", "run", "inspect", "verify"])
    args = cli.parse_args()
    meta, packets, requests = setup()
    if args.action == "prepare":
        freeze(HERE / "manifest.json", encoded(meta))
    pinned(HERE / "manifest.json", digest(encoded(meta)))
    if args.action == "run":
        sys.exit(dispatch(meta, requests))
    if args.action == "inspect":
        print(json.dumps(read_results(meta, packets), ensure_ascii=False, indent=2))
    if args.action == "verify":
        pinned(HERE / "results.json", digest(encoded(read_results(meta, packets))))
        print(len(requests), "paired request identities and receipt results verified")
