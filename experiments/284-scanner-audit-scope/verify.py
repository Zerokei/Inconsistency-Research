"""Read-only verification of current scope snapshots, actual runs and receipt-backed root counts."""
from collections import Counter,defaultdict
from experiment import HERE, ROOT, GROUPS, CACHE, OLD, jobs, freeze, read, fingerprint, product_hash, digest, canonical
from scanner.review import review
from scanner.reporting import measures


def unordered(value):
    if isinstance(value,list): return sorted(map(unordered,value),key=canonical)
    if isinstance(value,dict): return {k:unordered(v) for k,v in value.items()}
    return value


def verify():
    manifest=read(HERE/"manifest.json")
    assert product_hash()==manifest["implementation"]
    for path,h in manifest["fingerprints"].items(): assert fingerprint(ROOT/path)==h,path
    inventory=read(OLD/"evaluation-roots.json")
    scores=read(HERE/"scores.json")
    locks=read(HERE/"scope-lock.json")
    assert locks["sources"]=={g:fingerprint(HERE/g/"index.json") for g in GROUPS}
    complete={}
    confirmed={}
    receipts=defaultdict(set)
    missing=defaultdict(set)
    packet_changes={}
    gaps=[]
    for g,j in jobs():
        id=g+"/"+j["id"]
        folder,pin=freeze(g,j)
        assert locks["jobs"][id]["input_sha256"]==folder.name
        if id not in scores["reports"]:
            gaps.append(id)
            continue
        ref=scores["reports"][id]
        report_path=HERE/ref["path"]
        assert report_path.parent.parent==folder,(id,"source pin")
        assert ref["sha256"]==fingerprint(report_path)
        assert read(folder/"pin.json")==pin
        report=read(report_path)
        settings=report["run_config"]
        assert report["sources"]==pin["sources"] and settings["input_config_sha256"]==pin["config_sha256"]
        assert settings["source_selection"]["kind"]=="audit_scope" and settings["source_selection"]["sha256"]==pin["inputs"]["scope"]
        assert settings["taint_max_output_tokens"]==20000 and settings["taint_budget_policy"]=="unified"
        assert report["implementation_sha256"]==manifest["implementation"] and set(report["detectors"])==set(manifest["detectors"])
        assert report["run_config_sha256"]==digest(canonical(settings))
        initial=read(folder/"initial/report.json")["detectors"] if report_path.parent.name=="final" else report["detectors"]
        for d,stage in report["detectors"].items():
            before,after=initial[d]["items"],stage["items"]
            def entry(v): return (v["path"],v["line"],v["contract"],v["entry"])
            old_tasks=Counter((entry(v),v["review_task_id"]) for v in before)
            new_tasks=Counter((entry(v),v["review_task_id"]) for v in after)
            if old_tasks!=new_tasks:
                def packet_contents(items):
                    return Counter((entry(v),digest(canonical(unordered(v.get("task"))))) for v in items)
                packet_changes[id+"/"+d]={"old_only":sum((old_tasks-new_tasks).values()),
                         "new_only":sum((new_tasks-old_tasks).values()),
                         "entry_and_order_independent_task_content_equal":packet_contents(before)==packet_contents(after)}
            assert stage["counts"]==measures(stage["items"]),(id,d,"counts")
            for i,item in enumerate(stage["items"]):
                state,trail,answer=review(d,item,CACHE,False)
                assert (state,answer)==(item["status"],item["answer"]),(id,d,i,"requires fresh CLI replay")
                assert [(s["stage"],s.get("request_sha256")) for s in trail]==[(s["stage"],s.get("request_sha256")) for s in item["stages"]]
                if state=="confirmed": confirmed[id+"/"+d+"/"+str(i)]=set(j["cases"])
                for s in trail:
                    if s.get("source")=="cache": receipts[s["stage"]].add(s["request_sha256"])
                    elif s.get("status")=="missing_receipt":missing[s["stage"]].add(s["request_sha256"])
        complete[id]=all(d["status"]=="complete" for d in report["detectors"].values())
    assert set(complete)==set(scores["reports"])
    assert not gaps and not any(missing.values()), (gaps,{s:len(v) for s,v in missing.items()})
    assert not scores["alerts_awaiting_root_review"] and not read(HERE/"review-queue.json")
    assert set(scores["roots"])==set(inventory["roots"])
    for rid,row in scores["roots"].items():
        ref=inventory["roots"][rid]
        rr={ref["cohort"]+"/"+f.rsplit("/",1)[0] for f in ref["findings"]}
        assert rr==set(row["cases"])
        assert (row["status"]=="matched")==bool(row["evidence"])
        for alert in row["evidence"]:
            assert alert in confirmed and rr & confirmed[alert],(rid,alert)
        if row["status"]=="unmatched": assert not row["issues"]
    for name,s in scores["statistics"].items():
        assert s["matched"]+s["unmatched"]+s["unresolved"]==s["total"],name
    used=set().union(*receipts.values())
    new=set()
    outcomes=Counter()
    for file in (HERE/"passes").glob("*/*.json"):
        if file.name=="summary.json": continue
        log=read(file)
        outcomes[log.get("source",log.get("status","unknown"))]+=1
        if log.get("source")=="live": new.add(log["request_sha256"])
    return {"reports_verified":len(complete),"complete_reports":sum(complete.values()),"jobs_without_report":gaps,
            "roots_verified":len(scores["roots"]),"confirmed_alerts_awaiting_root_review":scores["alerts_awaiting_root_review"],
            "task_id_changes_between_cli_passes":packet_changes,
            "confirmed_alerts":len(confirmed),"distinct_receipts":{s:len(v) for s,v in receipts.items()},
            "receipt_sources":{"historical_receipts_used":len(used-new),"new_receipts_used":len(used&new),
                               "new_receipts_outside_final_inputs":len(new-used),"logged_stage_outcomes":dict(outcomes)},
            "missing":{s:len(v) for s,v in missing.items()},
            "score_sha256":fingerprint(HERE/"scores.json"),"scope_indexes":{g:fingerprint(HERE/g/"index.json") for g in GROUPS}}


if __name__=="__main__":
    import json
    print(json.dumps(verify(),indent=2,ensure_ascii=False))
