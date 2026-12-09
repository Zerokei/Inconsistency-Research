"""Build/verify the selected struct-write input and run the frozen 191 review stages."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "191-business-config-transfer-corpus"
sys.path.insert(0, str(PRIOR))
import cohort
import evaluate

def reuse_decisions(decisions, freeze):
    prior = HERE.parent / "193-repaired-project-e2e"
    previous = json.loads(gzip.decompress((prior / "requests.json.gz").read_bytes()))
    reused = []
    for key in sorted(previous.keys() & decisions.keys()):
        request = decisions[key]
        if cohort.encoded(request) != cohort.encoded(previous[key]):
            continue
        filename = f"receipts/{key}.json"
        raw = (prior / filename).read_bytes()
        receipt = json.loads(raw)
        assert receipt["key"] == key and receipt["status"] == "answered"
        assert receipt["request_sha256"] == evaluate.digest(request)
        evaluate.previous.decider.api.validated_answer(receipt["response"], cohort.read(HERE / "manifest.json")["response_version"])
        dest = HERE / filename
        if freeze and not dest.exists():
            dest.parent.mkdir(exist_ok=True)
            with dest.open("xb") as f:
                f.write(raw)
        assert dest.read_bytes() == raw
        reused.append(filename)
    return reused

def prepare(freeze):
    def artifact(name, data):
        dest = HERE / name
        if freeze:
            evaluate.freeze(dest, data)
        raw = gzip.decompress(dest.read_bytes()) if dest.suffix == ".gz" else dest.read_bytes()
        assert json.loads(raw) == data, name

    cfg = cohort.read(HERE / "manifest.json")
    snapshot = gzip.decompress((HERE / cfg["registry_snapshot"]).read_bytes())
    assert hashlib.sha256(snapshot).hexdigest() == cfg["registry_sha256"]
    old_cfg = cohort.read(PRIOR / "manifest.json")
    for name in ("model", "response_version", "endpoint", "taint", "taint_prompt"):
        assert cfg[name] == old_cfg[name]
    for name, digest in old_cfg["inputs_sha256"].items():
        assert cohort.sha(PRIOR / name) == digest, name
    data = json.loads(subprocess.check_output(["node", HERE / "front.cjs"]))
    for name, key in [("projects.json","projects"), ("inventory.json","inventory"),
                      ("inputs.json.gz","packets"), ("owner-proofs.json","owners")]:
        artifact(name, data[key])
    cohort.HERE = cohort.BASE = HERE
    groups, requests = cohort.build()
    proofs = data["sourceProofs"]
    assert set(requests) == set(proofs)
    folds = {k:r["state"]["initialization_context"] for k,r in requests.items()
             if "initialization_context" in r["state"]}
    decisions = {}
    for k, request in requests.items():
        if any(p["status"] == "proved" for p in proofs[k]):
            continue
        request["state"]["source_proofs"] = proofs[k]
        groups[k]["request_sha256"] = evaluate.digest(request)
        decisions[k] = request
    for name, value in [("cohort.json",groups), ("proofs.json",proofs),
                        ("folds.json",folds), ("requests.json.gz",decisions)]:
        artifact(name,value)
    paths = ["front.cjs", "detector.cjs", "../193-repaired-project-e2e/owner.cjs", "run.py", "projects.json", "inventory.json",
             "inputs.json.gz", "owner-proofs.json", "cohort.json", "proofs.json", "folds.json",
             "requests.json.gz", cfg["selection"], "../192-business-config-project-ast/compile.cjs",
             "../191-business-config-transfer-corpus/cohort.py", "../191-business-config-transfer-corpus/evaluate.py",
             "../191-business-config-transfer-corpus/owner.cjs", "../183-business-config-corpus/packet.cjs",
             "../182-business-config-compiler-facts/build.cjs", "../181-business-config-e2e/build.cjs",
             "../189-business-config-smt-corpus/batch.py", "../186-business-config-decider/run.py",
             "../181-business-config-e2e/e2e.py", "../103-init-full-replay/replay.py", *old_cfg["inputs_sha256"]]
    paths.extend(reuse_decisions(decisions, freeze))
    pins = {name:cohort.sha(HERE / name) for name in paths}
    if freeze and "sha256" not in cfg:
        cfg["sha256"] = pins
        (HERE / "manifest.json").write_bytes(cohort.encoded(cfg))
    assert cfg["sha256"] == pins
    print("targets", len(data["projects"]), "candidates", len(groups),
          "owner exclusions", len(data["owners"]), "Decider", len(decisions))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["prepare","verify-front","decide","check-decisions","queue","taint","verify"])
    stage = parser.parse_args().stage
    if stage in ("prepare","verify-front"):
        prepare(stage == "prepare")
    else:
        evaluate.HERE = HERE
        evaluate.main(stage)
