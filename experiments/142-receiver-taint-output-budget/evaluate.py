"""Merge 22 validated decisions with the ten budget retries and score unique findings."""
from collections import Counter
import json

from budget import HERE, PREVIOUS, api, inputs, paired


def evaluate():
    cfg = api.read(HERE / "manifest.json")
    for filename, digest in cfg["receipt_sha256"].items():
        assert api.sha((HERE / "receipts" / filename).read_bytes()) == digest, filename
    for filename, digest in cfg["adjudication_source_sha256"].items():
        assert api.sha((HERE.parents[1] / filename).read_bytes()) == digest, filename
    old = api.read(PREVIOUS / "results.json")["revised"]
    previous = {r["task_id"]: r for r in old["entries"]}
    decisions = api.read(HERE / "adjudications.json")
    reviews = {(r["task_id"], r["effect_index"]): r for r in decisions}
    assert len(reviews) == len(decisions)
    consumed = set()
    entries = []
    for packet, body, source in inputs():
        tid = packet["id"]
        prior = previous[tid]
        response = paired.taint.decide(packet, body, source, False)
        if source == PREVIOUS:
            assert prior["status"] == response["status"] == "completed"
            assert prior["effect_verdicts"] == [e["verdict"] for e in response["answer"]["effects"]]
            row = dict(prior)
        else:
            assert prior["group"] == "other" and prior["reason"] == "max_output_tokens"
            row = dict(task_id=tid, receiver=packet["receiver"], signature=packet["signature"],
                       group="other", status=response["status"], confirmed_roots=[])
            if response["status"] == "completed":
                effects = response["answer"]["effects"]
                row["effect_verdicts"] = [e["verdict"] for e in effects]
                row["entry_verdict"] = next(v for v in ("confirmed", "unresolved", "excluded")
                                            if v in row["effect_verdicts"])
                for i, effect in enumerate(effects):
                    if effect["verdict"] != "confirmed":
                        continue
                    key = (tid, i)
                    a = reviews[key]
                    assert a["label"] in {"Other_TP", "FP", "pending"} and a["basis"] and a["sources"]
                    row["confirmed_roots"].append({"label": a["label"], "root": a["root"]})
                    consumed.add(key)
            else:
                row["entry_verdict"] = "incomplete_run"
                raw = api.read(source / "receipts" / (response["request_sha256"] + "-taint.json"))
                details = raw.get("response", {}).get("incomplete_details") or {}
                row["reason"] = details.get("reason") or response.get("error") or response["status"]
        row.update(receipt_source=139 if source == PREVIOUS else 142, request_sha256=api.sha(body))
        entries.append(row)
    assert consumed == set(reviews)
    assert list(previous) == [r["task_id"] for r in entries]
    labels = ("TP", "FP", "Other_TP", "pending")
    roots = {v: {x["root"] for r in entries for x in r["confirmed_roots"] if x["label"] == v} for v in labels}
    assert len(set().union(*roots.values())) == sum(len(s) for s in roots.values())
    counts = {group: Counter(r["entry_verdict"] for r in entries if r["group"] == group)
              for group in ("development", "other")}
    tp, fp = len(roots["TP"]), len(roots["FP"])
    n = sum(counts["development"].values())
    fp_entries = sum(any(root["label"] == "FP" for root in row["confirmed_roots"])
                     for row in entries if row["group"] == "other")
    return dict(registry_version=cfg["registry_version"], entry_counts=counts, other_entries_with_fp=fp_entries,
                rerun_counts=Counter(r["entry_verdict"] for r in entries
                if r["receipt_source"] == 142), TP=tp, FP=fp, FN=n-tp, Other_TP=len(roots["Other_TP"]),
                pending_roots=len(roots["pending"]), precision=tp/(tp+fp), recall=tp/n, entries=entries)


if __name__ == "__main__":
    print(json.dumps(evaluate(), ensure_ascii=False, indent=2))
