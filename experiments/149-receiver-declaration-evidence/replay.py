"""Paired receiver documentation treatment, sharing the version-148 reviewer."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import gzip
import json
from pathlib import Path
from runpy import run_path
import sys

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent / "148-receiver-origin-authority"
sys.path.insert(0, str(PARENT))
import completion
from detector import api, decide, make_request


def queue():
    packets = json.loads(gzip.decompress((HERE/"packets.json.gz").read_bytes()))
    prior = completion.jobs()
    if [p["id"] for p in packets] != [p["id"] for p, _, _ in prior]:
        raise ValueError("Task queue differs")
    rows = []
    for packet, (old, old_body, origin) in zip(packets, prior):
        body = make_request(packet, json.loads(old_body)["max_output_tokens"])
        if (body == old_body) != (packet == old):
            raise ValueError("Unexpected treatment")
        rows.append((packet, body, origin if body == old_body else HERE))
    return rows


def config(rows):
    parent = api.read(PARENT/"manifest.json")
    files = [HERE/"build.cjs", HERE/"replay.py", HERE/"packets.json.gz",
             PARENT/"manifest.json", PARENT/"completion/manifest.json",
             PARENT/"completion/results.json", PARENT/"detector.py", PARENT/"prompt.txt"]
    return dict(experiment=149, registry_version=236, registry_sha256=parent["registry_sha256"],
                registry_snapshot="../148-receiver-origin-authority/registry-236.json.gz",
                source_inventory="../119-source-authorization-workload/inventory.json", targets=parent["targets"],
                question="仅补接收函数、所属合约以及显式继承接口的声明注释，能否更准确地区分指定来源与合法直调？",
                selection="实验 148 补全队列的全部 32 项；证据收集不读取裁决、GT、项目名称或修复版。完全相同的请求逐字节复用。",
                scoring=parent["scoring"], model=parent["model"], effort=parent["effort"],
                budget="沿用 148 补全队列逐项输出预算。只提交正文改变的任务。10k 首轮确因输出上限中止可另存一份 20k 回执。最多四个并发，不重试语义裁决。",
                references={str(p.relative_to(HERE.parents[1])):api.sha(p.read_bytes()) for p in files},
                requests={p["id"]: {"sha256":api.sha(b), "directory":str(d.relative_to(HERE.parent)),
                          "budget":json.loads(b)["max_output_tokens"]} for p,b,d in rows})


def selected_jobs(allow_completion):
    rows = queue()
    cfg = api.read(HERE/"manifest.json")
    if config(rows) != cfg:
        raise ValueError("Frozen sources or settings changed")
    selected = []
    for p,b,d in rows:
        if allow_completion and d == HERE:
            receipt = api.read(d/"receipts"/(api.sha(b)+"-taint.json"))
            detail = receipt.get("response", {}).get("incomplete_details") or {}
            if (receipt["status"] == "incomplete" and detail.get("reason") == "max_output_tokens"
                    and json.loads(b)["max_output_tokens"] == 10_000):
                b, d = make_request(p, 20_000), HERE/"completion"
        selected.append((p,b,d))
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run", "verify", "score"))
    parser.add_argument("--complete", action="store_true")
    args = parser.parse_args()
    if args.action == "freeze":
        api.write_once(HERE/"manifest.json", config(queue()))
        return
    rows = selected_jobs(args.complete)
    if args.action == "score":
        # Legacy transport inserts another experiment containing score.py into sys.path.
        score_rows = run_path(str(PARENT / "score.py"))["score_rows"]
        reviews = api.read(PARENT/"adjudications.json") + api.read(PARENT/"completion/adjudications.json")
        reviews += api.read(HERE/"adjudications.json")
        if args.complete and (HERE/"completion/adjudications.json").exists():
            reviews += api.read(HERE/"completion/adjudications.json")
        hashes = {api.sha(b) for p,b,d in rows}
        print(json.dumps(score_rows(rows, [r for r in reviews if r["request_sha256"] in hashes]),
                         indent=2, ensure_ascii=False))
        return
    def review(job):
        p, b, d = job
        if d not in (HERE, HERE/"completion") or args.action == "verify":
            status = decide(p,b,d,False)["status"]
        else:
            status = decide(p,b,d,True)["status"]
        print(p["id"], status, flush=True)
        return status
    if args.action == "run":
        # decide uses the legacy transport's per-process receipt directory. Keep
        # workers in one directory, replay the other groups sequentially by path.
        counts = Counter()
        for directory in dict.fromkeys(d for _,_,d in rows):
            group = [row for row in rows if row[2] == directory]
            if directory not in (HERE, HERE/"completion"):
                counts.update(map(review, group))
                continue
            receipts = directory/"receipts"
            receipts.mkdir(exist_ok=True, parents=True)
            with (receipts/".lock").open("a") as lock, ThreadPoolExecutor(max_workers=4) as pool:
                fcntl.flock(lock, fcntl.LOCK_EX)
                counts.update(pool.map(review, group))
    else:
        counts = Counter(map(review, rows))
    print(dict(counts))
    return int(counts["completed"] != len(rows))


if __name__ == "__main__":
    sys.exit(main())
