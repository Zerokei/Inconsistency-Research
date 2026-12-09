"""Recompute both arms using the same ten family targets and effect-level reviews."""
import argparse
from collections import Counter
import json

from experiment import HERE, OLD, YIELD_ROOT, api, decide, inputs


def baseline_roots(entries):
    revision = api.read(OLD / "finding-rescore-r236.json")
    roots = {r["root"]: r["label"] for row in entries for r in row["confirmed_roots"]}
    del roots[revision["frozen_alarm_root"]]
    roots[revision["ground_truth_id"]] = "Other_TP"
    roots[YIELD_ROOT] = "Other_TP"
    return roots


def metrics(roots, targets):
    counts = Counter(roots.values())
    if not set(roots.values()) <= {"TP", "Other_TP", "FP", "pending"}:
        raise ValueError("Unknown review label")
    tp, fp = counts["TP"], counts["FP"]
    if any(root not in targets for root, label in roots.items() if label == "TP"):
        raise ValueError("Unregistered family TP")
    return dict(TP=tp, FP=fp, Other_TP=counts["Other_TP"], pending=counts["pending"],
                FN=len(targets)-tp, precision=tp/(tp+fp) if tp+fp else None, recall=tp/len(targets))


def evaluate(completed_queue=False):
    reviews = api.read(HERE / "adjudications.json")
    if completed_queue:
        from completion import DIRECTORY, jobs
        selected = jobs()
        reviews += api.read(DIRECTORY / "adjudications.json")
    else:
        selected = [(p, b, HERE) for p, b in inputs()]
    return score_rows(selected, reviews)


def score_rows(selected, reviews):
    cfg = api.read(HERE / "manifest.json")
    targets = cfg["targets"]
    family = set(targets.values())
    baseline = baseline_roots(api.read(OLD / "results.json")["entries"])
    by_effect = {(r["task_id"], r["effect_index"]): r for r in reviews}
    if len(by_effect) != len(reviews):
        raise ValueError("Duplicate effect review")
    roots = {}
    entries = []
    used = set()
    for task, body, source in selected:
        tid = task["id"]
        decision = decide(task, body, source, False)
        row = dict(task_id=tid, receiver=task["receiver"], signature=task["signature"],
                   request_sha256=api.sha(body), status=decision["status"], effects=[])
        for i, effect in enumerate(decision.get("answer", {}).get("effects", [])):
            item = {k: effect[k] for k in ("effect", "verdict", "authority_basis")}
            if effect["verdict"] == "confirmed":
                key = (tid, i)
                review = by_effect[key]
                if (review["request_sha256"] != row["request_sha256"] or not review["basis"]
                        or not review["sources"]):
                    raise ValueError(f"Unbound review: {key}")
                label, root = review["label"], review["root"]
                if label == "TP" and root != targets.get(tid):
                    raise ValueError(f"Wrong target: {key}")
                if roots.setdefault(root, label) != label:
                    raise ValueError(f"Inconsistent root labels: {root}")
                item.update(label=label, root=root)
                used.add(key)
            row["effects"].append(item)
        verdicts = {e["verdict"] for e in row["effects"]}
        row["entry_verdict"] = next((v for v in ("confirmed", "unresolved", "excluded") if v in verdicts),
                                    decision["status"])
        entries.append(row)
    if used != set(by_effect):
        raise ValueError("Unconsumed effect reviews")
    return dict(registry_version=cfg["registry_version"], family_targets=len(family),
                baseline=metrics(baseline, family), revised=metrics(roots, family),
                entry_counts=dict(Counter(r["entry_verdict"] for r in entries)),
                missing_targets=sorted(family - {k for k, v in roots.items() if v == "TP"}),
                previous_fp={k: ("confirmed_again" if k in roots else "not_confirmed")
                             for k, v in baseline.items() if v == "FP"},
                new_fp=sorted(k for k, v in roots.items() if v == "FP" and k not in baseline),
                entries=entries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--completed-queue", action="store_true")
    print(json.dumps(evaluate(parser.parse_args().completed_queue), indent=2, ensure_ascii=False))
