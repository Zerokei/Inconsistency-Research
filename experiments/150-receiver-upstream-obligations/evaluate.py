"""Score each confirmed effect after a source-based review; deduplicate root causes."""
import argparse
from collections import Counter
import json
from runpy import run_path

from paired import BASE, HERE, PARENT, ROOT, api, decide, selected


def evaluate(complete, literal_lists=False):
    from literal_lists import read_with_lists
    metrics = run_path(str(PARENT/"score.py"))["metrics"]
    config = api.read(HERE/"manifest.json")
    targets = config["targets"]
    baseline = api.read(BASE / ("results.json" if complete else "paired-results.json"))
    roots_before = {e["root"]: e["label"] for row in baseline["entries"]
                    for e in row["effects"] if "root" in e}
    groups = selected(complete)
    reviews = api.read(HERE/"adjudications.json")
    if complete:
        reviews += api.read(HERE/"completion/adjudications.json")
    by_hash = {(r["request_sha256"], r["effect_index"]): r for r in reviews}
    if len(by_hash) != len(reviews):
        raise ValueError("Duplicate adjudication")
    scored_hashes = set()
    consumed = set()
    entries, roots = [], {}
    for p,b,d in groups:
        result = read_with_lists(p,b,d) if literal_lists else decide(p,b,d,False)
        key = api.sha(b)
        if result["status"] == "completed":
            scored_hashes.add(key)
        answer = result.get("answer", {})
        items = []
        for i,effect in enumerate(answer.get("effects", [])):
            item = {k:effect[k] for k in ("effect","verdict","authority_basis")}
            if item["verdict"] == "confirmed":
                idx = (key,i)
                r = by_hash[idx]
                label, root = r["label"], r["root"]
                if r["task_id"] != p["id"] or not r["basis"] or not r["sources"]:
                    raise ValueError(f"Unbound adjudication {idx}")
                if not all((ROOT / source).is_file() for source in r["sources"]):
                    raise ValueError(f"Missing adjudication evidence {idx}")
                if label == "TP" and root != targets.get(p["id"]):
                    raise ValueError(f"Wrong target {idx}")
                if roots.setdefault(root,label) != label:
                    raise ValueError(f"Inconsistent root {root}")
                item.update(label=label,root=root)
                consumed.add(idx)
            items.append(item)
        verdicts = {i["verdict"] for i in items}
        entry = next((v for v in ("confirmed","unresolved","excluded") if v in verdicts), result["status"])
        entries.append(dict(task_id=p["id"],receiver=p["receiver"],signature=p["signature"],request_sha256=key,
                            status=result["status"],entry_verdict=entry,
                            accepted_literal_list="exact_source_lists" in result,
                            upstream_obligations=answer.get("upstream_obligations", []),effects=items))
    if consumed != {key for key in by_hash if key[0] in scored_hashes}:
        raise ValueError("Extra adjudication")
    family = set(targets.values())
    return dict(registry_version=236,family_targets=len(family),baseline=baseline["revised"],
                revised=metrics(roots,family),statuses=dict(Counter(e["status"] for e in entries)),
                entry_counts=dict(Counter(e["entry_verdict"] for e in entries)),
                missing_targets=sorted(family-{k for k,v in roots.items() if v=="TP"}),
                prior_fp={k:roots.get(k) for k,v in roots_before.items() if v=="FP"},
                added_fp=sorted(k for k,v in roots.items() if v=="FP" and k not in roots_before),entries=entries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--complete",action="store_true")
    parser.add_argument("--literal-lists",action="store_true",help="Secondary lossless reference-list diagnostic")
    args = parser.parse_args()
    print(json.dumps(evaluate(args.complete,args.literal_lists), indent=2, ensure_ascii=False))
