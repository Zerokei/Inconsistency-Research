"""Report historical regression entries outside development project/source clusters."""
from pathlib import Path
import argparse
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from trial import OLD, digest, freeze, read
from results import aggregate


def split(directory):
    inventory = directory.parents[1] / "86-full-detector-e2e/inventory.json"
    entries = read(directory/"manifest.json")["requests"]
    inv = read(inventory)
    fields = {}
    for k in entries:
        row = inv[k]
        fields[k] = {("project",row["project"]), ("source",row["source"])}
        fields[k].update(("source", source) for source, _ in row["refs"])
    development = set(read(directory/"manifest.json")["development"])
    related = set(development)
    while True:
        values = set.union(*(fields[k] for k in related))
        updated = {k for k,attrs in fields.items() if values & attrs}
        if updated == related:
            break
        related = updated
    return {"inventory_sha256":digest(inventory.read_bytes()), "development":sorted(development),
            "outside_development_same_cluster":sorted(related-development),
            "outside_development_clusters":sorted(entries.keys()-related)}


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=("prepare","score","verify"))
    p.add_argument("--version",choices=("v11","v12","v16"),default="v11")
    args=p.parse_args()
    mode=args.mode
    directory=HERE.parent/args.version
    groups=split(directory)
    if mode=="prepare":
        freeze(directory/"overlap-groups.json",groups)
    else:
        assert read(directory/"overlap-groups.json")==groups
        keys=groups["outside_development_clusters"]
        strict=read(directory/"full-review.json")["strict"]
        baseline=read(HERE.parents[1]/"91-full-entry-parameter-taint/strict-matches.json")
        results={"baseline":aggregate(read(OLD/"scores.json"),{k for k,r in baseline.items() if r["strict"]},keys),
                 "candidate":aggregate(read(directory/"full-scores.json"),{k for k,r in strict.items() if r["matched"]},keys)}
        out=directory/"overlap-results.json"
        if mode=="score":
            freeze(out, results)
        else:
            assert read(out)==results
        print(results)
    print({k:len(v) for k,v in groups.items() if isinstance(v,list)})
