"""Project-disjoint Taint challenge on registered historical controls before Decider apply."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import gzip
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"152-receiver-claim-review"))
from review_claims import api,propositions,review
from detector import decide,make_request


def samples():
    rows=json.loads(gzip.decompress((HERE/"packets.json.gz").read_bytes()))
    if len({r["project"] for r in rows})!=len(rows) or len({r["packet"]["id"] for r in rows})!=len(rows):
        raise ValueError("Duplicate project or task")
    return rows


def config(rows):
    base=api.read(HERE.parent/"152-receiver-claim-review/manifest.json")
    paths=[HERE/"packets.json.gz",HERE/"packets.cjs",HERE/"trial155.py",HERE.parent/"134-receiver-decider-apply/results.json",
           HERE.parent/"119-source-authorization-workload/inventory.json",HERE.parent/"149-receiver-declaration-evidence/build.cjs",
           HERE.parent/"152-receiver-claim-review/manifest.json",HERE.parent/"127-receiver-manual-audit/cohort.json"]
    return dict(experiment=155,registry_version=236,registry_sha256=base["registry_sha256"],registry_snapshot=base["registry_snapshot"],
                question="在 149/152 Taint 开发集之外的已登记项目上，独立反证复核是否错误撤销有效主张，能否去除误报？",
                selection="134 已暂缓而该项目无任何项进入原 32 队列。排除所有核心开发项目、同名协议（忽略审计年月）和与上述项目共享源码文件字节的项目。每项目取带固定前缀的 SHA-256 最小任务 ID。选题不读 127 人工判词、GT、模型结果；先前分流已见这些项目，属于 Taint 项目外对照。",
                protocol="按 149 的 shadow 队列仅为评估取出包，再按同版 Taint 和 152 已冻结的保守二审。与正常端到端 apply 的零排队区别。任何报警按逐根因来源复核；缺少正例不能估计召回。相同项目不会用于本轮调参。",
                budget=f"每个入口一次 20k；仅当有 confirmed 才加一次 10k。最多 {2*len(rows)} 次，四并发，gpt-6-luna/high，不作语义重试。",
                hashes={str(p.relative_to(HERE.parents[1])):api.sha(p.read_bytes()) for p in paths},
                tasks={r["project"]:{"task":r["packet"]["id"],"sha256":api.sha(make_request(r["packet"],20_000))} for r in rows})


def run(row, live):
    p=row["packet"]
    first=decide(p,make_request(p,20_000),HERE,live)
    if first["status"]!="completed":
        return dict(project=row["project"],task=p["id"],first=first["status"],review="not_run",claims={})
    claims=propositions(first["answer"])
    second=review(p,claims,live,HERE)
    return dict(project=row["project"],task=p["id"],first=first["status"],review=second["status"],
                claims={k:{"effect":text,"review":second.get("answer",{}).get(k)} for k,text in claims.items()})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("freeze","run","verify"))
    args=parser.parse_args()
    rows=samples()
    cfg=config(rows)
    if args.action=="freeze":
        api.write_once(HERE/"manifest.json",cfg)
        sys.exit()
    if cfg!=api.read(HERE/"manifest.json"):
        raise ValueError("Frozen inputs differ")
    if args.action=="run":
        receipts=HERE/"receipts"
        receipts.mkdir(exist_ok=True)
        with (receipts/".lock").open("a") as lock, ThreadPoolExecutor(max_workers=4) as pool:
            fcntl.flock(lock,fcntl.LOCK_EX)
            out=list(pool.map(lambda row:run(row,True),rows))
    else:
        out=[run(row,False) for row in rows]
    print(json.dumps(out,indent=2,ensure_ascii=False))
