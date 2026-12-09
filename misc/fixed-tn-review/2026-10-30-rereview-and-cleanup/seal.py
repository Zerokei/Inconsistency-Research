"""Freeze the independent review and cleanup after final checks."""
from pathlib import Path
import hashlib
import json
import shutil

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert not (RUN / "delivery-audit.json").exists()
audit = json.loads((RUN / "audit.json").read_text())
assert audit["status"] == "passed"
baseline = json.loads((RUN / "baseline.json").read_text())
post_review = json.loads((RUN / "post-cleanup-review.json").read_text())
assert post_review["status"] == "passed" and not post_review["errors"]
manifest = json.loads((ROOT / "datasets/manifest.json").read_text())
packet = {"schema_version": 1, "registry_version": manifest["registry_version"], "manifest_sha256": sha(ROOT / "datasets/manifest.json"), "cases": []}
snapshot = RUN / "after/datasets/manifest.json"
snapshot.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(ROOT / "datasets/manifest.json", snapshot)
for cid in baseline["selected_cases"]:
    case = ROOT / "datasets/test_cases" / cid
    preview = ROOT / "misc/dataset-workbench/dist/cases" / cid
    expected = {str(path.relative_to(case)): sha(path) for path in case.rglob("*") if path.is_file()}
    actual = {str(path.relative_to(preview)): sha(path) for path in preview.rglob("*") if path.is_file()}
    assert actual == expected, cid
    fixed_path = case / "description/assets/fixed-version.json"
    fixed = json.loads(fixed_path.read_text())
    saved = RUN / "after" / fixed_path.relative_to(ROOT)
    saved.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(fixed_path, saved)
    context = case / "description/assets/fixed/source-context.json"
    if context.exists():
        saved_context = RUN / "after" / context.relative_to(ROOT)
        saved_context.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(context, saved_context)
    if fixed["authorization_review"]["tn_eligibility"] == "eligible_with_assumptions":
        row = next(row for row in manifest["cases"] if row["case_id"] == cid)
        packet["cases"].append({"case_id": cid, "assumptions": fixed["authorization_review"]["assumptions"], "fixed_source_files": row["fixed_source_files"], "neutral_context": {"path": str(context.relative_to(ROOT)), "sha256": sha(context)}})
assert len(packet["cases"]) == 6
(RUN / "tn-candidates.json").write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n")
for relative in ["fixed_versions.py", "workbench.py", "README.md", "tests/test_workbench.py"]:
    destination = RUN / "tooling" / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "misc/dataset-workbench" / relative, destination)
checks = {"independent_source_reviews": 7, "fixed_source_bytes_preserved": True, "neutral_source_context_coverage": "passed", "workbench_refresh_context_boundary_tests": "passed", "full_repository_pytest": "passed", "dataset_validation": "passed", "preview_byte_mirror_and_old_assets_absent": "passed", "git_diff_check": "passed", "six_frozen_fixed_runs_unchanged": True, "compiler_or_evm_executed_for_fixed_sources": False, "model_or_detector_called": False, "deployed": False}
(RUN / "checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2) + "\n")
files = {str(path.relative_to(RUN)): {"sha256": sha(path), "bytes": path.stat().st_size} for path in sorted(RUN.rglob("*")) if path.is_file()}
seal = {"schema_version": 1, "status": "sealed", "registry_version": audit["registry_version"], "manifest_sha256": sha(ROOT / "datasets/manifest.json"), "checks": checks, "files": files}
(RUN / "delivery-audit.json").write_text(json.dumps(seal, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"status": "sealed", "files": len(files), "registry_version": audit["registry_version"]}))
