"""Freeze, run and verify the paired offline-corpus receiver review."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import gzip
import json
import sys

from obligations import HERE, PARENT, api, decide, make_request, previous

BASE = HERE.parent / "149-receiver-declaration-evidence"
ROOT = HERE.parents[1]


def jobs():
    baseline = api.read(BASE / "manifest.json")
    packets = json.loads(gzip.decompress((BASE / "packets.json.gz").read_bytes()))
    if [p["id"] for p in packets] != list(baseline["requests"]) or len(packets) != 32:
        raise ValueError("Baseline task IDs changed")
    rows = []
    for p in packets:
        ref = baseline["requests"][p["id"]]
        if api.sha(previous.make_request(p, ref["budget"])) != ref["sha256"]:
            raise ValueError("Baseline request no longer reproducible")
        rows.append((p, make_request(p, ref["budget"]), HERE))
    return rows


def manifest(rows):
    baseline = api.read(BASE / "manifest.json")
    paths = [BASE / n for n in ("manifest.json", "packets.json.gz", "results.json", "paired-results.json")]
    paths += [PARENT/"detector.py", PARENT/"prompt.txt", HERE/"obligations.py", HERE/"instructions.txt",
              HERE/"paired.py", HERE.parent/"119-source-authorization-workload/inventory.json"]
    if api.sha(gzip.decompress((PARENT/"registry-236.json.gz").read_bytes())) != baseline["registry_sha256"]:
        raise ValueError("Frozen registry mismatch")
    return dict(experiment=150, registry_version=236, registry_sha256=baseline["registry_sha256"],
                question="逐项登记上游义务与独立裁决能否减少义务遗漏，并保住正常独立用途？",
                selection="149 的全部 32 份中性包；代码、提示词、输入和逐项输出预算均可逐字节配对。",
                treatment="只改 Taint 的裁决指令、结构化答复与对应校验。原始输入和模型设置沿用 149。",
                targets=baseline["targets"], scoring=baseline["scoring"], model=baseline["model"],
                effort=baseline["effort"], budget="按 149 首轮逐项上限。只对 10k 且因输出长度中止的答复追加一次 20k，分别报告首轮及补全。并发4，无语义重试。",
                diagnostic="单列 Decent M-02 的协议费是否作为独立义务、裁决和依据。对照 149 所有阳性根因、新旧 FP 与正常独立调用。仅开发集。",
                source_inventory=baseline["source_inventory"],
                registry_snapshot="../148-receiver-origin-authority/registry-236.json.gz",
                references={str(p.relative_to(ROOT)): api.sha(p.read_bytes()) for p in paths},
                requests={p["id"]: {"sha256": api.sha(b), "budget": json.loads(b)["max_output_tokens"]} for p,b,d in rows})


def selected(complete):
    rows = jobs()
    if manifest(rows) != api.read(HERE/"manifest.json"):
        raise ValueError("Frozen configuration changed")
    if not complete:
        return rows
    result = []
    for p,b,d in rows:
        receipt = api.read(d/"receipts"/(api.sha(b)+"-taint.json"))
        detail = (receipt.get("response") or {}).get("incomplete_details") or {}
        if (receipt["status"] == "incomplete" and detail.get("reason") == "max_output_tokens"
                and json.loads(b)["max_output_tokens"] == 10_000):
            b, d = make_request(p, 20_000), HERE/"completion"
        result.append((p,b,d))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "verify"))
    parser.add_argument("--complete", action="store_true")
    args = parser.parse_args()
    if args.action == "freeze":
        api.write_once(HERE/"manifest.json", manifest(jobs()))
        sys.exit()
    rows = selected(args.complete)
    counts = Counter()
    def evaluate(row):
        p, b, d = row
        result = decide(p, b, d, args.action == "run" and (not args.complete or d != HERE))
        print(p["id"], result["status"], result.get("error", ""), flush=True)
        return result["status"]
    for d in dict.fromkeys(d for p,b,d in rows):
        group = [row for row in rows if row[2] == d]
        if args.action == "verify" or (args.complete and d == HERE):
            counts.update(map(evaluate, group))
            continue
        receipts = d/"receipts"
        receipts.mkdir(parents=True, exist_ok=True)
        with (receipts/".lock").open("a") as lock, ThreadPoolExecutor(max_workers=4) as pool:
            fcntl.flock(lock, fcntl.LOCK_EX)
            counts.update(pool.map(evaluate, group))
    print(dict(counts))
    sys.exit(counts["completed"] != len(rows))
