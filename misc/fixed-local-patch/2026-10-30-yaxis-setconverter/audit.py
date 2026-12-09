"""Verify the exact one-line source change and preservation of dataset history."""
from pathlib import Path
import hashlib
import json
import re

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]
PREFIX = "datasets/test_cases/yaxis-m13"


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(folder):
    return {str(path.relative_to(ROOT)): {"sha256": sha(path), "bytes": path.stat().st_size} for path in sorted(folder.rglob("*")) if path.is_file()}


baseline = read(RUN / "baseline.json")
before, after = baseline["datasets"], inventory(ROOT / "datasets")
assert before.keys() == after.keys()
modified = sorted(path for path in before if before[path] != after[path])
assert set(modified) == {"datasets/manifest.json", PREFIX + "/fixed/Controller.sol", PREFIX + "/description/assets/fixed-version.json", PREFIX + "/description/assets/fixed/source-context.json", PREFIX + "/description/index.html"}
for folder, previous in baseline["frozen_runs"].items():
    assert inventory(ROOT / folder) == previous, folder
old_source = (RUN / "before" / PREFIX / "fixed/Controller.sol").read_bytes()
new_source = (ROOT / PREFIX / "fixed/Controller.sol").read_bytes()
anchor = b'    {\n        require(manager.allowedConverters(_converter), "!allowedConverters");\n        _vaultDetails[_vault].converter = _converter;'
replacement = b'    {\n        require(manager.allowedVaults(_vault), "!_vault");\n        require(manager.allowedConverters(_converter), "!allowedConverters");\n        _vaultDetails[_vault].converter = _converter;'
assert old_source.count(anchor) == 1
assert new_source == old_source.replace(anchor, replacement, 1)
fixed = read(ROOT / PREFIX / "description/assets/fixed-version.json")
assert fixed["authorization_review"]["tn_eligibility"] == "inconclusive"
assert fixed["local_derivation"]["source_sha256"] == hashlib.sha256(new_source).hexdigest()
assert fixed["local_derivation"]["patch_sha256"] == sha(RUN / "combined-vault-allowlist.patch")
for item in fixed["files"]:
    path = ROOT / PREFIX / "description" / item["path"]
    assert sha(path) == item["sha256"]
    assert len(path.read_text().splitlines()) == item["line_count"]
old_context = (RUN / "before" / PREFIX / "description/assets/fixed/source-context.json").read_text()
new_context = (ROOT / PREFIX / "description/assets/fixed/source-context.json").read_text()
assert new_context == old_context.replace(hashlib.sha256(old_source).hexdigest(), hashlib.sha256(new_source).hexdigest())
parent = read(RUN / "before/datasets/manifest.json")
current = read(ROOT / "datasets/manifest.json")
old_rows = {row["case_id"]: row for row in parent["cases"]}
for row in current["cases"]:
    previous = old_rows[row["case_id"]]
    if row["case_id"] != "yaxis-m13":
        assert row == previous, row["case_id"]
        continue
    left, right = dict(previous), dict(row)
    for key in ["description_sha256", "detail_sha256", "assets", "fixed_source_files"]:
        left.pop(key, None)
        right.pop(key, None)
    assert left == right
    assert row["fixed_source_files"][1:] == previous["fixed_source_files"][1:]
for key in parent.keys() | current.keys():
    if key not in {"registry_version", "updated_at", "cases"}:
        assert parent.get(key) == current.get(key), key
assert current["registry_version"] == parent["registry_version"] + 1
assert sha(ROOT / f"misc/dataset-workbench/snapshots/manifest.v{parent['registry_version']}.json") == baseline["manifest_sha256"]
section = r"<!-- fixed-version:start -->[\s\S]*?<!-- fixed-version:end -->"
assert re.sub(section, "", (RUN / "before" / PREFIX / "description/index.html").read_text()) == re.sub(section, "", (ROOT / PREFIX / "description/index.html").read_text())
case = ROOT / PREFIX
preview = ROOT / "misc/dataset-workbench/dist/cases/yaxis-m13"
assert {str(path.relative_to(case)): sha(path) for path in case.rglob("*") if path.is_file()} == {str(path.relative_to(preview)): sha(path) for path in preview.rglob("*") if path.is_file()}
report = {"status": "passed", "registry_version": current["registry_version"], "source_sha256": hashlib.sha256(new_source).hexdigest(), "one_added_require": True, "onlyStrategist_and_allowedConverters_preserved": True, "all_31_other_fixed_sources_unchanged": True, "eight_frozen_runs_unchanged": True, "buggy_classification_and_GT_unchanged": True, "HTML_outside_fixed_section_unchanged": True, "preview_byte_mirror": True, "compiler_or_evm_executed": False, "modified": modified}
(RUN / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(report, ensure_ascii=False))
