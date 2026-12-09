"""Apply the reviewed fixed-context supplement and audit its bounded changes."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RUN = Path(__file__).resolve().parent
BASELINE = json.loads((RUN / "baseline.json").read_text())
CASE_IDS = BASELINE["case_ids"]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def inventory():
    return {path.relative_to(ROOT).as_posix(): {"sha256": sha(path), "bytes": path.stat().st_size}
            for path in (ROOT / "datasets").rglob("*") if path.is_file()}


def execute(name, *args):
    command = [sys.executable, "misc/dataset-workbench/workbench.py", *args]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    (RUN / f"{name}.log").write_text(result.stdout + result.stderr)
    if result.returncode:
        raise RuntimeError(f"{name} failed; see {name}.log")
    return {"command": "uv run --offline --no-sync python " + " ".join(command[1:]), "exit_code": result.returncode, "log": f"{name}.log"}


def audit():
    current = inventory()
    baseline = BASELINE["dataset_files"]
    added = sorted(current.keys() - baseline.keys())
    removed = sorted(baseline.keys() - current.keys())
    changed = sorted(path for path in baseline.keys() & current.keys() if baseline[path] != current[path])
    assert not removed, removed
    allowed_changes = {"datasets/manifest.json"}
    for cid in CASE_IDS:
        allowed_changes.update({f"datasets/test_cases/{cid}/description/index.html", f"datasets/test_cases/{cid}/description/assets/fixed-version.json"})
    assert set(changed) <= allowed_changes, set(changed) - allowed_changes
    allowed_additions = {f"datasets/test_cases/{cid}/description/assets/fixed/source-context.json" for cid in CASE_IDS}
    for path in added:
        assert path in allowed_additions or any(path.startswith(f"datasets/test_cases/{cid}/fixed/") and path.endswith(".sol") for cid in CASE_IDS), path
    before_manifest = read(RUN / "before/datasets/manifest.json")
    after_manifest = read(ROOT / "datasets/manifest.json")
    assert after_manifest["registry_version"] == before_manifest["registry_version"] + 1
    assert after_manifest["fixed_versions"]["by_status"] == before_manifest["fixed_versions"]["by_status"]
    assert after_manifest["fixed_versions"]["fixed_are_clean_negatives"] is False
    before_rows = {row["case_id"]: row for row in before_manifest["cases"]}
    after_rows = {row["case_id"]: row for row in after_manifest["cases"]}
    assert before_rows.keys() == after_rows.keys()
    allowed_fields = {"assets", "description_sha256", "detail_sha256", "fixed_source_files"}
    for cid, row in before_rows.items():
        if cid not in CASE_IDS:
            assert row == after_rows[cid], cid
        else:
            assert {key: value for key, value in row.items() if key not in allowed_fields} == {key: value for key, value in after_rows[cid].items() if key not in allowed_fields}, cid
    source_additions = len([path for path in added if path.endswith(".sol")])
    assert after_manifest["fixed_versions"]["source_files"] == before_manifest["fixed_versions"]["source_files"] + source_additions
    prepared = read(RUN / "prepared-checks.json")
    assert source_additions == prepared["added_source_files"]
    for cid in CASE_IDS:
        source = RUN / "prepared/datasets/test_cases" / cid
        target = ROOT / "datasets/test_cases" / cid
        for path in source.rglob("*"):
            if path.is_file():
                assert sha(path) == sha(target / path.relative_to(source)), path
    for cid in ("yaxis-m13", "behodler-m13", "decent-m2"):
        case = ROOT / "datasets/test_cases" / cid
        if case.exists():
            assert not list((case / "fixed").rglob("*.sol")), cid
    result = {"parent_registry_version": before_manifest["registry_version"], "registry_version": after_manifest["registry_version"], "manifest_sha256": sha(ROOT / "datasets/manifest.json"), "added_source_files": source_additions, "added_context_files": len(added) - source_additions, "added_files": added, "changed_files": changed, "removed_files": removed, "original_fixed_bytes_preserved": True, "all_buggy_sources_unchanged": True, "classification_and_ground_truth_unchanged": True, "other_cases_unchanged": True, "withdrawn_fixed_sources_remain_absent": True, "compiled_or_evm_executed": False, "cases": prepared["cases"], "fixed_versions": after_manifest["fixed_versions"]}
    dump(RUN / "delivery-audit.json", result)
    return result


def apply():
    assert not (RUN / "applied.json").exists(), "Already applied"
    assert inventory() == BASELINE["dataset_files"], "Dataset changed since the recorded baseline"
    changed_targets = []
    new_targets = []
    try:
        for cid in CASE_IDS:
            source = RUN / "prepared/datasets/test_cases" / cid
            target = ROOT / "datasets/test_cases" / cid
            files = [path for path in (source / "fixed").rglob("*") if path.is_file()]
            files += [source / "description/assets/fixed-version.json", source / "description/assets/fixed/source-context.json"]
            for path in files:
                destination = target / path.relative_to(source)
                if destination.exists():
                    if sha(path) == sha(destination):
                        continue
                    assert path.name == "fixed-version.json", destination
                    changed_targets.append(destination)
                else:
                    new_targets.append(destination)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, destination)
        args = ["sync-fixed", "--refresh-context"]
        for cid in CASE_IDS:
            args.extend(["--case", cid])
        checks = [execute("sync-fixed", *args), execute("validate", "validate"), execute("build", "build")]
        result = audit()
        dump(RUN / "applied.json", {"parent_registry_version": BASELINE["registry_version"], "registry_version": result["registry_version"], "manifest_sha256": result["manifest_sha256"], "checks": checks})
        print(json.dumps({key: result[key] for key in ("registry_version", "added_source_files", "added_context_files", "original_fixed_bytes_preserved", "classification_and_ground_truth_unchanged")}, ensure_ascii=False))
    except BaseException:
        for path in new_targets:
            if path.exists():
                path.unlink()
        for path in changed_targets + [ROOT / "datasets/manifest.json"] + [ROOT / "datasets/test_cases" / cid / "description/index.html" for cid in CASE_IDS]:
            backup = RUN / "before" / path.relative_to(ROOT)
            if backup.exists():
                shutil.copy2(backup, path)
        assert inventory() == BASELINE["dataset_files"], "Rollback did not restore the baseline"
        raise


if __name__ == "__main__":
    if sys.argv[1:] == ["--apply"]:
        apply()
    elif sys.argv[1:] == ["--audit"]:
        result = audit()
        print(json.dumps({"registry_version": result["registry_version"], "audit": "passed"}, ensure_ascii=False))
    else:
        raise SystemExit("Use --apply once, or --audit after application")
