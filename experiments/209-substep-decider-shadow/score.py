"""Evaluate recorded shadow choices without editing or dispatching any Taint queue."""
from collections import Counter
import argparse
import gzip
import json
import re

from prepare import HERE, BASE, encoded, read, sha
from shadow import annotate

HIST = HERE.parent / "86-full-detector-e2e"
LABEL = {"排除":"negative","待核":"unresolved","支持":"source_positive"}


def labels(inventory):
    positions = {}
    for key, row in inventory.items():
        for o in row["occurrences"]:
            positions[(o["path"], o["line"], row["contract"]+"."+row["name"])] = key
    new = {}
    for line in (BASE/"new-candidate-review.md").read_text().splitlines():
        parts = line.split(" | ")
        if len(parts) != 4 or parts[2] not in LABEL:
            continue
        anchor = re.search(r"→ \[([^\]]+)\]\(../../([^#]+)#L(\d+)\)$", parts[1])
        name, path, number = anchor.groups()
        key = positions[path,int(number),name]
        assert key not in new
        new[key] = LABEL[parts[2]]
    assert set(new) == set(inventory) - set(read(HIST/"inventory.json"))
    assert Counter(new.values()) == {"negative":50,"unresolved":16,"source_positive":2}
    targets = {ids[0]:gt for gt,ids in read(HIST/"reference.json")["substep"].items() if ids}
    recovered, = [k for k,r in inventory.items() if (r["project"],r["contract"],r["name"]) ==
                  ("Spartan","SynthVault","depositForMember")]
    targets[recovered] = "124"
    rescore = read(HIST/"substep-finding-rescore-r241.json")
    others = {}
    for k,r in rescore["reviews"].items():
        if "same_entry_gt" in r:
            targets[k] = r["same_entry_gt"]
        if r["status"] == "Other_TP":
            others[k] = r["gt"]
    assert len(targets)==9 and len(others)==2 and set(targets)|set(others) <= set(inventory)
    return new,targets,others


def score():
    registry = read(HERE/"manifest.json")
    for f,h in registry["sha256"].items():
        if sha(HERE/f) != h:
            raise ValueError(f"Artifact mismatch: {f}")
    inv = read(BASE/"r247/inventory.json")
    new,targets,others = labels(inv)
    cohort = read(HERE/"cohort.json")
    requests = json.loads(gzip.decompress((HERE/"requests.json.gz").read_bytes()))
    shadow = annotate(inv, cohort, requests, HERE/"receipts", registry["response_version"])
    rows = {}
    for key, r in inv.items():
        rows[key] = dict(project=r["project"],contract=r["contract"],entry=r["name"],
                         reference=new.get(key,"historical"),target=targets.get(key),other_gt=others.get(key),
                         **shadow[key])

    def group(keys):
        keys = sorted(keys)
        return dict(total=len(keys), answered=sum(rows[k]["status"]=="answered" for k in keys),
                    would_defer=sum(rows[k]["would_defer"] for k in keys),
                    deferred_keys=[k for k in keys if rows[k]["would_defer"]])
    both = set(targets)|{k for k,l in new.items() if l=="source_positive"}
    groups = {"all":group(rows),"old":group(set(rows)-set(new)),"new":group(new),
              **{l:group(k for k,t in new.items() if t==l) for l in LABEL.values()},
              "family_gt":group(targets),"known_pattern_union":group(both),"other_gt":group(others)}
    return dict(groups=groups,choices=dict(Counter(r["choice"] for r in rows.values() if r["choice"])),
                taint_eligible=len(rows), actual_skipped=0, rows=rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--freeze",action="store_true")
    args = cli.parse_args()
    result=score()
    if args.freeze:
        from prepare import freeze
        assert result["groups"]["all"]["answered"]==136
        freeze(HERE/"results.json",encoded(result))
    if (HERE/"results.json").exists():
        assert (HERE/"results.json").read_bytes()==encoded(result)
    print(json.dumps({k:[v["answered"],v["would_defer"],v["total"]] for k,v in result["groups"].items()}))
