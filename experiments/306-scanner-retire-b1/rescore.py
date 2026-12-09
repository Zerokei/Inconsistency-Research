"""Project frozen research and project-scan decisions onto the active detector selection."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import runpy


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads((ROOT / path).read_bytes())


def paper_scores(plan, cohort, active):
    scores = read(plan["parent_results"])
    assert scores["cohort"] == plan["cohort"] and scores["roots"].keys() == cohort["included"].keys()
    assert scores["detectors"].keys() - active == {"init"} and active <= scores["detectors"].keys()
    scanner = scores["tools"]["scanner"]
    all_removed_hits = {root for family in scores["detectors"].values() for root in family["removed_hits"]}
    assert all_removed_hits == set(scanner["removed_hit_ids"])
    del scores["detectors"]["init"]
    for row in scores["roots"].values():
        assert ("scanner" in row["hit_by"]) == bool(row["detector_hits"])
        row["detector_targets"] = [k for k in row["detector_targets"] if k in active]
        row["detector_hits"].pop("init", None)
        if not row["detector_hits"] and "scanner" in row["hit_by"]:
            row["hit_by"].remove("scanner")

    groups = read(plan["fp_ledger"])["groups"]
    assert len(groups) == scanner["fp_all_inputs"]
    retained = {g["id"] for g in groups if any(m["detector"] in active for m in g["members"])}
    outside = retained & set(scanner["removed_fp_ids"])
    scanner.update(fp_all_inputs=len(retained), removed_fp_ids=sorted(outside), fp=len(retained - outside))
    scanner["removed_hit_ids"] = sorted({root for family in scores["detectors"].values() for root in family["removed_hits"]})
    recount = runpy.run_path(str(HERE.parent / "298-overgrant-evaluation-r409/rescore.py"))["recount"]
    return recount(scores, cohort, plan["cohort"])


def project_scores(plan, cohort, detector_ids):
    frozen = read(plan["project_results"])
    inputs = read(plan["project_scope"])
    selections = cohort["included"]
    cases = {"test_cases/" + f.rsplit("/", 1)[0] for r in selections.values() for f in r["findings"]}
    projects = {key for key, p in inputs.items() if cases.intersection(p["cases"])}
    assert cases <= {c for key in projects for c in inputs[key]["cases"]}
    assert set(selections) <= set(frozen["statistics"]["paper"]["matched"] + frozen["statistics"]["paper"]["unresolved_ids"] +
                                  frozen["statistics"]["paper"]["missed"])

    def select(locations):
        return [loc for loc in locations if loc[0] in projects and loc[2] in detector_ids]

    hits = {k: locs for k in selections if (locs := select(frozen["hits"].get(k, [])))}
    excluded_hits = {k: locs for k in cohort["excluded_roots"] if (locs := select(frozen["hits"].get(k, [])))}
    claims = {}
    for kind, groups in frozen["claim_groups"]["paper"].items():
        claims[kind] = {key: kept for key, locs in groups.items() if (kept := select(locs))}
    assert not frozen["unjudged"]["paper"]
    tp, fp = len(hits), len(claims["fp_groups"])
    return dict(source=plan["project_results"], cohort=plan["cohort"], projects=sorted(projects),
                roots=len(selections), tp=tp, fp=fp, pending=len(claims["pending"]),
                without_confirmed_hit=sorted(selections.keys() - hits.keys()),
                recall=[tp, len(selections)], adjudicated_precision=[tp, tp + fp],
                hits=hits, outside_cohort_hits=excluded_hits, claim_groups=claims)


def main(write):
    plan = read(HERE / "manifest.json")
    for path, expected in plan["inputs"].items():
        assert sha256((ROOT / path).read_bytes()).hexdigest() == expected, path
    catalog, cohort = read(plan["catalog"]), read(plan["cohort"])
    raw = gzip.decompress((ROOT / plan["registry_snapshot"]).read_bytes())
    assert sha256(raw).hexdigest() == plan["registry_sha256"] == cohort["registry_sha256"]
    assert json.loads(raw)["registry_version"] == plan["registry_version"] == cohort["registry_version"]
    assert len(catalog) == len({r["id"] for r in catalog}) == len({r["key"] for r in catalog}) == 11
    scores = paper_scores(plan, cohort, {r["key"] for r in catalog})
    project = project_scores(plan, cohort, {r["id"] for r in catalog})
    for name, data in (("results.json", scores), ("project-results.json", project)):
        path = HERE / name
        content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        if write:
            path.write_text(content, encoding="utf-8")
        else:
            assert path.read_text(encoding="utf-8") == content, name
    for row in (scores["tools"]["scanner"], project):
        print("TP", row["tp"], "FP", row["fp"], "Recall", row["recall"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true", help="重建本实验的两个结果文件")
    main(cli.parse_args().write)
