"""Offline paired scoring; manual notes are never read by the model runner."""
import argparse
import gzip
from collections import Counter
from experiment import HERE, BASE, EXP, prepare, read, digest, freeze, outcome, summarize
from assessment import assess

def changes(old,new):
    return sorted(p for p in old["parameters"].keys() | new["parameters"].keys()
                  if old["parameters"].get(p,{}).get("verdict") != new["parameters"].get(p,{}).get("verdict"))

def preview():
    _,jobs = prepare()
    old = read(BASE/"full-scores.json")
    for p in sorted((HERE/"receipts").glob("*.json")):
        rec = read(p)
        if rec["status"]!="completed":
            continue
        key = p.stem
        row = summarize(jobs[key][0],outcome(rec).get("decisions",[]))
        before=old[key]
        diff=changes(before,row)
        if before["gt"] or diff:
            print(key,before["gt"] or ("CONTROL" if before["control"] else "-"),before["project"],before["entry"],
                  before["entry_verdict"],row["entry_verdict"],flush=True)
            for i in (diff or row["parameters"]):
                for label,ans in [("old",before),("new",row)]:
                    v = ans["parameters"].get(i,{})
                    print(label,i,v.get("reason","incomplete"))

def evaluate():
    old=read(BASE/"full-scores.json")
    new=read(HERE/"scores.json")
    oracle=read(HERE/"strict-review.json")
    baseline_review=read(BASE/"full-review.json")
    notes=read(HERE/"change-notes.json")
    m,tasks=prepare()
    assert digest(gzip.decompress((EXP/"71-forwarding-census/v4/registry-204.json.gz").read_bytes()))==m["registry_sha256"]
    assert set(old)==set(new)==set(tasks)
    rows={}
    for k,b in old.items():
        a=new[k]
        diff=changes(b,a)
        a_strict=oracle["strict"].get(k,{}).get("matched",False)
        b_strict=baseline_review["strict"].get(k,{}).get("matched",False)
        rows[k]=dict(project=a["project"],entry=a["entry"],gt=a["gt"],control=bool(a["control"]),
                     direct=any(o["kind"]=="direct-argument" for p in tasks[k][0]["parameters"]
                                for s in p["sites"] for o in s["observations"]),
                     v28=b["entry_verdict"],generic=a["entry_verdict"],v28_strict=b_strict,
                     generic_strict=a_strict,changed_parameters=diff,note=notes.get(k))
    changed={k for k,r in rows.items() if r["v28"]!=r["generic"] or r["changed_parameters"] or r["v28_strict"]!=r["generic_strict"]}
    assert set(notes)==changed,(set(notes)^changed)
    groups={}
    for label,selected in [("all",list(rows)),("direct",[k for k,r in rows.items() if r["direct"]]),
                           ("other",[k for k,r in rows.items() if not r["direct"]])]:
        groups[label]={}
        for arm in ["v28","generic"]:
            counts=Counter(rows[k][arm] for k in selected)
            strict=[k for k in selected if rows[k][arm+"_strict"]]
            groups[label][arm]=dict(verdicts=counts,strict_entries=len(strict),
                mechanisms=sorted(set(int(rows[k]["gt"]) for k in strict)),
                controls=Counter(rows[k][arm] for k in selected if rows[k]["control"]))
    return dict(generic_gate=assess(new,oracle,full=True),v28_gate=assess(old,baseline_review,full=True),
                groups=groups,transitions=Counter(r["v28"]+" -> "+r["generic"] for r in rows.values()),entries=rows)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["preview","write","verify"])
    action=parser.parse_args().action
    if action=="preview":
        preview()
    else:
        summary=evaluate()
        if action=="write":
            freeze(HERE/"comparison.json",summary)
        else:
            assert summary==read(HERE/"comparison.json")
        print(summary["groups"],summary["transitions"])
