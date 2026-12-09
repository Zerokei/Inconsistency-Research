"""Compare archived decisions; disagreement is a diagnostic, not a new verdict."""
from collections import Counter
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from trial import OLD, freeze, read


def audit():
    old = read(OLD/"scores.json")
    new = read(HERE/"full-scores.json")
    strict_old = read(HERE.parents[1]/"91-full-entry-parameter-taint/strict-matches.json")
    strict_new = read(HERE/"full-review.json")["strict"]
    groups = {}
    for key, row in new.items():
        a = old[key]["entry_verdict"] == "confirmed"
        b = row["entry_verdict"] == "confirmed"
        group = ("both" if b else "92_only") if a else ("11_only" if b else "neither")
        entry = groups.setdefault(group, Counter())
        entry["entries"] += 1
        entry["controls"] += int(bool(row["control"]))
        entry["unlabelled"] += int(not row["control"] and not row["gt"])
        entry["strict_in_92"] += int(strict_old.get(key, {}).get("strict", False))
        entry["strict_in_11"] += int(strict_new.get(key, {}).get("matched", False))
    return {key:dict(value) for key,value in groups.items()}


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    out=HERE/"disagreement.json"
    data=audit()
    if args.write:
        freeze(out,data)
    else:
        assert read(out)==data
    print(data)
