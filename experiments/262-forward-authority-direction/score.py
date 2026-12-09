"""Check the reviewed effect rows and compare the five predefined root identities."""
import argparse
from collections import Counter
from importlib.util import module_from_spec, spec_from_file_location
import json

from run import HERE, previous, encoded, freeze, reports


def score(revision):
    folder = HERE if revision == "r1" else HERE / "r2"
    if revision == "r1":
        data = reports()
    elif revision == "final":
        from finalize import results
        raw = results()
        assert (HERE/"final.json").read_bytes() == encoded(raw)
        data = raw["entries"]
    else:
        spec = spec_from_file_location("slot_replay", folder/"replay.py")
        replay = module_from_spec(spec)
        spec.loader.exec_module(replay)
        data = replay.reports()
    label_file = HERE/"final-adjudications.json" if revision == "final" else folder/"adjudications.json"
    labels = json.loads(label_file.read_bytes())
    base = json.loads((previous.BASE / "manifest.json").read_bytes())
    direct = base["evaluation_only"]["direct_mechanisms"]
    identities = base["evaluation_only"]["reference_entries"]
    old = json.loads((previous.HERE / "scores.json").read_bytes())
    groups = {name:set() for name in ("TP", "FP", "Other_TP", "pending")}
    matched_targets = set()
    independent_observations = set()
    assert labels.keys() == data.keys()
    for key, row in data.items():
        verdict = row["verdict"]
        review = labels[key]
        assert row["receipt_sha256"] == review["receipt_sha256"]
        assert verdict == review["verdict"]
        findings = row.get("findings", [])
        judged = set()
        for item in review["judgments"]:
            index = item["effect_index"]
            assert 0 <= index < len(findings) and index not in judged and item["reason"]
            judged.add(index)
            f = findings[index]
            category, identity = item["class"], item["identity"]
            if category in {"independent_match", "independent_observation"}:
                assert f["disposition"] in {"independent", "outside"}
                independent_observations.add(identity)
                if category == "independent_match":
                    groups["Other_TP"].add(identity)
                continue
            assert f["disposition"] == "c1"
            groups[category].add(identity)
            if category == "TP" and int(identity) in direct and key in identities[identity]:
                matched_targets.add(int(identity))
        assert {i for i,f in enumerate(findings) if f["disposition"] == "c1"} <= judged
    manifest = json.loads((folder / "manifest.json").read_bytes())
    count = Counter(r["verdict"] for r in data.values() if r["verdict"])
    total_in, total_out = 0, 0
    for h in manifest["requests"].values():
        rec = json.loads((folder / "receipts" / f"{h}-taint.json").read_bytes())["attempts"][-1]
        if rec["state"] == "received":
            usage = json.loads(rec["raw_response"]).get("usage") or {}
            total_in += usage.get("input_tokens", 0)
            total_out += usage.get("output_tokens", 0)
    tp, fp = len(groups["TP"]), len(groups["FP"])
    return {"stages":dict(Counter(r["status"] for r in data.values())), "verdicts":dict(count),
            "old_verdicts":{k:old["entries"][k]["verdict"] for k in data},
            "old_direct_hits":old["hits"], "direct_hits":sorted(matched_targets),
            "misses":sorted(set(direct)-matched_targets), "recall":[len(matched_targets),len(direct)],
            "classes":{cat:sorted(ids) for cat,ids in groups.items()}, "adjudicated_precision":[tp,tp+fp],
            "separate_observations":sorted(independent_observations),
            "usage":{"input_tokens":total_in,"output_tokens":total_out},"entries":data}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["freeze","verify"])
    parser.add_argument("--revision", choices=["r1","r2","final"], default="r1")
    args = parser.parse_args()
    result = score(args.revision)
    path = HERE / {"r1":"scores.json", "r2":"r2/scores.json", "final":"final-scores.json"}[args.revision]
    if args.action == "freeze":
        freeze(path, encoded(result))
    else:
        assert path.read_bytes() == encoded(result)
    print(json.dumps({k:v for k,v in result.items() if k not in {"entries","old_verdicts"}}, ensure_ascii=False))
