"""Audit the applied scope without re-running models or historical reviews."""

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


baseline = read(RUN / "baseline.json")
plan = read(RUN / "plan.json")
before = baseline["datasets"]
after = inventory(ROOT / "datasets")
added = sorted(after.keys() - before.keys())
removed = sorted(before.keys() - after.keys())
modified = sorted(p for p in before.keys() & after.keys() if before[p] != after[p])
expected_added = {x["path"] for x in plan["writes"] if x["new"]}
expected_modified = {"datasets/manifest.json"}
for case in plan["cases"]:
    prefix = "datasets/test_cases/" + case["case_id"]
    expected_modified |= {prefix + "/description/assets/fixed-version.json", prefix + "/description/index.html"}
assert set(added) == expected_added
assert not removed
assert set(modified) == expected_modified, modified
assert inventory(ROOT / "misc/fixed-review/2026-10-29") == baseline["frozen_review"]
parent = read(RUN / "before/datasets/manifest.json")
manifest = read(ROOT / "datasets/manifest.json")
old_rows = {x["case_id"]: x for x in parent["cases"]}
rows = {x["case_id"]: x for x in manifest["cases"]}
selected = {x["case_id"] for x in plan["cases"]}
for cid, row in rows.items():
    previous = old_rows[cid]
    if cid not in selected:
        assert previous == row
        continue
    left = dict(previous)
    right = dict(row)
    for key in ["description_sha256", "detail_sha256", "fixed_source_files"]:
        left.pop(key, None)
        right.pop(key, None)
    old_assets = {x["path"]: x for x in left.pop("assets")}
    new_assets = {x["path"]: x for x in right.pop("assets")}
    assert left == right, cid
    for path, record in old_assets.items():
        if path.endswith("/description/assets/fixed-version.json"):
            continue
        assert new_assets[path] == record
    assert row["fixed_source_files"][:len(previous["fixed_source_files"])] == previous["fixed_source_files"]
    prefix = row["directory"]
    original_html = (RUN / "before" / prefix / "description/index.html").read_text()
    current_html = (ROOT / prefix / "description/index.html").read_text()
    section = r"<!-- fixed-version:start -->[\s\S]*?<!-- fixed-version:end -->"
    assert re.sub(section, "", original_html) == re.sub(section, "", current_html)
    assert sha(RUN / "cases" / cid / "analysis.json") == next(x["analysis_sha256"] for x in plan["cases"] if x["case_id"] == cid)
for key in parent.keys() | manifest.keys():
    if key not in {"cases", "registry_version", "updated_at", "fixed_versions"}:
        assert parent.get(key) == manifest.get(key), key
assert manifest["registry_version"] == parent["registry_version"] + 1
assert manifest["fixed_versions"] == {**parent["fixed_versions"], "source_files": parent["fixed_versions"]["source_files"] + 207}
assert sum(bool(x.get("fixed_source_files")) for x in rows.values()) == 58
assert sum(len(x.get("fixed_source_files", [])) for x in rows.values()) == 305
for entry in plan["writes"]:
    assert sha(ROOT / entry["path"]) == entry["sha256"], entry["path"]
for path, record in before.items():
    if "/fixed/" in path:
        assert after[path] == record
assert sha(ROOT / f"misc/dataset-workbench/snapshots/manifest.v{parent['registry_version']}.json") == baseline["parent_manifest_sha256"]
audit = {
    "schema_version": 1,
    "date": "2026-10-30",
    "status": "applied_and_scope_validated",
    "baseline_sha256": sha(RUN / "baseline.json"),
    "plan_sha256": sha(RUN / "plan.json"),
    "manifest_sha256": sha(ROOT / "datasets/manifest.json"),
    "registry_version_before": parent["registry_version"],
    "registry_version_after": manifest["registry_version"],
    "cases": plan["cases"],
    "added_solidity_files_to_fixed": 207,
    "fixed_cases": 58,
    "fixed_source_files": 305,
    "dataset_changes": {"added": added, "modified": modified, "removed": removed},
    "checks": {
        "all_original_fixed_source_bytes_preserved": True,
        "buggy_sources_classification_and_evaluation_reference_unchanged": True,
        "non_fixed_manifest_fields_unchanged": True,
        "old_review_448_files_unchanged": True,
        "unbound_candidate_bank_excluded_from_fixed": True,
        "case_json_bytes_unchanged": True,
        "html_outside_fixed_section_unchanged": True,
        "all_planned_file_hashes_match": True,
        "pre_application_overlay_validation": "passed",
        "independent_agent_plan_review": "passed",
        "compiler_or_evm_executed": False,
        "deployed": False,
    },
}
(RUN / "applied.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"cases": len(plan["cases"]), "added_fixed_sources": 207, "fixed_source_files": 305, "unexpected_dataset_changes": 0, "frozen_review_unchanged": True}, ensure_ascii=False))
