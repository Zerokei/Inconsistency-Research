"""Apply the final ALP ruling to the frozen 271 comparison. Default to a read-only verification."""
import argparse

from reassess import HERE, digest, encode, read


def project():
    decision = read(HERE / "alp-claim-decision.json")
    parent = HERE / "results.json"
    assert digest(parent.read_bytes()) == decision["parent_results_sha256"]
    result = read(parent)
    arm = result["arms"]["scanner"]
    ledger_path = HERE / arm["ledger"]
    assert digest(ledger_path.read_bytes()) == arm["ledger_sha256"]
    ledger = read(ledger_path)
    old, = ledger["pending"]
    assert old["id"] == decision["id"] and old["review"] == decision["previous_review"]
    assert decision["disposition"] == "fp" and all(g["id"] != old["id"] for g in ledger["groups"])
    member, = old["members"]
    item, = [g for g in ledger["reviewed"] if g["id"] == old["id"]]
    assert item == old
    item.update(disposition="fp", reason=decision["reason"], basis=decision["basis"], review="alp-claim-decision.json")
    ledger["groups"].append(item)
    ledger.update(parent=str(ledger_path.relative_to(HERE.parents[1])), parent_sha256=arm["ledger_sha256"], pending=[])
    group = result["detector_reviews"][member["detector"]]
    entry, = [e for e in group["entries"] if e["entry"] == member["entry"]]
    summary, = [s for s in result["review_summary"] if s["claim"] == old["claim"] and s["arms"] == ["scanner"]]
    for row in (entry, summary):
        assert row["status"] == "pending"
        row.update(status="fp", reason=decision["reason"])
    group["fp"] = sum(any(m["detector"] == member["detector"] for m in g["members"]) for g in ledger["groups"])
    fp = len(ledger["groups"])
    content = encode(ledger)
    arm.update(fp_unique=fp, fp_members=sum(len(g["members"]) for g in ledger["groups"]),
               pending=0, precision=[arm["tp"], arm["tp"] + fp],
               ledger="scanner-v2.json", ledger_sha256=digest(content))
    return {"scanner-v2.json": content, "results-v2.json": encode(result)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Rebuild the v2 projections")
    args = parser.parse_args()
    for name, data in project().items():
        if args.write:
            (HERE / name).write_bytes(data)
        else:
            assert (HERE / name).read_bytes() == data, name
