"""Freeze the source-only interventions, verify exact inputs and replay or submit reviews."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "207-pair-taint"
old = runpy.run_path(str(PRIOR / "review.py"))
transport = old["transport"]
read = transport.read
ARMS = ("roles", "state", "both")
FINAL_STATUSES = {"completed", "invalid_answer", "incomplete"}
ARCHIVE = HERE / "packets.json.gz"
MANIFEST = HERE / "manifest.json"


def payload(packet):
    return transport.encode(transport.payload(packet, (PRIOR / "prompt.txt").read_text(), old["CFG"], old["SCHEMA"]))


def lines(packet):
    return {(doc["unit"], int(s.split(" ", 1)[0])): s for doc in packet["documents"] for s in doc["lines"]}


def offline(packets):
    base, _, parent = old["materials"]()
    assert parent == read(PRIOR / "manifest.json")
    assert len(packets) == len(base) == 17
    for prior, variants in zip(base, packets, strict=True):
        roles, state, both = (variants[k] for k in ARMS)
        assert {k:v for k,v in roles.items() if k!="roleMapping"} == prior
        assert {k:v for k,v in both.items() if k!="roleMapping"} == state
        assert roles["roleMapping"] == both["roleMapping"]
        assert all(state[k] == prior[k] for k in prior if k!="documents")
        assert lines(prior).items() <= lines(state).items()
        for doc in state["documents"]:
            nums = [int(line.split(" ",1)[0]) for line in doc["lines"]]
            assert sorted(set(nums)) == nums
        for mapping in roles["roleMapping"]:
            if "bGuardCandidates" in mapping:
                assert mapping["bGuardCandidates"]
            else:
                assert mapping["bGuard"]["line"] and mapping["correspondence"]["entry"]["write"]
        for w in state["stateEvidence"]["writers"]:
            span = w["source"]
            assert all((span["unit"],i) in lines(state) for i in range(span["start"],span["end"]+1))
    # Acceptance fixtures are evaluation-only and never imported by the builder.
    for i in range(4):
        v = packets[i]
        assert v["roles"]["roleMapping"][0]["bCheck"] == "caller == owner"
        assert v["roles"]["roleMapping"][0]["proposedOnA"] == "caller == receiver"
        assert {("u002",513),("u002",514),("u002",515)} <= lines(v["state"]).keys()
    assert all(("u001",n) in lines(packets[7]["state"]) for n in (1143,1432,1433,1443,1447,1454))
    for i in (13,14):
        assert all(("u001",n) in lines(packets[i]["state"]) for n in range(286,297))
    assert all(("u002",n) in lines(packets[11]["state"]) for n in (471,484,492,495))
    assert all(("u001",n) in lines(packets[10]["state"]) for n in (2641,2995))
    for i in (4,5):
        assert any('excludeFromReward' in w['method'] for w in packets[i]["state"]["stateEvidence"]["writers"])
    return base, parent


def prepare(freeze):
    raw = subprocess.check_output(["node", HERE/"packets.cjs"])
    packets = json.loads(raw)
    base, parent = offline(packets)
    requests = []
    for i,(prior,variants) in enumerate(zip(base,packets,strict=True),1):
        for arm,p in variants.items():
            body = payload(p)
            requests.append(dict(pair=i,arm=arm,sha256=transport.sha(body),source_lines=len(lines(p)),
                                 new_source_lines=len(lines(p).keys()-lines(prior).keys()),input_bytes=len(body)))
    manifest = dict(experiment=210,registry_version=247,registry_sha256=parent["registry_sha256"],
        source_manifest="../203-guarded-write-pair-volume/manifest.json",source_manifest_sha256=parent["source_manifest_sha256"],
        queue="../205-all-pair-review/queue.json",queue_sha256=parent["queue_sha256"],prior_manifest=transport.digest(PRIOR/"manifest.json"),
        question="角色映射与状态写入来源分别影响哪些判决？",arms=ARMS,**old["CFG"],
        prompt_sha256=transport.digest(PRIOR/"prompt.txt"),builder_sha256=transport.digest(HERE/"packets.cjs"),
        packet_sha256=transport.sha(raw),evaluation_reference_sha256=transport.digest(PRIOR/"judgments.json"),
        baseline_results_sha256=transport.digest(PRIOR/"results.json"),
        budget="17 pairs per arm; reuse byte-identical requests; one 16k completion only on an 8k length truncation",
        score="207 predicate adjudication; confirmed alarms; pair precision and reachable unique GT recall; development/outside split",
        family="../../misc/planning/detector-families.md", requests=requests)
    if freeze:
        if not ARCHIVE.exists():
            with ARCHIVE.open("xb") as f:
                f.write(gzip.compress(raw,mtime=0))
        if not MANIFEST.exists():
            transport.write_once(MANIFEST, manifest)
    assert json.loads(json.dumps(manifest))==read(MANIFEST)
    assert gzip.decompress(ARCHIVE.read_bytes())==raw
    print("17 pair fixtures and 51 arm inputs verified",flush=True)


def materials():
    m = read(MANIFEST)
    raw = gzip.decompress(ARCHIVE.read_bytes())
    assert transport.sha(raw)==m["packet_sha256"]
    assert transport.digest(PRIOR/"prompt.txt")==m["prompt_sha256"]
    packets=json.loads(raw)
    jobs=[]
    for row in m["requests"]:
        packet=packets[row["pair"]-1][row["arm"]]
        body=payload(packet)
        assert transport.sha(body)==row["sha256"]
        jobs.append((row,packet,body))
    return jobs


def attempt(body, live):
    digest=transport.sha(body)
    for journal in (PRIOR/"receipts",PRIOR/"output-limit/receipts",HERE/"receipts"):
        path=journal/(digest+"-taint.json")
        if path.exists():
            record=read(path)
            assert record["request_sha256"]==digest
            saved=record["attempts"][-1]
            if not live or saved["state"]=="received":
                return saved
    if not live:
        return {"state":"pending"}
    httpx=old["httpx"]
    with httpx.Client(timeout=httpx.Timeout(360,connect=20),follow_redirects=False) as client:
        return old["submit"](body,HERE/"receipts",client,transport.api_key)


def evaluate(job,live):
    row,packet,body=job
    first=attempt(body,live)
    reply=old["classify_attempt"](first,packet)
    if reply["status"]=="incomplete" and json.loads(first["raw_response"]).get("incomplete_details",{}).get("reason")=="max_output_tokens":
        expanded=json.loads(body)
        expanded["max_output_tokens"]=16000
        body=transport.encode(expanded)
        reply=old["classify_attempt"](attempt(body,live),packet)
    return dict(pair=row["pair"],arm=row["arm"],request=transport.sha(body),**reply)


def run(live):
    jobs=materials()
    if live:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for r in pool.map(lambda j:evaluate(j,True),jobs):
                print(r["pair"],r["arm"],r["status"],r.get("verdict",""),flush=True)
    rows=[evaluate(j,False) for j in jobs]
    if all(r["status"] in FINAL_STATUSES for r in rows):
        saved=HERE/"results.json"
        if live and not saved.exists():
            transport.write_once(saved,rows)
        if saved.exists():
            assert read(saved)==rows
    print({status:sum(r["status"]==status for r in rows) for status in sorted({r["status"] for r in rows})})
    return rows


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=["freeze","verify","run","status"])
    action=cli.parse_args().action
    if action in ("freeze","verify"):
        prepare(action=="freeze")
    if action in ("run","status","verify"):
        run(action=="run")
