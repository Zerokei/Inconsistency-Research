"""Freeze an explicit, closed retrospective sample. No arbitrary-project input."""
from pathlib import Path
import gzip
import hashlib
import json
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
def read(path):
    return json.loads(path.read_bytes())

def digest(data):
    return hashlib.sha256(data).hexdigest()

def dump(name, data):
    (HERE / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")

def archive(number, filename):
    return read(next(HERE.parent.glob(number + "-*")) / filename)

registry_path = next(HERE.parent.glob("73-*/centrifuge-imports/registry-205.json.gz"))
registry_bytes = gzip.decompress(registry_path.read_bytes())
registry = json.loads(registry_bytes)
paths = {}
hashes = {}
for case in registry["cases"]:
    for src in case["source_files"]:
        p = src["path"]
        if p.startswith("datasets/test_cases/") and "/buggy/" in p:
            hashes[p] = src["sha256"]
            paths.setdefault(src["sha256"], p)

questions = read(HERE / "questions.json")
tasks, labels = {}, {}
# Preserve strings and line numbering while eliminating comments, including audit hints.
lex = re.compile(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""")
def redact(match):
    token = match[0]
    if token.startswith("/"):
        return re.sub(r"[^\n]", " ", token)
    return token

def add(family, identity, file, anchors, extra=()):
    assert file in hashes
    raw = (ROOT / file).read_bytes()
    assert digest(raw) == hashes[file]
    lines = lex.sub(redact, raw.decode()).splitlines()
    # Use complete bodies of the nearest enclosing concrete function/modifier.
    masked = [lex.sub(lambda m: " " * len(m[0]), s) for s in lines]
    spans = []
    for i,s in enumerate(masked):
        if not re.match(r"^\s*(?:function\b|constructor\s*\(|modifier\b|fallback\s*\(|receive\s*\()", s):
            continue
        depth = 0
        opened = False
        for j in range(i, min(i+350,len(lines))):
            fragment = masked[j]
            if not opened:
                if ";" in fragment.split("{",1)[0]:
                    break
                opened = "{" in fragment
            depth += fragment.count("{") - fragment.count("}")
            if opened and depth == 0:
                spans.append((i+1,j+1))
                break
    selected = set()
    for a in [*anchors,*extra]:
        lo,hi = min(((lo,hi) for lo,hi in spans if lo<=a<=hi),key=lambda s:s[1]-s[0])
        selected.update(range(lo, hi+1))
    source = [f"{i} {lines[i-1].rstrip()}" for i in sorted(selected) if lines[i-1].strip()]
    packet = dict(question=questions[family], observations={"entry":anchors[0],"related_lines":anchors[1:]}, source=source)
    key = digest(json.dumps(packet,ensure_ascii=False,sort_keys=True).encode())[:16]
    assert key not in tasks
    tasks[key] = packet
    labels[key] = dict(family=family, identity=identity, path=file, sha256=hashes[file], anchors=anchors, context=list(extra))

sub = archive("68","matrix.json")["rows"]
for row in sub:
    if row["mechanism"] in (53,76):
        r = row["relation"]
        add("substep", row["mechanism"], r["path"], [r["substep_line"],r["parent_line"]])
samples = archive("67","results.json")["review_sample"]
for i,parent in [(0,3349),(2,2254)]:
    r=samples[i]
    add("substep", r["function"],r["path"],[r["line"],parent])
debits=archive("69","results.json")["checks"]
for r in debits:
    if r["kind"]=="gt" and r["id"] in (28,142):
        add("debit",r["id"],paths[r["sha"]],[r["line"],*r["debit_lines"]])
for r in archive("69","reference.json")["controls"][:2]:
    add("debit",r["id"],r["path"],[r["line"]])
orders=archive("70","oracle.json")
for r in [r for r in orders["cases"] if r["mechanism_id"] in (4,77)]+orders["controls"][:2]:
    add("order",r.get("mechanism_id",r["id"]),r["source"]["path"],[r["entry"]["definition_line"],*[e["site_line"] for e in r["effects"]]])
forward=archive("71","oracle.json")
for r in [r for r in forward["direct_gt"] if r["ordinal"] in (18,101)]+forward["controls"][:2]:
    p=r["entry"]["source"]
    w=r["witness"]["call_source"]
    add("forward",r.get("ordinal",r["id"]),p["path"],[p["definition_line"],w["line"] if isinstance(w,dict) else w])
roles=archive("75","results.json")["matrix"]
for r in roles:
    if r["mechanism"] in (48,75):
        a=[r["entry_line"],r["write_line"]]
        for kind in ("condition","effect"):
            h,line,_=r["guarded_use"][kind]
            assert h==r["source_sha256"]
            a.append(line)
        add("role",r["mechanism"],paths[r["source_sha256"]],a)
for r in archive("75","reference.json")["controls"][:2]:
    add("role",r["name"],paths[r["source_sha256"]],[r["entry_line"]],[1551,1611,1560])
doc=(ROOT/"misc/planning/gt-detection-paths.md").read_text().split("## 审计单列 · 首次配置抢占")[1].split("<details>")[0]
init={}
for row in doc.splitlines():
    m=re.match(r"\| (\d{3}) \|",row)
    if m:
        init[int(m[1])] = row
for n,context in [(14,[677,802,806]),(116,[9627,9656])]:
    p,line=re.search(r"\(\.\./\.\./(datasets/[^)]+\.sol)#L(\d+)\)",init[n]).groups()
    add("initial",n,p,[int(line)],context)
pool=labels[next(k for k,v in labels.items() if v["identity"]==116)]["path"]
add("initial","owner-constructor",pool,[1984])
add("initial","nonzero-constructor-assignment",pool,[9627],[9668,9656])

groups=dict(substep=[r["mechanism"] for r in sub if r["frozen_status"]=="direct"],
            debit=sorted({r["id"] for r in debits if r["kind"]=="gt"}),
            order=sorted({r["mechanism_id"] for r in orders["cases"]}),
            forward=[r["ordinal"] for r in forward["direct_gt"]],role=sorted({r["mechanism"] for r in roles}),
            identity=[17,25,43,56,57,66,69,72])
dump("coverage.json",dict(direct=groups,conditional=[81],initialization_classified=sorted(init)))
dump("reference.json",labels)
dump("inputs.json",dict(sorted(tasks.items())))
dump("manifest.json",dict(registry_version=205,registry_snapshot=str(registry_path.relative_to(ROOT)),
     registry_sha256=digest(registry_bytes),experiment=84,question="Can family-specific Taint questions adjudicate frozen archive entries and legal controls?",
     model="gpt-6-luna",effort="high",max_output_tokens=4000,tools=[],max_turns=len(tasks),semantic_retries=0,
     selection="Purposeful two registered mechanisms and two legal near-neighbors per family. Source-anchored development replay; initialization conditional on deployment. No candidate-discovery or population precision estimate.",
     scoring="Predefined matched relation, actor and effect with source evidence; other mechanisms do not count. Conditional initialization must name the state assumption. Abstentions and incomplete outputs remain visible.",
     tasks_sha256=digest((HERE/"inputs.json").read_bytes()),prompt_sha256=digest((HERE/"prompt.txt").read_bytes()),
     reference_sha256=digest((HERE/"reference.json").read_bytes()),coverage_sha256=digest((HERE/"coverage.json").read_bytes())))
