"""Recompute the comparison metrics from the per-tool independent-claim ledgers."""
import argparse
from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def adjudicated_counts(hits, groups):
    tp = len(set(hits))
    fp = len({group["id"] for group in groups})
    return dict(tp=tp, fp_unique=fp, precision=[tp, tp + fp])


def score():
    plan = read(HERE / "manifest.json")
    arms = {}
    for arm, hits in plan["root_hits"].items():
        path = HERE / f"{arm}.json"
        ledger = read(path)
        groups = ledger["groups"]
        ids = [group["id"] for group in groups]
        members = [member if isinstance(member, str) else member["alarm"]
                   for group in groups for member in group["members"]]
        if len(ids) != len(set(ids)) or len(members) != len(set(members)):
            raise ValueError(f"{arm}: repeated group or false-positive claim")
        if any(not all(group[field] for field in ("project", "claim", "reason", "members")) for group in groups):
            raise ValueError(f"{arm}: missing false-positive evidence")
        if len(set(hits)) != len(hits):
            raise ValueError(f"{arm}: repeated GT identity")
        hit_bytes = json.dumps(sorted(hits), ensure_ascii=False, separators=(",", ":")).encode()
        arms[arm] = dict(**adjudicated_counts(hits, groups), fp_members=len(members),
                         pending=len(ledger["pending"]),
                         gt_ids_sha256=sha256(hit_bytes).hexdigest(), ledger=path.name,
                         ledger_sha256=sha256(path.read_bytes()).hexdigest())
    return dict(experiment=270, registry_version=plan["registry_version"], gt_roots=171, arms=arms)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    options = parser.parse_args()
    result = score()
    encoded = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if options.out is None:
        print(encoded, end="")
    else:
        options.out.write_text(encoded, encoding="utf-8")
