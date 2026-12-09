"""Rebuild Scanner C1 and C2 packets from the archived Solidity inputs and replay locally."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from pairs import SCANNER, compilers, digest, exp, read, source, wire
from scanner import identity_review, review
from scanner.forward import group_candidates, paths
from scanner.handoff import attach
from scanner.source import components


def run_engine(files, detector, compiler, *, settings=None, witnesses=None):
    settings=settings or {"remappings":[]}
    paths_by_unit={f["unit"]:f["path"] for f in files}
    groups=components([dict(f,path=f["unit"]) for f in files],settings)
    payload=dict(sources=files,settings=settings,components=[[paths_by_unit[u] for u in g] for g in groups],
                 compiler=compiler,detectors=[detector],forward={})
    if detector=="C1":
        payload["forward"]["paths"]=witnesses if witnesses is not None else paths(files)
    proc=subprocess.run(["node","--max-old-space-size=4096",SCANNER/"scanner/engine.cjs"],
                        input=wire(payload),capture_output=True,timeout=300)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode()[-2000:])
    engine=json.loads(proc.stdout)
    output=engine["results"][detector]
    if detector=="C2":
        for row in output["rows"]:
            attach(detector,row,{f["path"]:f for f in files},engine["functions"],engine["compiler"])
    return output,engine["diagnostics"]


def source_file(repo,spec):
    path=spec["paths"][0]
    sha=spec["sha"]
    bounds=spec["dependency_only"]
    return {**source(repo,dict(path=path,sha256=sha,target_scope=dict(source_sha256=sha,dependency_only_sections=bounds)),path),
            "unit":path.split("/buggy/",1)[-1],"contracts":None}


def compiler_index(repo,paths):
    by_version={}
    for path in paths:
        match=re.search(r"solc-(\d+)-(\d+)-(\d+)",Path(path).name)
        if match:
            by_version[".".join(match.groups())]=path
    assert "0.8.25" in by_version
    return by_version


def versions(repo,files,comp,*,pinned=True):
    ast=exp(repo,"73")/"ast.cjs"
    script="""const selection=require(process.argv[1]).selectVersion;
const files=JSON.parse(require('fs').readFileSync(0,'utf8'));
process.stdout.write(JSON.stringify(Object.fromEntries(files.map(f=>[f.sha256,selection(f.text)??null]))));"""
    raw=subprocess.check_output(["node","-e",script,ast],input=wire(files))
    choices=json.loads(raw)
    pin={unit["sha"]:unit["version"] for unit in read(exp(repo,"67")/"manifest.json")["units"]} if pinned else {}
    return {sha:comp[pin.get(sha) or version or "0.7.6"] for sha,version in choices.items()}


def inspect_job(job):
    detector, label, files, compiler=job
    try:
        result,diagnostics=run_engine(files,detector,compiler)
        context={"issues":result["issues"],"diagnostics":[d["errors"][0].splitlines()[0] for d in diagnostics]}
        return label,result["rows"],context
    except (ValueError,KeyError,TypeError,RuntimeError,OSError,subprocess.TimeoutExpired) as exc:
        return label,[],{"error":str(exc)}


IMPORT=re.compile(r"""\bimport\s+(?:(?:"([^"]+)"|'([^']+)')\s*[^;]*|[^;]*?\bfrom\s*(?:"([^"]+)"|'([^']+)'))\s*;""")
MARKERS=re.compile(r"^[ \t]*//(?!/)[ \t]*(?:File:[ \t]*)?([\w@.+~-][\w@./+~-]*\.sol)[ \t]*\r?$|^[ \t]*//(?!/)[^\n]*\(([\w@.+~-][\w@./+~-]*\.sol)\)[ \t]*\r?$",re.M)


def imported_sections(roots,providers):
    import posixpath

    def canonical(name):
        name=posixpath.normpath(name)
        name=re.sub(r"^(?:lib|node_modules)/","",name)
        return re.sub(r"^([^/]+)/src/",r"\1/",name)

    mapped=[(f["unit"],f["text"],f["path"]) for f in providers]
    for file in providers:
        text=file["text"]
        markers=list(MARKERS.finditer(text))
        for i,m in enumerate(markers):
            name=m[1] or m[2]
            content=text[m.end():markers[i+1].start() if i+1<len(markers) else len(text)]
            mapped.append((name,content,f'{file["path"]}:{text[:m.end()].count(chr(10))+1}'))
    resolved={f["unit"]:f for f in roots}
    pending=list(resolved.values())
    while pending:
        datum=pending.pop()
        for match in IMPORT.finditer(datum["text"]):
            name=next(n for n in match.groups() if n is not None)
            if name.startswith("."):
                name=posixpath.normpath(posixpath.join(posixpath.dirname(datum["unit"]),name))
            if name in resolved:
                continue
            key=canonical(name)
            choices=[(content,path) for recorded,content,path in mapped if
                     canonical(recorded)==key or canonical(recorded).endswith("/"+key) or key.endswith("/"+canonical(recorded))]
            if not choices or len({c[0] for c in choices})!=1:
                continue
            content,where=choices[0]
            sha=digest(content.encode())
            dependency=dict(path=where+"@"+name,unit=name,sha256=sha,text=content,role="dependency",
                            contracts=None,target_scope={"dependency_only_sections":[]})
            resolved[name]=dependency
            pending.append(dependency)
    return list(resolved.values())


def complete_overlays(repo,modules):
    info=read(exp(repo,"71")/"v5/smt/v2/manifest.json")["compilation_contexts"]
    path=repo/info["index"]
    assert digest(path.read_bytes())==info["index_sha256"]
    result={}
    for ctx in read(path)["contexts"]:
        if ctx["neutral_key"] not in info["roots"]:
            continue
        settings={**(ctx.get("compiler_settings") or {}),"remappings":ctx["remappings"]}
        resolved=[]
        for file in ctx["files"]:
            origin=ctx["source_dir"]+"/"+file["path"]
            unit=file["path"]
            root=unit==ctx["entrypoint"]
            path=ctx["registered_path_host_only"] if root else origin
            spec=dict(path=path,unit=unit,sha256=file["sha256"],target_scope=None)
            resolved.append(dict(source(repo,spec,origin),role="production" if root else "dependency",contracts=None))
        version=modules[ctx["compiler"]["candidate"]]
        assert any(f["sha256"]==ctx["registered_sha256"] and f["role"]=="production" for f in resolved)
        result[ctx["registered_sha256"]]=(resolved,settings,version)
    return result


def inspect_forward(job):
    project,files,versions,partitions,overlays,supplements,expected=job
    try:
        candidates=paths(files,project,partitions)
        by_hash={f["sha256"]:f for f in files}
        groups=defaultdict(set)
        plans=[]
        for f in files:
            sha=f["sha256"]
            entries=[r for r in candidates if r["path"]==f["path"]]
            if not entries:
                continue
            if sha in overlays:
                plans.append((*overlays[sha],{f["path"]}))
                continue
            required={sha}|{frame["source_sha256"] for r in entries for frame in r["witness"]["call_path"]}
            groups[versions[sha],tuple(sorted(required))].add(f["path"])
        for (compiler,required),roots in groups.items():
            region=[by_hash[h] for h in required]
            plans.append((imported_sections(region,files+supplements),None,compiler,roots))
        results=[]
        issues=[]
        for units,settings,compiler,roots in plans:
            relevant=[r for r in candidates if r["path"] in roots]
            result,diagnostics=run_engine(units,"C1",compiler,settings=settings,witnesses=relevant)
            results.extend(result["rows"])
            issues.extend(result["issues"])
            issues.extend(d["errors"][0].splitlines()[0] for d in diagnostics)
        ids={r["id"] for r in candidates}
        conditional={p["id"] for row in results for p in row["evidence"]["paths"] if p["proof"]["status"]=="conditional"}
        expected_conditional={key for key,status in expected.items() if status=="conditional"}
        return project,group_candidates(results),{
            "issues":issues,"retained_paths":len(ids),"retained_paths_match":ids==expected.keys(),
            "conditional_paths":len(conditional),"conditional_paths_match":conditional==expected_conditional,
            "retained_missing":sorted(expected.keys()-ids),"retained_additional":sorted(ids-expected.keys()),
            "conditional_missing":sorted(expected_conditional-conditional),"conditional_additional":sorted(conditional-expected_conditional),
        }
    except (ValueError,KeyError,TypeError,RuntimeError,OSError,subprocess.TimeoutExpired) as exc:
        return project,[],{"error":str(exc)}


def archived_v28_task(key, original, expected_groups, expected_modifiers):
    frozen=original[key]
    task=dict(question=frozen["question"],entry=frozen["observations"]["entry"],
              parameters=expected_groups[key],documents=frozen["documents"])
    if expected_modifiers[key]:
        task["modifier_context"]=expected_modifiers[key]
    return task


def body(key,item):
    conf=review.load(key+".json")
    if key=="C1":
        payload=review.taint_request(key,item["task"],conf)
    else:
        fields=dict(model=conf["model"],effort=conf["reasoning"]["effort"],max_output_tokens=conf["max_output_tokens"])
        payload=identity_review.request(fields,item["instructions"],item["task"])
    return review.request_bytes("taint",payload)


def replay(detector,item,raw,record,cache):
    review.import_receipt(cache,raw,record)
    status,stages,answer=review.review(detector,item,cache,False,replay_frozen=True)
    assert len(stages)==1 and stages[0]["source"]=="cache" and stages[0]["request_sha256"]==digest(raw)
    return status,answer


def normalized_relations(rows):
    return sorted(wire(row).decode() for row in rows.values())


def reports_for_identity(repo,selected,available,cache):
    base=exp(repo,"86")
    orig=read(base/"inputs.json")
    relations=read(exp(repo,"88")/"relations.json")
    groups=read(exp(repo,"90")/"groups.json")
    modifiers=read(exp(repo,"92")/"v2/modifiers.json")
    scope=read(exp(repo,"92")/"scoped/scope.json")
    frozen=exp(repo,"94")/"v28"
    fingerprints=read(frozen/"manifest.json")["requests"]
    statuses=read(frozen/"full-scores.json")
    result=[]
    for key,expected in sorted(selected.items()):
        info=dict(id=key,source=expected["source"],entry=expected["name"],line=expected["line"],project=expected["project"])
        candidates=[a for a in available.get(expected["source"],[]) if (a["line"],a["entry"])==(expected["line"],expected["name"])]
        if len(candidates)!=1:
            info["difference"]="missing_candidate" if not candidates else "ambiguous_candidate"
            result.append(info)
            continue
        item,=candidates
        expected_task=archived_v28_task(key,orig,groups,{key:modifiers[key] if scope[key] else []})
        info.update(location=item["path"],contract=item["contract"],relation_count=len(item["evidence"]["relations"]),
                    groups_match=item["task"]["parameters"]==expected_task["parameters"],
                    relations_match=normalized_relations(item["evidence"]["relations"])==normalized_relations(relations[key]),
                    documents_match=item["task"]["documents"]==expected_task["documents"],
                    modifiers_match=item["evidence"]["modifiers"]==modifiers[key],
                    modifier_scope_match=item["evidence"]["review_scope"]==scope[key])
        raw=body("C2",item)
        info["request_match"]=digest(raw)==fingerprints[key]
        if info["request_match"]:
            status,answer=replay("C2",item,raw,read(frozen/"receipts"/(key+".json")),cache)
            want=statuses[key]["entry_verdict"]
            info.update(status=status,expected_status=want,replay_match=status=={"confirmed":"confirmed","refuted":"excluded","unresolved":"unresolved","incomplete":"unresolved"}[want])
            if status in {"confirmed","excluded"} and answer:
                info["evidence_refs"]=[d["source_refs"] for d in answer["decisions"]]
        result.append(info)
    return result


def reports_for_forward(repo,selected,available,cache):
    base=exp(repo,"86")
    originals_raw=(base/"inputs.json").read_bytes()
    frozen=exp(repo,"108")
    manifest=read(frozen/"manifest.json")
    tasks_raw=(frozen/"inputs.json").read_bytes()
    assembly_raw=(frozen/"assembly.json").read_bytes()
    assert digest(originals_raw)==manifest["baseline_tasks_sha256"]
    assert digest(tasks_raw)==manifest["tasks_sha256"]
    assert digest(assembly_raw)==manifest["assembly_sha256"]
    originals,tasks,assembly=map(json.loads,(originals_raw,tasks_raw,assembly_raw))
    for path,sha in manifest["fixture_files"].items():
        assert digest((repo/path).read_bytes())==sha
    for key in selected:
        observation=assembly[key].get("observation")
        if observation:
            assert digest((repo/observation["path"]).read_bytes())==observation["sha256"]
    result=[]
    for key,expected in sorted(selected.items()):
        info=dict(id=key,source=expected["source"],entry=expected["name"],line=expected["line"],project=expected["project"],
                  evidence_mode=assembly[key]["mode"])
        candidates=[a for a in available.get(expected["project"],[]) if
                    (a["line"],a["entry"])==(expected["line"],expected["name"])]
        if len(candidates)!=1 or "task" not in candidates[0]:
            info["difference"]="missing_conditional_candidate"
            if candidates:
                info["path_statuses"]=[{k:p["proof"].get(k) for k in ("status","reason","gap")}
                                       for p in candidates[0]["evidence"]["paths"]]
            result.append(info)
            continue
        item,=candidates
        info.update(path=item["path"],contract=item["contract"],path_count=len(item["evidence"]["paths"]),
                    observations_match=item["task"]["observations"]==originals[key]["observations"],
                    documents_match=item["task"]["documents"]==originals[key]["documents"])
        if not info["observations_match"]:
            info["observation_difference"]={"product":item["task"]["observations"],"frozen":originals[key]["observations"]}
        if not info["documents_match"]:
            def lines(task):
                return {(doc["file"],int(s.split(" ",1)[0])):s for doc in task["documents"] for s in doc["lines"]}
            native,prior=lines(item["task"]),lines(originals[key])
            info["document_difference"]={"missing":sorted(prior.keys()-native.keys()),
                "additional":sorted(native.keys()-prior.keys()),
                "reworded":sorted(k for k in prior.keys()&native.keys() if prior[k]!=native[k])}
        archived=read(frozen/"receipts"/(key+".json"))
        raw=body("C1",item)
        info["request_match"]=digest(raw)==archived["request_sha256"]
        if info["request_match"]:
            status,answer=replay("C1",item,raw,archived,cache)
            info.update(status=status,replay_match=answer is not None)
            if answer:
                info["evidence_lines"]=answer["source_lines"]
        elif info["evidence_mode"]!="original":
            assert digest(body("C1",{"task":tasks[key]}))==archived["request_sha256"]
            info["context_required"]=True
        result.append(info)
    return result


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("repo",type=Path)
    cli.add_argument("--output",type=Path,required=True)
    cli.add_argument("--detectors",choices=("C1","C2","both"),default="both")
    cli.add_argument("--workers",type=int,default=4)
    cli.add_argument("--input",help="只运行指定项目、样本 ID 或源码指纹")
    args=cli.parse_args()
    repo=args.repo.resolve()
    base=exp(repo,"86")
    inv=read(base/"inventory.json")
    scope=read(exp(repo,"71")/"v4/scope.json")
    selected={k:r for k,r in inv.items() if r["family"] in {"identity","forward"} and
              (not args.input or args.input in " ".join((k,r["source"],r["project"],r["name"])))}
    files={u["sha"]:source_file(repo,u) for u in scope["units"]
           if u["project"] in {r["project"] for r in selected.values()}}
    comp=compiler_index(repo,compilers(repo))
    report={}
    for name,family,reports in (("C1","forward",reports_for_forward),("C2","identity",reports_for_identity)):
        if args.detectors not in (name,"both"):
            continue
        candidates={k:r for k,r in selected.items() if r["family"]==family}
        version=versions(repo,list(files.values()),comp,pinned=name=="C2")
        by_project=defaultdict(list)
        for u in scope["units"]:
            if u["sha"] in files and u["project"] in {r["project"] for r in candidates.values()}:
                f=files[u["sha"]]
                by_project[u["project"]].append(dict(f,role="dependency") if name=="C1" and u["added"] else f)
        if name=="C2":
            jobs=[(name,h,[files[h]],version[h]) for h in sorted({r["source"] for r in candidates.values()})]
            inspect=inspect_job
        else:
            overlays=complete_overlays(repo,comp)
            supplement=read(exp(repo,"73")/"centrifuge-imports/manifest.json")
            supplemental=[dict(source(repo,{**s,"target_scope":None},s["path"]),role="dependency",contracts=None)
                          for s in supplement["added_sources"]]
            frozen_smt=read(exp(repo,"71")/"v5/smt/v2/run-1/results.json.gz")["paths"]
            expected=defaultdict(dict)
            for proof in frozen_smt:
                expected[proof["project"]][proof["id"]]=proof["status"]
            jobs=[]
            for project,group in sorted(by_project.items()):
                partitions=defaultdict(set)
                for u in scope["units"]:
                    if u["project"]!=project:
                        continue
                    for field in ("cases","revisions"):
                        for key in u[field]:
                            partitions[field,key].add(u["sha"])
                extra=supplemental if project==supplement["project"] else []
                jobs.append((project,group,version,list(partitions.values()),overlays,extra,expected[project]))
            inspect=inspect_forward
        actual={}
        contexts={}
        with ThreadPoolExecutor(args.workers) as pool:
            for i,(label,rows,info) in enumerate(pool.map(inspect,jobs),1):
                actual[label]=rows
                contexts[label]=info
                if i%5==0 or i==len(jobs):
                    print(name,i,"/",len(jobs),flush=True)
        with TemporaryDirectory(prefix="scanner-identity-forward-") as temporary:
            results=reports(repo,candidates,actual,Path(temporary))
        summary=Counter()
        for row in results:
            summary.update({k:int(v) for k,v in row.items() if k.endswith("_match") and isinstance(v,bool)})
            if "difference" in row:
                summary[row["difference"]]+=1
        report[name]=dict(entries=len(candidates),summary=dict(summary),results=results,source_contexts=contexts)
        print(name,len(candidates),dict(summary),flush=True)
    with args.output.open("xb") as stream:
        stream.write(wire(report,pretty=True))


if __name__=="__main__":
    main()
