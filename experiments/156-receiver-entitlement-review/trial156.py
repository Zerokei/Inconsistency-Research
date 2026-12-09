"""A narrow evidentiary check for open first-pass findings, without new alarms."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
from pathlib import Path
from runpy import run_path
import sys

HERE=Path(__file__).resolve().parent
PREV=HERE.parent/"152-receiver-claim-review"
ROOT=HERE.parents[1]
sys.path.insert(0,str(PREV))
from review_claims import api,taint
base=run_path(str(PREV/"trial.py"))
oldgate=run_path(str(PREV/"review_claims.py"))


def jobs():
    rows=[]
    for p,claims,h in base["jobs"]():
        verdict=oldgate["review"](p,claims)
        opened={k:v for k,v in claims.items() if verdict.get("answer",{}).get(k,{}).get("judgment")=="open"}
        if opened:
            rows.append((p,opened))
    return rows


def body(p,items):
    one=taint.record({"decision":{"type":"string","enum":["grounded","undetermined","unestablished_right"]},
        "basis":{"type":"string"},"evidence":{"type":"array","items":{"type":"string","enum":[e["id"] for e in p["evidence"]]}}})
    cfg=dict(model="gpt-6-luna",effort="high",max_output_tokens=10000)
    return api.encode(api.payload({"packet":p,"propositions":items},(HERE/"prompt.txt").read_text(),cfg,taint.record({k:one for k in items})))


def classify(p,items,live=False,directory=HERE):
    b=body(p,items)
    api.HERE=directory
    rec=api.request(api.sha(b),"entitlement",b,not live)
    r={"status":rec["status"],"sha256":api.sha(b)}
    if r["status"]!="completed":return r
    a=rec["answer"]
    available={e["id"] for e in p["evidence"]}
    if not isinstance(a,dict) or set(a)!=set(items):return {**r,"status":"invalid_answer"}
    for v in a.values():
        if (not isinstance(v,dict) or set(v)!={"decision","basis","evidence"}
                or v["decision"] not in {"grounded","undetermined","unestablished_right"}
                or not isinstance(v["basis"],str) or not v["basis"].strip()
                or not isinstance(v["evidence"],list) or not v["evidence"]
                or any(i not in available for i in v["evidence"])):
            return {**r,"status":"invalid_answer"}
    return {**r,"answer":a}


def config(rows):
    prev=api.read(PREV/"manifest.json")
    paths=[PREV/"results.json",PREV/"manifest.json",HERE/"trial156.py",HERE/"prompt.txt",
           base["BASE"]/"packets.json.gz",base["BASE"]/"results.json"]
    return dict(experiment=156,registry_version=236,registry_sha256=prev["registry_sha256"],
                registry_snapshot=prev["registry_snapshot"],source_inventory=prev["source_inventory"],targets=prev["targets"],
                selection="152 保守版所有二审 open 的效果。运行端从已冻结的中性任务和模型原始回执提取命题，不读人工标签。",
                question="仅对不确定主张区分源代码已建立的权益与另行假定的利益归属，是否能减少误报且保留 TP？",
                policy="仅撤回明确选择 unestablished_right 的效果。无法裁决及技术失败保留初判；仅当同一根因的所有效果都撤回才移出计分。",
                scoring="保留 152 的其他全部决定和 149 的效果到根因映射；Other_TP 单列。",
                budget="每个触发的入口一次 gpt-6-luna、高推理、10k，无语义重试，四并发。",
                hashes={str(p.relative_to(ROOT)):api.sha(p.read_bytes()) for p in paths},
                requests={p["id"]:{"hash":api.sha(body(p,c)),"keys":list(c)} for p,c in rows})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("freeze","run","verify","score"))
    args=parser.parse_args()
    rows=jobs()
    cfg=config(rows)
    if args.action=="freeze":
        api.write_once(HERE/"manifest.json",cfg)
        sys.exit()
    if cfg!=api.read(HERE/"manifest.json"):raise ValueError("Inputs changed")
    if args.action=="run":
        receipts=HERE/"receipts"; receipts.mkdir(exist_ok=True)
        with (receipts/".lock").open("a") as lock, ThreadPoolExecutor(max_workers=4) as pool:
            fcntl.flock(lock,fcntl.LOCK_EX); results=list(pool.map(lambda r:classify(*r,live=True),rows))
    else:
        results=[classify(*row) for row in rows]
    if args.action!="score":
        print(Counter(r["status"] for r in results))
        sys.exit()
    recorded=api.read(PREV/"results.json")
    removed={(x["task"],x["claim"]) for x in recorded["primary"]["removed_claims"]}
    new=[]
    for (p,c),r in zip(rows,results,strict=True):
        new.extend((p["id"],k) for k,v in r.get("answer",{}).items() if v["decision"]=="unestablished_right")
    roots={}
    for row in api.read(base["BASE"]/"results.json")["entries"]:
        for i,eff in enumerate(row["effects"]):
            key=(row["task_id"],f"p{i}")
            if eff["verdict"]=="confirmed" and key not in removed and key not in new:
                roots[eff["root"]]=eff["label"]
    ct=Counter(roots.values())
    print(json.dumps(dict(registry_version=236,TP=ct["TP"],FP=ct["FP"],Other_TP=ct["Other_TP"],FN=len(cfg["targets"])-ct["TP"],
                    precision=ct["TP"]/(ct["TP"]+ct["FP"]),recall=ct["TP"]/len(cfg["targets"]),
                    retained_roots=roots,withdrawn=new,checks={p["id"]:r for (p,c),r in zip(rows,results,strict=True)}),indent=2,ensure_ascii=False))
