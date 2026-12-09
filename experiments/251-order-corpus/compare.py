"""Compare full frozen E2 requests, independently of evaluation labels."""
from collections import Counter
import gzip
import json
from pathlib import Path
import re
import subprocess
import sys

from scan import HERE, EXP, ROOT, CACHE, cfg, read, sha, encode, inventory
sys.path.insert(0,str(EXP/"247-economic-credit-targets"))
import run as frozen

load = frozen.baseline.regression.load
order = load(EXP/"223-order-ir-shared-taint/prepare.py","e2_order")
document = order.document
# The historical builder collects neutral anchors, then its single-file document.
# Defer that last step to verify all source hashes before interpreting line numbers.
order.document = lambda *_: None
bound = load(EXP/"225-bound-authorization-taint/batch.py","e2_bound")
CONFIG = read(EXP/"234-economic-taint-regression/manifest.json")
PROMPT = (ROOT/cfg["prompt"]).read_text()
QUESTION = (ROOT/cfg["question_file"]).read_text()
assert sha(PROMPT.encode()) == CONFIG["prompt_sha256"] and sha(QUESTION.encode()) == CONFIG["question_sha256"]
CATALOG = read(order.PREVIOUS/"static.json")["catalog"]


def candidate(row, ir, d, functions, legacy_encoded):
    h = row["declaring_source"]
    source = d/(h+".sol")
    irrow = dict(line=row["line"],sha256=h,source=str(source))
    static,packet = order.order_packet(irrow,{"state":"compiled","compiler":None,"ir":ir},[])
    if not packet:
        return None,None
    cs = static["candidates"]
    item = dict(effects=len(cs))
    detector = order.Detector(ir)
    files = {h}
    obs = packet["observations"]
    lines = {n for _,n in obs["related_lines"]}
    for c in cs:
        effect = detector.effects[c["effect"]]
        if c["effect"] in legacy_encoded:
            # The released 224 arm attaches the encoding proof before 225 binds roles.
            proof = {k:order.anchor({"evidence":effect[k]}) for k in
                     ("encoding_evidence","selector_evidence","token_family_evidence","evidence")}
            c["payment_encoding"] = dict(selector=effect["selector"],family_basis=effect["token_family_basis"],proof=proof)
            for ref in proof.values():
                files.add(ref["source_sha256"])
                lines.update(range(ref["start_line"],ref["end_line"]+1))
        facts = [c["source"], *c["static_hint"]["evidence"]]
        facts.extend(order.anchor(detector.frames[f]) for f in effect["path"])
        facts.extend(order.anchor(detector.conditions[g]) for g in detector.guards(effect["conditions"]))
        for check in c["signer_checks"]:
            facts.extend((check["check"],check["recovery"]))
        files.update(v["source_sha256"] for v in facts)
    obs["related_lines"] = [[h[:10],n] for n in sorted(lines)]
    item["effects_sha256"] = sha(encode(cs))
    if files != {h}:
        item["error"] = "multi_source_evidence_outside_v1_single_file_task_builder"
        return item,None
    raw = source.read_bytes()
    assert sha(raw)==h
    funcs = CATALOG[h]["functions"] if h in CATALOG else functions[h]
    doc = document(raw,h,funcs,[row["line"],*[n for _,n in obs["related_lines"]]])
    return item,dict(question=QUESTION.strip(), obligations=[bound.obligation(c) for c in cs],
                     observations=obs, documents=[doc])


def compare_unit(i,u,wires):
    d = CACHE/str(i)
    entries = read(d/"entries.json")
    functions = json.loads(gzip.decompress((d/"functions.json.gz").read_bytes()))
    results = []
    requests = []
    packed = {}
    for j,entry in enumerate(entries):
        row = dict(unit=i,project=u["project"],**{k:v for k,v in entry.items() if k not in ("old","new","shared")})
        legacy_encoded = set()
        for arm in ("old","new"):
            if not entry.get(arm): continue
            if arm=="new" and entry.get("shared"):
                if "old" in row: row[arm]=row["old"]
                continue
            ir = json.loads(gzip.decompress((d/f"{j}-{arm}.gz").read_bytes()))
            if arm == "old":
                legacy_encoded = {e["id"] for e in ir["effects"] if e.get("confidence") == "source_bound_encoded_payment_intent"}
            item,packet = candidate(row,ir,d,functions,legacy_encoded)
            if item is None: continue
            row[arm]=item
            if packet is None: continue
            fingerprint = sha(encode(packet))
            if fingerprint not in packed:
                requests.append(packet)
                packed[fingerprint]=[]
            packed[fingerprint].append(item)
        results.append(row)
    if requests:
        paths = {p.stem[:10]:str(p.with_suffix("")) for p in d.glob("*.index")}
        assert len(paths)==len(list(d.glob("*.index")))
        output = frozen.node(EXP/"248-economic-credit-corpus/bind.cjs",dict(sources=paths,packets=requests))
        for req,result in zip(requests,output,strict=True):
            if "error" in result: info = dict(error=result["error"])
            else:
                base = frozen.baseline.original_body(result["packet"],PROMPT,CONFIG,CONFIG["max_output_tokens"])
                wire = frozen.taint_budget.prepare_request(base)
                h=sha(wire)
                info=dict(request=h,historical_budget_request=sha(base))
                wires.setdefault(h,wire)
            for item in packed[sha(encode(req))]: item.update(info)
    return results


def valid_receipt(path,wire):
    rec=read(path)
    if rec.get("request_sha256")!=sha(wire): return False
    responses=[rec["response"]] if "response" in rec else [json.loads(t["raw_response"]) for t in rec.get("attempts",[]) if t["state"]=="received"]
    if len(responses)!=1: return False
    res=responses[0]
    req=json.loads(wire)
    if res.get("status")!="completed" or any(res.get(k)!=req[k] for k in ("model","max_output_tokens","tools","store","instructions")) or res["reasoning"]["effort"]!=req["reasoning"]["effort"]: return False
    texts=[c["text"] for out in res["output"] for c in out.get("content",[]) if c["type"]=="output_text"]
    if len(texts)!=1: return False
    try: ans=json.loads(texts[0])
    except ValueError: return False
    props=req["text"]["format"]["schema"]["properties"]
    lines={int(s.split()[0]) for d in json.loads(req["input"])["documents"] for s in d["lines"]}
    cites=ans.get("source_lines",[])
    return set(ans)==set(props) and ans["verdict"] in props["verdict"]["enum"] and all(isinstance(ans[k],str) for k in props if k!="source_lines") and isinstance(cites,list) and all(type(n) is int for n in cites) and 2<=len(set(cites))<=5 and set(cites)<=lines


def archives(wires):
    paths=subprocess.check_output(["rg","--files","--hidden","--no-ignore","experiments","-g","**/receipts/*.json"],cwd=ROOT,text=True).splitlines()
    head=re.compile(rb'"request_sha256"\s*:\s*"([0-9a-f]{64})"')
    found={}
    for p in sorted(paths):
        path=ROOT/p
        if HERE in path.parents: continue
        with path.open("rb") as f:
            buf=f.read(16384)
            m=head.search(buf)
            if not m: m=head.search(buf+f.read())
        if m and (h:=m[1].decode()) in wires and valid_receipt(path,wires[h]):
            found.setdefault(h,p)
    return found


def main():
    units,cases=inventory()
    wires={}
    all_rows=[row for i,u in enumerate(units) for row in compare_unit(i,u,wires)]
    errors=[row for row in all_rows if "error" in row]
    exact=archives(wires)
    historic={read(p)["request_sha256"]:p for p in (EXP/"234-economic-taint-regression/receipts").glob("*.json")}
    queue={}
    entries=[]
    for r in all_rows:
        a,b=r.get("old"),r.get("new")
        if not a and not b: continue
        state="added" if not a else "removed" if not b else "unbuilt" if not b.get("request") else "restored" if not a.get("request") else "unchanged" if a["request"]==b["request"] else "changed"
        r["comparison"]=state
        h=(b or {}).get("request")
        if h:
            if h in exact: r["identical_receipt"]=exact[h]
            lower=historic.get(b["historical_budget_request"])
            if lower:
                packet=json.loads(json.loads(wires[h])["input"])
                original=frozen.baseline.original_body(packet,PROMPT,CONFIG,CONFIG["max_output_tokens"])
                if valid_receipt(lower,original): r["historical_budget_receipt"]=str(lower.relative_to(ROOT))
            if state in {"added","changed","restored"} and h not in exact:
                queue[h]="requests/"+h+".json.gz"
        entries.append(r)
    for h,p in queue.items():
        (HERE/p).parent.mkdir(exist_ok=True)
        frozen.freeze(HERE/p,gzip.compress(wires[h],mtime=0))
    stats=[]
    for i,u in enumerate(units):
        rows=[r for r in all_rows if r["unit"]==i]
        stats.append(dict(unit=i,project=u["project"],source=u["sha"],path=u["path"],state=u["state"],
                          production=sum(r["group"]=="production" for r in rows),
                          legacy_panel=sum(r["group"]=="legacy_panel" for r in rows),
                          truncated=sum(bool(r.get("truncated")) for r in rows),
                          errors=sum("error" in r for r in rows)))
    result=dict(projects=len({u["project"] for u in units}),cases=len(cases),units=stats,
                entries=entries,errors=errors,queue=queue)
    # The authorized batch is an independent immutable wire manifest.
    assert read(HERE/"comparison.json")["queue"] == queue
    frozen.freeze(HERE/"verified-comparison.json",encode(result))
    print(dict(states=Counter(r["comparison"] for r in entries),queue=len(queue),errors=len(errors),
               exact=sum("identical_receipt" in r for r in entries),historical=sum("historical_budget_receipt" in r for r in entries)))


if __name__=="__main__":
    main()
