"""Aggregate entry-level paired transitions after manual reading of both arms."""
import argparse
from collections import Counter
from mining_replay import HERE, OLD, base

# Adjudicated against the final p1 reasons. A second, unrelated allegation in
# generic/b90f does not erase its separately substantiated mining claim.
V28_MISSES = {"34250f8a05ccbbd5a4fa", "8d8849ab7e43ed89b501"}
OLD_OTHER_WITH_MINING_QUESTION = {
    "generic": "8cf38090f01ee27f16da", "v28": "8e3ad8c820c501589289",
}


def compare():
    manifest = base.read(HERE/"manifest.json")
    outcomes = base.read(HERE/"scores.json")
    old = base.read(OLD/"comparison.json")["entries"]
    rows, counts = {}, {}
    for arm in ("generic", "v28"):
        n = Counter()
        for job, score in outcomes.items():
            group, key = job.split("-")
            if group != arm:
                continue
            assert score["service"] == "completed" and score["complete"]
            verdict = old[key][arm]
            pending = verdict == "unresolved" or key == OLD_OTHER_WITH_MINING_QUESTION[arm]
            matched = arm == "generic" or key not in V28_MISSES
            param = score["parameters"]["p1"]
            assert param["address"] == "factories"
            assert param["verdict"] == ("confirmed" if matched else "refuted")
            assert not old[key][arm+"_strict"]
            rows[job] = dict(entry=manifest["requests"][job]["entry"], old_verdict=verdict,
                             old_mining_pending=pending, new_verdict=score["entry_verdict"],
                             matched=matched, reason=param["reason"])
            n["entries"] += 1
            n["hits"] += matched
            n["old_"+verdict] += 1
            n[verdict+"_to_hit"] += matched
            n["old_mining_pending"] += pending
            n["mining_pending_to_hit"] += pending and matched
        counts[arm] = dict(n)
    return dict(counts=counts, entries=rows)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode", choices=["write","verify"])
    args=parser.parse_args()
    results=compare()
    if args.mode=="write":
        base.freeze(HERE/"paired-review.json",results)
    else:
        assert results==base.read(HERE/"paired-review.json")
    print(results["counts"])
