"""Fresh temporal evidence review of 152's open claims; no tuning labels enter requests."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
from pathlib import Path
from runpy import run_path
import sys

HERE=Path(__file__).resolve().parent
PRIOR=HERE.parent/"156-receiver-entitlement-review"
sys.path.insert(0,str(HERE.parent/"152-receiver-claim-review"))
from review_claims import api,request as baseline_request,validate
source=run_path(str(PRIOR/"trial156.py"))


def body(packet,claims):
    obj=json.loads(baseline_request(packet,claims))
    obj["instructions"]=(HERE/"prompt.txt").read_text()
    return api.encode(obj)


def check(packet,claims,live,directory=HERE):
    b=body(packet,claims)
    digest=api.sha(b)
    api.HERE=directory
    rec=api.request(digest,"temporal",b,not live)
    r={"status":rec["status"],"sha256":digest}
    if rec["status"]=="completed":
        try:
            r["answer"]=validate(rec["answer"],packet,claims)
        except (ValueError,TypeError,KeyError) as err:
            r.update(status="invalid_answer",error=str(err))
    return r


def config(rows):
    prev=api.read(PRIOR/"manifest.json")
    files=[HERE/"prompt.txt",HERE/"trial157.py",PRIOR/"manifest.json",PRIOR/"trial156.py",
           source["PREV"]/"results.json",source["base"]["BASE"]/"packets.json.gz"]
    return dict(experiment=157,registry_version=236,registry_sha256=prev["registry_sha256"],targets=prev["targets"],
                registry_snapshot=prev["registry_snapshot"],source_inventory=prev["source_inventory"],
                selection="仅复核实验 152 的 7 个 open 命题，沿用同一 4 个入口。原有 156 的判词、人工标签及参考资料不入模型。",
                question="在效果发生前固定状态和受权条件，能否纠正用操作后新取得的权益反推既有归属的错误？",
                primary="仅当原 152 已给 open 且本轮有效答复再次给 open 或 refuted 时撤回。技术失败、首次有依据支持的报警保留。",
                secondary="仅撤回明确 refuted，重复 open 保留。两个预登记策略均据实报告。",
                budget="4 次 gpt-6-luna/high，10k，不重试语义裁决。",
                scoring="沿用 152 按根因人工评分；不新增报警，报告非家族 TP 及降为待证的效果。",
                files={str(f.relative_to(HERE.parents[1])):api.sha(f.read_bytes()) for f in files},
                requests={p["id"]: api.sha(body(p,c)) for p,c in rows})


def score(rows,checks):
    last=api.read(source["PREV"]/"results.json")
    old={(r["task"],r["claim"]) for r in last["primary"]["removed_claims"]}
    before=api.read(source["base"]["BASE"]/"results.json")
    results={}
    decisions={(p["id"],k):v["judgment"] for (p,c),r in zip(rows,checks,strict=True) for k,v in r.get("answer",{}).items()}
    for name,drop in (("primary",{"refuted","open"}),("secondary",{"refuted"})):
        withdrawn={k for k,v in decisions.items() if v in drop}
        roots={}
        for row in before["entries"]:
            for i,e in enumerate(row["effects"]):
                if e["verdict"]=="confirmed" and (row["task_id"],f"p{i}") not in old|withdrawn:
                    roots[e["root"]]=e["label"]
        counts=Counter(roots.values())
        tp,fp=counts["TP"],counts["FP"]
        results[name]=dict(TP=tp,FP=fp,FN=before["family_targets"]-tp,Other_TP=counts["Other_TP"],
                           precision=tp/(tp+fp),recall=tp/before["family_targets"],retained_roots=roots,withdrawn=sorted(withdrawn))
    return {"registry_version":236,**results,"checks":{p["id"]:r for (p,c),r in zip(rows,checks,strict=True)}}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("freeze","run","verify","score"))
    args=parser.parse_args()
    rows=source["jobs"]()
    frozen=config(rows)
    if args.action=="freeze":
        api.write_once(HERE/"manifest.json",frozen)
        sys.exit()
    if frozen!=api.read(HERE/"manifest.json"):raise ValueError("Inputs differ")
    if args.action=="run":
        receipts=HERE/"receipts";receipts.mkdir(exist_ok=True)
        with (receipts/".lock").open("a") as lock,ThreadPoolExecutor(max_workers=4) as pool:
            fcntl.flock(lock,fcntl.LOCK_EX)
            checks=list(pool.map(lambda row:check(*row,True),rows))
    else:
        checks=[check(*row,False) for row in rows]
    if args.action=="score":print(json.dumps(score(rows,checks),indent=2,ensure_ascii=False))
    else:print(Counter(r["status"] for r in checks))
