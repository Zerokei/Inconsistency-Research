"""Verify the one-line patch and exact dataset/history preservation."""
from pathlib import Path
import difflib
import hashlib
import json
import re

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]
PREFIX = "datasets/test_cases/yaxis-m13"
OLD = "Controller.f745a360.sol"
NEW = "Controller.f745a360.local-allowedvaults-check.sol"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read(path):
    return json.loads(path.read_text())

def inventory(folder):
    return {str(p.relative_to(ROOT)): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(folder.rglob("*")) if p.is_file()}

baseline = read(RUN / "baseline.json")
before = baseline["datasets"]
after = inventory(ROOT / "datasets")
added = sorted(after.keys() - before.keys())
removed = sorted(before.keys() - after.keys())
modified = sorted(path for path in before.keys() & after.keys() if before[path] != after[path])
asset = PREFIX + "/description/assets/fixed/local-patch-20261030/"
assert set(added) == {PREFIX + "/fixed/" + NEW, asset + "upstream/" + OLD, asset + "local-version.json", asset + "source-context.json", asset + "setcap-allowedvaults.patch"}, added
assert removed == [PREFIX + "/fixed/" + OLD], removed
assert set(modified) == {"datasets/manifest.json", PREFIX + "/description/assets/fixed-version.json", PREFIX + "/description/index.html"}, modified
for folder, previous in baseline["frozen_runs"].items():
    assert inventory(ROOT / folder) == previous, folder
original = (RUN / "before" / PREFIX / "fixed" / OLD).read_bytes()
patched = (ROOT / PREFIX / "fixed" / NEW).read_bytes()
anchor = b"    {\n        _vaultDetails[_vault].caps[_strategy] = _cap;"
replacement = b'    {\n        require(manager.allowedVaults(_vault), "!_vault");\n        _vaultDetails[_vault].caps[_strategy] = _cap;'
assert original.count(anchor) == 1
assert patched == original.replace(anchor, replacement, 1)
assert (ROOT / asset / "upstream" / OLD).read_bytes() == original
parent = read(RUN / "before/datasets/manifest.json")
current = read(ROOT / "datasets/manifest.json")
old_rows = {row["case_id"]: row for row in parent["cases"]}
for row in current["cases"]:
    previous = old_rows[row["case_id"]]
    if row["case_id"] != "yaxis-m13":
        assert row == previous, row["case_id"]
        continue
    left, right = dict(previous), dict(row)
    for key in ["description_sha256", "detail_sha256", "fixed_source_files", "assets"]:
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
context = read(ROOT / asset / "source-context.json")
for item in context["source_files"]:
    path = ROOT / item["dataset_path"]
    assert path.exists() and sha(path) == item["sha256"], item["dataset_path"]
report = {"status": "passed", "source_delta": "one allowedVaults require before cap state write", "provenance": "locally_patched", "registry_version": current["registry_version"], "source_sha256": sha(ROOT / PREFIX / "fixed" / NEW), "changes": {"added": added, "modified": modified, "removed": removed}, "preserved": ["all buggy sources", "classification", "evaluation references", "all other cases", "all four frozen runs", "31 unchanged fixed context files", "HTML outside fixed section"], "compiler_or_evm_executed": False, "deployed": False}
(RUN / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"status": "passed", "source_change": "one added require", "registry_version": current["registry_version"], "frozen_runs_unchanged": 4}, ensure_ascii=False))
