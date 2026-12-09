"""按固定清单重算逐根因成绩；默认只读核验。"""
import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_bytes())


def fraction(numerator, denominator):
    return [numerator, denominator] if denominator else None


def recount(previous, cohort, path):
    scores = deepcopy(previous)
    rows = {root: previous["roots"][root] for root in cohort["included"]}
    scores.update(roots=rows, count=len(rows), registry_version=cohort["registry_version"], cohort=path)
    for key, tool in scores["tools"].items():
        tp = sum(key in row["hit_by"] for row in rows.values())
        all_fp = tool["fp_all_inputs"]
        tool.update(tp=tp, fn=len(rows) - tp, precision=fraction(tp, tp + tool["fp"]),
                    recall=fraction(tp, len(rows)), precision_all_inputs=fraction(tp, tp + all_fp),
                    precision_all_reports=fraction(tp, tp + len(tool["removed_hit_ids"]) + all_fp))
    for key, detector in scores["detectors"].items():
        targets = sum(key in row["detector_targets"] for row in rows.values())
        hits = Counter(row["detector_hits"].get(key) for row in rows.values())
        tp = hits["target"] + hits["discovery"]
        detector.update(targets=targets, target_tp=hits["target"], discovery_tp=hits["discovery"],
                        other_tp=hits["other"], tp=tp, fn=targets - hits["target"],
                        precision=fraction(tp, tp + detector["fp"]), recall=fraction(hits["target"], targets))
    return scores


def main(args):
    plan = read(HERE / "manifest.json")
    for name, digest in plan["inputs"].items():
        assert sha256((ROOT / name).read_bytes()).hexdigest() == digest, name
    parent = read(ROOT / plan["parent_cohort"])
    frozen = read(ROOT / plan["parent_results"])
    assert recount(frozen, parent, plan["parent_cohort"]) == frozen
    cohort = deepcopy(parent)
    removed = cohort["included"].pop(plan["removed_root"])
    assert removed["findings"] == [plan["removed_finding"]]
    assert cohort["included"][plan["retained_root"]]["findings"] == [plan["retained_finding"]]
    registry = read(ROOT / plan["registry_snapshot"])
    registry_sha = plan["inputs"][plan["registry_snapshot"]]
    assert registry["registry_version"] == plan["registry_version"]
    cohort.update(registry_version=registry["registry_version"], registry_sha256=registry_sha)
    findings = [f for row in cohort["included"].values() for f in row["findings"]]
    cases = {f.rsplit("/", 1)[0] for f in findings}
    original_cases = {f.rsplit("/", 1)[0] for row in parent["included"].values() for f in row["findings"]}
    assert cases == original_cases  # 误报按纳入案例计分，两个 PoolTogether 案例仍在范围内。
    cohort["counts"].update(included_findings=len(findings), included_roots=len(cohort["included"]))
    registered = {r["case_id"]: r for r in registry["cases"]}
    by_case = Counter(f.rsplit("/", 1)[0] for f in findings)
    for row in cohort["excluded_roots"].values():
        by_case.update(f.rsplit("/", 1)[0] for f in row["findings"])
    assert by_case == {k: r["evaluation_reference"]["finding_count"] for k, r in registered.items()
                       if r["status"] == "classified"}
    if args.sources:
        print(json.dumps({k: r["source_files"] for k, r in registered.items() if k in cases}, ensure_ascii=False, indent=2))
        return
    scores = recount(frozen, cohort, plan["cohort"])
    for path, data in ((ROOT / plan["cohort"], cohort), (HERE / "results.json", scores)):
        content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        if args.write:
            path.write_text(content, encoding="utf-8")
        else:
            assert path.read_text(encoding="utf-8") == content, path
    print(cohort["counts"])
    for tool in scores["tools"].values():
        print(tool["title"], tool["tp"], tool["fp"], tool["fn"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="生成本版清单和成绩")
    mode.add_argument("--sources", action="store_true", help="导出纳入案例的源码记录")
    main(parser.parse_args())
