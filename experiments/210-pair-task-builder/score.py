"""Compare archived receipts without issuing any requests; pending rows retain their status."""
import argparse
from collections import Counter
import gzip
import json
from pair_review import ARMS, ARCHIVE, FINAL_STATUSES, HERE, MANIFEST, PRIOR, evaluate, lines, materials, read, transport


def model_usage(digests):
    totals=Counter()
    for digest in dict.fromkeys(digests):
        for journal in (HERE/"receipts", PRIOR/"receipts", PRIOR/"output-limit/receipts"):
            path=journal/(digest+"-taint.json")
            if not path.exists():
                continue
            receipt=read(path)
            assert receipt["request_sha256"]==digest
            for attempt in receipt["attempts"]:
                if "raw_response" not in attempt:
                    continue
                usage=json.loads(attempt["raw_response"]).get("usage") or {}
                for key in ("input_tokens","output_tokens"):
                    totals[key]+=usage.get(key,0)
            break
    return dict(totals)


def summarize(rows):
    completed=[r for r in rows if r["status"]=="completed"]
    pending=sum(r["status"] not in FINAL_STATUSES for r in rows)
    alarms=[r for r in completed if r["verdict"]=="confirmed"]
    positive=[r for r in alarms if r["gt"]]
    possible={r["gt"] for r in rows if r["gt"]}
    hits={r["gt"] for r in positive}
    return dict(pairs=len(rows),completed=len(completed),pending=pending,invalid_or_incomplete=len(rows)-len(completed)-pending,tp=len(positive),
                fp=len(alarms)-len(positive),other_tp=0,confirmed_gt=sorted(hits,key=int),
                precision=len(positive)/len(alarms) if alarms else None,
                reachable_gt=len(possible),recall=len(hits)/len(possible) if possible and not pending else None,
                fn=len(possible-hits) if not pending else None,
                input_tokens=sum(r.get("usage",{}).get("input_tokens",0) for r in rows),
                output_tokens=sum(r.get("usage",{}).get("output_tokens",0) for r in rows),
                verdicts=dict(Counter(r["verdict"] for r in completed)))


def reports():
    manifest=read(MANIFEST)
    assert transport.digest(PRIOR/"judgments.json")==manifest["evaluation_reference_sha256"]
    assert transport.digest(PRIOR/"results.json")==manifest["baseline_results_sha256"]
    prior=read(PRIOR/"results.json")
    labels=read(PRIOR/"judgments.json")
    parent=HERE.parent/"203-guarded-write-pair-volume"
    development=set(read(parent/"summary.json")["development_replay"])
    queue=read(HERE.parent/"205-all-pair-review/queue.json")
    packets=json.loads(gzip.decompress(ARCHIVE.read_bytes()))
    rows=[]
    def scored(result,arm):
        i=result["pair"]-1
        return dict(pair=i+1,arm=arm,status=result["status"],verdict=result.get("verdict"),
                    gt=labels[i]["gt"],development=bool(development.intersection(queue[i]["cases"])),
                    previous=prior[i]["verdict"])
    for result,original in zip(prior,read(PRIOR/"manifest.json")["requests"],strict=True):
        rows.append({**scored(result,"baseline"),"usage":model_usage([original,result["request"]])})
    for job in materials():
        result=evaluate(job,False)
        row=scored(result,result["arm"])
        row["usage"]=model_usage([job[0]["sha256"], result["request"]])
        i=row["pair"]-1
        original=lines(packets[i]["roles"])
        enlarged=lines(job[1])
        cited=set(result.get("answer",{}).get("source_lines",[]))
        # Legacy schema stores bare line numbers. Multiple source units can share them.
        row["new_citations"]=[dict(unit=u,line=n,ambiguous=sum(k==n for _,k in enlarged)>1)
                              for u,n in sorted(enlarged.keys()-original.keys()) if n in cited]
        row["input_bytes"]=job[0]["input_bytes"]
        row["new_source_lines"]=job[0]["new_source_lines"]
        rows.append(row)
    summaries={}
    for arm in ("baseline",*ARMS):
        group=[r for r in rows if r["arm"]==arm]
        summaries[arm]=dict(all=summarize(group),development=summarize([r for r in group if r["development"]]),
                            outside=summarize([r for r in group if not r["development"]]))
    return dict(summary=summaries,rows=rows)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--freeze",action="store_true")
    args=cli.parse_args()
    report=reports()
    dest=HERE/"scores.json"
    if args.freeze:
        if any(r["status"] not in FINAL_STATUSES for r in report["rows"]):
            raise SystemExit("Incomplete cohort: final scores cannot be frozen")
        if not dest.exists():
            transport.write_once(dest,report)
    if dest.exists():
        assert read(dest)==report
    print(json.dumps(report["summary"],ensure_ascii=False,indent=2))
