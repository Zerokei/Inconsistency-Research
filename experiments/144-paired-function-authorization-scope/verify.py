"""Read-only integrity and scope checks for the paired-function review."""

import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read_json(path):
    return json.loads(path.read_text())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify():
    manifest = read_json(HERE / "manifest.json")
    for path, sha in manifest["inputs_sha256"].items():
        assert digest((ROOT / path).read_bytes()) == sha, path
    frozen = gzip.decompress((ROOT / manifest["registry_snapshot"]).read_bytes())
    assert digest(frozen) == manifest["registry_sha256"]
    registry = json.loads(frozen)
    assert registry["registry_version"] == manifest["registry_version"]
    included = {case["case_id"]: case for case in registry["cases"] if case["status"] == "classified"}
    sources = {}
    for case in included.values():
        for item in case["source_files"]:
            path = item["path"]
            data = (ROOT / path).read_bytes()
            assert digest(data) == item["sha256"], path
            sources[path] = len(data.splitlines())

    coverage = read_json(ROOT / manifest["coverage"])
    pool = read_json(ROOT / manifest["development_pool"])
    identities = {row["mechanism_id"]: row for row in coverage["mechanisms"]}
    covered = set(identities) - set(coverage["uncovered_mechanism_ids"])
    remaining = {row["mechanism_id"] for row in pool["remaining"]}
    assert set(included) == {f.split("/")[0] for row in identities.values() for f in row["findings"]}
    reviews = {}
    for name in manifest["batches"]:
        for row in read_json(HERE / name):
            key = row["id"]
            assert key in identities and key not in reviews, key
            assert row["target"] and row["rule"] and row["anchors"], key
            case_ids = {f.split("/")[0] for f in identities[key]["findings"]}
            for anchor in row["anchors"]:
                path, line = anchor.rsplit(":", 1)
                assert path in sources and 1 <= int(line) <= sources[path], anchor
                if path.split("/")[2] not in case_ids:
                    assert path in manifest["supplement_only"].get(str(key), []), (key, anchor)
            reviews[key] = row
    assert set(reviews) == set(identities)
    for decision in read_json(HERE / "adjudications.json"):
        key = decision["id"]
        assert reviews[key]["verdict"] == decision["initial"], key
        reviews[key] = {**reviews[key], "verdict": decision["final"]}
    counts = Counter(row["verdict"] for row in reviews.values())
    assert set(counts) <= {"direct", "conditional", "none"}
    for row in reviews.values():
        if row["verdict"] in {"direct", "conditional"}:
            extra = manifest["supplement_only"].get(str(row["id"]), [])
            primary = {a for a in row["anchors"] if a.rsplit(":", 1)[0] not in extra}
            assert row["reference"] and len(primary) >= 2, row["id"]
    summary = {}
    for label in ("direct", "conditional", "none"):
        keys = {key for key, row in reviews.items() if row["verdict"] == label}
        summary[label] = {
            "all": len(keys), "covered": len(keys & covered),
            "uncovered": len(keys - covered), "development_pool": len(keys & remaining),
        }
    assert summary == manifest["summary"], summary
    assert sum(len(x["findings"]) for x in identities.values()) == manifest["findings"]
    assert len(included) == manifest["case_count"] and len(reviews) == manifest["mechanisms"]
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    verify()
