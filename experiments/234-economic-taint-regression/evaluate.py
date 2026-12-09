"""Validate wire receipts, independent same-root judgments and the predefined release gate."""
import argparse
from collections import Counter, defaultdict
from regression import HERE, EXP, ROOT, prepare, load, read, bind, digest, encode, freeze


def evaluate(mode):
    manifest, inputs, panel = prepare()
    reader = load(EXP / "221-debit-taint/score.py", "shared_receipt")
    reader.HERE = HERE
    review = {} if mode == "inspect" else read(HERE / "adjudications.json")
    receipts = HERE / "receipts"
    if mode != "inspect":
        bind({p.stem for p in receipts.glob("*.json")} == set(inputs), "complete receipt set")
    alerts = set()
    pairs = []
    extra = manifest["full_file_sensitivity"]
    for original in [*panel, dict(family="credit", kind="sensitivity", gt=65, name="全文", task=extra)]:
        row = dict(original)
        row.update(verdict=None, classification=None)
        task = row["task"]
        if task:
            path = receipts / (task + ".json")
            if not path.exists():
                bind(mode == "inspect", "missing receipt")
                continue
            state, answer, outside = reader.receipt(task, inputs[task], manifest)
            row["receipt_sha256"] = digest(path.read_bytes())
            row["state"] = state
            if answer:
                row["lines"] = answer["source_lines"]
                if outside or not (2 <= len(set(row["lines"])) <= 5):
                    row["state"] = "citation_failure"
                else:
                    row.update(verdict=answer["verdict"], state="valid")
            if row["verdict"] == "confirmed":
                alerts.add(task)
                if mode != "inspect":
                    note = review[task]
                    bind(note["classification"] in {"TP","Other_TP","FP","pending"} and note["reason"], "alarm review")
                    bind(note["classification"] != "TP" or note["gt"] == row["gt"] is not None, "target identity")
                    bind(digest((ROOT / note["reference"]).read_bytes()) == note["reference_sha256"], "evaluation evidence")
                    row["classification"] = note["classification"]
            if mode == "inspect":
                print(row["family"],row["kind"],row["gt"],row["name"],task,row["state"],row["verdict"])
            else:
                bind(state != "started", "turn in flight")
        pairs.append(row)
    if mode == "inspect":
        return
    bind(set(review) == alerts, "reviewed alarm coverage")
    families = {}
    for family, expected in manifest["release_gate"].items():
        cohort = [r for r in pairs if r["family"] == family and r["kind"] != "sensitivity"]
        targets = [r for r in cohort if r["kind"] == "gt"]
        roots = defaultdict(list)
        for row in targets:
            roots[row["gt"]].append(row["classification"] == "TP")
        hits = sorted(k for k, entries in roots.items() if all(entries))
        missed = sorted(set(roots) - set(hits))
        bind(len(roots) == expected, "target denominator")
        judgments = Counter(r["classification"] for r in cohort if r["classification"])
        controls = [r for r in cohort if r["kind"] == "control"]
        families[family] = dict(targets=expected, hit=hits, missed=missed, target_entries=len(targets),
                                entry_hits=sum(r["classification"] == "TP" for r in targets),
                                FP=judgments["FP"], Other_TP=judgments["Other_TP"], pending=judgments["pending"],
                                control_states=dict(Counter(r["verdict"] or r["state"] for r in controls)),
                                control_FP=sum(r["classification"] == "FP" for r in controls))
    results = dict(registry_version=manifest["registry_version"], families=families,
                   release_gate_passed=all(not s["missed"] for s in families.values()),
                   outcomes=dict(Counter(r["verdict"] or r["state"] for r in pairs if r["task"])),
                   primary=pairs[:-1], full_file_sensitivity=pairs[-1])
    if mode == "freeze":
        freeze(HERE / "results.json",encode(results))
    bind(read(HERE / "results.json") == results,"saved regression scores")
    print(encode({k:v for k,v in results.items() if k not in {"primary","full_file_sensitivity"}}).decode())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode",choices=["inspect","freeze","verify"])
    evaluate(cli.parse_args().mode)
