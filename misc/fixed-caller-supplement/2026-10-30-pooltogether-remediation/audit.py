"""Verify exact upstream bytes and bound all dataset changes to the requested case."""
from pathlib import Path
import hashlib
import json
import posixpath
import re

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]
PREFIX = "datasets/test_cases/pooltogether-prize-m6"
CASE = ROOT / PREFIX
ASSET = CASE / "description/assets/fixed/remediation-20261030"


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(folder):
    return {str(path.relative_to(ROOT)): {"sha256": sha(path), "bytes": path.stat().st_size} for path in sorted(folder.rglob("*")) if path.is_file()}


baseline = read(RUN / "baseline.json")
before, after = baseline["datasets"], inventory(ROOT / "datasets")
added = sorted(after.keys() - before.keys())
removed = sorted(before.keys() - after.keys())
modified = sorted(path for path in before.keys() & after.keys() if before[path] != after[path])
new_asset = PREFIX + "/description/assets/fixed/remediation-20261030/"
assert all(path.startswith(new_asset) or path.startswith(PREFIX + "/fixed/") for path in added), added
assert all(path.startswith(PREFIX + "/fixed/") for path in removed), removed
assert all(path in {"datasets/manifest.json", PREFIX + "/description/assets/fixed-version.json", PREFIX + "/description/index.html"} or path.startswith(PREFIX + "/fixed/") for path in modified), modified
for folder, original in baseline["frozen_runs"].items():
    assert inventory(ROOT / folder) == original, folder
old_fixed = read(RUN / "before" / PREFIX / "description/assets/fixed-version.json")
assert (ASSET / "pr31-archive/fixed-version.json").read_bytes() == (RUN / "before" / PREFIX / "description/assets/fixed-version.json").read_bytes()
for item in old_fixed["files"]:
    archived = ASSET / "pr31-archive/source-files" / Path(item["path"]).relative_to("../fixed")
    assert sha(archived) == item["sha256"]
fixed = read(CASE / "description/assets/fixed-version.json")
plan = read(RUN / "prepared/copy-plan.json")
assert len(plan) == len(fixed["files"])
for item in fixed["files"]:
    path = CASE / "description" / item["path"]
    data = path.read_bytes()
    assert sha(path) == item["sha256"]
    assert len(data.decode().splitlines()) == item["line_count"]
    assert hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() == item["git_blob_sha"]
    assert data == (RUN / plan[str(Path(item["path"]).relative_to("../fixed"))]).read_bytes()
assert not any(item["repository"] == "OpenZeppelin/openzeppelin-contracts" and item["commit"].startswith("7ec712") for item in fixed["files"])
context = read(ASSET / "source-context.json")
assert len(context["source_files"]) == len(fixed["files"])
import_counts = {}
for compiler_root in context["compiler_roots"]:
    units = compiler_root["source_units"]
    assert len({item["source_unit_path"] for item in units}) == len(units)
    unit_map = {item["source_unit_path"]: item for item in units}
    imports_checked = 0
    for item in units:
        assert sha(ROOT / item["dataset_path"]) == item["sha256"]
        text = (ROOT / item["dataset_path"]).read_text()
        text = re.sub(r"/\*[\s\S]*?\*/|//[^\n]*", "", text)
        for target in re.findall(r'\bimport\s+(?:[^;]*?\bfrom\s*)?["\']([^"\']+)["\']\s*;', text):
            target = posixpath.normpath(posixpath.join(posixpath.dirname(item["source_unit_path"]), target)) if target.startswith(".") else target
            matches = []
            mappings = compiler_root.get("upstream_remappings", compiler_root.get("remappings", [])) + compiler_root.get("nested_remappings", [])
            for order, mapping in enumerate(mappings):
                left, right = mapping.split("=", 1)
                context_prefix = ""
                if ":" in left:
                    context_prefix, left = left.split(":", 1)
                    if not item["source_unit_path"].startswith(context_prefix):
                        continue
                if target.startswith(left):
                    matches.append((len(left), len(context_prefix), order, posixpath.normpath(right + target[len(left):])))
            resolved_target = max(matches)[3] if matches else target
            assert resolved_target in unit_map, (compiler_root["name"], item["source_unit_path"], target, resolved_target)
            imports_checked += 1
    import_counts[compiler_root["name"]] = imports_checked
resolved = read(RUN / "vault-claimer/resolved-compiler-roots.json")
assert all(not root["unresolved_imports"] for root in resolved["compiler_roots"])
parent = read(RUN / "before/datasets/manifest.json")
current = read(ROOT / "datasets/manifest.json")
old_rows = {row["case_id"]: row for row in parent["cases"]}
for row in current["cases"]:
    previous = old_rows[row["case_id"]]
    if row["case_id"] != "pooltogether-prize-m6":
        assert row == previous, row["case_id"]
        continue
    left, right = dict(previous), dict(row)
    for name in ["description_sha256", "detail_sha256", "fixed_source_files", "assets"]:
        left.pop(name, None)
        right.pop(name, None)
    assert left == right
for name in parent.keys() | current.keys():
    if name not in {"registry_version", "updated_at", "cases", "fixed_versions"}:
        assert parent.get(name) == current.get(name), name
old_counts, new_counts = dict(parent["fixed_versions"]), dict(current["fixed_versions"])
assert old_counts.pop("source_files") - len(old_fixed["files"]) + len(fixed["files"]) == new_counts.pop("source_files")
assert old_counts == new_counts
assert current["registry_version"] == parent["registry_version"] + 1
assert sha(ROOT / f"misc/dataset-workbench/snapshots/manifest.v{parent['registry_version']}.json") == baseline["manifest_sha256"]
section = r"<!-- fixed-version:start -->[\s\S]*?<!-- fixed-version:end -->"
assert re.sub(section, "", (RUN / "before" / PREFIX / "description/index.html").read_text()) == re.sub(section, "", (CASE / "description/index.html").read_text())
report = {
    "status": "passed", "registry_version": current["registry_version"],
    "old_source_count": len(old_fixed["files"]), "new_source_count": len(fixed["files"]),
    "local_solidity_edits": False, "all_source_git_blob_sha256_line_counts_match": True,
    "independently_resolved_imports_by_root": import_counts,
    "compiler_or_evm_executed": False, "deployed": False,
    "previous_frozen_runs_unchanged": len(baseline["frozen_runs"]),
    "preserved": ["all buggy sources", "manual classification", "evaluation references", "all other cases", "all five previous frozen runs", "HTML outside fixed section", "complete prior 42-source bundle"],
    "changes": {"added": added, "removed": removed, "modified": modified},
}
(RUN / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({name: value for name, value in report.items() if name != "changes"}, ensure_ascii=False))
