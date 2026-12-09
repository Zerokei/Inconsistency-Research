"""Fresh repeat of the two frozen policies, retaining every completed draw."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
from pathlib import Path
from runpy import run_path
import sys

HERE=Path(__file__).resolve().parent
P152=HERE.parent/"152-receiver-claim-review"
P157=HERE.parent/"157-receiver-right-before-effect"
sys.path.insert(0,str(P152))
from review_claims import api,review,request
baseline=run_path(str(P152/"trial.py"))
temporal=run_path(str(P157/"trial157.py"))


def manifest(rows):
    old=api.read(P157/"manifest.json")
    files=[P152/"manifest.json",P157/"manifest.json",P157/"trial157.py",P157/"prompt.txt",P152/"review_claims.py",
           P152/"prompt.txt",HERE/"repeat.py",baseline["BASE"]/"results.json"]
    return dict(experiment=158,registry_version=236,registry_sha256=old["registry_sha256"],registry_snapshot=old["registry_snapshot"],
                source_inventory=old["source_inventory"],targets=old["targets"],question="保持 149 一阶段回执不变，152、157 两个策略的增益在第二次独立提交中能否复现？",
                selection="保留同一 32 项全部一阶段输出；复核所有 14 个含确认项的入口；仅在本次二审含 open 时运行冻结的 157 第三审。",
                budget="先进行 14 次同哈希新提交；最多另 14 次条件三审；gpt-6-luna/high/10k。每项仅一次，不从两次中挑选更好裁决。",
                scoring="分别报告两次 152、157 的根因结果，以及相同主张的裁决一致数；状态异常保留上阶段并单列。重复提交不保证统计独立，不估算独立项目误差。",
                hashes={str(p.relative_to(HERE.parents[1])):api.sha(p.read_bytes()) for p in files},
                requests={p["id"]:api.sha(request(p,claims)) if claims else None for p,claims,h in rows})


def run(row, live):
    p,claims,h=row
    second=review(p,claims,live,HERE)
    opened={k:claims[k] for k,v in second.get("answer",{}).items() if v["judgment"]=="open"}
    third=temporal["check"](p,opened,live,HERE) if opened else {"status":"not_applicable"}
    return second,third


def score(rows,checks):
    truth=api.read(baseline["BASE"]/"results.json")
    before=api.read(P152/"results.json")
    temporal_before=api.read(P157/"results.json")
    order={p["id"]:(c,h,sec,third) for (p,c,h),(sec,third) in zip(rows,checks,strict=True)}
    roots152,roots157={},{}
    agree=Counter()
    for entry in truth["entries"]:
        tid=entry["task_id"]
        claims,primary,sec,third=order[tid]
        if entry["request_sha256"]!=primary:
            raise ValueError("Unexpected primary receipt")
        for i,e in enumerate(entry["effects"]):
            if e["verdict"]!="confirmed":continue
            k=f"p{i}"
            if claims[k]!=e["effect"]:raise ValueError("Different proposition")
            s=sec.get("answer",{}).get(k,{}).get("judgment")
            t=third.get("answer",{}).get(k,{}).get("judgment")
            old=before["reviews"][tid].get("answer",{}).get(k,{}).get("judgment")
            old3=temporal_before["checks"].get(tid,{}).get("answer",{}).get(k,{}).get("judgment")
            if s is not None and old is not None:
                agree["second_compared"]+=1;agree["second_same"]+=int(old==s)
            if t is not None and old3 is not None:
                agree["third_compared"]+=1;agree["third_same"]+=int(old3==t)
            if s!="refuted":
                roots152[e["root"]]=e["label"]
                if s!="open" or t not in {"open","refuted"}:
                    roots157[e["root"]]=e["label"]
    summary={}
    for name,roots in (("repeat152",roots152),("repeat157",roots157)):
        count=Counter(roots.values());tp,fp=count["TP"],count["FP"]
        summary[name]=dict(TP=tp,FP=fp,Other_TP=count["Other_TP"],FN=truth["family_targets"]-tp,
                           precision=tp/(tp+fp),recall=tp/truth["family_targets"],retained_roots=roots)
    return dict(registry_version=236,**summary,agreement=agree,
                second_status=Counter(s["status"] for s,t in checks),third_status=Counter(t["status"] for s,t in checks),
                checks={p["id"]:dict(second=s,third=t) for (p,c,h),(s,t) in zip(rows,checks,strict=True)})


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action",choices=("freeze","run","verify","score"))
    args=ap.parse_args()
    rows=baseline["jobs"]()
    cfg=manifest(rows)
    if args.action=="freeze":
        api.write_once(HERE/"manifest.json",cfg)
        sys.exit()
    if cfg!=api.read(HERE/"manifest.json"): raise ValueError("Frozen settings differ")
    if args.action=="run":
        receipts=HERE/"receipts";receipts.mkdir(exist_ok=True)
        with (receipts/".lock").open("a") as lock,ThreadPoolExecutor(max_workers=4) as pool:
            fcntl.flock(lock,fcntl.LOCK_EX)
            checks=list(pool.map(lambda r:run(r,True),rows))
    else:
        checks=[run(r,False) for r in rows]
    report=score(rows,checks)
    if args.action=="score":print(json.dumps(report,ensure_ascii=False,indent=2))
    else:print(report["second_status"],report["third_status"])
