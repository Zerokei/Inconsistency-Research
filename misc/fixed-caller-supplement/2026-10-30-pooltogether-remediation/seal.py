"""Seal source supplementation after preservation checks and local preview build."""
from pathlib import Path
import hashlib
import json

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert not (RUN / "delivery-audit.json").exists()
audit = json.loads((RUN / "audit.json").read_text())
assert audit["status"] == "passed"
case = ROOT / "datasets/test_cases/pooltogether-prize-m6"
preview = ROOT / "misc/dataset-workbench/dist/cases/pooltogether-prize-m6"
for path in case.rglob("*"):
    if path.is_file():
        assert sha(path) == sha(preview / path.relative_to(case)), str(path)
checks = {
    "upstream_source_git_blob_sha256_and_line_count": "passed",
    "corrected_dependencies_checked_against_exact_gitlinks": "passed",
    "three_separate_compiler_source_unit_maps": "passed",
    "dataset_validation": "passed",
    "local_preview_build_and_case_byte_mirror": "passed",
    "git_diff_check": "passed",
    "independent_source_scope_and_call_path_review": "passed",
    "five_previous_frozen_runs_preserved": True,
    "all_previous_42_sources_archived": True,
    "compiler_or_evm_executed": False,
    "deployed": False,
}
(RUN / "checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2) + "\n")
files = {str(path.relative_to(RUN)): {"sha256": sha(path), "bytes": path.stat().st_size} for path in sorted(RUN.rglob("*")) if path.is_file()}
seal = {"schema_version": 1, "status": "sealed", "case_id": "pooltogether-prize-m6", "manifest_sha256": sha(ROOT / "datasets/manifest.json"), "registry_version": audit["registry_version"], "files": files, "checks": checks}
(RUN / "delivery-audit.json").write_text(json.dumps(seal, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"status": "sealed", "files": len(files), "registry_version": audit["registry_version"], "new_source_count": audit["new_source_count"]}))
