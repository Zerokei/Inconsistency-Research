"""Run the frozen scoring rules on the new receipts, then compare paired entries."""
import importlib.util
import json

from paired import BASE, HERE, api, inputs


def compare():
    # Use the same evaluator; only the new receipts, review and request builder change.
    spec = importlib.util.spec_from_file_location("receiver_scoring_136", BASE / "evaluate.py")
    scorer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scorer)
    scorer.HERE = HERE
    scorer.runner = {"inputs": inputs}
    new = scorer.evaluate()
    old = api.read(BASE / "results.json")
    assert [r["task_id"] for r in old["entries"]] == [r["task_id"] for r in new["entries"]]

    def roots(result, label):
        return {v["root"] for r in result["entries"] for v in r["confirmed_roots"] if v["label"] == label}

    def hit(row):
        return any(v["label"] == "TP" for v in row["confirmed_roots"])

    groups = {"previously_unresolved": [], "previously_truncated": [], "previously_matched": []}
    for before, after in zip(old["entries"], new["entries"], strict=True):
        if before["group"] != "development":
            continue
        if hit(before):
            group = "previously_matched"
        elif before["entry_verdict"] == "incomplete_run":
            group = "previously_truncated"
        else:
            assert before["entry_verdict"] == "unresolved"
            group = "previously_unresolved"
        groups[group].append(dict(task_id=after["task_id"], signature=after["signature"],
                                  matched=hit(after), verdict=after["entry_verdict"]))
    assert [len(v) for v in groups.values()] == [4, 1, 6]
    deltas = {}
    for label in ("TP", "FP", "Other_TP"):
        a, b = roots(old, label), roots(new, label)
        deltas[label] = {"added": sorted(b-a), "removed": sorted(a-b), "retained": sorted(a&b)}
    paired = [(a, b) for a, b in zip(old["entries"], new["entries"], strict=True)
              if a["status"] == b["status"] == "completed"]
    common = {"entries": len(paired)}
    for i, version in enumerate(("baseline", "revised")):
        subset = {"entries": [pair[i] for pair in paired]}
        common[version] = {label: len(roots(subset, label)) for label in ("TP", "FP", "Other_TP")}
    return {"baseline": {k: v for k, v in old.items() if k != "entries"},
            "revised": new, "paired_development": groups, "root_changes": deltas,
            "both_versions_completed": common}


if __name__ == "__main__":
    print(json.dumps(compare(), ensure_ascii=False, indent=2))
