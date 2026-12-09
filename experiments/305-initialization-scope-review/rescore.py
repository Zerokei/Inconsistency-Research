"""核验当前版清单和离线成绩，或导出所选案例的源码登记。"""
import argparse
from collections import Counter
from copy import deepcopy
import gzip
from hashlib import sha256
import json
from pathlib import Path
import runpy


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_bytes())


def findings(rows):
    return [f for row in rows.values() for f in row["findings"]]


def case_ids(aliases):
    return {f.rsplit("/", 1)[0] for f in aliases}


def build_cohort(plan, parent, registry):
    cohort = deepcopy(parent)
    cohort["cohort_revision"] = plan["cohort_revision"]
    cohort["definition"] += plan["selection"]
    for root, entry in plan["excluded_entries"].items():
        row = cohort["included"].pop(root)
        reason = f"{entry} 的抢先调用依赖业务实例对外开放首次初始化窗口。"
        if root == "60":
            reason = "seedMarket 确定市场的首个非零库存，抢先设置依赖项目开市前对外开放的配置窗口。"
        elif root == "131":
            reason = "PublicLock.initialize 的两种匹配路径均依赖同一业务实例或待登记模板的首次初始化机会，按 M-08 的完整根因移出。"
        assert root not in cohort["excluded_roots"]
        cohort["excluded_roots"][root] = dict(project=row["project"], findings=row["findings"],
                                             reason="outside_scope", detail="部署或开市时的首次初始化抢跑", rationale=reason)
    included = findings(cohort["included"])
    excluded = findings(cohort["excluded_roots"])
    aliases = included + excluded
    assert len(aliases) == len(set(aliases))
    assert set(aliases) == set(findings(parent["included"]) + findings(parent["excluded_roots"]))
    registered = {r["case_id"]: r["evaluation_reference"]["finding_count"]
                  for r in registry["cases"] if r["status"] == "classified"}
    assert Counter(f.rsplit("/", 1)[0] for f in aliases) == registered
    kept, outside = case_ids(included), case_ids(excluded)
    cohort["counts"].update(included_roots=len(cohort["included"]), included_findings=len(included),
                            included_cases=len(kept), mixed_cases=len(kept & outside),
                            excluded_roots=len(cohort["excluded_roots"]),
                            registered_cases_entirely_outside=len(outside - kept))
    return cohort


def project_scores(plan, parent, cohort, frozen):
    assert frozen["cohort"] == plan["parent_cohort"] and frozen["roots"].keys() == parent["included"].keys()
    previous_b1 = {k for k, row in frozen["roots"].items() if "init" in row["detector_targets"]}
    removed = set(plan["excluded_entries"])
    assert removed <= previous_b1 and previous_b1 - removed == set(plan["retained_b1_roots"])
    evidence = runpy.run_path(str(HERE.parent / "279-paper-overgrant-evaluation/rescore.py"))
    projects = {r["case_id"]: r["project"] for r in evidence["read"](ROOT / plan["fp_project_index"])["cases"]
                if r["status"] == "classified"}
    kept = case_ids(findings(cohort["included"]))
    before = case_ids(findings(parent["included"]))
    scores = deepcopy(frozen)
    bean = scores["bean_fp_review"]
    assert bean["case"] in kept
    for tool, result in scores["tools"].items():
        path = plan["fp_ledgers"].get(tool)
        groups = read(ROOT / path)["groups"] if path else []
        ids = {g["id"] for g in groups}
        assert len(ids) == len(groups) and bean["id"] not in ids
        assert len(ids) + (tool == bean["arm"]) == result["fp_all_inputs"]
        in_scope = evidence["fp_in_cohort"]
        old_out = {g["id"] for g in groups if not in_scope(tool, g, projects, before)}
        new_out = {g["id"] for g in groups if not in_scope(tool, g, projects, kept)}
        assert old_out == set(result["removed_fp_ids"]) and old_out <= new_out
        result["removed_fp_ids"] = sorted(new_out)
        result["fp"] = result["fp_all_inputs"] - len(new_out)
        hits = {k for k in removed if tool in frozen["roots"][k]["hit_by"]}
        result["removed_hit_ids"] = sorted(set(result["removed_hit_ids"]) | hits)
        if tool == "scanner":
            # A group counts once for Scanner and once for each detector that reported it.
            for detector, family in scores["detectors"].items():
                family_ids = {g["id"] for g in groups if any(m["detector"] == detector for m in g["members"])}
                assert len(family_ids - old_out) == family["fp"]
                family["fp"] = len(family_ids - new_out)
                hits = {k for k in removed if detector in frozen["roots"][k]["detector_hits"]}
                family["removed_hits"] = sorted(set(family["removed_hits"]) | hits)
    recount = runpy.run_path(str(HERE.parent / "298-overgrant-evaluation-r409/rescore.py"))["recount"]
    assert recount(frozen, parent, plan["parent_cohort"]) == frozen
    return recount(scores, cohort, plan["cohort"])


def main(args):
    plan = read(HERE / "manifest.json")
    for path, digest in plan["inputs"].items():
        assert sha256((ROOT / path).read_bytes()).hexdigest() == digest, path
    raw = gzip.decompress((ROOT / plan["registry_snapshot"]).read_bytes())
    assert sha256(raw).hexdigest() == plan["registry_sha256"]
    registry = json.loads(raw)
    parent = read(ROOT / plan["parent_cohort"])
    assert parent["registry_version"] == registry["registry_version"] == plan["registry_version"]
    assert parent["registry_sha256"] == plan["registry_sha256"]
    cohort = build_cohort(plan, parent, registry)
    if args.sources:
        cases = case_ids(findings(cohort["included"]))
        print(json.dumps({r["case_id"]: r["source_files"] for r in registry["cases"] if r["case_id"] in cases},
                         ensure_ascii=False, indent=2))
        return
    scores = project_scores(plan, parent, cohort, read(ROOT / plan["parent_results"]))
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
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="重建本版清单和成绩")
    mode.add_argument("--sources", action="store_true", help="导出纳入案例的源码记录")
    main(cli.parse_args())
