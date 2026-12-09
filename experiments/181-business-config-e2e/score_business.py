"""Score validated terminal decisions against separate, root-level adjudications."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def score(targets, inventory, results, reviews):
    by_key = {r["key"]: r for r in inventory}
    if len(by_key) != len(inventory) or set(results) != set(by_key):
        raise ValueError("Missing or duplicate entry")
    alerts = {k for k, r in results.items() if r.get("verdict") == "confirmed" and r["status"] == "completed"}
    if set(reviews) != alerts:
        raise ValueError("Every alert requires its own root review")
    hits = set()
    counts = Counter()
    for k, review in reviews.items():
        status = review["class"]
        if status not in {"TP", "FP", "Other_TP", "pending"} or not review["reason"].strip():
            raise ValueError("Invalid root review")
        counts[status] += 1
        if status == "TP":
            finding = review["finding"]
            if finding not in targets or (by_key[k]["source"], by_key[k]["entry"]) != targets[finding]:
                raise ValueError("TP does not identify its registered entry")
            hits.add(finding)
    fn = len(set(targets) - hits)
    alarm_denominator = counts["TP"] + counts["FP"]
    return dict(entries=len(inventory), target_findings=len(targets), alerts=len(alerts), TP=counts["TP"],
                Other_TP=counts["Other_TP"], FP=counts["FP"], FN=fn, pending=counts["pending"],
                missed=sorted(set(targets) - hits),
                precision=counts["TP"]/alarm_denominator if alarm_denominator else None,
                recall=len(hits)/len(targets) if targets else None,
                decisions=dict(Counter(r.get("verdict", r["status"]) for r in results.values())))


def main(freeze):
    upstream = read(HERE.parent / "180-business-config-address/manifest.json")
    rows = upstream["evaluation"]
    targets = {r["finding"]: (r["source_sha256"], r["entry"]) for r in rows}
    inventory = read(HERE / "inventory.json")
    verdicts = read(HERE / "results.json")
    adjudications = read(HERE / "adjudications.json")
    files = adjudications["reference_sha256"]
    for path, expected in files.items():
        if digest(ROOT / path) != expected:
            raise ValueError(f"Evaluation reference changed: {path}")
    for row in rows:
        case, finding = row["finding"].split("/")
        name = f"datasets/test_cases/{case}/description/assets/evaluation-reference.json"
        if name not in files or finding not in {f["id"] for f in read(ROOT / name)["findings"]}:
            raise ValueError("GT missing from frozen reference")
    result = score(targets, inventory, verdicts, adjudications["alerts"])
    files = [HERE / name for name in ("requests.json", "results.json", "adjudications.json", "manifest.json")]
    files += [HERE / "receipts" / (r["key"] + "-taint.json") for r in inventory]
    result["sha256"] = {str(p.relative_to(HERE)): digest(p) for p in files}
    path = HERE / "scores.json"
    if freeze and not path.exists():
        with path.open("x") as out:
            json.dump(result, out, ensure_ascii=False, indent=2)
            out.write("\n")
    if read(path) != result:
        raise ValueError("Frozen score or receipt changed")
    print({k: v for k, v in result.items() if k != "sha256"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true")
    main(parser.parse_args().freeze)
