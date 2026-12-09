"""Recount frozen decisions on the r407 dataset, or export its selected source records."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PARENT = HERE.parent / "279-paper-overgrant-evaluation"


def read(path):
    return json.loads(path.read_bytes())


def selected_cases(roots):
    return {alias.rsplit("/", 1)[0] for row in roots.values() for alias in row["findings"]}


def build_cohort(plan, registry, parent):
    case, root = plan["excluded_case"], plan["excluded_root"]
    records = {entry["case_id"]: entry for entry in registry["cases"]}
    included = parent["included"].copy()
    removed = included.pop(root)
    assert selected_cases({root: removed}) == {case} and records[case]["status"] == "excluded"
    historical = parent["historical_exclusions"].copy()
    assert case not in historical
    historical[case] = dict(root_id=root, reason=plan["reason"], detail="缺少漏洞版本的关键源码",
                            rationale=records[case]["ground_truth"]["reason"])
    excluded = parent["excluded_roots"]
    kept_cases, other_cases = selected_cases(included), selected_cases(excluded)
    assert set(historical) == {key for key, row in records.items() if row["status"] == "excluded"}
    assert kept_cases | other_cases == {key for key, row in records.items() if row["status"] == "classified"}
    counts = dict(included_roots=len(included), included_findings=sum(len(row["findings"]) for row in included.values()),
                  included_cases=len(kept_cases), mixed_cases=len(kept_cases & other_cases),
                  excluded_roots=len(excluded), registered_cases_entirely_outside=len(other_cases - kept_cases),
                  historically_excluded_cases=len(historical))
    return dict(registry_version=registry["registry_version"], registry_sha256=plan["registry_sha256"],
                definition=parent["definition"], counts=counts, included=included,
                excluded_roots=excluded, historical_exclusions=historical)


def main(args):
    plan = read(HERE / "manifest.json")
    for manifest in (plan, read(PARENT / "manifest.json")):
        for name, expected in manifest["inputs"].items():
            assert sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    parent = read(ROOT / plan["parent_cohort"])
    raw = (ROOT / plan["registry_snapshot"]).read_bytes()
    assert sha256(raw).hexdigest() == plan["registry_sha256"], plan["registry_snapshot"]
    registry = json.loads(raw)
    assert registry["registry_version"] == plan["registry_version"]
    cohort = build_cohort(plan, registry, parent)
    if args.sources:
        cases = selected_cases(cohort["included"])
        inputs = {r["case_id"]: r["source_files"] for r in registry["cases"] if r["case_id"] in cases}
        print(json.dumps(inputs, ensure_ascii=False, indent=2))
        return

    replay = runpy.run_path(str(PARENT / "rescore.py"))
    # The frozen ledgers include reports on subsequently archived inputs. Use the
    # original case identities to attribute those reports before applying today's scope.
    root = plan["excluded_root"]
    ledger_scope = dict(cohort, excluded_roots={**cohort["excluded_roots"], root: parent["included"][root]})
    scores = replay["evaluate"](ledger_scope, read(HERE.parent / "274-authorization-scope-rescore/results.json")["roots"],
                                read(replay["BEAN"] / "results.json"),
                                read(HERE.parent / "278-e1-bean-target-set/results.json"),
                                replay["read"](replay["BEAN"] / "registry.json.gz"))
    scores["cohort"] = plan["cohort"]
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
    mode.add_argument("--sources", action="store_true", help="导出纳入案例的源码登记")
    mode.add_argument("--write", action="store_true", help="生成本版本清单与成绩")
    main(parser.parse_args())
