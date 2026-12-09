"""Paired claim review on the frozen, fully completed 149 queue."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import gzip
import json
from runpy import run_path

from review_claims import HERE,api,propositions,request,review

BASE = HERE.parent/"149-receiver-declaration-evidence"
ROOT = HERE.parents[1]


def jobs():
    previous = run_path(str(BASE/"replay.py"))
    items = []
    for packet,body,loc in previous["selected_jobs"](True):
        result = previous["decide"](packet,body,loc,False)
        if result["status"] != "completed":
            raise ValueError("Missing primary receipt")
        items.append((packet,propositions(result["answer"]),result["request_sha256"]))
    return items


def manifest(rows):
    old = api.read(BASE/"manifest.json")
    files = [BASE/"packets.json.gz",BASE/"results.json",BASE/"manifest.json",HERE/"review_claims.py",
             HERE/"prompt.txt",HERE/"trial.py",HERE.parent/"119-source-authorization-workload/inventory.json"]
    return dict(experiment=152,registry_version=236,registry_sha256=old["registry_sha256"],
                registry_snapshot=old["registry_snapshot"],source_inventory=old["source_inventory"],
                targets=old["targets"],selection="实验 149 同一队列全部 32 项；已有模型确认的效果才触发一次源码复核。仅发送中性包及模型给出的效果表述，无人工裁决或 GT。",
                question="独立核对受保护对象及来源职责能否消除 FP，保留 149 的既有命中？",
                budget="每个含候选命题的入口一次，最多四个并发；gpt-6-luna/high，10k，不对语义结果重试。",
                policies={"primary":"refuted 才撤回；open 或技术失败时保留原报警并标明状态。",
                          "secondary":"仅在新裁决有效时，将 open 也列待证；技术失败仍用原报警。"},
                scoring="复核仅能撤回或保留初判。先在每个效果上应用规则，再沿用冻结人工根因去重。独立报告技术有效率、工程回退和 Other_TP，不把回退算作复核成功。",
                hashes={str(p.relative_to(ROOT)):api.sha(p.read_bytes()) for p in files},
                requests={p["id"]:{"primary":h,"review":api.sha(request(p,c)) if c else None} for p,c,h in rows})


def score(rows, reviews):
    baseline = api.read(BASE/"results.json")
    truth = {r["task_id"]:r for r in baseline["entries"]}
    targets = api.read(HERE/"manifest.json")["targets"]
    if len(truth)!=len(rows) or set(truth)!={p["id"] for p,c,h in rows}:
        raise ValueError("Different evaluation cohort")
    out = {}
    for name,retract in (("primary",{"refuted"}),("secondary",{"refuted","open"})):
        roots, change = {}, []
        for (p,claims,primary_hash), check in zip(rows,reviews,strict=True):
            row = truth[p["id"]]
            if row["request_sha256"]!=primary_hash:
                raise ValueError("Different primary result")
            for i,effect in enumerate(row["effects"]):
                if effect["verdict"]!="confirmed":
                    continue
                key=f"p{i}"
                if claims[key]!=effect["effect"]:
                    raise ValueError("Different proposition")
                verdict = check.get("answer",{}).get(key,{}).get("judgment")
                if verdict in retract:
                    change.append(dict(task=p["id"],claim=key,root=effect["root"],label=effect["label"],judgment=verdict))
                else:
                    roots[effect["root"]]=effect["label"]
        counts=Counter(roots.values())
        tp,fp=counts["TP"],counts["FP"]
        out[name]=dict(TP=tp,FP=fp,Other_TP=counts["Other_TP"],FN=len(targets)-tp,
                       precision=tp/(tp+fp) if tp+fp else None,recall=tp/len(targets),
                       retained_roots=roots,removed_claims=change)
    return dict(registry_version=236,baseline=baseline["revised"],review_status=dict(Counter(r["status"] for r in reviews)),
                reviews={p["id"]:r for (p,_,_),r in zip(rows,reviews,strict=True)},**out)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("freeze","run","verify","score"))
    args=parser.parse_args()
    rows=jobs()
    cfg=manifest(rows)
    if args.action=="freeze":
        api.write_once(HERE/"manifest.json",cfg)
    else:
        if cfg!=api.read(HERE/"manifest.json"):
            raise ValueError("Frozen configuration differs")
        if args.action=="run":
            receipts=HERE/"receipts"
            receipts.mkdir(exist_ok=True)
            with (receipts/".lock").open("a") as lock, ThreadPoolExecutor(max_workers=4) as pool:
                fcntl.flock(lock,fcntl.LOCK_EX)
                reviews=list(pool.map(lambda job:review(job[0],job[1],True),rows))
        else:
            reviews=[review(p,c) for p,c,h in rows]
        if args.action=="score":
            print(json.dumps(score(rows,reviews),ensure_ascii=False,indent=2))
        else:
            print(Counter(r["status"] for r in reviews))
