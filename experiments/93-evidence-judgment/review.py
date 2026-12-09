"""Review each frozen entry and report the evidence underlying its decision."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
OLD = EXP / "92-authorization-effect-review/scoped"
sys.path.insert(0, str(EXP / "91-full-entry-parameter-taint"))
from census import BASE, PREV, digest, freeze, packets, read, send_once, verified_json
from entry_review import obj, summarize

BOUNDARY = {"exceeds": "confirmed", "within": "refuted", "undetermined": "unresolved"}
FACETS = ("basis", "scope", "effect")


def schema(task):
    text = {"type":"string"}
    ref = obj({"file":text, "line":{"type":"integer"}})
    facet = obj({"statement":text, "refs":{"type":"array", "items":ref}})
    row = obj({"id":{"type":"string", "enum":[p["id"] for p in task["parameters"]]},
               **{f:facet for f in FACETS}, "boundary":{"type":"string","enum":list(BOUNDARY)},
               "missing":text, "consequence_conditions":text})
    return obj({"decisions":{"type":"array","items":row}})


def bundle():
    other = EXP / "92-authorization-effect-review/v2"
    mods = verified_json(other / "modifiers.json", read(other / "manifest.json")["modifiers_sha256"])
    prompt = (HERE / "prompt.txt").read_text()
    for key, task, old_wire in packets():
        if mods[key]:
            task = {**task, "modifier_context":mods[key]}
        payload = json.loads(old_wire)
        payload.update(instructions=prompt, input=json.dumps(task,ensure_ascii=False))
        payload["text"]["format"].update(name="authorization_evidence",schema=schema(task))
        yield key, task, json.dumps(payload,ensure_ascii=False).encode()


def evaluate(task, response):
    parts = [c["text"] for item in response.get("output",[]) for c in item.get("content",[])
             if c.get("type") == "output_text"]
    if response.get("status") != "completed" or len(parts) != 1:
        return summarize(task, [])
    records = json.loads(parts[0])["decisions"]
    decisions = []
    for r in records:
        valid = all(r[f]["statement"].strip() and r[f]["refs"] for f in FACETS)
        if r["boundary"] == "undetermined" and not r["missing"].strip():
            valid = False
        verdict = BOUNDARY.get(r["boundary"])
        refs = [ref for f in FACETS for ref in r[f]["refs"]]
        # Count malformed/duplicate rows too; no silent promotion to a full answer.
        decisions.append({**r,"verdict":verdict if valid else None,
                          "source_refs":refs,"reason":r["effect"]["statement"]})
    return summarize(task, decisions)


def prepare():
    parent = read(PREV / "manifest.json")
    jobs = {k:digest(b) for k,_,b in bundle()}
    assert len(jobs) == 126
    freeze(HERE / "manifest.json", {
        "experiment":93,"registry_version":parent["registry_version"],"registry_sha256":parent["registry_sha256"],
        "source_hashes":parent["source_hashes"],"selection":"All 126 previously frozen identity-family entries",
        "question":"Does separately recording authorization provenance, scope and effect improve factual correctness and verdicts?",
        "evaluation":"Frozen 8 mechanisms, 57 controls; five predeclared rationale checks in rubric.md",
        "model":parent["model"],"effort":parent["effort"],"max_output_tokens":parent["max_output_tokens"],
        "budget":"One Luna High request per entry, no semantic retries, no tools",
        "prompt_sha256":digest((HERE/"prompt.txt").read_bytes()),"rubric_sha256":digest((HERE/"rubric.md").read_bytes()),
        "baseline_sha256":digest((OLD/"scores.json").read_bytes()),"requests":jobs})


def main():
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["prepare","show","run","score","verify"])
    p.add_argument("entry",nargs="?")
    args=p.parse_args()
    if args.mode=="prepare":
        return prepare()
    m=read(HERE/"manifest.json")
    jobs=list(bundle())
    assert {k:digest(b) for k,_,b in jobs}==m["requests"]
    assert m["rubric_sha256"]==digest((HERE/"rubric.md").read_bytes())
    if args.mode=="show":
        print(next(b.decode() for k,_,b in jobs if k==args.entry))
        return
    if args.mode=="run":
        def send(job):
            k,_,b=job
            path=HERE/"receipts"/(k+".json")
            if not path.exists():
                send_once(path,b)
            assert read(path)["request_sha256"]==m["requests"][k]
        with ThreadPoolExecutor(max_workers=16) as workers:
            list(workers.map(send,jobs))
        return
    old=verified_json(OLD/"scores.json",m["baseline_sha256"])
    results={}
    for k,t,_ in jobs:
        rec=read(HERE/"receipts"/(k+".json"))
        assert rec["request_sha256"]==m["requests"][k] and rec["status"]!="started"
        row=old[k]
        results[k]={**{f:row[f] for f in ("project","entry","gt","control")},
                    "before":row["entry_verdict"],"service":rec["status"],
                    **evaluate(t,rec.get("response",{}))}
    if args.mode=="score":
        freeze(HERE/"scores.json",results)
    else:
        assert results==read(HERE/"scores.json")
    print(Counter(r["entry_verdict"] for r in results.values()))


if __name__=="__main__":
    main()
