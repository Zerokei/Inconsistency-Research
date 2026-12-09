"""以冻结报警重算纯过授样本的工具表现与分布；默认只读核对。"""
import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "experiments/_shared"))
from src.registry_inputs import registry_input
TOOLS = ("scanner", "actaint", "trace-4o", "trace-luna-json", "trace-luna")
TIMINGS = ("first_config", "unlocked_implementation", "other_order", "independent", "uncertain")


def read(path):
    return json.loads(path.read_bytes())


def compute():
    plan = read(HERE / "manifest.json")
    inputs = {p: registry_input(ROOT, plan["registry_version"], ROOT / p) for p in plan["inputs"]}
    for path, fingerprint in plan["inputs"].items():
        assert sha256(inputs[path].read_bytes()).hexdigest() == fingerprint, path
    registry_bytes = gzip.decompress((ROOT / plan["registry_snapshot"]).read_bytes())
    assert sha256(registry_bytes).hexdigest() == plan["registry_uncompressed_sha256"]
    registry = json.loads(registry_bytes)
    parent = read(HERE.parent / "274-authorization-scope-rescore/results.json")
    assert parent["registry_version"] == registry["registry_version"] == plan["registry_version"]
    projects = {r["case_id"]: r["project"] for r in registry["cases"] if r["status"] == "classified"}
    entries = read(HERE.parent / "272-e2-gt-rescore/actaint.json")["reviews"]
    old = {(r["case_id"], r["finding_id"]): r["primary"]
           for r in read(ROOT / "misc/writing/semantic-preclassification.json")["records"]}
    additions = {}
    for line in inputs["misc/dataset-workbench/GT_ADDITIONS.md"].read_text().splitlines():
        match = re.match(r"^\| [^|]* \| `([^`]+)` \| `([^`]+)` \| ([^|]+) \|", line)
        if match:
            case, finding, origin = match.groups()
            additions[case, finding] = origin.strip()
    aliases = defaultdict(list)
    for entry in entries:
        aliases[entry["root"]].append((entry["case"], entry["finding"]))
    assert len(additions) == 76 and set(additions) <= {(e["case"], e["finding"]) for e in entries}
    target = {k: v for k, v in parent["roots"].items() if v["decision"] == "过授"}
    review = read(HERE / "timing-review.json")
    assert [r["root"] for r in review] == list(target) and len(target) == 148
    overrides = plan["primary_assignments"]
    assert overrides.keys() <= target.keys()
    roots = {}
    for reviewed in review:
        root = reviewed["root"]
        items = aliases[root]
        historical = {old[pair] for pair in items if pair in old}
        assert len(historical) <= 1
        primary = overrides[root][0] if root in overrides else historical.pop()
        assert primary in plan["primary_definitions"]
        origin, = {additions.get(pair, "首次纳入") for pair in items}
        project, = {projects[case] for case, _ in items}
        assert reviewed["timing"] in TIMINGS
        assert reviewed["pending_evidence"] in {"pending", "before", "none"}
        src, _, anchor = reviewed["source"].partition("#")
        source_path = ROOT / src
        assert source_path.is_file() and reviewed["reason"].strip()
        if anchor.startswith("L"):
            assert 0 < int(anchor[1:]) <= len(source_path.read_bytes().splitlines())
        roots[root] = dict(label=target[root]["label"], project=project, primary=primary,
                           timing=reviewed["timing"], pending_evidence=reviewed["pending_evidence"],
                           origin=origin, hit_by=target[root]["hit_by"])

    arms = {}
    for name in TOOLS:
        hits = {root for root, r in roots.items() if name in r["hit_by"]}
        baseline = parent["arms"][name]
        fp = baseline["fp"]
        tp = len(hits)
        assert tp == baseline["recall_by_direction"]["过授"][0]
        previous_hits = baseline["tp"] + len(baseline["removed_hit_ids"])
        arms[name] = dict(tp=tp, fp=fp, fn=len(roots)-tp, removed_vs_173=previous_hits-tp,
                          precision=[tp, tp+fp] if tp+fp else None,
                          precision_original_denominator=[tp, previous_hits+fp] if previous_hits+fp else None,
                          recall=[tp, len(roots)])

    def counts(subset):
        return dict(n=len(subset), hits={name: sum(name in r["hit_by"] for r in subset) for name in TOOLS},
                    origins=dict(Counter(r["origin"] for r in subset)),
                    registry_project_names=len({r["project"] for r in subset}))

    breakdowns = {}
    for field in ("primary", "timing", "pending_evidence", "origin"):
        breakdowns[field] = {tag: counts([r for r in roots.values() if r[field] == tag])
                             for tag in sorted({r[field] for r in roots.values()})}
        assert sum(v["n"] for v in breakdowns[field].values()) == len(target)
    subsets = {
        "exclude_business_first_config": [r for r in roots.values() if r["timing"] != "first_config"],
        "exclude_all_initial_configuration": [r for r in roots.values() if r["timing"] not in TIMINGS[:2]],
        "independent_only": [r for r in roots.values() if r["timing"] == "independent"],
    }
    return dict(registry_version=registry["registry_version"], arms=arms, breakdowns=breakdowns,
                subsets={k: counts(v) for k, v in subsets.items()}, roots=roots)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    payload = json.dumps(compute(), ensure_ascii=False, indent=2) + "\n"
    results = HERE / "results.json"
    if args.write:
        results.write_text(payload)
    else:
        assert results.read_text() == payload
    print("148 个根因、五组工具配置、逐项时序复核与来源分层核对通过。")
