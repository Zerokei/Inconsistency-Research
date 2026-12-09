"""Freeze the full entry comparison and the requests that are eligible for differential review."""
import gzip
import json
import re
import subprocess
from collections import Counter
from pathlib import Path
import sys
from scan import HERE, EXP, ROOT, CACHE, inventory

sys.path.insert(0,str(EXP/"247-economic-credit-targets"))
import run as frozen

read, sha, encode = frozen.read,frozen.digest,frozen.encode
LIMITS = "局部表达式按各自函数的调用帧解释。外部同签名实现仅是可能绑定；赋值和调用意图均须核对实际净效果。"
PROMPT = (EXP/"233-compiler-authoritative-taint/prompt.txt").read_text()
CONFIG = read(EXP/"234-economic-taint-regression/manifest.json")
QUESTION = (EXP/"227-credit-obligation-taint/question.txt").read_text()
assert sha(PROMPT.encode()) == CONFIG["prompt_sha256"] and sha(QUESTION.encode()) == CONFIG["question_sha256"]


def build(entry,siblings,lines):
    refs = list(entry["docs"])
    compatible = []
    docs = {key:frag for _,r in siblings for key,frag in r.get("fragments",{}).items()}
    for effect in entry["effects"]:
        if effect["kind"] not in ("external_issuance","share_deposit"):
            continue
        receiver = effect.get("receiver_type","").removeprefix("contract ")
        for other,r in siblings:
            for impl in r.get("implementations",{}).get(effect["signature"],[]):
                if receiver in other["production"] and receiver != impl["host"]:
                    continue
                compatible.append(dict(at=effect["line"],host=impl["host"],documents=impl["docs"]))
                refs.extend(impl["docs"])
    budget,chosen,omitted = 32000,{},[]
    for ref in dict.fromkeys(refs):
        frag = docs[ref]
        if len(frag["code"]) <= budget:
            chosen[ref] = frag
            budget -= len(frag["code"])
        else:
            omitted.append(ref)
    effects = frozen.credit.candidates(entry)
    root_doc = docs[refs[0]]
    obs = dict(entry=[root_doc["unit"],entry["line"],entry["signature"]],host=entry["host"],
               candidates=effects,typed_effects=entry["effects"],calls=entry["links"],
               compatible_implementations=compatible,omitted=omitted,analysis_limits=LIMITS)
    return dict(question=QUESTION.strip(),obligations=[frozen.credit.obligation(e) for e in effects],
                observations=obs,documents=frozen.credit.documents(dict(documents=chosen),lines))


def comparison():
    units,cases = inventory()
    census = read(EXP/"215-entitlement-credit/census.json")
    selections = {}
    rows = {}
    dir_wires = CACHE/"wires"
    dir_wires.mkdir(exist_ok=True)
    packed = {}
    for side in ("old","new"):
        results = [json.loads(gzip.decompress((CACHE/str(i)/(side+".json.gz")).read_bytes())) for i in range(len(units))]
        selections[side] = [dict(state=r["state"],entries=r["entries"],candidates=len(r["candidates"]),
                            context_error=r["context_error"]) for r in results]
        for i,(u,r) in enumerate(zip(units,results,strict=True)):
            assert r["source"] == u["sha"]
            assert r["entries"] == census[i]["public_entries"] and r["state"] == census[i]["state"]
            if side == "old":
                assert len(r["candidates"]) == census[i]["candidates"]
            if not r["candidates"]:
                continue
            group = [j for j,other in enumerate(units) if u["project"] == other["project"] and
                     Path(u["path"]).parent == Path(other["path"]).parent]
            siblings = [(units[j],results[j]) for j in group]
            paths = {}
            for j in [*group,i]:
                for idx in (CACHE/str(j)).glob("*.index"):
                    paths[idx.stem[:12]] = str(idx.with_suffix(""))
            lines = {k:Path(p+".sol").read_bytes().decode().splitlines() for k,p in paths.items()}
            batch,keys = [],[]
            for e in r["candidates"]:
                key = (i,e["host"],e["signature"],e["line"])
                row = rows.setdefault(key,dict(unit=i,project=u["project"],source=u["sha"],host=e["host"],entry=e["signature"],line=e["line"]))
                assert side not in row
                info = row[side] = {"effects_sha256":sha(encode(e["effects"]))}
                if r["context_error"]:
                    info["error"] = "selector_context_failure"
                    continue
                try:
                    candidate = build(e,siblings,lines)
                    # Identical neutral packets and compiler indexes need only one declaration binding.
                    ids = tuple(sorted((d["file"],paths[d["file"]]) for d in candidate["documents"]))
                    fingerprint = (sha(encode(candidate)),ids)
                    if fingerprint in packed:
                        info.update(packed[fingerprint])
                    else:
                        keys.append((info,fingerprint))
                        batch.append(candidate)
                except (KeyError,ValueError,AssertionError) as exc:
                    info["error"] = f"{type(exc).__name__}: {exc}"
            if not batch:
                continue
            output = frozen.node(HERE/"bind.cjs",dict(sources=paths,packets=batch))
            for item,(info,fingerprint) in zip(output,keys,strict=True):
                if "error" in item:
                    info["error"] = item["error"]
                else:
                    packet = item["packet"]
                    base = frozen.baseline.original_body(packet,PROMPT,CONFIG,CONFIG["max_output_tokens"])
                    wire = frozen.taint_budget.prepare_request(base)
                    info.update(request=sha(wire),historical_budget_request=sha(base))
                    path = dir_wires / (sha(wire)+".gz")
                    if not path.exists():
                        path.write_bytes(gzip.compress(wire,mtime=0))
                packed[fingerprint] = dict(info)
    for row in rows.values():
        a,b = row.get("old"),row.get("new")
        if a is None: state = "added"
        elif b is None: state = "removed"
        elif "request" not in b: state = "unbuilt"
        elif "request" not in a: state = "restored"
        elif a["request"] == b["request"]: state = "unchanged"
        else: state = "changed"
        row["comparison"] = state
    return units,cases,selections,list(rows.values())


def main():
    units,cases,selected,rows = comparison()
    # Check both transport formats, including the archived ordinary task-ID receipts.
    files = subprocess.check_output(["rg","--files","--hidden","--no-ignore","experiments",
                                     "-g","**/receipts/*.json"],cwd=ROOT,text=True).splitlines()
    wanted = {r["new"]["request"] for r in rows if r.get("new",{}).get("request")}
    exact = {}
    header = re.compile(rb'"request_sha256"\s*:\s*"([0-9a-f]{64})"')
    for name in sorted(files):
        path = ROOT/name
        if HERE in path.parents:
            continue
        with path.open("rb") as stream:
            head = stream.read(16384)
        match = header.search(head)
        if not match:
            with path.open("rb") as stream:
                match = header.search(stream.read())
        if match and match[1].decode() in wanted:
            h = match[1].decode()
            rec = read(path)
            if rec.get("request_sha256") != h:
                continue
            valid = rec.get("response",{}).get("status") == "completed" or any(
                t.get("state") == "received" and json.loads(t["raw_response"]).get("status") == "completed"
                for t in rec.get("attempts",[]))
            if valid:
                exact.setdefault(h,path)
    old = {read(p)["request_sha256"]:p for p in (EXP/"234-economic-taint-regression/receipts").glob("*.json")}
    queue = {}
    for r in rows:
        h = r.get("new",{}).get("request")
        if not h:
            continue
        if h in exact:
            p = exact[h]
            assert read(p)["request_sha256"] == h
            r["identical_receipt"] = str(p.relative_to(ROOT))
        earlier = old.get(r["new"]["historical_budget_request"])
        if earlier and read(earlier)["status"] == "completed":
            r["historical_budget_receipt"] = str(earlier.relative_to(ROOT))
        if r["comparison"] in {"added","changed","restored"} and h not in exact:
            queue[h] = "requests/"+h+".json.gz"
    for h,dest in queue.items():
        file = HERE/dest
        file.parent.mkdir(exist_ok=True)
        frozen.freeze(file,(CACHE/"wires"/(h+".gz")).read_bytes())
    detail = dict(projects=len({u["project"] for u in units}),cases=len(cases),
                  units=[dict(path=u["path"],source=u["sha"],old=selected["old"][i],new=selected["new"][i]) for i,u in enumerate(units)],
                  entries=rows,queue=queue)
    frozen.freeze(HERE/"comparison.json",encode(detail))
    print(Counter(r["comparison"] for r in rows),len(queue),"to review",sum("identical_receipt" in r for r in rows),"exact receipts")

if __name__ == "__main__":
    main()
