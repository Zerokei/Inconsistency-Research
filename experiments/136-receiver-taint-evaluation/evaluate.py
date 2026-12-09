"""Score the validated answers against the independent, effect-level review."""
from collections import Counter, defaultdict
import json
from pathlib import Path
from runpy import run_path

HERE = Path(__file__).resolve().parent
# The frozen transport imports another experiment's module named "run".
runner = run_path(str(HERE / "run.py"))
taint = runner["taint"]


def evaluate():
    archive = taint.transport.read(HERE / "manifest.json")["receipt_sha256"]
    for name, digest in archive.items():
        if taint.transport.sha((HERE / "receipts" / name).read_bytes()) != digest:
            raise ValueError(f"Changed receipt: {name}")
    queue = taint.transport.read(HERE.parent / "134-receiver-decider-apply/results.json")
    targets = {r["task_id"]: (r["case_id"], r["finding_id"]) for r in queue["development_gt_in_taint"]}
    review = taint.transport.read(HERE / "adjudications.json")
    by_effect = {(r["task_id"], r["effect_index"]): r for r in review}
    assert len(by_effect) == len(review)
    totals = {"development": Counter(), "other": Counter()}
    alarms = defaultdict(set)
    entries = []
    consumed = set()
    for task, body in runner["inputs"]():
        tid = task["id"]
        group = "development" if tid in targets else "other"
        res = taint.decide(task, body, HERE, False)
        row = dict(task_id=tid, receiver=task["receiver"], signature=task["signature"],
                   group=group, status=res["status"], confirmed_roots=[])
        if res["status"] != "completed":
            row["entry_verdict"] = "incomplete_run"
            receipt = taint.transport.read(HERE / "receipts" / (res["request_sha256"] + "-taint.json"))
            reason = (receipt.get("response", {}).get("incomplete_details") or {}).get("reason")
            row["reason"] = reason or res.get("error") or res["status"]
        else:
            effects = res["answer"]["effects"]
            verdicts = {e["verdict"] for e in effects}
            row["entry_verdict"] = next(v for v in ("confirmed", "unresolved", "excluded") if v in verdicts)
            row["effect_verdicts"] = [e["verdict"] for e in effects]
            for i, effect in enumerate(effects):
                if effect["verdict"] != "confirmed":
                    continue
                key = (tid, i)
                a = by_effect[key]
                consumed.add(key)
                label, root = a["label"], a["root"]
                assert label in {"TP", "Other_TP", "FP", "pending"} and a["basis"] and a["sources"]
                if label == "TP":
                    assert tid in targets and root == "/".join(targets[tid])
                alarms[label].add(root)
                row["confirmed_roots"].append({"label": label, "root": root})
        totals[group][row["entry_verdict"]] += 1
        entries.append(row)
    assert consumed == set(by_effect)
    assert len(set().union(*alarms.values())) == sum(map(len, alarms.values()))
    tp, fp = len(alarms["TP"]), len(alarms["FP"])
    other = [r for r in entries if r["group"] == "other"]
    counts = {group: dict(values) for group, values in totals.items()}
    return dict(registry_version=queue["registry_version"], entry_counts=counts,
                other_entries_with_fp=sum(any(x["label"] == "FP" for x in r["confirmed_roots"]) for r in other),
                TP=tp, Other_TP=len(alarms["Other_TP"]), FP=fp, FN=len(targets)-tp,
                pending_roots=len(alarms["pending"]), precision=tp/(tp+fp) if tp+fp else None,
                recall=tp/len(targets), entries=entries)


if __name__ == "__main__":
    print(json.dumps(evaluate(), ensure_ascii=False, indent=2))
