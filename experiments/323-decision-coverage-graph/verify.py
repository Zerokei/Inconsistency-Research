"""Rebuild the panel, send only the shuffled anonymous graphs to the standalone rule, then score."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys

from project import project

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PARENT = HERE.parent / "311-production-role-graphs"
SLICES = {"maia":["maia.payable","maia.call"],"baby":["baby.joined"],"reaper":["reaper.withdraw","reaper.all"],
          "anyswap":["anyswap.permit","anyswap.direct"],"anyswap_token":["anyswap.token.relay"],
          "pool":["pool.fee","pool.deposit.zero"]}


def read(p):
    return json.loads(p.read_bytes())


def run():
    frozen = read(PARENT/"graphs.json")
    policies = read(PARENT/"policies.json")
    batch, locations = {}, {}
    for name, slices in SLICES.items():
        for label in slices:
            # The old policy formula, subsidiary results, and evidence/GT indexes are excluded.
            data = {k:frozen[label][k] for k in ("terms","operands","events")}
            g = project(data,policies[name])
            batch[label], locations[label] = g.export(), g.sites

    def control(name, base):
        g = batch[name] = deepcopy(batch[base])
        return g
    g = control("remove_basis","reaper.all")
    g["bases"].clear()
    g = control("wrong_object","anyswap.token.relay")
    d, = g["decisions"]
    d["object"] = len(g["terms"])
    g["terms"].append(["atom"])
    g = control("other_scope","pool.deposit.zero")
    g["bases"][0]["scope"][1] = len(g["terms"])
    g["terms"].append(["atom"])
    g = control("incompatible_path","pool.deposit.zero")
    # A separately satisfiable basis is inactive on this successful path.
    guard = g["path"][0]
    g["bases"][0]["when"].append(len(g["terms"]))
    g["terms"].append(["not",guard])
    g = control("unreachable_effect","reaper.withdraw")
    guard = g["path"][0]
    g["path"].append(len(g["terms"]))
    g["terms"].append(["not",guard])
    g = control("three_distinct","anyswap.token.relay")
    d, = g["decisions"]
    values = [d["chooser"],d["scope"][1],d["object"]]
    for i,a in enumerate(values):
        for b in values[:i]:
            g["path"].append(len(g["terms"]))
            g["terms"].append(["ne",a,b])

    keys = list(batch)
    rng = random.Random(323)
    rng.shuffle(keys)
    for g in batch.values():
        # Slot, function and value symbols carry only within-graph identities.
        slots = sorted({x["slot"] for x in g["bases"] + g["decisions"]})
        codes = rng.sample(range(100000),len(slots))
        for x in g["bases"]+g["decisions"]:
            x["slot"] = codes[slots.index(x["slot"])]
        rng.shuffle(g["bases"])
    graphs = [batch[k] for k in keys]
    p = subprocess.run([sys.executable, "-I", HERE/"rule.py"],input=json.dumps(graphs),text=True,
                       capture_output=True,check=True)
    answers = dict(zip(keys,json.loads(p.stdout),strict=True))
    references = read(PARENT/"reference.json")
    source_rows = read(PARENT/"results.json")["rows"]
    for label, sites in locations.items():
        ref = (references["development"] | references["separate_source_control"])[label]
        expected = [ref["expected"]=="gap"]
        if label in ("baby.joined","anyswap.permit"):
            expected.append(False)
        assert answers[label] == dict(feasible=True,risk=expected), label
        assert all(f"{file}:{line}" in source_rows[label]["evidence"] for file,line in sites)
    for k in ("remove_basis","wrong_object","other_scope","incompatible_path"):
        assert answers[k] == dict(feasible=True,risk=[True]), k
    assert answers["unreachable_effect"] == dict(feasible=False,risk=[False])
    assert answers["three_distinct"] == dict(feasible=True,risk=[False])
    return {"graphs.json":graphs, "results.json":{"batch_order":keys,"answers":answers,"locations":locations}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--record",action="store_true")
    args = parser.parse_args()
    for file, fingerprint in read(HERE/"manifest.json")["inputs"].items():
        assert hashlib.sha256((ROOT/file).read_bytes()).hexdigest() == fingerprint,file
    for name, output in run().items():
        path = HERE/name
        if args.record:
            with path.open("x") as f:
                json.dump(output,f,indent=2,ensure_ascii=False)
                f.write("\n")
        else:
            assert read(path) == output,name
    print("Verified five scoped roots, seven covered real decisions and six graph controls.")
