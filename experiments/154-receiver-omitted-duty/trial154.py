"""Pre-registered supplement to 152, gated by the original primary semantic decision."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
from runpy import run_path
import sys

from omission import HERE,api,assess,request
sys.path.insert(0,str(HERE.parent/"152-receiver-claim-review"))
PARENT=HERE.parent/"152-receiver-claim-review"
base=run_path(str(PARENT/"trial.py"))
ROOT=HERE.parents[1]


def jobs():
    return [(p,h) for p,claims,h in base["jobs"]() if not claims]


def config(rows):
    prior=api.read(PARENT/"manifest.json")
    files=[PARENT/"results.json",PARENT/"manifest.json",base["BASE"]/"packets.json.gz",HERE/"prompt.txt",HERE/"omission.py",HERE/"trial154.py"]
    return dict(experiment=154,registry_version=236,registry_sha256=prior["registry_sha256"],
                registry_snapshot=prior["registry_snapshot"],source_inventory=prior["source_inventory"],
                targets=prior["targets"],question="在第一阶段没有确认效果的入口上，单独核对一项承诺的适用范围，能否找回漏项并控制新增误报？",
                design="152 保守主臂全部保留。149 技术有效且没有 confirmed 效果的入口才触发；同一 32 项中为 18 项，仅给中性源码包。每个入口最多报告一项。未以 GT 选择任务。",
                budget="18 次 gpt-6-luna/high、单项 10k，最多四个并发。保留失败弃权，无语义重试。",
                scoring="只有有效 confirmed 增加报警。按同版参考逐根因独立评审，和 152 保留的根因取并集。open 单列。另记录目标义务识别与是否确认为家族 TP。",
                hashes={str(p.relative_to(ROOT)):api.sha(p.read_bytes()) for p in files},
                requests={p["id"]:{"sha256":api.sha(request(p)),"primary":h} for p,h in rows})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["freeze","run","verify","score"])
    args=parser.parse_args()
    rows=jobs()
    cfg=config(rows)
    if args.action=="freeze":
        api.write_once(HERE/"manifest.json",cfg)
        sys.exit()
    if cfg!=api.read(HERE/"manifest.json"):
        raise ValueError("Frozen inputs or settings differ")
    if args.action=="run":
        receipts=HERE/"receipts"
        receipts.mkdir(exist_ok=True)
        with (receipts/".lock").open("a") as lock, ThreadPoolExecutor(max_workers=4) as pool:
            fcntl.flock(lock,fcntl.LOCK_EX)
            checks=list(pool.map(lambda item:assess(item[0],HERE,True),rows))
    else:
        checks=[assess(p,HERE) for p,h in rows]
    statuses=Counter(r["status"] for r in checks)
    if args.action!="score":
        print(dict(statuses))
        sys.exit()
    control=api.read(PARENT/"results.json")["primary"]
    roots=dict(control["retained_roots"])
    reviews=api.read(HERE/"adjudications.json")
    new={}
    for (p,h),r in zip(rows,checks,strict=True):
        if r.get("answer",{}).get("decision")!="confirmed":
            continue
        key=r["request_sha256"]
        label=reviews[key]
        root=label["root"]
        if (label["task"]!=p["id"] or label["label"] not in {"TP","FP","Other_TP","pending"} or not label["basis"]
                or not label["sources"] or not all((ROOT/path).is_file() for path in label["sources"])
                or (label["label"]=="TP" and cfg["targets"].get(p["id"])!=root)
                or roots.setdefault(root,label["label"])!=label["label"]):
            raise ValueError(f"Unbound review {key}")
        new[key]=label
    if new.keys()!=reviews.keys():
        raise ValueError("Unexpected adjudicated decision")
    counts=Counter(roots.values())
    tp,fp=counts["TP"],counts["FP"]
    print(json.dumps(dict(registry_version=236,TP=tp,FP=fp,Other_TP=counts["Other_TP"],pending=counts["pending"],
                          FN=len(cfg["targets"])-tp,precision=tp/(tp+fp),recall=tp/len(cfg["targets"]),
                          statuses=statuses,new=new,retained_roots=roots,
                          entries={p["id"]:r for (p,_),r in zip(rows,checks,strict=True)}),ensure_ascii=False,indent=2))
