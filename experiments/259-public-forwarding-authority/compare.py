"""Isolate static selection by replaying the verified 108 verdicts on the same entries."""
import argparse
from collections import Counter
import json
import runpy

from run import BASE, HERE, cohort, digest, encoded, freeze, prepared


def compare():
    manifest, _ = prepared()
    tasks, base = cohort()
    old_receipt = runpy.run_path(str(BASE / "score.py"))["receipt"]
    roots = json.loads((BASE / "target-review.json").read_bytes())
    targets = base["evaluation_only"]["reference_entries"]
    direct = base["evaluation_only"]["direct_mechanisms"]
    before = set()
    kept = set(manifest["requests"])
    evidence = {}
    counters = {"108_all": Counter(), "108_retained": Counter(), "259_retained": Counter()}
    for key, task in tasks.items():
        verdict, old = old_receipt(BASE, key, task, base)
        if verdict == "confirmed":
            before.add(key)
        original = old["response"]["usage"]
        for field in ("input_tokens", "output_tokens"):
            counters["108_all"][field] += original[field]
        if key not in kept:
            continue
        raw = (HERE / "receipts" / (manifest["requests"][key] + "-taint.json")).read_bytes()
        response = json.loads(json.loads(raw)["attempts"][-1]["raw_response"])
        for field in ("input_tokens", "output_tokens"):
            counters["108_retained"][field] += original[field]
            counters["259_retained"][field] += response["usage"][field]
        evidence[key] = {"108": verdict, "108_request": old["request_sha256"],
                         "259_receipt_sha256": digest(raw)}
    target_coverage = [n for n in direct if kept.intersection(targets[str(n)])]
    hits = [n for n in target_coverage if any(k in kept and k in before and roots[k]["root_match"]
                                               for k in targets[str(n)])]
    return dict(cohort_entries=len(tasks), retained_entries=len(kept), direct_targets_retained=target_coverage,
                old_alarms_retained=sorted(before & kept), old_alarms_removed=sorted(before - kept),
                old_semantic_root_hits_after_gate=hits, tokens=counters, entries=evidence)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["freeze", "verify"])
    args = parser.parse_args()
    data = compare()
    path = HERE / "static-ablation.json"
    if args.action == "freeze":
        freeze(path, encoded(data))
    else:
        assert path.read_bytes() == encoded(data)
    print({k: v for k, v in data.items() if k != "entries"})
