"""Offline scoring of reviewed terminal answers; never imported in the model runner."""
import argparse
from collections import Counter
from pathlib import Path
import json
from hashlib import sha256

HERE=Path(__file__).resolve().parent
EXP=HERE.parent
ROOT=EXP.parent
BASE=EXP/"109-init-configuration-uses"

def read(p):
    return json.loads(p.read_bytes())

def evaluate(d):
    identity = {}
    for g in read(ROOT/"misc/dataset-workbench/canonical-finding-groups.v1.json")["groups"]:
        for case in g["source_cases"]:
            identity[case,g["finding_id"]] = (g["primary_case"],g["finding_id"])
    oracle={}
    for m in read(ROOT/"misc/planning/initialization-core-scope.json")["members"]:
        case=m["case_id"],m["finding_id"]
        oracle[identity.get(case,case)]=m["mechanism"]
    refs={r["task"]:r["candidate_refs"] for r in read(EXP/"99-initialization-audit/matrix.json")}
    sites={s["taskKey"]:s for e in read(EXP/"99-initialization-audit/syntax-fix/entries.json") for s in e["instances"]}
    before={x["task"]:x for x in read(BASE/"matrix.json")}
    labels=read(d/"review.json")
    rows=read(d/"results.json")
    assert len(rows)==len(before)==119 and {x["task"] for x in rows}==before.keys()
    assert {x["task"] for x in rows if x["final"]=="retain"}==labels.keys()
    hits, noise, matrix=set(),set(),[]
    for x in rows:
        k=x["task"]
        b=before[k]
        r=dict(task=k,index=b["index"],entry=b["entry"],baseline=b["final"],final=x["final"],routed=x["routed"],findings=[],unmatched=[])
        if k in labels:
            review=labels[k]
            assert review["sha256"]==sha256(x["reason"].encode()).hexdigest()
            tag,root=review["tag"],review["root"]
            r.update(tag=tag,root=root,note=review["note"])
            if tag=="match":
                pairs={identity.get(tuple(pair),tuple(pair)) for pair in refs[k]}
                assert pairs and all(oracle[pair]==int(root) for pair in pairs)
                r["findings"]=sorted(pairs)
                hits.update(pairs)
            elif tag=="fp":
                claims={(Path(p).parts[2],root) for p in sites[k]["paths"]}
                r["unmatched"]=sorted(claims)
                noise.update(claims)
            else:
                assert tag=="duplicate"
        matrix.append(r)
    assert len(oracle)==45
    controls=read(d/"control-results.json")
    receipts=[read(p) for p in (d/"receipts").glob("*-review.json")]
    assert len(receipts)==90 and all(r["status"] in ("completed","incomplete") for r in receipts)
    oldfp={tuple(claim) for row in before.values() for claim in row["unmatched"]}
    scores=dict(tp=len(hits),fp=len(noise),fn=len(oracle)-len(hits),precision=len(hits)/(len(hits)+len(noise)),recall=len(hits)/len(oracle),
        mechanisms=len({oracle[k] for k in hits}),missing=sorted(oracle.keys()-hits),new_fp=sorted(noise-oldfp),removed_fp=sorted(oldfp-noise),
        retained=sum(x["final"]=="retain" for x in rows),historical=dict(Counter(x["historical"] for x in rows)),
        controls_correct=sum(c["final"]==c["expected"] for c in controls),usage={k:sum(r["response"]["usage"][k] for r in receipts) for k in ("input_tokens","output_tokens","total_tokens")})
    return sorted(matrix,key=lambda x:x["index"]),scores

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("version")
    p.add_argument("--save",action="store_true")
    a=p.parse_args()
    d=HERE/a.version
    for name,value in zip(("matrix.json","scores.json"),evaluate(d)):
        dest=d/name
        if a.save and not dest.exists(): dest.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n")
        assert read(dest)==json.loads(json.dumps(value))
