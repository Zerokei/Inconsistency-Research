"""Rebuild the paired regression summary and fingerprints after independent scoring."""
import argparse
from collections import Counter

from assessment import assess
from trial import development, HERE, OLD, digest, freeze, read


def aggregate(rows, strict, keys):
    selected = [rows[k] for k in keys]
    matched = [k for k in keys if k in strict]
    return {"entries":len(selected), "verdicts":dict(Counter(r["entry_verdict"] for r in selected)),
            "control_verdicts":dict(Counter(r["entry_verdict"] for r in selected if r["control"])),
            "strict_entries":len(matched), "strict_mechanisms":sorted({rows[k]["gt"] for k in matched})}


def collect(version):
    base = read(OLD / "scores.json")
    base_notes = read(HERE.parent / "91-full-entry-parameter-taint/strict-matches.json")
    directory = HERE / version
    rows = read(directory / "full-scores.json")
    notes = read(directory / "full-review.json")
    assert set(rows) == set(base)
    assert all(rows[k] == v for k, v in read(directory / "dev-scores.json").items())
    assert all(rows[k]["before"] == base[k]["entry_verdict"] for k in rows)
    transitions = Counter((rows[k]["before"], rows[k]["entry_verdict"]) for k in rows)
    files = list((directory / "receipts").glob("*.json"))
    assert {p.stem for p in files} == rows.keys()
    files.extend(directory / name for name in ("manifest.json","dev-review.json","full-review.json","full-scores.json"))
    result = {"gate":assess(rows,notes,full=True),
              "transitions":{f"{a} -> {b}":n for (a,b),n in sorted(transitions.items())},
              "sha256":{str(p.relative_to(directory)):digest(p.read_bytes()) for p in sorted(files)}}
    dev = development(version)
    for group, keys in (("development", dev), ("outside_development", rows.keys()-dev), ("all", rows.keys())):
        result[group] = {
            "baseline": aggregate(base, {k for k,v in base_notes.items() if v["strict"]}, keys),
            "candidate": aggregate(rows, {k for k,v in notes["strict"].items() if v["matched"]}, keys)}
    return result


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    data=collect(args.version)
    output=HERE / args.version / "comparison.json"
    if args.write:
        freeze(output, data)
    else:
        assert read(output)==data
    print(data["gate"])
