"""Rebuild experiment 224 from registered Solidity and compare against the frozen 223 queue."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "223-order-ir-shared-taint"
sys.path.insert(0, str(OLD))
from cohort import ROOT, PREVIOUS, bind, digest, encode, freeze, order_cohort, read
from prepare import SCORE_QUESTION, order_packet
from prepare_batch import document
from detect import anchor


def build(directory):
    rows = read(HERE / "cohort.json")
    registered = [{k:v for k,v in r.items() if k != "prior_task"} for r in order_cohort()]
    bind(len(rows) == 3 and all(r in registered for r in rows), "registered entry and production scope")
    prior = {(r["sha256"],r["line"]):r for r in read(OLD / "order-static.json")}
    catalog = read(PREVIOUS / "static.json")["catalog"]
    prev = read(OLD / "order-specialist/manifest.json")
    prompt = (OLD / "order-specialist/prompt.txt").read_bytes()
    bind(digest(prompt) == prev["prompt_sha256"], "specialist prompt changed")
    tasks, inventory, projections = {}, [], []
    for r in rows:
        h, line = r["sha256"], r["line"]
        functions = catalog[h]["functions"]
        analysis = read(directory / f"{h}-{line}.json")
        old, _ = order_packet(r, {**analysis, "ir":analysis["baseline"]}, functions)
        bind(all(v == prior[h,line][k] for k,v in old.items()), "223 replay changed")
        new, packet = order_packet(r, analysis, functions)
        recovered = {}
        for e in analysis["ir"]["effects"]:
            if e.get("confidence") != "source_bound_encoded_payment_intent":
                continue
            proof = {k:anchor({"evidence":e[k]}) for k in
                     ("encoding_evidence","selector_evidence","token_family_evidence","evidence")}
            recovered[e["id"]] = dict(selector=e["selector"], kind=e["kind"], asset=e["asset"], operator=e["operator"],
                payer=e["from"], receiver=e["to"], amount=e["amount"], path=e["path"], conditions=e["conditions"],
                family_basis=e["token_family_basis"], proof=proof)
        key = None
        if packet:
            obs = packet["observations"]
            lines = {n for _,n in obs["related_lines"]}
            for c in obs["candidates"]:
                proof = recovered[c["effect"]]
                c["payment_encoding"] = {k:proof[k] for k in ("selector","family_basis","proof")}
                for ref in proof["proof"].values():
                    bind(ref["source_sha256"] == h, "mismatched source proof")
                    lines.update(range(ref["start_line"],ref["end_line"]+1))
            obs["related_lines"] = [[h[:10],n] for n in sorted(lines)]
            raw = (ROOT / r["source"]).read_bytes()
            task = dict(question=read(SCORE_QUESTION)["order"], observations=obs,
                        documents=[document(raw,h,functions,[line,*lines])])
            key = digest(encode(task))[:20]
            bind(key not in tasks, "duplicate task")
            tasks[key] = task
        projections.append(dict(**r,compiler=new["compiler"],baseline_count=len(old["candidates"]),
                                candidate_count=len(new["candidates"]),self_pulls=new["self_pulls"],
                                recovered=recovered,candidates=new["candidates"],limits=new["analysis_limits"]))
        inventory.append(dict(**r,task=key,candidate_count=len(new["candidates"])))
    inv, inp = encode(inventory), encode(dict(sorted(tasks.items())))
    bind(len(tasks) == 2, "changed request budget")
    return {"static.json":encode(projections),"inputs.json":inp,"inventory.json":inv,"prompt.txt":prompt,
            "manifest.json":encode(dict(experiment=224, registry_version=prev["registry_version"],
                registry_sha256=prev["registry_sha256"], source_cohort_sha256=digest((HERE/"cohort.json").read_bytes()),
                baseline_static_sha256=digest((OLD/"order-static.json").read_bytes()),
                question="Can source-bound ABI encoding and execution recover both missed payment effects and their specific authority reviews?",
                selection="Two specified archived misses and Bancor's previously frozen self-payment control.",
                evaluation="Rebuild old and new IR; match asset, payer, recipient, amount, entry and execution path. A complete in-packet specialist reply must identify the same root to count. Static control only.",
                model=prev["model"],effort=prev["effort"],max_output_tokens=prev["max_output_tokens"],
                max_turns=2,budget="One independent specialist turn per nonempty entry, no tools or semantic retries.",
                tasks_sha256=digest(inp),inventory_sha256=digest(inv),prompt_sha256=digest(prompt)))}


def prepare(create=False):
    with TemporaryDirectory() as temp:
        subprocess.run(["node", str(HERE / "extract.cjs"), temp], check=True)
        for name, raw in build(Path(temp)).items():
            if create:
                freeze(HERE / name,raw)
            else:
                bind((HERE / name).read_bytes() == raw, name)
    print("Verified baseline replay, new projections and two specialist packets.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze",action="store_true")
    prepare(parser.parse_args().freeze)
