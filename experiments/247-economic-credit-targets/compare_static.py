"""Check the released E3 development cohort and the three selected production units offline."""
import gzip
import json

from run import HERE, EXP, ROOT, SELECTION, bind, digest, node, read

old = EXP / "215-entitlement-credit"
labels = read(old / "evaluation.json")
cohort = read(old / "cohort.json")
packets = json.loads(gzip.decompress((old / "inputs.json.gz").read_bytes()))
units = {u["path"]: u for u in read(old / "dev-sources.json")}
cache = {}


def candidates(unit, selector):
    key = unit["path"], str(selector)
    if key not in cache:
        bind(digest((ROOT / unit["path"]).read_bytes()) == unit["sha"], "unit identity")
        result, = node(selector, {"units": [unit], "contexts": False})
        bind(result["state"] == "typed", "typed unit required")
        cache[key] = result["candidates"]
    return cache[key]


prior = []
for root_id, row in [*labels["targets"].items(), *(("control", r) for r in labels["controls"])]:
    key = row["key"]
    u = units[cohort[key]["path"]]
    all_effects = candidates(u, HERE / "detector.cjs")
    entry, = [c for c in all_effects if c["host"] == row["host"] and c["signature"] == row["signature"]]
    baseline = packets[key]["effects"]
    bind(all(e in entry["effects"] for e in baseline), "lost original effect")
    prior.append(dict(root=root_id, host=row["host"], signature=row["signature"], original=len(baseline),
                      retained=sum(e in entry["effects"] for e in baseline), revised=len(entry["effects"])))

catalog = read(old / "census.json")
changes = []
for root_id in SELECTION:
    row = read(HERE / root_id / "entry.json")
    u, = [u for u in catalog if u["path"] == row["source"]]
    def names(selector):
        return {c["host"] + "." + c["signature"] for c in candidates(u, selector)}
    before, after = names(old / "detector.cjs"), names(HERE / "detector.cjs")
    changes.append(dict(root=root_id, before=len(before), after=len(after),
                        added=sorted(after-before), removed=sorted(before-after)))
print(json.dumps(dict(released_panel=prior, target_units=changes), ensure_ascii=False, indent=2))
