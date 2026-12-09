"""从冻结的 registry 和逐项裁决只读复算范围与既有覆盖。"""

import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read_json(path):
    return json.loads(path.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify():
    manifest = read_json(HERE / "manifest.json")
    for path, expected in manifest["sha256"].items():
        assert digest((ROOT / path).read_bytes()) == expected, path
    raw = gzip.decompress((HERE / "registry-235.json.gz").read_bytes())
    assert digest(raw) == manifest["registry_sha256"]
    registry = json.loads(raw)
    assert registry["registry_version"] == manifest["registry_version"]
    expected_keys = set()
    for case in registry["cases"]:
        if case["status"] != "classified":
            continue
        directory = Path(case["directory"])
        assert directory.parent == Path("datasets/test_cases")
        ref = str(directory / "description/assets/evaluation-reference.json")
        for item in case["source_files"] + [next(a for a in case["assets"] if a["path"] == ref)]:
            assert digest((ROOT / item["path"]).read_bytes()) == item["sha256"], item["path"]
        for finding in read_json(ROOT / ref)["findings"]:
            key = case["case_id"], finding["id"]
            assert key not in expected_keys, key
            expected_keys.add(key)

    old = read_json(ROOT / manifest["coverage_baseline"])["findings"]
    baseline = {(r["case_id"], r["finding_id"]): r for r in old}
    rescore = read_json(ROOT / manifest["coverage_update"])
    assert rescore["manifest_sha256"] == manifest["registry_sha256"]
    new_tp = {tuple(d["gt"].split("/")) for d in rescore["decisions"] if d["status"] in {"TP", "Other_TP"}}
    assert expected_keys - set(baseline) <= new_tp
    assert set(baseline) <= expected_keys
    result = read_json(HERE / "review.json")
    rows = result["findings"]
    assert len(rows) == len(expected_keys)
    assert {(r["case_id"], r["finding_id"]) for r in rows} == expected_keys
    mechanisms = {}
    tallies = Counter()
    line_counts = {}
    for row in rows:
        key = row["case_id"], row["finding_id"]
        old_row = baseline.get(key, {})
        mid = old_row.get("legacy_mechanism") or "/".join(key)
        covered = bool(old_row.get("credited_by")) or key in new_tp
        assert (mid, covered) == (row["mechanism_id"], row["already_covered"]), key
        verdict = row["verdict"]
        assert verdict in manifest["verdicts"] and row["reason"], key
        for ref in row["refs"]:
            path, line = ref.rsplit(":", 1)
            if path not in line_counts:
                line_counts[path] = len((ROOT / path).read_bytes().splitlines())
            assert 1 <= int(line) <= line_counts[path], ref
        assert verdict == "other" or row["refs"], key
        previous = mechanisms.setdefault(mid, (verdict, covered))
        assert previous == (verdict, covered), mid
        tallies[verdict] += 1
    summary = {
        "cases": len({key[0] for key in expected_keys}),
        "findings": len(rows),
        "already_covered_findings": sum(row["already_covered"] for row in rows),
        "mechanisms": len(mechanisms),
        "already_covered_mechanisms": sum(hit for _, hit in mechanisms.values()),
        "by_verdict": {},
    }
    for verdict in manifest["verdicts"]:
        matches = [hit for v, hit in mechanisms.values() if v == verdict]
        summary["by_verdict"][verdict] = {
            "findings": tallies[verdict],
            "mechanisms": len(matches),
            "already_covered_mechanisms": sum(matches),
        }
    assert summary == result["summary"]
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    verify()
