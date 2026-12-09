"""Score only registered historical roots after detection. Overlap alone never establishes a TP."""
from collections import Counter, defaultdict
from experiment import HERE, OLD, ROOT, CACHE, GROUPS, canonical, digest, read, write, jobs, fingerprint, file_arg
from receipts import active_reports
from coordinates import locate, inherited_entries, in_production
from scanner.review import review
from scanner.evidence import SourceIndex, citations
import sys
sys.path.append(str(OLD))
from evaluation import local_overlaps, SCOPES, ANCHOR_ROLES


def signature(det, item, report):
    hashes = {s["path"]:s["sha256"] for s in report["sources"]}
    return digest(canonical([det,item["review_task_id"],hashes[item["path"]],item["contract"],item["entry"],
                             item["line"],item["answer"]]))


def old_index():
    result = defaultdict(dict)
    lookup = {}
    for file in OLD.glob("judgments-*.json"): lookup.update(read(file))
    prior = read(OLD/"scores.json")["roots"]
    matched=defaultdict(set)
    for rid,r in prior.items():
        for aid in r["matched_alerts"]: matched[aid].add(rid)
    for file in sorted((OLD/"runs").glob("*/*/*/report.json")):
        report=read(file)
        cohort,cid=file.relative_to(OLD/"runs").parts[:2]
        for d,r in report["detectors"].items():
            for i,item in enumerate(r["items"]):
                if item["status"]!="confirmed": continue
                aid=digest(canonical([file.relative_to(ROOT).as_posix(),d,i,digest(canonical(item))]))
                decision=lookup.get(aid,{})
                original=lookup[decision["duplicate_of"]] if "duplicate_of" in decision else decision
                if not original.get("root_matching_complete",original.get("complete")): continue
                sig=signature(d,item,report)
                union=result[cohort+"/"+cid].setdefault(sig,{"roots":set(),"historical_alerts":[]})
                union["roots"].update(matched[aid])
                union["historical_alerts"].append(aid)
    return {c:{s:{**v,"roots":sorted(v["roots"])} for s,v in sigs.items()} for c,sigs in result.items()}


def score():
    histfile=HERE/"historical-judgments.json"
    if not histfile.exists(): write(histfile,old_index())
    history=read(histfile)
    inv=read(OLD/"evaluation-roots.json")
    old=read(OLD/"scores.json")["roots"]
    root_cases={k:{r["cohort"]+"/"+f.rsplit("/",1)[0] for f in r["findings"]} for k,r in inv["roots"].items()}
    registered=defaultdict(set)
    for rid,cc in root_cases.items():
        for c in cc: registered[c].add(rid)
    scope_gaps={}
    expected=defaultdict(set)
    for group,j in jobs():
        for c in j["cases"]: expected[c].add((group,j["id"]))
    for group in GROUPS:
        file=HERE/group/"index.json"
        if file.exists(): scope_gaps.update(read(file).get("gaps",{}))
    judgments={}
    for file in sorted(HERE.glob("reviewed-*.json")):
        for key,row in read(file).items():
            if key in judgments: raise ValueError("Duplicate human judgment "+key)
            judgments[key]=row
    reviewed=defaultdict(set)
    hits=defaultdict(set)
    observed=defaultdict(set)
    completed=defaultdict(set)
    unfinished=defaultdict(set)
    full_scopes=defaultdict(set)
    covered_refs=set()
    aligned=defaultdict(Counter)
    root_by_ref={(r["cohort"],f):rid for rid,r in inv["roots"].items() for f in r["findings"]}
    queue=[]
    report_ids={}
    status_counts=Counter()
    missing=set()
    missing_by_group=defaultdict(set)
    execution=Counter()
    for group,j,folder in active_reports():
        path=folder/"final/report.json"
        if not path.exists(): path=folder/"initial/report.json"
        report=read(path)
        tag=(group,j["id"])
        prod=[s for s in report["sources"] if s["role"]=="production"]
        build=file_arg(j,"build")
        sections=read(build).get("dependency_only_sections",{}) if build else {}
        inherited=inherited_entries(report,sections)
        report_ids["/".join(tag)]=dict(path=path.relative_to(HERE).as_posix(),sha256=fingerprint(path),cases=j["cases"],
                                       scope_kind=j["scope_kind"],scope_complete=j["complete"])
        full=all(d["status"]=="complete" for d in report["detectors"].values())
        index=None
        views={}
        for case in j["cases"]:
            cohort,cid=case.split("/")
            refcase=inv["cases"][cohort][cid]
            mapping=HERE/"evaluation"/"production-coordinates"/group/j["id"]/folder.name/(cid+".json")
            if not mapping.exists(): write(mapping,locate(j,report,refcase,sections,inherited))
            moved=read(mapping)
            covered_refs.update((case,f) for f in moved)
            for ref,finding in refcase["findings"].items():
                if any(p["role"] in ANCHOR_ROLES and p["sha256"]==s["sha256"] and
                       in_production(sections,inherited,s["path"],p["start_line"],p["end_line"])
                       for p in finding["locations"] for s in prod):
                    covered_refs.add((case,ref))
            views[case]={"findings":{f:{**v,"locations":[*v["locations"],
                        *({**r["scanned"],"role":r["registered"]["role"]} for r in moved.get(f,[]))]}
                        for f,v in refcase["findings"].items()}}
            observed[case].add(tag)
            if j["complete"]: full_scopes[case].add(tag)
            if full: completed[case].add(tag)
        for det,stage in report["detectors"].items():
            execution[stage["status"]]+=1
            for i,item in enumerate(stage["items"]):
                if item["status"]=="missing_receipt":
                    state,stages,answer=review(det,item,CACHE,False)
                    if state=="confirmed":
                        if index is None:
                            project=file_arg(j,"project")
                            index=SourceIndex([{**s,"text":(project/s["path"]).read_bytes().decode("utf-8")} for s in report["sources"]])
                        item={**item,"status":state,"stages":stages,"answer":answer}
                        item["citations"]=citations(det,item,index)
                    elif state!="missing_receipt":
                        item={**item,"status":state}
                    else:
                        item={**item,"stages":stages}
                status_counts[item["status"]]+=1
                for case in j["cases"]:
                    for ref,roles in local_overlaps({"entry_locations":item.get("entry_locations",[])},views[case]).items():
                        rid=root_by_ref.get((case.split("/")[0],ref))
                        if rid is not None and set(roles)&ANCHOR_ROLES and (case,ref) in covered_refs:
                            aligned[rid][item["status"]]+=1
                if item["status"]=="missing_receipt":
                    s=item["stages"][-1]
                    missing.add((s["stage"],s["request_sha256"]))
                    missing_by_group[group].add((s["stage"],s["request_sha256"]))
                if item["status"]!="confirmed": continue
                sig=signature(det,item,report)
                open_cases=[]
                hints={}
                for case in j["cases"]:
                    key=digest(canonical([case,sig]))
                    decision=judgments.get(key,history.get(case,{}).get(sig))
                    if decision is not None:
                        ids=set(decision["roots"])
                        if not ids<=registered[case]: raise ValueError("Judgment for different root/case "+key)
                        for rid in ids: hits[rid].add("/".join(tag)+"/"+det+"/"+str(i))
                        reviewed[case].add(key)
                    else:
                        unfinished[case].add(key)
                        open_cases.append([case,key])
                        hints[case]=local_overlaps(item,views[case])
                if open_cases:
                    queue.append(dict(report=path.relative_to(HERE).as_posix(),detector=det,index=i,
                                      signature=sig,cases=open_cases,location_hints=hints,answer=item["answer"]))
    root_rows={}
    for rid,ref in inv["roots"].items():
        cases=root_cases[rid]
        flags=set()
        for c in cases:
            if not expected[c] or c in scope_gaps or full_scopes[c]!=expected[c]: flags.add("scope_incomplete")
            if expected[c]-observed[c]: flags.add("report_pending")
            if observed[c]-completed[c]: flags.add("stages_incomplete")
            if unfinished[c]: flags.add("root_review_pending")
            if not any((c,f) in covered_refs for f in ref["findings"]): flags.add("reference_source_unverified")
        state="matched" if hits[rid] else "unresolved" if flags else "unmatched"
        root_rows[rid]=dict(scope=ref["scope"],status=state,previous=old[rid]["status"],issues=sorted(flags),
                            cases=sorted(cases),evidence=sorted(hits[rid]),aligned_entry_statuses=dict(aligned[rid]))
    stats={}
    for name,keys in SCOPES.items():
        subset=[(rid,r) for rid,r in root_rows.items() if r["scope"] in keys]
        counts=Counter(r["status"] for _,r in subset)
        stats[name]=dict(total=len(subset),matched=counts["matched"],unmatched=counts["unmatched"],unresolved=counts["unresolved"],
                         observed_scope_roots=sum(any(observed[c] for c in r["cases"]) for _,r in subset),
                         independently_scoped_roots=sum(all(expected[c] and c not in scope_gaps and full_scopes[c]==expected[c] for c in r["cases"]) for _,r in subset),
                         newly_matched=[rid for rid,r in subset if r["status"]=="matched" and r["previous"]!="matched"])
    write(HERE/"review-queue.json",queue)
    write(HERE/"scores.json",dict(statistics=stats,roots=root_rows,reports=report_ids,cases_with_reports=len(observed.keys() & {c for c,v in observed.items() if v}),
                                  detector_states=dict(execution),item_states=dict(status_counts),missing_requests=dict(Counter(s for s,_ in missing)),
                                  missing_requests_by_group={g:dict(Counter(s for s,_ in wires)) for g,wires in missing_by_group.items()},
                                  alerts_awaiting_root_review=len(queue)))
    print({k:[v["matched"],v["total"],v["unresolved"]] for k,v in stats.items()},flush=True)


if __name__=="__main__": score()
