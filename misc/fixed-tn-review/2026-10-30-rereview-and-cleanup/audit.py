"""Check source preservation, neutral context coverage and exact cleanup boundaries."""
from pathlib import Path
import hashlib
import json
import re

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(folder):
    return {str(path.relative_to(ROOT)): {"sha256": sha(path), "bytes": path.stat().st_size} for path in sorted(folder.rglob("*")) if path.is_file()}


baseline = read(RUN / "baseline.json")
selected = baseline["selected_cases"]
before, after = baseline["datasets"], inventory(ROOT / "datasets")
added = sorted(after.keys() - before.keys())
removed = sorted(before.keys() - after.keys())
modified = sorted(path for path in before.keys() & after.keys() if before[path] != after[path])
prefixes = ["datasets/test_cases/" + cid for cid in selected]
old_controller = "datasets/test_cases/yaxis-m13/fixed/Controller.f745a360.local-allowedvaults-check.sol"
new_controller = "datasets/test_cases/yaxis-m13/fixed/Controller.sol"
assert set(added) == {prefix + "/description/assets/fixed/source-context.json" for prefix in prefixes if (ROOT / prefix / "description/assets/fixed/source-context.json").exists()} | {new_controller}
assert all(path == old_controller or any(path.startswith(prefix + "/description/assets/fixed/") for prefix in prefixes) for path in removed)
assert set(modified) == {"datasets/manifest.json"} | {prefix + suffix for prefix in prefixes for suffix in ["/description/assets/fixed-version.json", "/description/index.html"]}
for folder, original in baseline["frozen_runs"].items():
    assert inventory(ROOT / folder) == original, folder
assert before[old_controller] == after[new_controller]
new_asset_files = new_asset_bytes = 0
eligibility = []


def source_nodes(value):
    if isinstance(value, dict):
        if "sha256" in value and any(key in value for key in ["fixed_path", "dataset_path", "path"]):
            yield value
        for child in value.values():
            yield from source_nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from source_nodes(child)


for cid in selected:
    prefix = "datasets/test_cases/" + cid
    case = ROOT / prefix
    previous = read(RUN / "before" / prefix / "description/assets/fixed-version.json")
    current = read(case / "description/assets/fixed-version.json")
    old_files = {item["path"].replace("Controller.f745a360.local-allowedvaults-check.sol", "Controller.sol"): item["sha256"] for item in previous["files"]}
    new_files = {item["path"]: item["sha256"] for item in current["files"]}
    assert old_files == new_files
    assets = sorted(path for path in (case / "description/assets/fixed").rglob("*") if path.is_file())
    expected = [case / "description/assets/fixed/source-context.json"] if current["files"] else []
    assert assets == expected
    context_paths = set()
    if assets:
        index = read(assets[0])
        for node in source_nodes(index):
            path = node.get("fixed_path") or node.get("dataset_path") or node.get("path")
            if path.startswith("datasets/"):
                target = ROOT / path
            elif path.startswith("fixed/"):
                target = case / path
            elif path.startswith("../fixed/"):
                target = case / "description" / path
            else:
                continue
            assert target.resolve().is_relative_to((case / "fixed").resolve())
            assert sha(target) == node["sha256"], path
            context_paths.add(target.resolve())
        assert context_paths == {(case / "description" / item["path"]).resolve() for item in current["files"]}
        assert not re.search(r'misc/|"(?:evidence_files|review_artifact|search_log|tn_eligibility)"', assets[0].read_text())
        new_asset_files += 1
        new_asset_bytes += assets[0].stat().st_size
    serialized = json.dumps(current, ensure_ascii=False)
    assert "misc/" not in serialized
    assert len(current["search_log"]) == 1
    eligibility.append({"case_id": cid, **current["authorization_review"]})
    section = r"<!-- fixed-version:start -->[\s\S]*?<!-- fixed-version:end -->"
    assert re.sub(section, "", (RUN / "before" / prefix / "description/index.html").read_text()) == re.sub(section, "", (case / "description/index.html").read_text())
parent = read(RUN / "before/datasets/manifest.json")
current = read(ROOT / "datasets/manifest.json")
old_rows = {row["case_id"]: row for row in parent["cases"]}
for row in current["cases"]:
    previous = old_rows[row["case_id"]]
    if row["case_id"] not in selected:
        assert row == previous
        continue
    left, right = dict(previous), dict(row)
    for key in ["description_sha256", "detail_sha256", "fixed_source_files", "assets"]:
        left.pop(key, None)
        right.pop(key, None)
    assert left == right
    if row["case_id"] != "yaxis-m13":
        assert row["fixed_source_files"] == previous["fixed_source_files"]
for key in parent.keys() | current.keys():
    if key not in {"registry_version", "updated_at", "cases"}:
        assert parent.get(key) == current.get(key), key
assert current["registry_version"] == parent["registry_version"] + 1
assert sha(ROOT / f"misc/dataset-workbench/snapshots/manifest.v{parent['registry_version']}.json") == baseline["manifest_sha256"]
applied = read(RUN / "applied.json")
report = {"status": "passed", "registry_version": current["registry_version"], "all_fixed_source_bytes_preserved": True, "neutral_contexts": new_asset_files, "before_case_asset_files": applied["old_case_asset_files"], "after_case_asset_files": new_asset_files, "before_case_asset_bytes": applied["old_case_asset_bytes"], "after_case_asset_bytes": new_asset_bytes, "external_before_archive_exact": True, "six_previous_frozen_runs_unchanged": True, "preserved": ["all buggy sources", "all fixed source bytes", "manual classifications", "evaluation references", "all unselected cases", "HTML outside fixed section", "historical experiments and six frozen fixed-production runs"], "changes": {"added": added, "removed": removed, "modified": modified}}
(RUN / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
(RUN / "tn-eligibility.json").write_text(json.dumps({"schema_version": 1, "manifest_sha256": sha(ROOT / "datasets/manifest.json"), "registry_version": current["registry_version"], "assessment_scope": "完整登记 fixed 授权路径；正常初始化/可信管理员为已接受的审计前提，不宣称任意状态或任意配置都安全。", "cases": eligibility}, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({key: value for key, value in report.items() if key != "changes"}, ensure_ascii=False))
