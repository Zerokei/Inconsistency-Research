"""Check the frozen cohort and tabulate cumulative evidence levels."""
import gzip
import json
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def load(path):
    return json.loads(path.read_text())


def verify():
    spec = load(HERE / "manifest.json")
    old = ROOT / spec["upstream_manifest"]
    assert sha256(old.read_bytes()).hexdigest() == spec["upstream_sha256"]
    upstream = load(old)
    for path, sha in upstream["inputs_sha256"].items():
        assert sha256((ROOT / path).read_bytes()).hexdigest() == sha, path
    registry = gzip.decompress((ROOT / spec["registry_snapshot"]).read_bytes())
    assert sha256(registry).hexdigest() == spec["registry_sha256_uncompressed"]
    sources = json.loads(registry)
    assert spec["registry_version"] == upstream["registry_version"] == sources["registry_version"]

    decisions = {r["id"]: r for f in upstream["batches"] for r in load(old.parent / f)}
    for row in load(old.parent / "adjudications.json"):
        assert decisions[row["id"]]["verdict"] == row["initial"]
        decisions[row["id"]]["verdict"] = row["final"]
    levels = {int(k): v for k, v in spec["highest_level"].items()}
    cohort = set(levels)
    assert cohort == {i for i, row in decisions.items() if row["verdict"] == "direct"}
    coverage = load(ROOT / upstream["coverage"])
    uncovered = cohort.intersection(coverage["uncovered_mechanism_ids"])
    covered = cohort - uncovered
    assert (len(covered), len(uncovered)) == (12, 10)
    owner = set(spec["owner_sensitivity_group"])
    assert len(owner) == 6 and owner <= covered and {levels[i] for i in owner} == {4}
    registered = {s["path"]: s["sha256"] for c in sources["cases"] for s in c["source_files"]}
    for i in cohort:
        for loc in decisions[i]["anchors"]:
            path, line = loc.rsplit(":", 1)
            source = (ROOT / path).read_bytes()
            assert sha256(source).hexdigest() == registered[path] and 0 < int(line) <= len(source.splitlines())
    assert set(levels.values()) == {0, 1, 2, 3, 4}
    columns = [covered, uncovered, cohort, (cohort - owner) | {min(owner)}]
    print("level  covered  uncovered  all  owner-as-one")
    for threshold in range(1, 5):
        print(threshold, *(f"{sum(levels[i] >= threshold for i in group)}/{len(group)}" for group in columns))


if __name__ == "__main__":
    verify()
