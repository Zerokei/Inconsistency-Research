"""Verify frozen inputs, each receipt identity and every report's current decision trail."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys

from run import ROOT, HERE, RUNS, CACHE, SCANNER, read, write

sys.path.insert(0,str(SCANNER))
from scanner import review
from scanner.source import canonical, digest


def verify():
    manifest=read(HERE/"manifest.json")
    for file,sha in manifest["fingerprints"].items():
        if digest((ROOT/file).read_bytes())!=sha:
            raise ValueError("Frozen input differs: "+file)
    plan=read(HERE/"plan.json")
    receipts=Counter()
    usage=defaultdict(Counter)
    indexed=set()
    read_back=set()
    for path in CACHE.glob("*/*.json"):
        record=read(path)
        body=record["request"]
        stage="decider" if body["model"]==review.DEC_MODEL else "taint"
        # Cache JSON preserves values but sorts keys. Recompute the actual wire bytes
        # below through the selected detector's request builder, with its field order.
        if digest(canonical(body))!=path.parent.name or record["wire_sha256"]!=path.stem:
            raise ValueError("Receipt fingerprint mismatch: "+str(path))
        indexed.add(path.stem)
        if stage=="taint" and (body["model"]!=manifest["model_budget"]["taint"] or
                                body["max_output_tokens"]!=manifest["model_budget"]["max_output_tokens_per_request"]):
            raise ValueError("Unexpected Taint configuration")
        receipts[stage]+=1
        data=record["response"].get("usage") or {}
        for field in ("input_tokens","output_tokens"):
            usage[stage][field]+=data.get(field,0)
    stages=Counter()
    stale=[]
    defaults=Counter()
    report_hashes={}
    outstanding={}
    matched_states=0
    for cohort,cases in plan["cases"].items():
        for cid,case in cases.items():
            for job in case["jobs"]:
                rel=Path(cohort)/cid/job["id"]
                path=RUNS/rel/"report.json"
                report=read(path)
                report_hashes[str(rel)] = digest(path.read_bytes())
                if report["implementation_sha256"]!=manifest["scanner_implementation_sha256"] or set(report["detectors"])!=set(plan["detectors"]):
                    raise ValueError("Not the pinned Scanner: "+str(rel))
                changed=False
                for detector,stage in report["detectors"].items():
                    stages[stage["status"]]+=1
                    for item in stage["items"]:
                        status,trail,answer=review.review(detector,item,CACHE,False)
                        read_back.update(s["request_sha256"] for s in trail if s.get("source")=="cache")
                        defaults[status]+=1
                        if (status,trail,answer)!=(item["status"],item["stages"],item["answer"]):
                            changed=True
                        else:
                            matched_states+=1
                        if status=="missing_receipt" and trail:
                            s=trail[-1]
                            path=CACHE/s["cache_key"]/(s["request_sha256"]+".pending")
                            outstanding[s["request_sha256"]]={"stage":s["stage"],"awaiting_receipt":path.is_file()}
                if changed:stale.append(str(rel))
    auth=read(HERE/"authorized-retry.json")["requests"]
    recovered=[w for w,r in auth.items() if (CACHE/r["cache_key"]/(w+".json")).is_file()]
    last=read(HERE/"authorized-retry-remaining.json")["requests"]
    if set(auth) & set(last) or not {p.name for p in (HERE/"authorized-retry-attempts").iterdir()} <= auth.keys() | last.keys():
        raise ValueError("Retry markers outside approved scope")
    last_recovered=sum((CACHE/r["cache_key"]/(w+".json")).is_file() for w,r in last.items())
    return {"registry_version":405,"production_packages":sum(len(c["jobs"]) for rows in plan["cases"].values() for c in rows.values()),
            "implementation_sha256":manifest["scanner_implementation_sha256"],"verified_unique_receipts":dict(receipts),
            "tokens_in_unique_receipts":dict(usage),"detector_execution":dict(stages),"current_item_verdicts":dict(defaults),
            "reproduced_report_items":matched_states,"reports_needing_refresh":stale,"outstanding_requests":outstanding,
            "cache_entries_not_reached":sorted(indexed-read_back),"initial_37_recovered":len(recovered),
            "remaining_7_recovered":last_recovered, "report_set_sha256":digest(canonical(report_hashes)),
            "adjudication_sha256":{p.name:digest(p.read_bytes()) for p in sorted(HERE.glob("judgments-*.json"))}}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--save",action="store_true",help="Write verification.json after the final offline replay")
    a=p.parse_args()
    result=verify()
    if a.save:
        write(HERE/"verification.json",result)
    print({k:v for k,v in result.items() if k not in ("outstanding_requests","reports_needing_refresh")})
    print("Reports needing refresh:",len(result["reports_needing_refresh"]),"Outstanding requests:",len(result["outstanding_requests"]))
