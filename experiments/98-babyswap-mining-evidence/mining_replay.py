"""Replay two frozen instructions with the same additional consumer source."""
import argparse
import gzip
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "97-generic-taint-replay"
PROV = HERE / "provenance"
sys.path.insert(0, str(OLD))
import experiment as base

RANGES = {
    "SwapMining.sol": [(21, 44), (68, 88), (135, 146), (213, 314)],
    "BabyLibrary.sol": [(8, 27)],
}


def source_documents():
    verified = json.loads(gzip.decompress((PROV / "sourcify.json.gz").read_bytes()))
    code = gzip.decompress((PROV / "runtime.bin.gz").read_bytes())
    binding = base.read(PROV / "binding.json")
    assert base.digest(code) == binding["runtime_sha256"]
    for key in ("onchainBytecode", "recompiledBytecode"):
        assert bytes.fromhex(verified["runtimeBytecode"][key][2:]) == code
    documents = []
    for name, ranges in RANGES.items():
        raw = (PROV / name).read_bytes()
        matching = [v["content"] for k,v in verified["sources"].items() if Path(k).name == name]
        assert matching == [raw.decode()]
        lines = raw.decode().splitlines()
        documents.append({"file": base.digest(raw)[:10],
                          "lines": [f"{i} {lines[i-1]}" for a,b in ranges for i in range(a,b+1)]})
    return documents


def prepare():
    frozen = base.read(OLD / "manifest.json")
    scores = base.read(OLD / "scores.json")
    generic_manifest, generic = base.prepare()
    assert generic_manifest == frozen
    v28 = base.archived_jobs("v28")
    docs = source_documents()
    jobs, pins = {}, {}
    for key, row in scores.items():
        if row["project"] != "BabySwap · BabySmartRouter":
            continue
        for arm, archive in (("generic", generic), ("v28", v28)):
            task, old = archive[key]
            request = json.loads(old)
            oldpin = frozen["requests"][key]["request" if arm == "generic" else "v28"]
            assert base.digest(old) == oldpin and json.loads(request["input"]) == task
            newtask = dict(task, documents=task["documents"] + docs)
            request["input"] = json.dumps(newtask, ensure_ascii=False)
            wire = json.dumps(request, ensure_ascii=False).encode()
            job = arm + "-" + key
            jobs[job] = (newtask,wire)
            pins[job] = dict(entry=row["entry"], archived=oldpin,
                             instructions=base.digest(request["instructions"].encode()),
                             evidence=base.digest(request["input"].encode()), request=base.digest(wire))
            if arm == "v28":
                assert pins["generic-"+key]["evidence"] == pins[job]["evidence"]
    assert len(jobs) == 18
    return jobs, dict(experiment=98, registry_version=210,
                      registry_sha256=base.digest(gzip.decompress((HERE/"registry-210.json.gz").read_bytes())),
                      original_registry_version=204,original_registry_sha256=frozen["registry_sha256"],
                      question="Does verified consumer source change strict BabySwap V-1 root-cause matches?",
                      selection="All nine BabySwap entries from frozen experiment 97",
                      evaluation="Per-entry strict confirmed relation to mining credit, transition by historical entry verdict and mining-specific verdict.",
                      budget="18 one-shot requests, no semantic retries",model=frozen["model"],effort=frozen["effort"],
                      oracle_sha256=base.digest((HERE/"reference-r3.json").read_bytes()), ranges=RANGES,
                      provenance={p.name:base.digest(p.read_bytes()) for p in sorted(PROV.iterdir())},requests=pins)


def dispatch(item):
    job,(_,wire) = item
    receipt = HERE/"receipts"/(job+".json")
    if not receipt.exists():
        base.send_once(receipt,wire)
    record = base.read(receipt)
    assert record["request_sha256"] == base.digest(wire)
    print(job, record["status"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode",choices=["freeze","run","score","verify"])
    args = parser.parse_args()
    jobs,manifest = prepare()
    if args.mode == "freeze":
        base.freeze(HERE/"manifest.json",manifest)
    else:
        assert base.read(HERE/"manifest.json") == json.loads(json.dumps(manifest))
    if args.mode == "run":
        with ThreadPoolExecutor(max_workers=9) as executor:
            list(executor.map(dispatch,jobs.items()))
    if args.mode in ("score","verify"):
        rows={}
        for job,(task,wire) in jobs.items():
            r=base.read(HERE/"receipts"/(job+".json"))
            assert r["request_sha256"]==base.digest(wire)
            decisions=base.outcome(r).get("decisions",[]) if r["status"]=="completed" else []
            rows[job] = dict(service=r["status"],usage=r.get("response",{}).get("usage"),**base.summarize(task,decisions))
        if args.mode=="score":
            base.freeze(HERE/"scores.json",rows)
        else:
            assert base.read(HERE/"scores.json")==rows
