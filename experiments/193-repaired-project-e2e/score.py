"""Score the two registered initialization entries after all routed reviews finish."""
import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

def read(name):
    return json.loads((HERE / name).read_bytes())

def score():
    targets = read("../192-business-config-project-ast/manifest.json")["targets"]
    baseline = read("../183-business-config-corpus/baseline.json")
    cases = {t["contract"]:t["case_id"] for t in targets}
    gt = {"GymVaultsBank":"AC-INIT-BANK-01", "TokenERC20":"AC-INIT-TOKEN-ADMIN-01"}
    groups, routes = read("cohort.json"), read("routes.json")
    final = read("taint/evaluated.json")
    assert set(routes) == {k for k,r in groups.items() if r["group"] in ("unproven","gated")}
    assert set(final) == set(read("taint/requests.json")) == {
        k for k,route in routes.items() if route in ("direct_proved","concern","insufficient")}
    assert not final, "New review results require independent adjudication"
    rows = []
    for project in read("projects.json"):
        contract, keys = project["contract"], project["candidates"]
        root_id, = (r["id"] for r in baseline if any(
            i["case"] == cases[contract] and i["finding"] == gt[contract] for i in r["items"]))
        assert set(keys) == {k for k,r in groups.items() if r["instance"] == contract}
        entries = [{"entry":groups[k]["entry"], "line":groups[k]["entryLine"],
                    "route":routes.get(k, groups[k]["group"])} for k in keys]
        assert all(e["entry"] != "initialize" for e in entries)
        rows.append(dict(contract=contract, finding=gt[contract], registry_root=root_id,
                         target_entry="initialize", candidates=entries, missed_at="static_selection"))
    assert {r["contract"] for r in rows} == set(gt)
    return dict(registry_version=237, projects=rows, TP=0, Other_TP=0, FP=0, FN=len(rows),
                pending=0, recall=0, precision=None,
                decider=sum(r != "direct_proved" for r in routes.values()), taint=len(final))

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    result = score()
    path = HERE / "scores.json"
    if args.freeze and not path.exists():
        with path.open("x") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
            f.write("\n")
    assert result == read("scores.json")
    print({k:v for k,v in result.items() if k != "projects"})
