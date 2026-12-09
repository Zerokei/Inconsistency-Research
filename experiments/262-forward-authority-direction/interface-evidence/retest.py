"""Paired input-only check using source-bound interface declarations."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import finalize
from run import ROOT, previous, prepared, digest, encoded, freeze, pinned, check_request
from review import attribute
r2=finalize.r2
KEYS=("afe7d61197889190bc5c","a40e50580440779f496a","d225baaf2f340a03a324")


def build():
    orig, base, bodies=r2.setup()
    pinned(HERE.parent/"r2/manifest.json",digest(encoded(orig)))
    prior,_,_=prepared()
    st=json.loads(pinned(previous.HERE/"static.json", prior["static_sha256"]))
    path_ids={k:[p["id"] for p in st[k]["paths"] if p["decision"]=="review"] for k in KEYS}
    decl=json.loads(subprocess.check_output(["node",str(HERE/"declarations.cjs")],
                    input=encoded(sorted({i for ids in path_ids.values() for i in ids}))))
    sources={s["sha256"]:f for f,s in prior["source_files"].items()}
    packets, requests, additions={}, {}, {}
    for k,ids in path_ids.items():
        packet=deepcopy(base[k]); additions[k]=[]
        docs={d["file"]:d for d in packet["documents"]}
        seen=set()
        for i in ids:
            for item in decl[i]:
                sha=item["sha"]; tag=sha[:10]
                if (sha,item["name"]) in seen: continue
                seen.add((sha,item["name"]))
                if tag not in docs: raise ValueError("interface outside current document cohort")
                lines=pinned(ROOT/sources[sha],sha).decode().splitlines()
                current={int(s.split()[0]):s for s in docs[tag]["lines"]}
                new=[]
                for span in item["spans"]:
                    for n in range(span["line"],span["line"]+span["length"]):
                        if n in current: continue
                        line=lines[n-1].strip()
                        if line and not line.startswith(("//","/*","*")):
                            current[n]=f"{n} {line}"; new.append(n)
                docs[tag]["lines"]=[current[n] for n in sorted(current)]
                additions[k].append({"interface":item["name"],"file":tag,"added_lines":new})
        packets[k]=packet
        body=json.loads(bodies[k])
        body["input"]=json.dumps(packet,ensure_ascii=False)
        body=previous.prepare_request(json.dumps(body,ensure_ascii=False).encode())
        requests[k]=body
    meta=dict(experiment=262, revision="interface-evidence", registry_version=prior["registry_version"],
              registry_sha256=prior["registry_sha256"], r2_manifest_sha256=digest(encoded(orig)),
              selection="同入口相反方向额度、固定目标资产案例、排队合法对照。仅补静态路径中源码实际引用的接口声明。",
              prompt_sha256=digest((HERE.parent/"r2/prompt.txt").read_bytes()),model=previous.MODEL,
              effort=previous.EFFORT,max_output_tokens=previous.MAX_OUTPUT_TOKENS,
              max_additional_requests=len(KEYS),semantic_retries=0,files={n:digest((HERE/n).read_bytes()) for n in ("declarations.cjs","retest.py")},
              packet_sha256=digest(encoded(packets)), additions=additions,requests={k:digest(b) for k,b in requests.items()})
    return meta,packets,requests


def load():
    meta=json.loads((HERE/"manifest.json").read_bytes())
    for n,h in meta["files"].items(): pinned(HERE/n,h)
    packets=json.loads(pinned(HERE/"packets.json",meta["packet_sha256"]))
    orig,_,base=r2.setup()
    if digest(encoded(orig))!=meta["r2_manifest_sha256"] or set(packets)!=set(KEYS): raise ValueError("scope mismatch")
    bodies={}
    for k,p in packets.items():
        b=json.loads(base[k]);b["input"]=json.dumps(p,ensure_ascii=False)
        bodies[k]=previous.prepare_request(json.dumps(b,ensure_ascii=False).encode());check_request(bodies[k],meta["requests"][k])
    return meta,packets,bodies


def dispatch(meta,bodies):
    import os,httpx
    from dotenv import load_dotenv
    from concurrent.futures import ThreadPoolExecutor
    sys.path.insert(0,str(HERE.parents[1]/"200-taint-orphan-recovery"))
    from recovery import submit
    load_dotenv(ROOT/".env")
    orig,_,base=r2.setup()
    with httpx.Client(timeout=httpx.Timeout(360,connect=20),follow_redirects=False) as client:
        def one(k):
            h=meta["requests"][k]
            if orig["requests"][k]==h:
                assert base[k]==bodies[k]
                # A genuinely unchanged packet must reuse its r2 receipt.
                source=r2.HERE/"receipts"/f"{h}-taint.json"
                freeze(HERE/"receipts"/source.name,source.read_bytes())
                return
            check_request(bodies[k],h)
            attempt=submit(bodies[k],HERE/"receipts",client,lambda:os.getenv("OPENAI_API_KEY"))
            print(k,attempt["state"],flush=True)
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(one,KEYS))


def report():
    meta, packets, _=load()
    ground=json.loads((HERE.parent/"final.json").read_bytes())["grant_sites"]
    rows={}
    for k,h in meta["requests"].items():
        file=HERE/"receipts"/f"{h}-taint.json"
        row=rows[k]={"verdict":None,"status":"missing"}
        if not file.exists(): continue
        raw=file.read_bytes();j=json.loads(raw)
        assert j["request_sha256"]==h
        a=j["attempts"][-1];row.update(receipt_sha256=digest(raw),status=a["state"])
        if a["state"]!="received":continue
        r=json.loads(a["raw_response"]);row.update(status=r["status"],incomplete_details=r.get("incomplete_details"))
        if r["status"]!="completed":continue
        texts=[c["text"] for m in r["output"] if m["type"]=="message" for c in m["content"] if c["type"]=="output_text"]
        if len(texts)!=1:
            row["status"]="no_structured_answer";continue
        row.update(finalize.normalize(packets[k],json.loads(texts[0]),ground[k]))
    return rows


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("action",choices=["prepare","run","verify","inspect","score"]);args=parser.parse_args()
    if args.action in {"prepare","verify"}:
        meta,packets,_=build()
        for n,raw in [("manifest.json",encoded(meta)),("packets.json",encoded(packets))]:
            if args.action=="prepare":freeze(HERE/n,raw)
            else:pinned(HERE/n,digest(raw))
    meta,packets,bodies=load()
    if args.action=="run":dispatch(meta,bodies)
    if args.action in {"inspect","score"}:
        rows=report()
        if args.action=="score":freeze(HERE/"results.json",encoded(rows))
        print(json.dumps(rows,ensure_ascii=False))
    if args.action=="verify" and (HERE/"results.json").is_file():pinned(HERE/"results.json",digest(encoded(report())))
