"""Evaluate the completed cohort by distinct historical root; never used in a request."""
from collections import Counter
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EX = HERE.parent


def read(path):
    return json.loads(path.read_bytes())


def evaluate(reports, additions):
    first = read(EX/"149-receiver-declaration-evidence/results.json")
    baseline = read(EX/"162-receiver-partition-pending/results.json")["fresh"]
    inherited = {r["task"]:r["verdicts"] for r in baseline["reports"] if r["cohort"] == "development"}
    by_id = {r["task"]:r for r in reports if r["cohort"] == "development"}
    if set(by_id) != set(inherited) or len(inherited) != len(first["entries"]):
        raise ValueError("Development subjects differ")
    promoted = set()
    withdrawn,roots = [],{}
    for r in first["entries"]:
        task = r["task_id"]
        result = by_id[task]
        for i,(v,e) in enumerate(zip(inherited[task],r["effects"],strict=True)):
            if v != "confirmed":
                continue
            action = result["actions"].get(f"p{i}")
            if action in ("manual","exclude"):
                withdrawn.append(dict(task=task,claim=f"p{i}",label=e["label"],root=e["root"],action=action))
            else:
                roots[e["root"]] = e["label"]
        for key,action in result["actions"].items():
            if action != "promote":
                continue
            identifier = f"{task}/{key}"
            promoted.add(identifier)
            a = additions[identifier]
            if a["label"] not in ("TP","Other_TP","FP") or not a["reason"]:
                raise ValueError("Unreviewed promotion")
            roots[a["root"]] = a["label"]
    if promoted != set(additions):
        raise ValueError("Unmatched adjudication")
    counts = Counter(roots.values())
    tp,fp = counts["TP"],counts["FP"]
    prior = baseline["retained_roots"]
    scoped = [r for r in reports if r["checks"]]
    bases = Counter()
    for r in scoped:
        checks = r["checks"]
        if len(checks) == 2 and all(c["status"] == "completed" for c in checks):
            for k,a in checks[0]["answer"].items():
                bases["compared"] += 1
                bases["same"] += int(a["basis"] == checks[1]["answer"][k]["basis"])
    return dict(registry_version=236,valid_primary=len(by_id),TP=tp,FP=fp,Other_TP=counts["Other_TP"],FN=first["family_targets"]-tp,
                precision=tp/(tp+fp) if tp+fp else None,recall=tp/first["family_targets"],family_targets=first["family_targets"],
                new_roots={k:v for k,v in roots.items() if k not in prior}, lost_roots={k:v for k,v in prior.items() if k not in roots},
                promotions=additions,withdrawn_effects=withdrawn,retained_roots=roots,primary_controls=baseline["control_alerts"],
                changes_in_controls=[r for r in reports if r["cohort"]=="control" and r["actions"]],
                triggered=len(scoped),checks=Counter(c["status"] for r in reports for c in r["checks"]),agreement=bases)


if __name__ == "__main__":
    print(json.dumps(evaluate(read(HERE/"decisions.json"),read(HERE/"adjudications.json")),indent=2,ensure_ascii=False))
