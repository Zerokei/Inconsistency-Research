"""Verify the frozen result, baseline parity and the original-IR-only ablation."""
import argparse
import json
from evaluate import HERE, main, put, read, sha, wire

def verify():
    result=main()
    assert json.loads(wire(result))==read(HERE/"results.json")
    sites=read(HERE/"sites.json")
    refs=read(HERE/"reference.json")
    packets=read(HERE/"requests.json")
    receipts=HERE/"receipts"
    assert {p.stem for p in receipts.glob("*.json")}==set(packets)
    for key,body in packets.items():
        assert sha(wire(body))==key
    ablation=[]
    for r,s,ref in zip(result["rows"],sites,refs,strict=True):
        job=s["job"]
        baseline=read(HERE.parent/"314-role-graph-local-account-index"/"runs"/job/"01-solve.json.gz")
        entries=[e for g in baseline["groups"] for e in g["entries"] if e["ir"]==r["ir"]
                 and e["signature"]==r["entry"] and e["host_file"]==r["file"] and e["host"]==s["host"]]
        e,=entries
        local=[q for q in e["claims"] if q["kind"]=="ledger_credit" and q["at"][:2]==[r["file"],r["line"]]]
        assert [q["verdict"] for q in local]==([] if r["baseline"]["verdict"]=="no_obligation" else [r["baseline"]["verdict"]])
        # With the legacy candidate front end an absent push cannot be classified;
        # every other site's comparison contains the same single selected write.
        ablation.append(r["baseline"]["verdict"] if r["recovered_append"] else r["slice"]["verdict"])
    return dict(verdicts=ablation,gt=sorted({root for (root,_,_),v in zip(refs,ablation) if root in (13,31) and v=="risk"}),
                fp_sites=[i for i,((root,_,_),v) in enumerate(zip(refs,ablation),1) if root is None and v=="risk"])
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--freeze",action="store_true")
    args=p.parse_args()
    ablation=verify()
    hashes={p.stem:sha(p.read_bytes()) for p in sorted((HERE/"receipts").glob("*.json"))}
    for filename,value in (("original-ir-decider.json",ablation),("receipt-hashes.json",hashes)):
        if args.freeze: put(HERE/filename,value)
        else: assert value==read(HERE/filename)
    print("314 parity, receipts and Z3 replay verified.",ablation)
