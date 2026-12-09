"""Read-only checks of saved source identities, denominators and review coverage."""
from collections import Counter
from cohort import HERE, ROOT, REG, digest, read

manifest=read(HERE/"manifest.json")
assert digest(REG)==manifest["registry_sha256"]
for name,expected in manifest["inputs"].items():
    assert digest(ROOT/name)==expected
for unit in manifest["units"]:
    assert unit["status"]=="ok" and digest(ROOT/unit["path"])==unit["sha"]
for name,n in (("counts.json",8),("counts-fields.json",10)):
    result=read(HERE/name)
    for section in ("total","excluding_initlike"):
        for k,v in result["all"][section].items():
            assert result["focus"][section][k]+result["other"][section][k]==v
    for g in ("all","focus","other"):
        for k,v in result[g]["total"].items():
            assert sum(p[k] for p in result[g]["by_project"].values())==v
    gt=result["focal_gt"]
    assert len(gt)==14 and all(row["entries_observed"] for row in gt.values())
    assert sum(row["chosen"] for row in gt.values())==n
result=read(HERE/"counts.json")
census=result["review_census"]
assert len(census)==result["all"]["excluding_initlike"]["nomod"]
assert sorted(Counter(r["judgment"] for r in census).values())==[3,12,23]
assert sum(result["other_modifiers_on_noninit_chosen"].values())==148
print("Input hashes, cohort totals, 14 known mechanisms and 38 reviewed entries verified.")
