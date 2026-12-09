"""Join frozen labels only after task selection. Do not use inference results here."""
import json
from hashlib import sha256
from collections import defaultdict
from pathlib import Path
here=Path(__file__).resolve().parent
exp=here.parent
root=exp.parent
def read(p):
    return json.loads(p.read_bytes())
def artifact(n,p):
    return read(next(exp.glob(f"{n}-*"))/p)
def digest(p):
    return sha256(p.read_bytes()).hexdigest()
rows=read(here/"inventory.json")
catalog=read(here/"static.json")["catalog"]
goals=defaultdict(dict)
def add(family,gt,h,line,*,effect=None,project=None):
    matches=set()
    for k,r in rows.items():
        if r["family"]!=family or (project and r["project"]!=project):
            continue
        for source,start in [(r["source"],r["line"]),*r.get("aliases",[])]:
            if source!=h:
                continue
            spans=[f for f in catalog[h]["functions"] if f["line"]==start and f["line"]<=line<=f["end"]]
            if (line==start or spans) and (not effect or list(effect) in r["refs"]):
                matches.add(k)
    if len(matches)!=1:
        raise ValueError((family,gt,h,line,effect,matches))
    bucket=goals[family].setdefault(str(gt),[])
    for k in matches:
        if k not in bucket:
            bucket.append(k)
for r in artifact(68,"matrix.json")["rows"]:
    if r["frozen_status"]=="direct":
        s=r["relation"]
        add("substep",r["mechanism"],digest(root/s["path"]),s["substep_line"])
goals["substep"]["124"]=[]
for r in artifact(69,"results.json")["checks"]:
    if r["kind"]=="gt":
        add("debit",r["id"],r["sha"],r["line"],effect=(r["sha"],r["debit_lines"][0]))
for r in artifact(70,"oracle.json")["cases"]:
    h=r["source"]["sha256"]
    add("order",r["mechanism_id"],h,r["entry"]["definition_line"],effect=(h,r["effects"][0]["site_line"]))
for r in artifact(71,"oracle.json")["direct_gt"]:
    s=r["entry"]["source"]
    add("forward",r["ordinal"],s["sha256"],s["definition_line"])
s=artifact(71,"v4/evaluation.json")["case_081"]
add("forward",81,digest(root/s["entry_source"]),534)
for r in artifact(75,"results.json")["matrix"]:
    h=r["source_sha256"]
    add("role",r["mechanism"],h,r["entry_line"],effect=(h,r["write_line"]))
for r in artifact(83,"evaluation.json").values():
    for gt in r["mechanisms"]:
        add("identity",int(gt),r["source_sha256"],r["line"],project=r["project"])
coverage=artifact(84,"coverage.json")["direct"]
for family,targets in coverage.items():
    assert {int(g) for g in goals[family] if int(g) not in (81,124)}==set(targets)
for fam,ft in goals.items():
    print(fam,len(ft),sum(map(len,ft.values())))
(here/"reference.json").write_text(json.dumps(goals,indent=2,sort_keys=True)+"\n")
