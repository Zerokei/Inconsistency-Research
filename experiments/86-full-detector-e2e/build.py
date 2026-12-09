"""Replay the six archived candidate selections on the frozen full historical cohort."""
import gzip
import importlib.util
import json
import re
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

here = Path(__file__).resolve().parent
exp = here.parent
root = exp.parent
def directory(n):
    return next(exp.glob(f"{n}-*"))
def load(p):
    return json.loads(gzip.decompress(p.read_bytes()) if p.suffix==".gz" else p.read_bytes())
def digest(raw):
    return sha256(raw).hexdigest()
def module(n, filename):
    d=directory(n)
    sys.path.insert(0,str(d))
    spec=importlib.util.spec_from_file_location("experiment"+str(n),d/filename)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
def freeze(name,data):
    raw=(json.dumps(data,ensure_ascii=False,indent=2)+"\n").encode()
    p=here/name
    if p.exists() and p.read_bytes()!=raw:
        raise ValueError(f"Freeze differs: {name}")
    p.write_bytes(raw)
    return digest(raw)

projects=load(here/"projects.json")
native=load(here/"static.json")
catalog=native["catalog"]
rows={}
def record(family,project,src,line,name,key,refs):
    assert project in projects
    k=digest(json.dumps([family,project,key],ensure_ascii=False).encode())[:20]
    r=rows.setdefault(k,dict(family=family,project=project,source=src,line=line,name=name,refs=[]))
    if (r["source"],r["line"])!=(src,line):
        r.setdefault("aliases",[]).append([src,line])
    for a in refs:
        if list(a) not in r["refs"]:
            r["refs"].append(list(a))
def totals(family,expected):
    got=Counter(r["project"] for r in rows.values() if r["family"]==family)
    assert all(got[p]==expected.get(p,0) for p in projects),(family,got,expected)

m=module(67,"census.py")
for u in load(directory(67)/"manifest.json")["units"]:
    if u["project"] not in projects or not u["active_scope"]:
        continue
    src=(root/u["path"]).read_bytes()
    ast=(Path("/private/tmp/scalar-66-ast-v1")/(u["sha"]+".json")).read_bytes()
    assert digest(ast)==u["ast_sha256"] and digest(src)==u["sha"]
    contracts={c["name"]:c for c in json.loads(ast)["nodes"] if c["nodeType"]=="ContractDefinition" and c["contractKind"]=="contract"}
    ids={i for name in u["names"] for i in contracts[name]["linearizedBaseContracts"]}
    for name,c in contracts.items():
        if c["id"] not in ids or name in u["dependency_only_contracts"]:
            continue
        for key,flags,symbol,parents,line in m.contract_entries(c,src):
            if "mutable_to_mutable" in flags:
                refs=[(u["sha"],f["line"]) for f in catalog[u["sha"]]["functions"] if f["name"] in parents and f["contract"]==name]
                record("substep",u["project"],u["sha"],line,symbol,[name,key],refs)
totals("substep",{k:v["mutable_to_mutable"] for k,v in load(directory(67)/"results.json")["active_with_bases"]["projects"].items()})

m69=module(69,"census.py")
m70=module(70,"census.py")
units=load(directory(69)/"manifest.json")["units"]
for u in units:
    if u["project"] not in projects or not u["runtime_active"]:
        continue
    assert digest((root/u["paths"][0]).read_bytes())==u["sha"]
    for (name,start,end,sig),r in m69.measure_source(u,normalize=True).items():
        if "no_quantity_match" in r["buckets"].get("runtime",[]):
            record("debit",u["project"],u["sha"],start,sig,[name,r["hash"]],[(u["sha"],line) for _,line,_ in sorted(r["effects"]["runtime"])])
    for r in m70.analyze(u):
        effects=[e for e in r["effects"] if e["payer"].startswith("#")]
        if effects:
            record("order",u["project"],u["sha"],r["start"],r["signature"],[r["declaration"],r["digest"]],
                   [(u["sha"],line) for e in effects for line in [*e["via"],e["site"]]])
for n,family,metric in [(69,"debit","no_quantity_match"),(70,"order","parameter_payer")]:
    totals(family,{k:v[metric] for k,v in load(directory(n)/"results.json")["runtime"]["projects"].items()})
for r in native["roles"]:
    record("role",r["project"],r["source"],r["line"],r["name"],r["key"],r["refs"])
totals("role",{r["project"]:r["direct"] for r in load(directory(75)/"results.json")["per_project"]})
smt=load(directory(71)/"v5/smt/v2/run-1/results.json.gz")["paths"]
paths={r["id"]:r for r in load(directory(71)/"v4/paths.json.gz")}
for r in smt:
    if r["project"] not in projects or r["status"]!="conditional":
        continue
    path=paths[r["id"]]
    e,w=path["entry"],path["witness"]
    record("forward",r["project"],e["source_sha256"],e["start_line"],e["signature"],r["entry"],
           [(f["source_sha256"],f["line"]) for f in [*w["call_path"],w["call"]]])
totals("forward",{p:len({r["entry"] for r in smt if r["project"]==p and r["status"]=="conditional"}) for p in projects})
items=load(directory(79)/"manifest.json")["items"]
for r in items:
    if r["project"] in projects:
        record("identity",r["project"],r["source"],r["line"],r["name"],r["id"],[(r["source"],i) for i in [*r["lines"],*r["functions"]]])
totals("identity",{p:len({r["id"] for r in items if r["project"]==p}) for p in projects})

questions=load(directory(84)/"questions.json")
questions["identity"]="谁能决定外部合约的地址？协议是否把这个地址当作具备特定资格的主体，并让它影响受保护的资产、资格或状态？检查该次效果的身份依据、有效授权或独立约束。"
lex=re.compile(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""")
def redact(m):
    return re.sub(r"[^\n]"," ",m[0]) if m[0].startswith("/") else m[0]
sources={}
for h,c in catalog.items():
    raw=(root/c["path"]).read_bytes()
    assert digest(raw)==h
    sources[h]=lex.sub(redact,raw.decode()).splitlines()
tasks={}
for key,r in rows.items():
    anchors=[(r["source"],r["line"]),*map(tuple,r["refs"])]
    docs=[]
    for h in dict.fromkeys(h for h,_ in anchors):
        lines=sources[h]
        defs=catalog[h]["functions"]
        core={f["id"] for sh,line in anchors if sh==h for f in defs if f["line"]<=line<=f["end"]}
        selected=set(core)
        frontier=core
        for _ in range(2):
            frontier={i for f in defs if f["id"] in frontier for i in f["refs"]}-selected
            selected.update(frontier)
        keep={line for sh,line in anchors if sh==h}
        keep.update(i for i,s in enumerate(lines,1) if re.match(r"\s*pragma\s+solidity",s))
        for f in defs:
            if f["id"] in selected:
                keep.update(range(f["line"],f["end"]+1))
                keep.add(f["header"])
        docs.append(dict(file=h[:10],lines=[f"{i} {lines[i-1].strip()}" for i in sorted(keep) if lines[i-1].strip()]))
    tasks[key]=dict(question=questions[r["family"]],observations=dict(entry=[r["source"][:10],r["line"],r["name"]],
        related_lines=[[h[:10],n] for h,n in r["refs"]]),documents=docs)
assert all(any(d["lines"] for d in t["documents"]) for t in tasks.values())
freeze("inventory.json",rows)
hash_tasks=freeze("inputs.json",dict(sorted(tasks.items())))
freeze("manifest.json",dict(experiment=86,registry_versions=[203,204,205],source_hashes={h:c["path"] for h,c in catalog.items()},
    registry_sha256={str(n):digest(gzip.decompress(p.read_bytes())) for n,p in [(203,directory(67)/"registry-203.json.gz"),(204,directory(71)/"v4/registry-204.json.gz"),(205,directory(73)/"centrifuge-imports/registry-205.json.gz")]},
    question="Strict entry precision and mechanism recall across six detectors on a full frozen candidate archive.",
    selection="All frozen runtime candidates within projects.json. Static per-project counts checked before labeling. All 94 projects; substep uses its original 83-project scope.",
    budget="One independent Luna High classification per candidate-family entry, no tools, 4000 output tokens, no semantic retries.",
    model="gpt-6-luna",effort="high",max_output_tokens=4000,max_turns=len(tasks),tasks_sha256=hash_tasks,prompt_sha256=digest((here/"prompt.txt").read_bytes())))
print(len(tasks),Counter(r["family"] for r in rows.values()),"largest packet bytes",max(len(json.dumps(t)) for t in tasks.values()))
