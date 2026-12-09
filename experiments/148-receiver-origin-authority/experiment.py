"""Freeze, run and replay the paired development queue."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import gzip
import json
from pathlib import Path
import sys

from detector import HERE, ROOT, api, decide, make_request

OLD = HERE.parent / "142-receiver-taint-output-budget"
PACKETS = HERE.parent / "136-receiver-taint-evaluation/packets.json.gz"
QUEUE = HERE.parent / "134-receiver-decider-apply/results.json"
YIELD_ROOT = "yield-m7/M-07"


def jobs():
    old = {r["task_id"]: r for r in api.read(OLD / "results.json")["entries"]}
    packets = json.loads(gzip.decompress(PACKETS.read_bytes()))
    if len(old) != 32 or list(old) != [p["id"] for p in packets]:
        raise ValueError("Paired queue identity changed")
    result = []
    for task in packets:
        source = old[task["id"]]["receipt_source"]
        caps = {139: 10_000, 142: 20_000}
        result.append((task, make_request(task, caps[source])))
    return result


def freeze():
    registry = (ROOT / "datasets/manifest.json").read_bytes()
    if json.loads(registry)["registry_version"] != 236:
        raise ValueError("Expected evaluation registry 236")
    sources = [HERE/"prompt.txt", HERE/"detector.py", HERE/"experiment.py", PACKETS, QUEUE,
               OLD/"results.json", OLD/"finding-rescore-r236.json",
               HERE.parent/"119-source-authorization-workload/inventory.json",
               HERE.parent/"116-cross-contract-source-authorization/taint.py",
               HERE.parent/"116-cross-contract-source-authorization/manifest.json",
               ROOT/"misc/planning/cross-contract-public-substep-v2.prompt.txt"]
    targets = {r["task_id"]: r["case_id"] + "/" + r["finding_id"]
               for r in api.read(QUEUE)["development_gt_in_taint"]}
    targets = {k: v for k, v in targets.items() if v != YIELD_ROOT}
    assert len(targets) == 10
    manifest = dict(experiment=148, registry_version=236, registry_sha256=api.sha(registry),
                    registry_snapshot="registry-236.json.gz", model="gpt-6-luna", effort="high",
                    question="明确来源授权义务后，能否保留指定上游和多来源目标，减少对独立公共效果的家族误报？",
                    selection="实验 134 经 Decider apply 的同序 32 个冻结源码任务，输入源码清单见实验 119；使用 236 标签重评。",
                    budget="最多 32 次有效提交；与实验 142 逐任务配对，22 项 10k，10 项 20k。最多 4 个并发。只重试已知连接前 DNS 失败。",
                    scoring="逐确认效果核对同版依据，按独立根因去重。目标集为原 11 项移出 Yield M-07 后的 10 项。独立实现缺陷的正确发现记 Other_TP，虚构的来源义务按 FP 另计，证据不足和截断不作阳性。分别重评旧版和新版。",
                    targets=targets, outside_control=YIELD_ROOT,
                    reference_sha256={str(f.relative_to(ROOT)): api.sha(f.read_bytes()) for f in sources},
                    requests={p["id"]: api.sha(b) for p, b in jobs()})
    with (HERE / manifest["registry_snapshot"]).open("xb") as f:
        f.write(gzip.compress(registry, mtime=0))
    api.write_once(HERE/"manifest.json", manifest)


def inputs():
    cfg = api.read(HERE/"manifest.json")
    if api.sha(gzip.decompress((HERE/cfg["registry_snapshot"]).read_bytes())) != cfg["registry_sha256"]:
        raise ValueError("Registry snapshot changed")
    for path, digest in cfg["reference_sha256"].items():
        if api.sha((ROOT/path).read_bytes()) != digest:
            raise ValueError(f"Changed reference: {path}")
    rows = jobs()
    if {p["id"]: api.sha(b) for p,b in rows} != cfg["requests"]:
        raise ValueError("Request identities changed")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "verify"))
    parser.add_argument("--first", action="store_true")
    args = parser.parse_args()
    if args.action == "freeze":
        freeze()
        return
    rows = inputs()
    if args.first:
        rows = rows[:1]
    live = args.action == "run"

    def review(job):
        packet, body = job
        status = decide(packet, body, HERE, live)["status"]
        print(packet["id"], status, flush=True)
        return status

    if live:
        (HERE/"receipts").mkdir(exist_ok=True)
        with (HERE/"receipts/.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with ThreadPoolExecutor(max_workers=4) as pool:
                counts = Counter(pool.map(review, rows))
    else:
        counts = Counter(map(review, rows))
    print(dict(counts))
    return int(counts["completed"] != len(rows))


if __name__ == "__main__":
    sys.exit(main())
