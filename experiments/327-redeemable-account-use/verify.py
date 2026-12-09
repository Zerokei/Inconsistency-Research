"""Compare all prior decisions to the new end-to-end CLI runs and rescore the controls."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys
from control import controls
HERE=Path(__file__).resolve().parent
EX=HERE.parent
ROOT=EX.parent
PREV=EX/"324-scanner-authorization-graph"
BASE=EX/"325-direct-root-baseline"
sys.path.insert(0,str(PREV))
# Historical score.py imports replay.py from its own experiment.
from score import read, encode, score, classify

def unpack(path):
    return json.loads(gzip.decompress(path.read_bytes()))

def run(folder):
    prior=unpack(PREV/"runs.json.gz")
    panel=list(prior)
    prior.update(unpack(BASE/"supplement.json.gz"))
    if folder:
        current={}
        for job in prior:
            d=folder/job
            report=read(d/"report.json")
            current[job]=dict(sources=report["sources"],compiler=report["compiler"],implementation=report["implementation_sha256"],
                              stages={k:{"status":v["status"],"issues":v["issues"]} for k,v in report["detectors"].items()},
                              **read(d/"authorization-graphs.json"))
    else:
        current=unpack(HERE/"runs.json.gz")
    reference=read(BASE/"results.json")
    delta=[]
    unchanged=0
    for job,new in current.items():
        old=prior[job]
        for k in ("sources","compiler","semantic_requests","stages"):
            assert old[k]==new[k],(job,k)
        for a,b in zip(old["entries"],new["entries"],strict=True):
            for key in a.keys()-{"decisions"}:
                assert a[key]==b[key],(job,a["entry"],key)
            additions=[d for d in b["decisions"] if d["kind"]=="redeemable debit"]
            assert a["decisions"]==[d for d in b["decisions"] if d["kind"]!="redeemable debit"],(job,a["entry"])
            unchanged+=len(a["decisions"])
            for d in additions:
                assert classify(d["graph"])=={"feasible":True,"risk":[True]}
                delta.append(dict(job=job,entry=b["entry"],site=d["site"],object=d["operands"]["object"],
                                  proof=d["redemption_evidence"]))
    frozen=score({k:current[k] for k in panel})
    prior_score=read(PREV/"results.json")
    for key in ("core","strict_roots","evidence","controls","legal_debits","credits","payees","anonymous_compatibility"):
        assert prior_score[key]==frozen[key],key
    target=next(r for r in reference["roots"] if r["root"]=="34")
    assert delta and all(d["job"].split("--")[0] in target["scenarios"] and d["object"]=="A0" and
                         any(e["bytecode"] and e["entry"]==d["entry"] for e in target["entries"]) and
                         d["entry"]["signature"]=="releaseCoin(address)" and d["site"][:2]==["BEP20Token.sol",396] and
                         any(p["read"][:2]==["BEP20Token.sol",867] and p["consume"][1]==873 and p["payment"][1]==896
                             and p["clear"]==d["site"] for p in d["proof"]) for d in delta)
    statuses={r["root"]:("source_bytecode" if r["root"]=="34" else r["status"]) for r in reference["roots"]}
    result=dict(runs=len(current),implementation=list(sorted({v["implementation"] for v in current.values()})),
                unchanged_decisions=unchanged,delta=delta,statuses=dict(Counter(statuses.values())),roots=statuses,
                legal_debits=frozen["legal_counts"],controls=controls())
    assert len(result["implementation"])==1
    if folder:
        (HERE/"runs.json.gz").write_bytes(gzip.compress(encode(current),mtime=0))
        (HERE/"results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    else:
        assert result==read(HERE/"results.json")
        for rel,expected in read(HERE/"manifest.json")["sha256"].items():
            assert hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==expected,rel
    print(result["statuses"],"added",len(delta),"previous",unchanged)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--freeze",type=Path)
    run(p.parse_args().freeze)
