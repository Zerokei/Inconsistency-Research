"""Rebuild holder requests, verify frozen receipts, and score the entire benchmark."""
import argparse
from collections import Counter
import json
from pathlib import Path
from runpy import run_path
import subprocess
import sys
from corpus import HERE, EXP, ROOT, V1, archive, digest, persist, read, setup, units

TAINT = EXP/"239-holder-policy-taint"
OLD = EXP/"228-pair-reportability"
CENSUS = EXP/"229-pair-gt-census"
sys.path.insert(0,str(ROOT/"misc/dataset-workbench"))
from coverage_matrix import collect


def identity(rows):
    return {r["id"]:sorted((i["case"],i["finding"]) for i in r["items"]) for r in rows}


def directed(contract,a,b,loc_a,loc_b):
    return (contract,a,b,tuple(loc_a),tuple(loc_b))


def evaluate():
    batches=setup()
    cfg=read(HERE/"manifest.json")
    assert cfg["bundles"]==batches
    for path,sha in cfg["dependencies"].items():
        assert digest((ROOT/path).read_bytes())==sha
    registry=archive(ROOT/cfg["registry_snapshot"])
    census=identity(read(CENSUS/"cohort.json"))
    assert identity(collect(ROOT,registry)["rows"])==census
    by_finding={tuple(item):key for key,rows in census.items() for item in rows}
    targets=set(cfg["target_roots"])
    broad=set(cfg["broad_targets"])
    assert targets <= broad <= set(census)

    seeds=archive(HERE/"seeds.json.gz")
    pairs=archive(HERE/"candidates.json.gz")
    old_pairs=archive(V1/"results/pairs.json.gz")
    assert seeds.keys()==pairs.keys()==old_pairs.keys()
    old_compare=read(V1/"results/comparison.json")
    assert old_compare["summary"]["equivalent"]
    source_old=read(OLD/"results.json")
    labels=read(EXP/"207-pair-taint/judgments.json")
    baseline=run_path(str(OLD/"review.py"))
    prepared,old_manifest=baseline["prepare"]()
    assert old_manifest==read(OLD/"manifest.json")
    requests=[]
    for js,stored,label,link in zip(prepared,source_old,labels,old_compare["pair_audit"],strict=True):
        i,packet,wire=js
        assert i==stored["pair"]==label["pair"]==link["pair"]
        assert link["same_direction"] and link["same_locations"] and link["same_evidence"]
        rebuilt=baseline["result"](js)
        assert all(rebuilt[k]==v for k,v in stored.items() if k in rebuilt)
        assert rebuilt["status"]=="completed" and rebuilt["reportability"]==link["historical_228"]
        report=rebuilt["reportability"]=="report"
        assert stored["gt"]==label["gt"]
        root=label["gt"] if report else None
        receipt=OLD/"receipts"/f"{i:02}.json"
        requests.append(dict(branch="v1",bundle=link["bundle"],contract=link["contract"],a=link["a"],
            b=link["b"],origin=f"228/{i:02}",request_sha256=digest(wire),
            receipt_sha256=digest(receipt.read_bytes()),status=rebuilt["status"],verdict=rebuilt["reportability"],
            matched_root=root,unmatched_claim=(f'{link["contract"]}.{link["a"]}' if report and not root else None),
            basis=label["reason"]))

    builder=run_path(str(TAINT/"run.py"))
    dev,jobs=builder["build"]()
    receipts=builder["results"](jobs)
    assert receipts==read(TAINT/"results.json")
    reviews=read(TAINT/"adjudications.json")
    lookup={digest(wire):(job,wire,result,review) for (_,_,wire),job,result,review in
            zip(jobs,dev["jobs"],receipts,reviews,strict=True)}
    raw_pairs=0
    combined_pairs=0
    batch_rows=[]
    for batch in batches:
        k=batch["key"]
        a=seeds[k]
        b=pairs[k]
        directions={directed(g["contract"],d["a"],d["b"],d["locations"]["a"],d["locations"]["b"])
                    for g in old_pairs[k]["groups"] for d in g["pairs"]}
        groups=b.get("holder_policy",[])
        batch_row=dict(bundle=k,cases=batch["cases"],holder_status=b["status"],
                       holder_reason=b.get("reason"),v1_pairs=len(directions))
        es=[e for g in a.get("groups",[]) for e in g["entries"]]
        batch_row.update(examined_holder_entries=len(es),entries_with_partial_paths=sum(bool(e["incomplete"]) for e in es),
                         holder_seeds=sum(len(g["entries"]) for g in a.get("anchors",[])))
        tasks=[(g["contract"],t) for g in groups for t in g["tasks"]]
        refs_count=sum(len(t["references"]) for _,t in tasks)
        raw_pairs+=refs_count
        batch_row.update(holder_references=refs_count,holder_tasks=len(tasks))
        def place(loc):
            return [loc["unit"],loc["line"]]
        if tasks:
            source=units(batch)
            packets=json.loads(subprocess.check_output(["node",str(TAINT/"task_builder.cjs")],
                               input=json.dumps(dict(units=source,groups=groups)).encode()))
            for (contract,t),p in zip(tasks,packets,strict=True):
                for ref in t["references"]:
                    directions.add(directed(contract,t["a"],ref["signature"],place(t["location"]),place(ref["location"])))
                payload=baseline["transport"].payload(p,(OLD/"prompt.txt").read_text(),old_manifest,baseline["SCHEMA"])
                wire=builder["prepare_request"](baseline["transport"].encode(payload))
                key=digest(wire)
                if key not in lookup:
                    raise ValueError(f"Unreviewed holder task {key} in {k}")
                job,prior,result,review=lookup[key]
                builder["check_request"](wire,job["request_sha256"])
                assert wire==prior and job["case"] in batch["cases"] and job["entry"]==t["a"]
                assert result["status"]=="completed" and result["id"]==review["id"]==job["id"]
                receipt=TAINT/"receipts"/("{:02}.json".format(job["id"]))
                assert digest(receipt.read_bytes())==review["receipt_sha256"]
                report=result["reportability"]=="report"
                root=by_finding[job["case"],review["target"]] if review["reported_target_mechanism"] else None
                requests.append(dict(branch="holder",bundle=k,contract=contract,a=t["a"],b=job["primary"],
                    origin="239/{:02}".format(job["id"]),request_sha256=key,receipt_sha256=review["receipt_sha256"],
                    status=result["status"],verdict=result["reportability"],matched_root=root,
                    unmatched_claim=t["a"] if report and not root else None,basis=review["reason"]))
        batch_row["unique_directed_pairs"]=len(directions)
        combined_pairs+=len(directions)
        batch_rows.append(batch_row)
    assert len(requests)==len({r["request_sha256"] for r in requests})
    alarms=[r for r in requests if r["verdict"]=="report"]
    hits={r["matched_root"] for r in alarms if r["matched_root"] in targets}
    other={r["matched_root"] for r in alarms if r["matched_root"] and r["matched_root"] not in targets}
    fp={r["unmatched_claim"] for r in alarms if not r["matched_root"]}
    tp_reports=sum(r["matched_root"] in targets for r in alarms)
    fp_reports=sum(not r["matched_root"] for r in alarms)
    assert None not in fp
    ordered=lambda xs:sorted(xs,key=int)
    score=dict(registry_version=cfg["registry_version"],included_cases=sum(len(b["cases"]) for b in batches),
        unique_inputs=len(batches),catalog_findings=sum(map(len,census.values())),catalog_roots=len(census),
        v1=old_compare["summary"]["unique_inputs"],holder_input_status=dict(Counter(r["holder_status"] for r in batch_rows)),
        holder_entries=sum(r["examined_holder_entries"] for r in batch_rows),
        holder_partial_entries=sum(r["entries_with_partial_paths"] for r in batch_rows),
        holder_unique_references=raw_pairs,union_directions=combined_pairs,requests=len(requests),
        returned=len(requests),reports=len(alarms),new_model_requests=0,
        family=dict(TP=len(hits),FP=len(fp),Other_TP=len(other),FN=len(targets-hits),
            target_ids=ordered(targets),hits=ordered(hits),fn_ids=ordered(targets-hits),pending=0,
            recall=len(hits)/len(targets),precision=len(hits)/(len(hits)+len(fp))),
        alarm=dict(tp=tp_reports,fp=fp_reports,precision=tp_reports/(tp_reports+fp_reports)),
        broad=dict(targets=len(broad),hits=len((hits|other)&broad),recall=len((hits|other)&broad)/len(broad)),
        whole_registry=dict(hits=len(hits|other),recall=len(hits|other)/len(census)))
    return {"scores.json":score,"reviews.json":requests,"per-input.json":batch_rows}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--freeze",action="store_true")
    args=p.parse_args()
    output=evaluate()
    for name,obj in output.items():
        if not args.freeze:
            assert (HERE/name).exists()
        persist(HERE/name,obj)
    print(json.dumps(output["scores.json"],ensure_ascii=False,indent=2))
