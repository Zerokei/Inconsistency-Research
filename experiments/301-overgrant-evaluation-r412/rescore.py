"""Rebuild or verify the r412 evaluation from frozen root decisions and FP ledgers."""
import argparse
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


def verify_fp_scope(plan, scores, before, after):
    evidence = runpy.run_path(str(HERE.parent / "279-paper-overgrant-evaluation/rescore.py"))
    registry = evidence["read"](ROOT / plan["fp_project_index"])
    projects = {r["case_id"]: r["project"] for r in registry["cases"] if r["status"] == "classified"}
    bean = scores["bean_fp_review"]
    assert bean["case"] in before & after
    for tool, result in scores["tools"].items():
        path = plan["fp_ledgers"].get(tool)
        groups = read(ROOT / path)["groups"] if path else []
        ids = {g["id"] for g in groups}
        if tool == bean["arm"]:
            assert bean["id"] not in ids
            ids.add(bean["id"])
        assert len(ids) == result["fp_all_inputs"]
        for cases in (before, after):
            outside = {g["id"] for g in groups if not evidence["fp_in_cohort"](tool, g, projects, cases)}
            # All FP groups counted in r409 still have an in-scope report after this exclusion.
            assert outside == set(result["removed_fp_ids"]) and len(ids - outside) == result["fp"], tool


def main(args):
    plan = read(HERE / "manifest.json")
    for path, digest in plan["inputs"].items():
        assert sha256((ROOT / path).read_bytes()).hexdigest() == digest, path
    raw = gzip.decompress((ROOT / plan["registry_snapshot"]).read_bytes())
    assert sha256(raw).hexdigest() == plan["registry_sha256"]
    registry = json.loads(raw)
    assert registry["registry_version"] == plan["registry_version"]

    parent = read(ROOT / plan["parent_cohort"])
    root = plan["excluded_root"]
    assert parent["included"][root]["findings"] == [plan["excluded_finding"]]
    prior = runpy.run_path(str(HERE.parent / "296-overgrant-evaluation-r407/rescore.py"))
    cohort = prior["build_cohort"](plan, registry, parent)
    cases_before = prior["selected_cases"](parent["included"])
    cases_after = prior["selected_cases"](cohort["included"])
    assert cases_after == cases_before - {plan["excluded_case"]}
    if args.sources:
        sources = {r["case_id"]: r["source_files"] for r in registry["cases"] if r["case_id"] in cases_after}
        print(json.dumps(sources, ensure_ascii=False, indent=2))
        return

    parent_scores = read(ROOT / plan["parent_results"])
    assert parent_scores["cohort"] == plan["parent_cohort"]
    assert parent_scores["roots"].keys() == parent["included"].keys()
    verify_fp_scope(plan, parent_scores, cases_before, cases_after)
    recount = runpy.run_path(str(HERE.parent / "298-overgrant-evaluation-r409/rescore.py"))["recount"]
    assert recount(parent_scores, parent, plan["parent_cohort"]) == parent_scores
    scores = deepcopy(parent_scores)
    removed = scores["roots"][root]
    for tool in removed["hit_by"]:
        scores["tools"][tool]["removed_hit_ids"] = sorted([*scores["tools"][tool]["removed_hit_ids"], root])
    for detector in removed["detector_hits"]:
        scores["detectors"][detector]["removed_hits"] = sorted([*scores["detectors"][detector]["removed_hits"], root])
    scores = recount(scores, cohort, plan["cohort"])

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
