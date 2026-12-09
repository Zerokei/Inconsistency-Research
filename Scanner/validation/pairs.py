"""Compare the Scanner A2 and A3 pipelines against the pinned local research snapshots."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

SCANNER=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SCANNER))
from scanner import pair_review, review


def read(path):
    raw=path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix==".gz" else raw)


def digest(raw):
    return sha256(raw).hexdigest()


def wire(obj, *, pretty=False):
    return (json.dumps(obj,ensure_ascii=False,indent=2 if pretty else None)+("\n" if pretty else "")).encode()


def exp(repo, number):
    return next((repo/"experiments").glob(f"{number}-*"))


def compilers(repo):
    modules={}
    for number in ("16","17"):
        for path in sorted((exp(repo,number)/"environment/solcjs/node_modules").glob("solc-*")):
            match=re.fullmatch(r"solc-(\d+)-(\d+)-(\d+)(-exact)?",path.name)
            if match and path.is_dir():
                version=".".join(match.group(1,2,3))
                if version not in modules or match[4]:
                    modules[version]=path
    if not {"0.7.6","0.8.25"} <= modules.keys():
        raise ValueError("需要实验 16 和 17 固定的本地 solc-js 目录")
    return list(map(str,modules.values()))


def source(repo,spec,origin):
    file=repo/origin
    raw=file.read_bytes() if file.is_file() else b""
    if digest(raw)!=spec["sha256"]:
        result=subprocess.run(["git","show",f"HEAD:{origin}"],cwd=repo,capture_output=True)
        raw=result.stdout
    if digest(raw)!=spec["sha256"]:
        raise ValueError(f"缺少历史源码 {origin} {spec['sha256']}")
    body=raw.decode("utf-8")
    scope=spec["target_scope"]
    if scope is not None:
        assert scope["source_sha256"]==spec["sha256"]
        lines=re.findall(r"[^\n]*\n|[^\n]+$",body)
        for section in scope["dependency_only_sections"]:
            fragment="".join(lines[section["start_line"]-1:section["end_line"]])
            assert digest(fragment.encode())==section["sha256"], origin
    return {
        **spec, "path":spec["path"], "unit":spec.get("unit") or spec["path"].split("/buggy/",1)[-1],
        "text":body,"role":"production","target_scope":scope or {"dependency_only_sections":[]},
    }


def cases(reg):
    return {c["case_id"]:c["source_files"] for c in reg["cases"] if c["status"]=="classified"}


def project_files(project, old, current):
    files=list(project["source_files"])
    for case in project["case_ids"]:
        prev, now=old[case],current[case]
        assert all(entry in now for entry in prev),case
        known={f["path"] for f in prev}
        present={(f["sha256"],wire(f["target_scope"])) for f in files}
        for f in now:
            if f["path"] in known or f["source_provenance"] in {"public-reproduction","reconstructed"}:
                continue
            key=(f["sha256"],wire(f.get("target_scope")))
            if key not in present:
                files.append({**{k:f[k] for k in ("path","sha256")},"target_scope":f.get("target_scope")})
                present.add(key)
    return files


def product(ident, detector, sources, modules):
    payload=dict(sources=sources,settings={},components=[],detectors=[detector],pair_compilers=modules,
                 pair_scope_id=ident,pair_stage_details=True)
    result=subprocess.run(["node","--max-old-space-size=4096",str(SCANNER/"scanner/engine.cjs")],
                          input=wire(payload),capture_output=True,timeout=300)
    if result.returncode:
        raise RuntimeError(result.stderr.decode()[-1600:])
    return json.loads(result.stdout)["results"][detector]


def a2_project(job):
    repo, modules, project, old, current, frozen=job
    ident=project["project_id"]
    row=dict(id=ident,cases=project["case_ids"])
    try:
        files=project_files(project,old,current)
        sources=[source(repo,s,s["path"]) for s in files]
        got=product(ident,"A2",sources,modules)
        stage=got["static_stages"]
        def keys(items):
            return [[c["receiver"],c["signature"],c["entry"]["path"],c["entry"]["start"]]
                    for item in items if item["stage"]=="review" for c in [item["candidate"]]]
        before,after=keys(stage["baseline"]),keys(stage["rows"])
        enriched=[key for a,b in zip(stage["rows"],stage["baseline"],strict=True)
                  if a["candidate"]!=b["candidate"] for key in keys([a])]
        summary=dict(raw=len(stage["baseline"]),before=len(before),after=len(after),
                     added=[k for k in after if k not in before],removed=[k for k in before if k not in after],
                     enriched=enriched)
        row.update(expected_raw=frozen["raw"],expected_screened=frozen["after"],
                   raw=summary["raw"],screened=summary["after"],stages_match=summary=={k:frozen[k] for k in summary},
                   unresolved=len(stage["unresolved"]),sources=len(sources))
        if not row["stages_match"]:
            row["changes"]={k:[frozen[k],v] for k,v in summary.items() if v!=frozen[k]}
        return row,got["rows"]
    except (AssertionError,KeyError,ValueError,RuntimeError,OSError,subprocess.TimeoutExpired) as exc:
        row["error"]=str(exc)
        if isinstance(exc,KeyError) and "got" in locals():
            row["issues"]=got.get("issues",[])
        return row,[]


def a3_bundle(job):
    repo,modules,batch,old_seeds,old_pairs,holder_seeds,holder_pairs=job
    ident=batch["key"]
    row=dict(id=ident,cases=batch["cases"])
    try:
        assert digest((json.dumps(batch["units"],ensure_ascii=False,sort_keys=True)+"\n").encode())==ident
        sources=[source(repo,s,origin) for s,origin in zip(batch["units"],batch["origins"],strict=True)]
        got=product(ident,"A3",sources,modules)
        stage=got["static_stages"]
        v1=stage["v1"]
        holder=stage["holder"]
        groups=[g["seed"] for g in v1]
        candidates=[g["result"] for g in v1]
        row.update(sources=len(sources),entries=sum(g["entries"] for g in groups),
                   v1_seeds=sum(len(g["seeds"]) for g in groups),v1_pairs=sum(len(g["pairs"]) for g in candidates),
                   expected_v1_pairs=sum(len(g["pairs"]) for g in old_pairs["groups"]),
                   matches_v1_seeds=groups==old_seeds["groups"],matches_v1_pairs=candidates==old_pairs["groups"],
                   holder_status=holder["status"],expected_holder_status=holder_pairs["status"])
        def without_provenance(groups):
            return [{**g,"entries":[{k:v for k,v in e.items() if k!="selected_by"} for e in g["entries"]]} for g in groups]
        if holder["status"]==holder_pairs["status"]=="ok":
            row.update(matches_holder_seeds=holder["groups"]==without_provenance(holder_seeds["groups"]),
                       matches_holder_anchors=holder["anchors"]==holder_seeds["anchors"],
                       matches_holder_pairs=holder["policy"]==holder_pairs["holder_policy"])
        row["holder_tasks"]=sum(len(g["tasks"]) for g in holder.get("policy",[]))
        row["holder_references"]=sum(len(t["references"]) for g in holder.get("policy",[]) for t in g["tasks"])
        return row,got["rows"]
    except (AssertionError,KeyError,ValueError,RuntimeError,OSError,subprocess.TimeoutExpired) as exc:
        row["error"]=str(exc)
        if isinstance(exc,KeyError) and "got" in locals():
            row["issues"]=got.get("issues",[])
        return row,[]


def a2_jobs(repo, modules):
    manifest=read(exp(repo,"256")/"manifest.json")
    base=repo/"experiments"
    inventory_file=base/manifest["inventory"]["path"]
    corpus_file=base/manifest["corpus"]["path"]
    assert digest(inventory_file.read_bytes())==manifest["inventory"]["sha256"]
    assert digest(corpus_file.read_bytes())==manifest["corpus"]["sha256"]
    inv=read(inventory_file)
    corpus={p["id"]:p for p in read(corpus_file)["rows"]}
    old_file=repo/inv["registry_snapshot"]
    new_file=exp(repo,"242")/"registry-252.json.gz"
    assert digest(gzip.decompress(old_file.read_bytes()))==inv["registry_sha256"]
    assert digest(gzip.decompress(new_file.read_bytes()))==manifest["registry_sha256"]
    old,current=cases(read(old_file)),cases(read(new_file))
    return [(repo,modules,p,old,current,corpus[p["project_id"]]) for p in inv["projects"]]


def a3_jobs(repo, modules):
    current=exp(repo,"240")
    v1=exp(repo,"235")/"results"
    manifest=read(current/"manifest.json")
    assert digest(gzip.decompress((repo/manifest["registry_snapshot"]).read_bytes()))==manifest["registry_sha256"]
    for line in (v1.parent/"SHA256SUMS").read_text().splitlines():
        expected,name=line.split(maxsplit=1)
        assert digest((v1.parent/name).read_bytes())==expected,name
    for path,expected in manifest["dependencies"].items():
        assert digest((repo/path).read_bytes())==expected,path
    old_a,old_b,new_a,new_b=map(read,(v1/"seeds.json.gz",v1/"pairs.json.gz",
                                        current/"seeds.json.gz",current/"candidates.json.gz"))
    return [(repo,modules,b,old_a[b["key"]],old_b[b["key"]],new_a[b["key"]],new_b[b["key"]])
            for b in manifest["bundles"]]


def pinned_receipt(repo, ref):
    path=repo/"experiments"/ref["path"]
    raw=path.read_bytes()
    assert digest(raw)==ref["sha256"],path
    return json.loads(raw)


def receiver_replay(repo, cache, records, full):
    base=exp(repo,"256")
    manifest=read(base/"manifest.json")
    outcomes=read(base/"outcomes.json")
    candidates={r["task"]:r for r in manifest["candidates"]}
    config=review.load("A2.json")
    old_config=dict(config)
    rule=(exp(repo,"249")/"followup-rule.txt").read_text().strip()+"\n\n"
    assert config["instructions"].count(rule)==1
    old_config["instructions"]=config["instructions"].replace(rule,"",1)
    load=review.load
    counters=Counter()
    observed=set()
    for row,items in records:
        audits=[]
        for item in items:
            task=item["task"]
            identity=task["id"]
            audit={"id":identity,"location":[item["path"],item["line"]]}
            audits.append(audit)
            spec=candidates.get(identity)
            if spec is None:
                audit["difference"]="candidate identity absent from freeze"
                counters["additional_packets"]+=1
                continue
            observed.add(identity)
            frozen=(base/"packets"/(identity+".json")).read_bytes()
            assert digest(frozen)==spec["packet_sha256"],identity
            decider=wire(dict(model=review.DEC_MODEL,state=item["decision"],questions=load("decider-118.json")),pretty=True)
            arms={arm:wire(pair_review.taint_body(profile,task))
                  for arm,profile in (("old",old_config),("new",config))}
            audit.update(packet_match=frozen==wire(task,pretty=True),
                         decider_match=digest(decider)==spec["decider_sha256"],
                         taint_requests={arm:digest(raw)==spec["arms"][arm]["sha256"] for arm,raw in arms.items()})
            for key in ("packet_match","decider_match"):
                counters[key]+=int(audit[key])
            for arm,match in audit["taint_requests"].items():
                counters[arm+"_request_match"]+=int(match)
            if not audit["decider_match"]:
                continue
            outcome=outcomes[identity]
            receipt_path=base/"decider"/(identity+".json")
            receipt=pinned_receipt(repo,spec["decider_cache"]) if spec["decider_cache"] else read(receipt_path)
            review.import_receipt(cache,decider,receipt)
            audit["route"]=outcome["route"]
            if outcome["route"]=="defer":
                matches=[]
                for frozen_mode in (False, True):
                    status,stages,_=review.review("A2",item,cache,False,replay_frozen=frozen_mode)
                    matches.append(status=="filtered_decider" and len(stages)==1 and stages[0]["choice"]==outcome["choice"])
                audit["route_match"]=all(matches)
                counters["route_match"]+=int(audit["route_match"])
                counters["deferred"]+=1
                continue
            audit["replay"]={}
            normal_route_match=[]
            for arm,body in arms.items():
                if not audit["taint_requests"][arm]:
                    continue
                expected=outcome["arms"][arm]
                receipt=pinned_receipt(repo,expected["receipt"])
                review.import_receipt(cache,body,receipt)
                with patch.object(review,"load",side_effect=lambda key:
                        old_config if arm=="old" and key=="A2.json" else load(key)):
                    status,stages,answer=review.review("A2",item,cache,False,replay_frozen=(arm=="old"))
                normal_route_match.append(len(stages)==2 and stages[0]["choice"]==outcome["choice"])
                want=expected["status"]
                if want=="valid":
                    want=review.verdict("A2",task,expected["answer"])
                matched=status==want and answer==expected["answer"]
                audit["replay"][arm]={"status":status,"match":matched,"receipt":expected["receipt"]["path"]}
                counters[arm+"_replayed"]+=int(matched)
                counters[arm+"_"+status]+=1
                if identity=="xcc116-8533cbbfaea4853b347de051" and arm=="new" and answer is not None:
                    audit["confirmed_evidence_ids"]=[e["evidence_ids"] for e in answer["effects"] if e["verdict"]=="confirmed"]
                    audit["request_sha256"]=digest(body)
            audit["route_match"]=bool(normal_route_match) and all(normal_route_match)
            counters["route_match"]+=int(audit["route_match"])
        row["packet_audit"]=audits
    if full:
        counters["missing_packets"]=len(candidates.keys()-observed)
    return dict(counters)


def pair_replay(repo, cache, records, full):
    frozen=read(exp(repo,"240")/"reviews.json")
    observed=set()
    counters=Counter()
    for row,items in records:
        audits=[]
        for item in items:
            key=item["evidence"]["branch"]
            branch="v1" if key=="v1" else "holder"
            task=item["task"]
            b=task["reference"] if key=="v1" else task["reference"]["method"]
            matches=[r for r in frozen if (r["bundle"],r["branch"],r["contract"],r["a"],r["b"])==
                     (row["id"],branch,item["contract"],item["entry"],b)]
            audit={"branch":branch,"contract":item["contract"],"a":item["entry"],"b":b,
                   "location":[item["path"],item["line"]]}
            audits.append(audit)
            profile="A3_V1" if key=="v1" else "A3"
            body=wire(pair_review.taint_body(review.load(profile+".json"),task))
            audit["request_sha256"]=digest(body)
            if len(matches)!=1:
                audit["difference"]="pair identity absent or ambiguous in freeze"
                counters["unmatched_candidates"]+=1
                continue
            expected=matches[0]
            index,number=expected["origin"].split("/")
            audit["id"]=expected["origin"]
            observed.add(expected["origin"])
            audit["request_match"]=digest(body)==expected["request_sha256"]
            counters[branch+"_request_match"]+=int(audit["request_match"])
            if not audit["request_match"]:
                continue
            receipt_path=exp(repo,index)/"receipts"/(number+".json")
            raw=receipt_path.read_bytes()
            assert digest(raw)==expected["receipt_sha256"],receipt_path
            review.import_receipt(cache,body,json.loads(raw))
            status,_,answer=review.review("A3",item,cache,False,replay_frozen=True)
            audit["status"]=status
            audit["replay_match"]=answer is not None and status=={
                "report":"confirmed","dismiss":"excluded","insufficient":"unresolved"}[expected["verdict"]]
            counters[branch+"_replayed"]+=int(audit["replay_match"])
            counters[branch+"_"+status]+=1
        row["packet_audit"]=audits
    if full:
        counters["missing_packets"]=len({r["origin"] for r in frozen}-observed)
    return dict(counters)


def summarize(name,records,replay):
    rows=[row for row,_ in records]
    fields=("raw","screened") if name=="A2" else ("entries","v1_seeds","v1_pairs","holder_tasks","holder_references")
    totals={key:sum(row.get(key,0) for row in rows) for key in fields}
    different=[]
    for row in rows:
        if ("error" in row or row.get("stages_match") is False
                or row.get("holder_status")!=row.get("expected_holder_status")
                or any(value is False for field,value in row.items() if field.startswith("matches_"))):
            different.append(row["id"])
    return dict(inputs=len(rows),different=different,totals=totals,replay=replay)


def parity_report_passes(report):
    for name,detector in report.items():
        summary=detector["summary"]
        if not summary["inputs"] or summary["different"] or summary["replay"].get("missing_packets"):
            return False
        for row in detector["inputs"]:
            for audit in row["packet_audit"]:
                if name=="A3":
                    if not audit.get("request_match") or not audit.get("replay_match"):
                        return False
                    continue
                if not all(audit.get(k) for k in ("packet_match","decider_match","route_match")):
                    return False
                if not all(audit["taint_requests"].values()):
                    return False
                if audit["route"]=="taint" and not all(audit["replay"][arm]["match"] for arm in ("old","new")):
                    return False
    return True


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("repository",type=Path)
    cli.add_argument("--output",type=Path,required=True)
    cli.add_argument("--workers",type=int,default=4)
    cli.add_argument("--detectors",choices=("A2","A3","both"),default="both")
    cli.add_argument("--input",help="只运行指定项目、样本 ID 或输入指纹")
    args=cli.parse_args()
    repo=args.repository.resolve()
    modules=compilers(repo)
    report={}
    for name,job_builder,run,replay in (("A2",a2_jobs,a2_project,receiver_replay),("A3",a3_jobs,a3_bundle,pair_replay)):
        if args.detectors not in ("both",name):
            continue
        jobs=job_builder(repo,modules)
        if args.input:
            jobs=[job for job in jobs if args.input in wire(job[2]).decode()]
        with ThreadPoolExecutor(args.workers) as pool:
            records=[]
            for i,record in enumerate(pool.map(run,jobs),1):
                records.append(record)
                if i%20==0:
                    print(f"{name} {i}/{len(jobs)}",flush=True)
        with TemporaryDirectory(prefix="scanner-pairs-") as folder:
            replayed=replay(repo,Path(folder),records,not args.input)
        summary=summarize(name,records,replayed)
        report[name]={"summary":summary,"inputs":[row for row,_ in records]}
        print(name,json.dumps(summary,ensure_ascii=False),flush=True)
    with args.output.open("xb") as file:
        file.write(wire(report,pretty=True))
    return 0 if parity_report_passes(report) else 1


if __name__=="__main__":
    sys.exit(main())
