"""Verify per-effect adjudications and compare distinct roots on the frozen cohort."""
import argparse
from collections import Counter
import json

from replay import HERE, PRIOR, digest, encoded, finalize, freeze, pinned, read_results, setup


def score():
    meta, packets, requests = setup()
    pinned(HERE / "manifest.json", digest(encoded(meta)))
    _, baseline_packets, baseline_requests = finalize.r2.setup()
    assert packets == baseline_packets
    guidance = (HERE / "holder-guidance.txt").read_text()
    for key, raw in requests.items():
        new, old_body = json.loads(raw), json.loads(baseline_requests[key])
        assert new.pop("instructions") == old_body.pop("instructions") + "\n" + guidance
        assert new == old_body
    rows = read_results(meta, packets)
    labels = json.loads((HERE / "adjudications.json").read_bytes())
    targets = json.loads((HERE.parent / "108-forward-recall-retest/manifest.json").read_bytes())["evaluation_only"]
    direct = set(targets["direct_mechanisms"])
    old = json.loads(pinned(PRIOR / "final-scores.json",
                    "d27209a794d23d3223e3b14cc2b7bf3d2fe783df4d97b0487cbfc9e2e0d89c46"))
    groups = {key:set() for key in ("TP", "FP", "Other_TP", "pending")}
    matched = set()
    usage = Counter()
    statuses, verdicts = Counter(), Counter()
    assert rows.keys() == labels.keys() == old["entries"].keys()
    for key, row in rows.items():
        review = labels[key]
        assert row["receipt_sha256"] == review["receipt_sha256"] and row["verdict"] == review["verdict"]
        assert review["assessment"]
        journal = json.loads((HERE / "receipts" / (meta["requests"][key] + "-taint.json")).read_bytes())
        attempt = journal["attempts"][-1]
        statuses[row["status"]] += 1
        if row["verdict"]:
            verdicts[row["verdict"]] += 1
        if attempt["state"] == "received":
            counts = json.loads(attempt["raw_response"]).get("usage") or {}
            usage.update({kind:counts.get(kind, 0) for kind in ("input_tokens", "output_tokens")})
        findings = row.get("findings", [])
        judged = set()
        for item in review["judgments"]:
            index, category, identity = item["index"], item["class"], item["identity"]
            assert 0 <= index < len(findings) and index not in judged and item["reason"]
            judged.add(index)
            disposition = findings[index]["disposition"]
            assert disposition in ({"independent", "outside", "c1"} if category == "Other_TP" else {"c1"})
            groups[category].add(identity)
            if category == "TP" and identity.isdigit() and int(identity) in direct:
                assert key in targets["reference_entries"][identity]
                matched.add(int(identity))
        assert {i for i, f in enumerate(findings) if f["disposition"] == "c1"} <= judged
    previous_hits = set(old["direct_hits"])
    tp = len(groups["TP"])
    return rows, dict(direct_hits=sorted(matched), gained=sorted(matched-previous_hits),
                      lost=sorted(previous_hits-matched), misses=sorted(direct-matched),
                      classes={k:sorted(v) for k,v in groups.items()}, family_precision=[tp,tp+len(groups["FP"])],
                      target_recall=[len(matched),len(direct)], statuses=dict(statuses),
                      verdicts=dict(verdicts), usage=dict(usage))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["freeze", "verify"])
    args = cli.parse_args()
    rows, summary = score()
    for name, value in (("results.json", rows), ("scores.json", summary)):
        raw = encoded(value)
        if args.action == "freeze":
            freeze(HERE / name, raw)
        else:
            pinned(HERE / name, digest(raw))
    print(json.dumps(summary, ensure_ascii=False))
