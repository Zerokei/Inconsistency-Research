"""Same-request independent resubmission of the pending-queue rule."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
from runpy import run_path
from policy import HERE,SCOPE,apply
from rights import api

old = run_path(str(SCOPE / "trial161.py"))
ROOT = HERE.parents[1]


def config(rows):
    original = old["manifest"](rows)
    if original != api.read(SCOPE / "manifest.json"):
        raise ValueError("Parent configuration differs")
    files = [HERE / "policy.py", HERE / "trial162.py", SCOPE / "manifest.json", SCOPE / "results.json",
             SCOPE / "rights.py", SCOPE / "prompt.txt", SCOPE / "trial161.py"]
    return dict(experiment=162,registry_version=original["registry_version"],registry_snapshot=original["registry_snapshot"],
                registry_sha256=original["registry_sha256"],source_inventory=original["source_inventory"],targets=original["targets"],
                selection=original["selection"],requests=original["requests"],fixture_expectations=original["fixture_expectations"],
                question="只对源码已证明隔离、两次有效复核均缺少业务权益证据的命题，保留人工队列并移出确定报警，能否重复降低 FP？",
                rule="沿用 161，仅另外处理证书适用且两个 basis 均为 indeterminate 的确认项。技术失败、有效正面证据及新旧分歧仍按 161 保守规则。",
                budget="先离线投影 161 的冻结回执，然后重新提交全部触发请求各两次，沿用相同正文及 10k 上限，每组共六次；不得从两组挑选。",
                scoring=original["scoring"],hashes={str(f.relative_to(ROOT)):api.sha(f.read_bytes()) for f in files})


def reports(rows, directory, live):
    def one(row):
        group,packet,receipt,proof = row
        result,checks = apply(packet,receipt["answer"],proof,directory,live)
        pending = [i for i,e in enumerate(result["effects"]) if e.get("review_reason") ==
                   "repeated_unestablished_entitlement_under_proven_partition"]
        return dict(task=packet["id"],cohort=group,checks=checks,verdicts=[e["verdict"] for e in result["effects"]],
                    moved_to_manual=pending)
    with ThreadPoolExecutor(max_workers=3 if live else 1) as pool:
        return list(pool.map(one,rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("freeze","run","verify"))
    args = parser.parse_args()
    rows = old["samples"]()
    cfg = config(rows)
    if args.action == "freeze":
        api.write_once(HERE / "manifest.json",cfg)
    else:
        if cfg != api.read(HERE / "manifest.json"):
            raise ValueError("Frozen configuration differs")
        if args.action == "run":
            directory = HERE / "receipts"
            directory.mkdir(exist_ok=True)
            with (directory / ".lock").open("a") as fd:
                fcntl.flock(fd,fcntl.LOCK_EX)
                draws = reports(rows,HERE,True)
            print(Counter(c["status"] for r in draws for c in r["checks"]))
        else:
            summary = {}
            for name,directory in (("retrospective",SCOPE),("fresh",HERE)):
                summary[name] = old["evaluate"](rows,reports(rows,directory,False),cfg)
            print(json.dumps(summary,indent=2,ensure_ascii=False))
