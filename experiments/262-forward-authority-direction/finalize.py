"""Resolve role aliases from a typed grant before the selected CALL, retaining the model output."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
import subprocess

from run import HERE, digest, encoded, freeze, pinned, prepared, previous
from review import attribute, positions

spec = spec_from_file_location("slotted_review", HERE / "r2/replay.py")
r2 = module_from_spec(spec)
spec.loader.exec_module(r2)


def grant_sites(packets):
    prior = json.loads((previous.HERE / "manifest.json").read_bytes())
    static = json.loads(pinned(previous.HERE / "static.json", prior["static_sha256"]))
    requests, ids = {}, {}
    for k, packet in packets.items():
        paths = [p["id"] for p in static[k]["paths"] if p["decision"] == "review"]
        for path_id, (tag, facts) in zip(paths, packet["review_paths"].items(), strict=True):
            ids[k,tag] = path_id
            requests[path_id] = [r["line"] for r in facts["earlier_entry_calls"]]
    sites = json.loads(subprocess.check_output(["node", str(HERE/"grants.cjs")], input=encoded(requests)))
    assert set(sites) == set(requests)
    return {k:{tag:sites[ids[k,tag]] for tag in packet["review_paths"]} for k,packet in packets.items()}


def normalize(packet, answer, sites):
    raw = [e for slot in r2.SLOTS for e in answer[slot]["effects"]]
    effects, corrections = [], []
    for index, effect in enumerate(raw):
        path = effect["path"]
        loc = positions([effect["event_ref"]])
        facts = packet["review_paths"].get(path)
        if (facts and effect["basis"] == "allowance" and effect["event"] == "grant"
                and loc <= positions(sites.get(path, [])) and loc <= positions(facts["earlier_entry_calls"])
                and loc <= positions(effect["effect_refs"])):
            canonical = {"grantor":"forwarder", "grantee":"downstream", "resource_owner":"forwarder",
                         "location":"before_call", "changes_with_function":"no"}
            corrections.append({"index":index, "event_ref":effect["event_ref"],
                                "model_fields":{k:effect[k] for k in canonical}, "source_fields":canonical})
            effect = {**effect, **canonical}
        effects.append(effect)
    result = attribute(packet, {**answer,"effects":effects})
    return {**result, "grounded_grants":corrections, "choice":answer["choice"]}


def results():
    meta, packets, _ = r2.setup()
    pinned(HERE/"r2/manifest.json", digest(encoded(meta)))
    sites = grant_sites(packets)
    rows = r2.reports()
    for k,row in rows.items():
        if row["status"] != "completed":
            continue
        file = HERE / "r2/receipts" / (meta["requests"][k] + "-taint.json")
        rec = json.loads(pinned(file,row["receipt_sha256"]))
        response = json.loads(rec["attempts"][-1]["raw_response"])
        text, = [c["text"] for item in response["output"] if item["type"]=="message"
                 for c in item["content"] if c["type"]=="output_text"]
        row.update(normalize(packets[k],json.loads(text),sites[k]))
    return {"files":{name:digest((HERE/name).read_bytes()) for name in ("grants.cjs","finalize.py")},
            "input_manifest_sha256":digest(encoded(meta)), "grant_sites":sites, "entries":rows}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["freeze","verify"])
    args=parser.parse_args()
    result=results()
    raw=encoded(result)
    if args.action=="freeze":
        freeze(HERE/"final.json",raw)
    else:
        pinned(HERE/"final.json",digest(raw))
    print(len(result["entries"]), "entries,",
          sum(len(r.get("grounded_grants",[])) for r in result["entries"].values()), "grounded grant rows")
