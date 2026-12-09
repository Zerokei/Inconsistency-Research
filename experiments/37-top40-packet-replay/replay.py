"""Replay the frozen Top40 and packet selections. No inference or source scanning."""
import hashlib
import json
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parents[1]
e26 = root / "experiments/26-static-to-llm-handoff"
e35 = root / "experiments/35-fixed-detector-validation"
sys.path.insert(0, str(root / "experiments/34-general-relation-retest/tools"))
from common34 import stable_id

bindings = {}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    bindings[str(path.relative_to(root))] = digest(path)
    return json.loads(path.read_bytes())


def save(name, value):
    (here / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


selection = read(e35 / "selection/validation-v1.json")["cases"]
index = read(e35 / "results/task-index-v1.json")
reviews = read(e35 / "evaluation/evidence-sufficiency-v1.json")
oracle = read(e26 / "evaluation/acceptance-v5.json")
rows = []
for case in selection:
    sample = case["sample_id"]
    queue = read(e26 / "results/all-v1" / sample / "candidate-queue.json")
    assert queue["case_id"] == case["case_id"]
    candidates = queue["candidates"][:40]
    keys = set()
    for candidate in candidates:
        ref = candidate["source_ref"]
        keys.add(stable_id("entry34", sample, ref["source_id"], ref["start"], ref["length"]))
    matched = []
    model_input_bytes = 0
    for packet in index["packets"]:
        if packet["sample_id"] != sample:
            continue
        if any(keys.intersection(atom["entry_refs"]) for atom in packet["atoms"]):
            file = packet["model_input"]
            assert digest(root / file["path"]) == file["sha256"]
            matched.append(packet["packet_id"])
            model_input_bytes += file["bytes"]
    target = next(t for t in reviews["targets"] if t["sample_id"] == sample and t["cohort"] == "validation")
    path = next(p for p in oracle["known_path_matrix"] if p["sample_id"] == sample)
    roots = {r["entry_ref"] for t in path["traces"] for r in t["roots"]}
    ranks = [c["rank"] for c in candidates if c["entry_ref"] in roots]
    rows.append(dict(case=case["case_id"], sample=sample, top_entries=len(candidates),
                     oracle_roots=len(roots), matched_ranks=ranks, packets=matched,
                     packet_bytes=model_input_bytes, prior_review=target["status"],
                     complete_packet_retained=target["status"] == "complete" and
                     bool(set(matched).intersection(target["packet_ids"]))))
assert len(rows) == len({r["sample"] for r in rows}) == 16
save("results.json", rows)
save("manifest.json", dict(question="What survives Top40 intersected with frozen v1 packets?",
     selection="All 16 experiment 35 validation findings, retrospective", top_k=40,
     planned_model="gpt-6-astra", model_calls=0, model_results="unmeasured", prompt=index["bindings"]["frozen_prompt"],
     dataset_manifest_sha256=digest(root / "datasets/manifest.json"), bindings=bindings))
