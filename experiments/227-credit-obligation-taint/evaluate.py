"""Verify frozen request identities, visible citations and post-review root adjudications."""
import argparse
from collections import Counter

from batch import CREDIT, EXP, HERE, ROOT, bind, digest, encode, freeze, load, read, verify


def results():
    verify()
    parser = load(EXP / "221-debit-taint/score.py", "archival_receipts")
    parser.HERE = HERE
    inv = read(HERE / "inventory.json")
    tasks = read(HERE / "inputs.json")
    manifest = read(HERE / "manifest.json")
    evaluation = read(CREDIT / "evaluation.json")
    old = read(CREDIT / "scores.json")["rows"]
    targets = {e["key"]: int(n) for n, e in evaluation["targets"].items()}
    controls = {e["key"] for e in evaluation["controls"]}
    notes = read(HERE / "adjudications.json")
    bind({r["archive_key"] for r in inv} == targets.keys() | controls, "evaluation identities")
    bind({p.stem for p in (HERE / "receipts").glob("*.json")} == set(tasks), "receipt coverage")
    rows, alerts = [], set()
    for entry in inv:
        k, t = entry["archive_key"], entry["task"]
        packet = tasks[t]
        state, reply, outside = parser.receipt(t, packet, manifest)
        verdict = None
        if reply and reply.get("source_lines") and not outside:
            state, verdict = "valid", reply["verdict"]
        elif reply:
            state = "invalid_citation"
        bind(state != "started", "review in progress")
        decision = None
        if verdict == "confirmed":
            alerts.add(t)
            note = notes[t]
            decision = note["classification"]
            bind(decision in {"TP", "Other_TP", "FP", "pending"} and note["reason"], "alarm classification")
            if decision == "TP":
                bind(note["gt"] == targets[k] and note["effect"] in {c["effect"] for c in packet["obligations"]},
                     "ground truth effect match")
                raw = (ROOT / note["reference"]).read_bytes()
                bind(digest(raw) == note["reference_sha256"], "GT source reference changed")
        rows.append(dict(task=t, host=entry["host"], entry=entry["entry"], gt=targets.get(k),
                         control=k in controls, obligations=entry["candidate_count"], review_state=state,
                         verdict=verdict, source_lines=reply.get("source_lines", []), unseen=outside,
                         classification=decision, old_verdict=old[k]["taint"]["verdict"],
                         old_classification=old[k]["classification"]))
    bind(set(notes) == alerts, "unmatched adjudications")
    counts = Counter(r["classification"] for r in rows if r["classification"])
    controls_by_verdict = Counter(r["verdict"] or r["review_state"] for r in rows if r["control"])
    n = len(targets)
    return dict(registry_version=manifest["registry_version"], targets=n, controls=len(controls),
                static_target_entries=sum(r["gt"] is not None and r["obligations"] > 0 for r in rows),
                obligations=sum(r["obligations"] for r in rows), valid=sum(r["review_state"]=="valid" for r in rows),
                TP=counts["TP"], FN=n-counts["TP"], FP=counts["FP"], Other_TP=counts["Other_TP"],
                pending_alerts=counts["pending"], recall=counts["TP"]/n,
                control_verdicts=dict(controls_by_verdict), rows=rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--freeze", action="store_true")
    args = cli.parse_args()
    data = results()
    if args.freeze:
        freeze(HERE / "results.json", encode(data))
    else:
        bind(read(HERE / "results.json") == data, "saved scores")
    print({k:v for k,v in data.items() if k != "rows"})
