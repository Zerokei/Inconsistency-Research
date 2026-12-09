"""Compare archived decisions and adjudicate all newly feasible risks against the fixed root references."""
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse

from pack import HERE, BASE, ROOT, read, write, canonical, digest, profile_table, baseline
from rescan_cohort import receipts

FLAGS = ("status","choice")


def site_key(s):
    return canonical({k:v for k,v in s.items() if k not in FLAGS})


def verify_requests(old, new, answers):
    old_q = {s["request_sha256"]:s for s in old["semantic_requests"]}
    new_q = {s["request_sha256"]:s for s in new["semantic_requests"]}
    assert old_q.keys() == new_q.keys()
    for key,s in new_q.items():
        previous = old_q[key]
        expected = answers[key] if previous["status"]=="missing_receipt" else previous["choice"]
        assert expected in ("yes","no") and s["status"]=="cache" and s["choice"]==expected


def deltas(old, current, answers):
    new_rows = {}
    retained = Counter()
    for profile, before in old.items():
        after=current[profile]
        for field in ("sources","compiler","implementation","config"):
            assert before[field] == after[field], (profile,field)
        verify_requests(before,after,answers)
        verified={s["request_sha256"]:s["choice"] for s in after["semantic_requests"]}
        assert [r["entry"] for r in before["entries"]] == [r["entry"] for r in after["entries"]]
        rows=[]
        for a,b in zip(before["entries"],after["entries"],strict=True):
            assert Counter(map(site_key,a["semantic_sites"])) == Counter(map(site_key,b["semantic_sites"]))
            assert all(s["status"]=="cache" and s["choice"]==verified[s["request_sha256"]] for s in b["semantic_sites"])
            assert a["limitations"] == b["limitations"]
            previous=Counter(canonical(d) for d in a["decisions"])
            added=[]
            indices=[]
            for n,d in enumerate(b["decisions"]):
                identity=canonical(d)
                if previous[identity]:
                    previous[identity]-=1
                    retained["decisions"]+=1
                    retained["risky"]+=int(d["feasible"] and any(d["risk"]))
                else:
                    assert d["family"]=="E3" and d["kind"]=="ledger credit"
                    assert any(s.get("at")==d["site"] and answers.get(s["request_sha256"])=="yes" for s in b["semantic_sites"])
                    assert baseline.solve_graph(canonical(d["graph"]))==dict(feasible=d["feasible"],risk=d["risk"])
                    added.append(d)
                    indices.append(n)
            # Any missing old decision must be re-adjudicated before carrying forward a GT.
            assert not +previous, (profile,a["entry"])
            if added:
                rows.append(dict(entry=b["entry"],decisions=added,indices=indices))
        new_rows[profile]=dict(entries=rows)
    return new_rows,retained


def evidence(delta):
    ev=baseline.EVAL
    roots=read(ev/"roots.json")
    refs={r["root"]:r for f in ev.glob("*-reference.json") for r in read(f)}
    indirect={key:{(r["job"],r["profile"],baseline.entry_key(r)) for r in item["entries"] if not r["direct"]}
              for f in ev.glob("*-actual.json.gz") for key,item in read(f).items()}
    table=profile_table()
    all_risks={}
    related=defaultdict(list)
    for (job,i),r in delta.items():
        links=baseline.source_links(r,table[job,i])
        owners,code=baseline.original(job,i)
        possible=[k for k,v in roots.items() if job in v["scenarios"]]
        for row in r["entries"]:
            e=row["entry"]
            ek=baseline.entry_key(e)
            for n,(index,d) in enumerate(zip(row["indices"],row["decisions"],strict=True)):
                if not (d["feasible"] and any(d["risk"])):
                    continue
                targets=links.get((ek,n),set())
                pointer=dict(job=job,profile=i,entry=e,index=index)
                key=digest(canonical(pointer))
                assert key not in all_risks
                all_risks[key]=dict(**pointer,site=d["site"],kind=d["kind"],operands=d["operands"],
                    basis=d["basis_sources"],bytecode=(e["host_file"],e["host"]) in code,
                    declarations=sorted([list(pair) for pair in targets]))
                for root in possible:
                    ref=refs[root]
                    names={(t["contract"],t["function"].split("(")[0]) for t in ref["entries"]}
                    if (baseline.matches(e,owners.get(ek),ref) or (job,i,ek) in indirect[root] or names & targets):
                        related[root].append(key)
    return all_risks,dict(related)


def evaluate(inspect):
    lock=read(HERE/"manifest.json")
    with TemporaryDirectory() as work:
        answers=receipts(Path(work)/"cache")
    frozen=read(BASE/"results.json")
    assert digest((BASE/"results.json").read_bytes())==lock["baseline_scoring_sha256"]
    assert digest((ROOT/read(BASE/"manifest.json")["cohort"]).read_bytes())==lock["cohort_sha256"]
    old=baseline.join(read(BASE/"runs-new.json.gz"))
    after=read(HERE/"runs.json.gz")
    table=profile_table()
    assert after.keys()=={f"{j}--{i}" for j,i in table}
    new={(j,i):after[f"{j}--{i}"] for j,i in table}
    for k,p in table.items():
        baseline.validate_profile(new[k],p,read(BASE/"manifest.json"))
    delta,retained=deltas(old,new,answers)
    risks,related=evidence(delta)
    requests={s["request_sha256"]:s["choice"] for r in new.values() for s in r["semantic_requests"]}
    counts=Counter(d["kind"] for run in delta.values() for e in run["entries"] for d in e["decisions"])
    assert len(requests)==662 and retained["decisions"]==frozen["decisions"]["decisions"]
    report=dict(profiles=len(new),entries=sum(len(r["entries"]) for r in new.values()),
        missing_receipts_filled=Counter(answers.values()),all_receipts=Counter(requests.values()),
        old_decisions_retained=retained,new_decisions=counts,new_feasible_risks=len(risks),
        e3_profiles=Counter(r["stages"]["E3"]["status"] for r in new.values()),
        risks=risks, related=related)
    if inspect:
        print("old decisions",retained,"new",counts,"new risks",len(risks))
        return report
    review=read(HERE/"review.json")
    unmatched={k for k,r in frozen["roots"].items() if r["status"]!="source_bytecode"}
    assert {k for k in unmatched if related.get(k)} <= set(review) <= unmatched
    roots={}
    for k,r in frozen["roots"].items():
        hits=review.get(k,{}).get("matches",[])
        for witness in hits:
            assert risks[witness]["job"] in r["scenarios"] and risks[witness]["bytecode"]
        roots[k]=dict(project=r["project"],fit=r["fit"],baseline=r["status"],
            matched=r["status"]=="source_bytecode" or bool(hits),new_witnesses=hits,
            related_new_risks=related.get(k,[]))
    added=[k for k,r in roots.items() if r["new_witnesses"]]
    metrics=dict(total=len(roots),matched=sum(r["matched"] for r in roots.values()),
        prior_retained=sum(r["baseline"]=="source_bytecode" and r["matched"] for r in roots.values()),
        added=added,added_outside_57=[k for k in added if roots[k]["fit"]!="direct"],
        groups={g:dict(total=sum(r["fit"]==g for r in roots.values()),matched=sum(r["fit"]==g and r["matched"] for r in roots.values()))
                for g in ("direct","partial","outside")})
    return {**metrics,**report,"roots":roots}


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--inspect",type=Path)
    parser.add_argument("--freeze",action="store_true")
    args=parser.parse_args()
    result=evaluate(bool(args.inspect))
    if args.inspect:
        write(args.inspect,result)
    elif args.freeze:
        write(HERE/"results.json",result)
    else:
        assert result==read(HERE/"results.json")
        for p,val in read(HERE/"artifacts.json").items():
            assert digest((ROOT/p).read_bytes())==val,p
    if not args.inspect:
        print({k:result[k] for k in ("matched","total","prior_retained","added","added_outside_57","groups")})
