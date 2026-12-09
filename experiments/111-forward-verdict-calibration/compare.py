"""Recompute the paired verdicts and audited entry metrics from sealed receipts."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
import sys

from replay import BASE, HERE, check_inputs

sys.path.insert(0, str(BASE))
from score import receipt


def read(path):
    return json.loads(path.read_bytes())


def read_run(folder, tasks):
    files = {p.stem for p in (folder / "receipts").glob("*.json") if "." not in p.stem}
    if files != set(tasks):
        raise ValueError(f"Incomplete run in {folder}")
    cfg = read(folder / "manifest.json")
    verdicts, usage = {}, Counter()
    for key, task in tasks.items():
        verdict, rec = receipt(folder, key, task, cfg)
        if rec["status"] != "completed":
            raise ValueError(f"Incomplete turn {key}: {rec['status']}")
        verdicts[key] = verdict
        for field in ("input_tokens", "output_tokens"):
            usage[field] += rec["response"]["usage"][field]
    return verdicts, usage


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    cfg = check_inputs()
    evaluation_registry = gzip.decompress((HERE / "evaluation-registry-219.json.gz").read_bytes())
    assert hashlib.sha256(evaluation_registry).hexdigest() == cfg["evaluation_registry_sha256"]
    assert json.loads(evaluation_registry)["registry_version"] == cfg["evaluation_registry_version"]
    tasks = read(HERE / "inputs.json")
    rows = read(BASE / "assembly.json")
    assert rows.keys() == tasks.keys()
    old, old_usage = read_run(BASE, tasks)
    new, new_usage = read_run(HERE, tasks)
    policy = cfg["evaluation_only"]
    known = set(policy["baseline_verified"])
    calibration = set(policy["calibration_cases"])
    old_labels = {key: label for field, label in [
        ("baseline_verified", "TP"), ("baseline_policy_fp", "FP"),
        ("calibration_cases", "pending")] for key in policy[field]}
    assert set(old_labels) == {k for k in tasks if old[k] == "confirmed"}
    targets = read(BASE / "target-review.json")
    direct = {ids[0] for num, ids in read(BASE / "manifest.json")["evaluation_only"]["reference_entries"].items()
              if int(num) in policy["direct_targets"]}
    reviewed = read(HERE / "review.json")
    changed = {k for k in tasks if new[k] != old[k]}
    required = changed | {k for k in tasks if new[k] == "confirmed"} | known | calibration
    assert required <= reviewed.keys() <= tasks.keys()
    new_labels = {k: r["alarm_class"] for k, r in reviewed.items() if "alarm_class" in r}
    assert set(new_labels) == {k for k in tasks if new[k] == "confirmed"}
    assert set(new_labels.values()) <= {"TP", "FP", "pending"}
    exact = {k for k, r in reviewed.items() if r.get("target_finding_match")}
    assert exact <= direct & {k for k in new_labels if new_labels[k] == "TP"}

    def metrics(verdicts, labels, roots, usage):
        hits = {k for k, label in labels.items() if label == "TP"}
        return {"outcomes": dict(Counter(verdicts.values())), "alarms": dict(Counter(labels.values())),
                "verified_precision": [len(hits), len(labels)], "direct_entry_recall": [len(hits & direct), len(direct)],
                "target_finding_recall": [len(roots), len(direct)], "baseline_verified_retained": len(hits & known),
                "usage": dict(usage)}

    summary = {"entries": len(tasks), "projects": len({row["project"] for row in rows.values()}),
               "baseline": metrics(old, old_labels, {k for k in direct if targets[k]["root_match"]}, old_usage),
               "revised": metrics(new, new_labels, exact, new_usage),
               "changed": len(changed), "transitions": dict(Counter(f"{old[k]} -> {new[k]}" for k in tasks))}
    table = ["# 30 个归档入口的配对复核", "",
             "| 项目及入口 | 实验 108 | 实验 111 | 111 报警复核 | 依据 |",
             "|---|---|---|---|---|"]
    for k in sorted(tasks, key=lambda k: (rows[k]["project"], rows[k]["entry_line"], k)):
        row = rows[k]
        table.append(f'| {row["project"]} · `{row["name"]}` L{row["entry_line"]} '
                     f'| [{old[k]}](../{BASE.name}/receipts/{k}.json) | [{new[k]}](receipts/{k}.json) '
                     f'| {new_labels.get(k, "—")} | {reviewed.get(k, {}).get("reason", "裁决与基线相同。")} |')
    outputs = {"summary.json": json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
               "matrix.md": "\n".join(table) + "\n"}
    for name, content in outputs.items():
        path = HERE / name
        if args.write and not path.exists():
            with path.open("x") as f:
                f.write(content)
        if path.read_text() != content:
            raise ValueError(f"Saved result differs: {path}")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
