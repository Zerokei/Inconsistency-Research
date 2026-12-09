"""Freeze exact request identities, reuse bound receipts and route both arms identically."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import runpy
import subprocess

import httpx
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
P = runpy.run_path(str(EXP / "249-receiver-followup-availability/run.py"))
read, sha, freeze, stage = (P[k] for k in ("read", "sha", "freeze", "stage"))
BUILD = {"old": P["wire"], "new": P["review_request"]}
DEC_DIRS = [EXP / d for d in (
    "243-receiver-registry-role-evidence/decider", "133-receiver-evidence-sufficiency/receipts",
    "129-post-builder-decider/online-v1/receipts", "118-source-authorization-screening/decider-receipts",
    "129-post-builder-decider/receipts", "242-receiver-interface-copies/decider",
    "167-receiver-project-source-verdict/decider-receipts")]


def validate_taint(path, packet, digest):
    saved = read(path)
    assert saved["request_sha256"] == digest
    if "attempts" in saved:
        received = [a for a in saved["attempts"] if a["state"] == "received"]
        if not received:
            return saved["attempts"][-1]["state"], None
        response = json.loads(received[-1]["raw_response"])
    else:
        response = saved.get("response")
        if not isinstance(response, dict):
            return saved.get("status", "invalid"), None
    if response.get("status") != "completed":
        return (response.get("incomplete_details") or {}).get("reason") or response.get("status", "invalid"), None
    try:
        output, = [c["text"] for item in response["output"] for c in item.get("content", []) if c["type"] == "output_text"]
        return "valid", P["taint"].validate_answer(packet, json.loads(output))
    except (ValueError, KeyError, TypeError) as exc:
        return "invalid_answer: " + str(exc), None


def receipt_ref(path):
    return {"path": str(path.relative_to(EXP)), "sha256": sha(path.read_bytes())}


def pin(ref):
    path = EXP / ref["path"]
    assert sha(path.read_bytes()) == ref["sha256"]
    return path


def make_plan():
    old_set = read(EXP / "142-receiver-taint-output-budget/finding-rescore-r237.json")
    inventory = EXP / "119-source-authorization-workload/inventory.json"
    source = EXP / "243-receiver-registry-role-evidence"
    snapshot = EXP / "242-receiver-interface-copies/registry-252.json.gz"
    corpus = read(source / "corpus.json")
    assert sha(gzip.decompress(snapshot.read_bytes())) == corpus["manifest_sha256"]
    spec = dict(experiment=256, family="跨合约来源授权", registry_version=252, registry_sha256=corpus["manifest_sha256"],
                inventory=receipt_ref(inventory), corpus=receipt_ref(source / "corpus.json"),
                decider_questions=receipt_ref(P["stage"].PREVIOUS/"decider-questions.json"),
                bindings=[receipt_ref(p) for p in [source/"build.cjs", HERE/"project.cjs",
                            EXP/"139-receiver-effect-verdict/prompt.txt",EXP/"249-receiver-followup-availability/followup-rule.txt"]],
                models=read(source/"manifest.json")["models"], targets=sorted(set(old_set["targets"]) | {"mimo-m6/M-06","vader-m1/M-01"}),
                historical_hits=old_set["versions"]["142"]["target_hits"], selection="243 全部 91 个静态候选，双臂共享正常路由，按根因去重。",
                budget={"decider":"每个未缓存入口最多一次","taint":"每个正常放行入口每臂最多一次，精确复用优先","forced":0},
                candidates=[])
    assert len(spec["targets"]) == 13 and "decent-bridge-m2/M-02" in spec["targets"]
    files = subprocess.check_output(["rg","--files","--hidden","--no-ignore","-g","*-taint.json",str(EXP)],text=True)
    receipts = defaultdict(list)
    for name in sorted(files.splitlines()):
        path = Path(name)
        if HERE not in path.parents:
            receipts[path.name].append(path)
    for f in sorted((HERE/"packets").glob("*.json")):
        pkt = read(f)
        assert pkt["id"] == f.stem
        raw, _ = stage.inspect_packet(pkt, HERE/"decider")
        row = dict(task=f.stem, packet_sha256=sha(f.read_bytes()), receiver=pkt["receiver"], signature=pkt["signature"],
                   decider_sha256=sha(raw), decider_cache=None, arms={})
        for directory in DEC_DIRS:
            path = directory/f.name
            if path.exists():
                _, dec = stage.inspect_packet(pkt,directory)
                if dec["source"]=="current" and dec["status"]=="answered":
                    row["decider_cache"]=receipt_ref(path)
                    break
        for arm, fn in BUILD.items():
            digest = sha(fn(pkt))
            cached = None
            for path in receipts[digest+"-taint.json"]:
                if validate_taint(path,pkt,digest)[0]=="valid":
                    cached = receipt_ref(path)
                    break
            row["arms"][arm] = {"sha256":digest,"cache":cached}
        spec["candidates"].append(row)
    assert len(spec["candidates"]) == 91
    freeze(HERE/"manifest.json",spec)


def process(action):
    spec=read(HERE/"manifest.json")
    counts=Counter()
    jobs=[]
    missing=[]
    outputs={}
    for row in spec["candidates"]:
        task=row["task"]
        f=HERE/"packets"/(task+".json")
        assert sha(f.read_bytes())==row["packet_sha256"]
        packet=read(f)
        decdir=pin(row["decider_cache"]).parent if row["decider_cache"] else HERE/"decider"
        raw, route=stage.inspect_packet(packet,decdir)
        assert sha(raw)==row["decider_sha256"]
        info={"status":route["status"],"choice":route.get("choice"),"route":None,"arms":{}}
        outputs[task]=info
        if route["status"] != "answered":
            counts["missing_decider"]+=1
            if route["status"]=="not_attempted":
                missing.append(packet)
            continue
        counts["decider_cached" if row["decider_cache"] else "decider_new"]+=1
        info["route"]=route["route"]
        counts[route["route"]]+=1
        if route["route"]!="taint":
            continue
        for arm,data in row["arms"].items():
            digest=data["sha256"]
            body=BUILD[arm](packet)
            P["taint_budget"].check_request(body,digest)
            path=pin(data["cache"]) if data["cache"] else HERE/"receipts"/(digest+"-taint.json")
            status,answer=validate_taint(path,packet,digest) if path.exists() else ("missing",None)
            counts[arm+("_cached" if data["cache"] else "_"+status)]+=1
            info["arms"][arm]=dict(status=status,receipt=receipt_ref(path) if path.exists() else None,answer=answer)
            if status=="missing":
                jobs.append((digest,body))
    print(json.dumps(counts,sort_keys=True), flush=True)
    if action=="decider" and missing:
        stage.CFG["budget"]["max_rate_limit_retries"]=0
        stage.decide(missing,HERE/"decider",True)
    if action=="taint" and jobs:
        load_dotenv(EXP.parent/".env")
        P["recovery"].MAX_ATTEMPTS=1
        def submit(job):
            digest,body=job
            P["taint_budget"].check_request(body,digest)
            with httpx.Client(timeout=httpx.Timeout(360,connect=20), follow_redirects=False) as client:
                result=P["recovery"].submit(body,HERE/"receipts",client,lambda:os.getenv("OPENAI_API_KEY"))
            print(digest[:12],result["state"],flush=True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(submit,jobs))
    if action=="collect":
        (HERE/"outcomes.json").write_text(json.dumps(outputs,ensure_ascii=False,indent=2)+"\n")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=["freeze","status","decider","taint","collect"])
    action=cli.parse_args().action
    if action=="freeze":
        make_plan()
    process(action)
