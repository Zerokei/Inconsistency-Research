"""Score all additional historical inputs of the 0.50 route using the frozen primary reviewer."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EX = HERE.parent
P149 = EX / "149-receiver-declaration-evidence"
P170 = EX / "170-receiver-decider-confidence"
sys.path.insert(0, str(EX / "148-receiver-origin-authority"))
from detector import api, decide, make_request


def config(rows):
    parent = api.read(P149 / "manifest.json")
    selected, = [r for r in api.read(P170 / "results.json") if r["min_defer_confidence"] == 0.5]
    packets = [r["packet"] for r in rows]
    if [p["id"] for p in packets] != selected["extra_tasks"] or len(packets) != 14:
        raise ValueError("Unexpected routing cohort")
    files = [HERE / n for n in ("trial.py", "packets.cjs", "packets.json.gz")]
    files.extend([P170 / "manifest.json", P170 / "results.json", P149 / "build.cjs", P149 / "manifest.json",
                  EX / "119-source-authorization-workload/inventory.json",
                  EX / "148-receiver-origin-authority/detector.py", EX / "148-receiver-origin-authority/prompt.txt"])
    return dict(experiment=171, registry_version=236, registry_sha256=parent["registry_sha256"],
                registry_snapshot="../148-receiver-origin-authority/registry-236.json.gz",
                source_inventory="../119-source-authorization-workload/inventory.json", routing_registry_version=235,
                question="历史队列中暂缓置信度低于 0.50 的全部 14 个入口单独送给既有 Taint，会产生多少报警及待证？",
                selection="170 的固定 14 项。逐项目按 149 shadow 取原暂缓包并校验原始 Decider 请求哈希。仅生产源码和中性上下文发送。",
                budget="每项一次 gpt-6-luna/high/10k，仅输出截断可再用 20k。最多四并发。与旧回执请求相同时复用。",
                evaluation="单列有效初判、含确认入口、仅待证入口、全部排除入口、技术失败。全部确报按 236 同版证据逐根因匹配。保留无法定性的报警。原 32 和项目外阳性分开报告；仅测新增项的 149 初判。",
                requests={p["id"]:{str(n):api.sha(make_request(p,n)) for n in (10000,20000)} for p in packets},
                hashes={str(f.relative_to(EX.parent)):api.sha(f.read_bytes()) for f in files})


def import_prior(manifest):
    previous = EX / "155-receiver-project-controls/receipts"
    for budgets in manifest["requests"].values():
        for digest in budgets.values():
            filename = digest + "-taint.json"
            old = previous / filename
            dest = HERE / "receipts" / filename
            if old.is_file() and not dest.exists():
                record = api.read(old)
                if record["status"] == "completed" and record["request_sha256"] == digest:
                    with dest.open("xb") as target:
                        target.write(old.read_bytes())


def check(row, live):
    packet = row["packet"]
    checks = []
    for cap in (10000, 20000):
        answer = decide(packet, make_request(packet, cap), HERE, live)
        checks.append(dict(budget=cap, **answer))
        if answer["status"] != "incomplete":
            break
        receipt = api.read(HERE / "receipts" / (answer["request_sha256"] + "-taint.json"))
        if (receipt["response"].get("incomplete_details") or {}).get("reason") != "max_output_tokens":
            break
    return dict(task=packet["id"], project=row["project"], checks=checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze","run","verify"))
    action = parser.parse_args().action
    rows = json.loads(gzip.decompress((HERE / "packets.json.gz").read_bytes()))
    manifest = config(rows)
    if action == "freeze":
        api.write_once(HERE / "manifest.json", manifest)
    elif manifest != api.read(HERE / "manifest.json"):
        raise ValueError("Frozen inputs differ")
    elif action == "run":
        folder = HERE / "receipts"
        folder.mkdir(exist_ok=True)
        with (folder / ".lock").open("a") as lock, ThreadPoolExecutor(max_workers=4) as pool:
            fcntl.flock(lock, fcntl.LOCK_EX)
            import_prior(manifest)
            reports = list(pool.map(lambda row: check(row, True), rows))
        print(Counter(r["checks"][-1]["status"] for r in reports))
    else:
        print(json.dumps([check(row, False) for row in rows], ensure_ascii=False, indent=2))
