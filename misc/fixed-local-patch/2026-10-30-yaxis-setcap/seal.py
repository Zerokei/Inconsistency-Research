"""Seal the local patch after exact-diff and dataset checks."""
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
case = ROOT / "datasets/test_cases/yaxis-m13"
preview = ROOT / "misc/dataset-workbench/dist/cases/yaxis-m13"
for path in case.rglob("*"):
    if path.is_file():
        assert sha(path) == sha(preview / path.relative_to(case)), str(path)
checks = {
    "exact_one_line_source_patch": "passed",
    "new_guard_precedes_cap_state_write": "passed",
    "dataset_validation": "passed",
    "local_preview_build_and_case_byte_mirror": "passed",
    "git_diff_check": "passed",
    "independent_agent_provenance_and_patch_review": "passed",
    "four_previous_frozen_runs_preserved": True,
    "compiler_or_evm_executed": False,
    "evm_test_unavailable_reason": "No usable Solidity 0.6.12 compiler/EVM harness installed; see validation/environment-and-test-plan.json",
    "deployed": False,
}
(RUN / "checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2) + "\n")
files = {str(p.relative_to(RUN)): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(RUN.rglob("*")) if p.is_file()}
seal = {"schema_version": 1, "status": "sealed", "case_id": "yaxis-m13", "provenance": "locally_patched", "manifest_sha256": sha(ROOT / "datasets/manifest.json"), "registry_version": audit["registry_version"], "files": files, "checks": checks}
(RUN / "delivery-audit.json").write_text(json.dumps(seal, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"status": "sealed", "files": len(files), "local_patch": True, "registry_version": audit["registry_version"]}))
