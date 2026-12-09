"""Verify archived source evidence and the level-three retrospective census."""
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_bytes())


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


@lru_cache(maxsize=None)
def source_info(name):
    raw = (ROOT / name).read_bytes()
    return digest(raw), len(raw.splitlines())


def verify():
    spec = read(HERE / "manifest.json")
    for name, sha in spec["sha256"].items():
        assert digest((ROOT / name).read_bytes()) == sha, name
    raw = gzip.decompress((ROOT / spec["registry_snapshot"]).read_bytes())
    assert digest(raw) == spec["registry_sha256_uncompressed"]
    reg = json.loads(raw)
    assert reg["registry_version"] == 236
    old = json.loads(gzip.decompress((ROOT / spec["previous_snapshot"]).read_bytes()))
    cases = {c["case_id"]: c for c in reg["cases"] if c["status"] == "classified"}
    old_cases = {c["case_id"]: c for c in old["cases"] if c["status"] == "classified"}
    assert len(cases) == 117 and cases.keys() == old_cases.keys()
    sources, findings = {}, set()
    for case, c in cases.items():
        assert c["source_files"] == old_cases[case]["source_files"]
        for item in c["source_files"]:
            assert source_info(item["path"])[0] == item["sha256"], item["path"]
        sources.update({item["path"]: item["sha256"] for item in c["source_files"] + c["assets"]})
        ref = c["directory"] + "/description/assets/evaluation-reference.json"
        assert source_info(ref)[0] == sources[ref]
        findings.update(case + "/" + f["id"] for f in read(ROOT / ref)["findings"])

    coverage = read(ROOT / spec["coverage"])
    mapping = {r["mechanism_id"]: r["findings"] for r in coverage["mechanisms"]}
    new_id = read(ROOT / spec["coverage_update"])["ground_truth_id"]
    assert new_id not in mapping
    mapping[new_id] = [new_id]
    assert {f for refs in mapping.values() for f in refs} == findings
    assert len(findings) == sum(map(len, mapping.values())) == 186
    old_levels = read(ROOT / spec["previous_levels"])["highest_level"]
    old_pass = {int(k) for k, v in old_levels.items() if v >= 3}
    missing = set(coverage["uncovered_mechanism_ids"])
    assert len(mapping) == 166 and len(missing) == 61

    rows = [r for name in spec["reviews"] for r in read(HERE / name)]
    assert len(rows) == len(mapping) and {r["id"] for r in rows} == set(mapping)
    for r in rows:
        assert r["reason"] and r["anchors"] and r["a"]
        assert r["verdict"] in {"pass", "near", "no", "not_established"}
        if r["verdict"] == "pass":
            assert r["b"] and r["predicate"]
        for loc in r["anchors"]:
            name, line = loc.rsplit(":", 1)
            sha, count = source_info(name)
            assert sha == sources[name] and 0 < int(line) <= count, loc
    passed = {r["id"] for r in rows if r["verdict"] == "pass"}
    assert old_pass <= passed
    assert passed - old_pass == {2, 7, 22, 53, 129}
    assert passed & missing == {7, 89, 97, 129, 171}
    correction = read(HERE / "scope-correction.json")
    assert digest((HERE / "manifest.json").read_bytes()) == correction["original_manifest_sha256"]
    assert correction["registry_version"] == spec["registry_version"]
    for change in correction["corrections"]:
        key = change["id"]
        assert change["original_verdict"] == "pass" and key in passed
        assert change["highest_level"] == old_levels[str(key)] < 3
        for loc in change["anchors"]:
            path, line = loc.rsplit(":", 1)
            sha, count = source_info(path)
            assert sha == sources[path] and 0 < int(line) <= count, loc
        passed.remove(key)
    assert len(passed) == 16 and passed & missing == {7, 89, 97, 171}
    lookups = read(HERE / "lookups.json")
    assert len(lookups) == len(mapping) and {r["id"] for r in lookups} == set(mapping)
    assert all(r["queries"] for r in lookups)
    if "--recheck-lookups" in sys.argv:
        from navigation import suggestions
        assert suggestions() == lookups
    print(f"{len(cases)} cases, {len(findings)} findings, {len(rows)} mechanisms; "
          f"{len(passed)} level 3+, {len(passed & missing)} previously uncovered")
    print("New references passing the threshold:", sorted(passed - old_pass))
    print("Previously uncovered mechanisms passing:", sorted(passed & missing))


if __name__ == "__main__":
    verify()
