"""Assemble current entry reviews and reuse only byte-identical completed requests."""
import sys
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2 = HERE.parent / "v2"
sys.path.insert(0, str(HERE.parent))
from replay import BASELINE, digest, freeze, packets, read, send_once, outcome, summarize


def requests():
    routing = read(HERE / "scope.json")
    notes = read(V2 / "modifiers.json")
    calibrated = (V2 / "prompt.txt").read_text()
    for key, task, body in packets():
        if routing[key]:
            payload = json.loads(body)
            if notes[key]:
                task = {**task, "modifier_context": notes[key]}
                payload["input"] = json.dumps(task, ensure_ascii=False)
            payload["instructions"] = calibrated
            body = json.dumps(payload, ensure_ascii=False).encode()
        yield key, task, body


def prepare():
    base = read(BASELINE / "manifest.json")
    sources = {}
    for key, _, body in requests():
        fingerprint = digest(body)
        origin = "."
        if base["requests"][key] == fingerprint:
            origin = "../../91-full-entry-parameter-taint"
        else:
            p = V2 / "receipts" / (key + ".json")
            if p.exists() and read(p)["request_sha256"] == fingerprint:
                origin = "../v2"
        sources[key] = {"body_sha256": fingerprint, "origin": origin}
    freeze(HERE / "manifest.json", {
        "registry_version":base["registry_version"], "registry_sha256":base["registry_sha256"],
        "source_hashes":base["source_hashes"], "model":base["model"], "effort":base["effort"],
        "max_output_tokens":base["max_output_tokens"], "prompt_sha256":digest((V2/"prompt.txt").read_bytes()),
        "scope_sha256":digest((HERE/"scope.json").read_bytes()), "selection":"All 126 identity entries",
        "evaluation":"Strict target match and 57 frozen control alerts, paired with 91",
        "budget":"One request per new byte identity, no semantic retries",
        "requests":sources})
    print(Counter(v["origin"] for v in sources.values()))


def main(mode):
    if mode == "prepare":
        return prepare()
    if mode == "show":
        print(next(body.decode() for k, _, body in requests() if k == sys.argv[2]))
        return
    m = read(HERE / "manifest.json")
    baseline = read(BASELINE / "scores.json")
    assert digest((HERE/"scope.json").read_bytes()) == m["scope_sha256"]
    bundle = list(requests())
    assert {k:digest(b) for k,_,b in bundle} == {k:v["body_sha256"] for k,v in m["requests"].items()}
    def process(item):
        key,task,body=item
        spec=m["requests"][key]
        path=HERE / spec["origin"] / "receipts" / (key+".json")
        if mode=="run" and not path.exists() and spec["origin"]==".":
            send_once(path,body)
        rec=read(path)
        assert rec["request_sha256"]==spec["body_sha256"] and rec["status"]!="started"
        old=baseline[key]
        return key,{**{f:old[f] for f in ("entry","project","control","gt")}, "before":old["entry_verdict"],
                    **summarize(task,outcome(rec).get("decisions",[])), "status":rec["status"],
                    "origin":spec["origin"]}
    with ThreadPoolExecutor(max_workers=10) as pool:
        scored=dict(pool.map(process,bundle))
    if mode=="run":
        freeze(HERE/"scores.json",scored)
    else:
        assert scored == read(HERE/"scores.json")
    print(Counter(r["entry_verdict"] for r in scored.values()))


if __name__=="__main__":
    main(sys.argv[1])
