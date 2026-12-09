"""Check exact current-data changes and preservation of all frozen evidence."""

from pathlib import Path
import hashlib
import json
import re

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def inventory(base):
    return {str(p.relative_to(ROOT)): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(base.rglob("*")) if p.is_file()}


if __name__ == "__main__":
    baseline = read(RUN / "baseline.json")
    plan = read(RUN / "applied-plan.json")
    parent = read(RUN / "before/datasets/manifest.json")
    manifest = read(ROOT / "datasets/manifest.json")
    before = baseline["datasets"]
    after = inventory(ROOT / "datasets")
    added = sorted(after.keys() - before.keys())
    removed = sorted(before.keys() - after.keys())
    modified = sorted(p for p in before.keys() & after.keys() if before[p] != after[p])
    selected = {entry["case_id"] for entry in plan["attachments"]}
    expected_modified = {"datasets/manifest.json"}
    for cid in selected:
        expected_modified.update({f"datasets/test_cases/{cid}/description/assets/fixed-version.json", f"datasets/test_cases/{cid}/description/index.html"})
    assert set(modified) == expected_modified, modified
    assert not removed
    assert set(added) == {entry["destination"] for entry in plan["additions"]}
    for path, previous in before.items():
        if "/fixed/" in path:
            assert after[path] == previous, path
    for folder, previous in baseline["frozen_runs"].items():
        assert inventory(ROOT / folder) == previous, folder
    previous_rows = {row["case_id"]: row for row in parent["cases"]}
    for row in manifest["cases"]:
        cid = row["case_id"]
        previous = previous_rows[cid]
        if cid not in selected:
            assert row == previous, cid
            continue
        left, right = dict(previous), dict(row)
        for key in ["description_sha256", "detail_sha256", "fixed_source_files"]:
            left.pop(key, None)
            right.pop(key, None)
        old_assets = {item["path"]: item for item in left.pop("assets")}
        new_assets = {item["path"]: item for item in right.pop("assets")}
        assert left == right, cid
        for path, record in old_assets.items():
            if path.endswith("/description/assets/fixed-version.json"):
                continue
            assert new_assets[path] == record, path
        assert row["fixed_source_files"][:len(previous["fixed_source_files"])] == previous["fixed_source_files"]
        rel = Path(row["directory"]) / "description/index.html"
        section = r"<!-- fixed-version:start -->[\s\S]*?<!-- fixed-version:end -->"
        assert re.sub(section, "", (RUN / "before" / rel).read_text()) == re.sub(section, "", (ROOT / rel).read_text()), cid
    for key in parent.keys() | manifest.keys():
        if key not in {"cases", "registry_version", "updated_at", "fixed_versions"}:
            assert parent.get(key) == manifest.get(key), key
    assert manifest["registry_version"] == parent["registry_version"] + 1
    expected_new_sources = sum("/fixed/" in item["destination"] and item["destination"].endswith(".sol") for item in plan["additions"])
    assert manifest["fixed_versions"] == {**parent["fixed_versions"], "source_files": parent["fixed_versions"]["source_files"] + expected_new_sources}
    assert sha(ROOT / f"misc/dataset-workbench/snapshots/manifest.v{parent['registry_version']}.json") == baseline["manifest_sha256"]
    for item in plan["attachments"]:
        assert sha(ROOT / item["path"]) == item["after_sha256"]
    for item in plan["additions"]:
        assert sha(ROOT / item["destination"]) == item["sha256"]
    report = {
        "status": "scope_and_preservation_checks_passed",
        "manifest_before": parent["registry_version"],
        "manifest_after": manifest["registry_version"],
        "manifest_sha256": sha(ROOT / "datasets/manifest.json"),
        "updated_cases": sorted(selected),
        "added_fixed_sources": expected_new_sources,
        "changes": {"added": added, "modified": modified, "removed": removed},
        "preserved": ["all three previous frozen runs", "all existing fixed source bytes", "all buggy source files and source records", "manual classification", "evaluation references", "case.json bytes", "HTML outside fixed section"],
        "transactions_broadcast": 0,
        "deployed": False,
    }
    (RUN / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({key: report[key] for key in ["status", "manifest_after", "added_fixed_sources"]}, ensure_ascii=False))
