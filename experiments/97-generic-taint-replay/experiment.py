"""Replay only the 126 pinned historical packets."""
import argparse
import json
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
HIST = EXP / "94-taint-prompt-calibration"
BASE = HIST / "v28"
SMOKE = EXP / "96-direct-argument-ablation"
sys.path.insert(0, str(HIST))
from trial import archived_jobs, digest, freeze, read, outcome, send_once, summarize
from entry_review import request

def neutral(base, task):
    lines = [base]
    for p in task["parameters"]:
        coords = []
        for site in p["sites"]:
            slots = sorted({op["explicit_argument_index"] for obs in site["observations"]
                            for op in obs.get("operands",[]) if isinstance(op.get("explicit_argument_index"),int)})
            coords.extend([f'{site["line"]}（实参 {n}）' for n in slots] or [str(site["line"])])
        if not coords:
            coords = list(dict.fromkeys(str(s["later_line"]) for s in p["sequence_context"]))
        lines.append(f'{p["id"]} 文件 {p["file"]} 行 ' + "、".join(coords))
    return "\n".join(lines)

def prepare():
    prompt = (SMOKE/"base.txt").read_text()
    source = read(BASE/"manifest.json")
    assert digest(prompt.encode()) == source["prompt_sha256"]
    previous = read(SMOKE/"manifest.json")
    for k,task in read(SMOKE/"tasks.json").items():
        wire = json.dumps(request(source,neutral(prompt,task),task),ensure_ascii=False).encode()
        assert any(m["case"]==k and m["arm"]=="A" and m["sha256"]==digest(wire) for m in previous["jobs"].values())
    jobs = {}
    hashes = {}
    for k,(task,wire) in archived_jobs("v28").items():
        assert digest(wire)==source["requests"][k]
        baseline = json.loads(wire)
        body = dict(baseline,instructions=neutral(prompt,task))
        assert body["input"]==baseline["input"] and json.loads(body["input"])==task
        payload = json.dumps(body,ensure_ascii=False).encode()
        jobs[k]=task,payload
        hashes[k]=dict(request=digest(payload),v28=digest(wire),evidence=digest(body["input"].encode()))
    assert len(jobs)==126 and sum(len(t["parameters"]) for t,_ in jobs.values())==138
    manifest = dict(experiment=97,selection="All frozen v28 entries",budget=126,
           registry_version=source["registry_version"],registry_sha256=source["registry_sha256"],
           source_hashes=source["source_hashes"],model=source["model"],effort=source["effort"],
           max_output_tokens=source["max_output_tokens"],requests=hashes,
           pins={str(p.relative_to(EXP)):digest(p.read_bytes()) for p in
                 [SMOKE/"base.txt", BASE/"manifest.json", BASE/"full-scores.json", BASE/"full-review.json",
                  HERE/"experiment.py",HERE/"protocol.md",EXP/"86-full-detector-e2e/manifest.json"]})
    return manifest,jobs

def results(jobs):
    old = read(BASE/"full-scores.json")
    rows = {}
    for k,(task,body) in jobs.items():
        receipt = read(HERE/"receipts"/(k+".json"))
        assert receipt["request_sha256"]==digest(body)
        decisions = outcome(receipt).get("decisions",[]) if receipt["status"]=="completed" else []
        rows[k]={**{f:old[k][f] for f in ("entry","project","gt","control")},
                 "service":receipt["status"],"usage":receipt.get("response",{}).get("usage"),
                 **summarize(task,decisions)}
    return rows

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["prepare","run","score","verify"])
    action=parser.parse_args().action
    spec,jobs=prepare()
    if action=="prepare":
        freeze(HERE/"manifest.json",spec)
    else:
        assert read(HERE/"manifest.json")==spec
    if action=="run":
        def dispatch(key):
            dest=HERE/"receipts"/(key+".json")
            if not dest.exists():
                send_once(dest,jobs[key][1])
            record=read(dest)
            assert record["request_sha256"]==spec["requests"][key]["request"]
            print(key,record["status"],flush=True)
        with ThreadPoolExecutor(max_workers=10) as pool:
            list(pool.map(dispatch,sorted(jobs)))
    if action in ("score","verify"):
        rows = results(jobs)
        if action=="score":
            freeze(HERE/"scores.json",rows)
        else:
            assert read(HERE/"scores.json")==rows
    print("126 request fingerprints verified",flush=True)
