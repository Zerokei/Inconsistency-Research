"""Withdraw the nine risk-bearing fixed versions requested by the user."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RUN = Path(__file__).resolve().parent
PARENT_SELECTION = ROOT / "misc/fixed-test-scope/2026-10-30-initial-review-admission/selection.json"
COHORT = json.loads(PARENT_SELECTION.read_text())
WITHDRAWN = COHORT["existing_risk_case_ids_not_admitted"]
RETAINED = [case["case_id"] for case in COHORT["cases"]]


def read(path):
    return json.loads(path.read_text())


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory():
    return {path.relative_to(ROOT).as_posix(): {"sha256": sha(path), "bytes": path.stat().st_size}
            for path in (ROOT / "datasets").rglob("*") if path.is_file()}


def prepare():
    assert not (RUN / "baseline.json").exists(), "Use a fresh withdrawal run"
    manifest = read(ROOT / "datasets/manifest.json")
    assert manifest["fixed_versions"]["by_status"]["verified"] == 55
    assert manifest["fixed_versions"]["source_files"] == 725
    rows = {row["case_id"]: row for row in manifest["cases"]}
    assert len(WITHDRAWN) == 9 and len(RETAINED) == 46 and not set(WITHDRAWN) & set(RETAINED)
    assert sum(len(rows[cid]["fixed_source_files"]) for cid in WITHDRAWN) == 14
    for case in COHORT["cases"]:
        row = rows[case["case_id"]]
        detail = read(ROOT / row["directory"] / "description/assets/fixed-version.json")
        assert detail["test_admission"]["included"] is True
        assert [(item["path"], item["sha256"]) for item in sorted(row["fixed_source_files"], key=lambda item: item["path"])] == [(item["path"], item["sha256"]) for item in case["source_files"]]
        assert all(sha(ROOT / item["path"]) == item["sha256"] for item in case["source_files"])
    files = inventory()
    for relative in ("datasets/manifest.json", "datasets/ac_categories.json", "datasets/README.md", "misc/dataset-workbench/README.md"):
        destination = RUN / "before" / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, destination)
    for cid in WITHDRAWN:
        case = ROOT / "datasets/test_cases" / cid
        for name in ("description", "fixed"):
            if (case / name).exists():
                shutil.copytree(case / name, RUN / "before/datasets/test_cases" / cid / name)
        review = ROOT / "misc/fixed-review/2026-10-29/reviews" / f"{cid}.json"
        destination = RUN / "prior-reviews" / review.name
        destination.parent.mkdir(exist_ok=True)
        shutil.copy2(review, destination)
    sys.path.insert(0, str(ROOT / "experiments/_shared"))
    from src.detection import curated
    registry = curated.load_registry()
    inputs = {case["case_id"]: hashlib.sha256(registry.build_input(case["case_id"]).encode()).hexdigest() for case in registry.cases}
    baseline = {"registry_version": manifest["registry_version"], "manifest_sha256": sha(ROOT / "datasets/manifest.json"), "dataset_files": files, "buggy_input_sha256": inputs}
    dump(RUN / "baseline.json", baseline)
    dump(RUN / "decision.json", {"decided_at": "2026-10-30", "decision_by": "user", "instruction": "那就把这几例的 fixed 版本也都删掉，只保留已经不存在漏洞的那些 fixed 项目。", "withdrawn_case_ids": WITHDRAWN, "retained_case_ids": RETAINED, "retained_test_standard": COHORT["test_standard"], "parent_selection": {"path": PARENT_SELECTION.relative_to(ROOT).as_posix(), "sha256": sha(PARENT_SELECTION)}})
    assert inventory() == files, "Dataset changed while preparing the parent snapshot"
    return baseline


def update():
    for cid in WITHDRAWN:
        case = ROOT / "datasets/test_cases" / cid
        assert case.parent == ROOT / "datasets/test_cases"
        path = case / "description/assets/fixed-version.json"
        detail = read(path)
        assert detail["status"] == "verified" and detail["files"]
        review = read(RUN / "prior-reviews" / f"{cid}.json")
        titles = [finding["title"] for finding in review["authorization_review"].get("findings", [])]
        detail["status"] = "candidate_unverified"
        detail["checked_at"] = "2026-10-30"
        detail["summary"] = "保留原 finding 的修复来源记录；因既有权限风险记录，按用户决定撤下活动 fixed 版本，不纳入 fixed TN 测试。"
        detail["files"] = []
        detail.pop("source_context", None)
        detail.pop("test_admission", None)
        detail["verification"] = {
            "method": "依据既有复核记录与用户决定撤下 fixed 版本，不新增漏洞审计结论。",
            "results": ["当前数据集不再保留本案 fixed 源码或 fixed 专用上下文。", "不纳入 fixed TN 测试，旧源码与审核记录保存在历史归档中。"],
            "limitations": titles,
        }
        if "authorization_review" in detail:
            detail["authorization_review"]["tn_eligibility"] = "not_available"
            detail["authorization_review"]["reason"] = "用户决定撤下该 fixed 版本，当前没有活动 fixed 源码。"
        dump(path, detail)
        for directory in (case / "fixed", case / "description/assets/fixed"):
            if directory.exists():
                assert not directory.is_symlink()
                shutil.rmtree(directory)
    path = ROOT / "datasets/README.md"
    text = path.read_text()
    old = "../misc/fixed-test-scope/2026-10-30-initial-review-admission/selection.json"
    assert old in text
    text = text.replace(old, "../misc/fixed-withdrawal/2026-10-30-nine-risk-cases/selection.json", 1)
    text = text.replace("已有具体权限风险的案例另行处理。", "已有权限风险记录的 fixed 版本已撤下，当前只保留这46案。", 1)
    path.write_text(text)
    path = ROOT / "misc/dataset-workbench/README.md"
    text = path.read_text()
    old = "../fixed-test-scope/2026-10-30-initial-review-admission/selection.json"
    assert old in text
    path.write_text(text.replace(old, "../fixed-withdrawal/2026-10-30-nine-risk-cases/selection.json", 1))


def command(name, *args):
    result = subprocess.run([sys.executable, "misc/dataset-workbench/workbench.py", *args], cwd=ROOT, text=True, capture_output=True)
    (RUN / f"{name}.log").write_text(result.stdout + result.stderr)
    if result.returncode:
        raise RuntimeError(f"{name} failed; see {name}.log")
    return {"command": "workbench.py " + " ".join(args), "exit_code": 0, "log": f"{name}.log"}


def audit(baseline):
    before = baseline["dataset_files"]
    current = inventory()
    added = sorted(current.keys() - before.keys())
    removed = sorted(before.keys() - current.keys())
    changed = sorted(path for path in before.keys() & current.keys() if before[path] != current[path])
    assert not added, added
    assert all(any(path.startswith(f"datasets/test_cases/{cid}/fixed/") or path.startswith(f"datasets/test_cases/{cid}/description/assets/fixed/") for cid in WITHDRAWN) for path in removed), removed
    assert len([path for path in removed if path.endswith(".sol")]) == 14
    allowed = {"datasets/manifest.json", "datasets/README.md"}
    for cid in WITHDRAWN:
        allowed.update({f"datasets/test_cases/{cid}/description/assets/fixed-version.json", f"datasets/test_cases/{cid}/description/index.html"})
    assert set(changed) <= allowed, set(changed) - allowed
    manifest = read(ROOT / "datasets/manifest.json")
    parent_manifest = read(RUN / "before/datasets/manifest.json")
    assert manifest["registry_version"] == baseline["registry_version"] + 1
    assert manifest["fixed_versions"]["by_status"] == {"candidate_unverified": 33, "not_found": 41, "verified": 46}
    assert manifest["fixed_versions"]["source_files"] == 711
    old_rows = {row["case_id"]: row for row in parent_manifest["cases"]}
    rows = {row["case_id"]: row for row in manifest["cases"]}
    assert rows.keys() == old_rows.keys()
    fields = {"assets", "description_sha256", "detail_sha256", "fixed_version_status", "fixed_source_files"}
    for cid, row in old_rows.items():
        if cid not in WITHDRAWN:
            assert row == rows[cid], cid
        else:
            assert {key: value for key, value in row.items() if key not in fields} == {key: value for key, value in rows[cid].items() if key not in fields}, cid
            assert not rows[cid]["fixed_source_files"]
            case = ROOT / "datasets/test_cases" / cid
            assert not (case / "fixed").exists() and not (case / "description/assets/fixed").exists()
    active = {cid for cid, row in rows.items() if row.get("fixed_source_files")}
    assert active == set(RETAINED)
    assert sum(len(row.get("fixed_source_files", [])) for row in rows.values()) == 711
    actual_sources = {path.relative_to(ROOT).as_posix() for path in (ROOT / "datasets/test_cases").glob("*/fixed/**/*.sol")}
    assert actual_sources == {item["path"] for cid in RETAINED for item in rows[cid]["fixed_source_files"]}
    sys.path.insert(0, str(ROOT / "experiments/_shared"))
    from src.detection import curated
    registry = curated.load_registry()
    inputs = {case["case_id"]: hashlib.sha256(registry.build_input(case["case_id"]).encode()).hexdigest() for case in registry.cases}
    assert inputs == baseline["buggy_input_sha256"]
    mirrors = 0
    for cid in WITHDRAWN + RETAINED:
        case = ROOT / "datasets/test_cases" / cid
        mirror = ROOT / "misc/dataset-workbench/dist/cases" / cid
        expected = {path.relative_to(case).as_posix(): sha(path) for path in case.rglob("*") if path.is_file()}
        actual = {path.relative_to(mirror).as_posix(): sha(path) for path in mirror.rglob("*") if path.is_file()}
        assert expected == actual, cid
        mirrors += len(actual)
    result = {"registry_version": manifest["registry_version"], "parent_registry_version": baseline["registry_version"], "manifest_sha256": sha(ROOT / "datasets/manifest.json"), "withdrawn_cases": 9, "withdrawn_source_files": 14, "retained_cases": 46, "retained_source_files": 711, "withdrawn_case_ids": WITHDRAWN, "retained_case_ids": RETAINED, "removed_files": removed, "changed_files": changed, "retained_case_files_and_registration_unchanged": True, "buggy_sources_classification_and_ground_truth_unchanged": True, "all_120_buggy_inputs_unchanged": True, "preview_mirror_files_verified": mirrors}
    dump(RUN / "audit.json", result)
    return result


def freeze_selection(result):
    selection = json.loads(json.dumps(COHORT))
    selection["selection_id"] = "fixed-tn-20261030-retained-46"
    selection["parent_selection"] = {"path": PARENT_SELECTION.relative_to(ROOT).as_posix(), "sha256": sha(PARENT_SELECTION)}
    selection["withdrawn_case_ids"] = WITHDRAWN
    selection.pop("existing_risk_case_ids_not_admitted", None)
    selection["dataset_manifest"] = {"path": "datasets/manifest.json", "registry_version": result["registry_version"], "sha256": result["manifest_sha256"], "frozen_path": "after/datasets/manifest.json"}
    for case in selection["cases"]:
        assert case["case_id"] in RETAINED
        entries = case["source_files"] + [case["fixed_detail"]]
        if case["neutral_context"]:
            entries.append(case["neutral_context"])
        for entry in entries:
            source = ROOT / entry["path"]
            assert sha(source) == entry["sha256"], source
            relative = "retained/" + entry["path"]
            destination = RUN / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            entry["frozen_path"] = relative
            assert sha(destination) == entry["sha256"]
    for relative in ("datasets/manifest.json", "datasets/README.md", "misc/dataset-workbench/README.md"):
        destination = RUN / "after" / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, destination)
    for cid in WITHDRAWN:
        for relative in ("description/assets/fixed-version.json", "description/index.html"):
            destination = RUN / "after/datasets/test_cases" / cid / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / "datasets/test_cases" / cid / relative, destination)
    dump(RUN / "selection.json", selection)


def apply():
    assert not (RUN / "applied.json").exists(), "Already applied"
    baseline = prepare()
    try:
        update()
        args = ["sync-fixed", "--refresh-context"]
        for cid in WITHDRAWN:
            args.extend(["--case", cid])
        checks = [command("sync-fixed", *args), command("validate", "validate"), command("build", "build")]
        result = audit(baseline)
        freeze_selection(result)
        dump(RUN / "applied.json", {"registry_version": result["registry_version"], "parent_registry_version": baseline["registry_version"], "manifest_sha256": result["manifest_sha256"], "checks": checks})
        print(json.dumps({key: result[key] for key in ("registry_version", "withdrawn_cases", "withdrawn_source_files", "retained_cases", "retained_source_files", "all_120_buggy_inputs_unchanged")}, ensure_ascii=False))
    except BaseException:
        for cid in WITHDRAWN:
            case = ROOT / "datasets/test_cases" / cid
            for name in ("description", "fixed"):
                backup = RUN / "before/datasets/test_cases" / cid / name
                current = case / name
                if current.exists():
                    shutil.rmtree(current)
                if backup.exists():
                    shutil.copytree(backup, current)
        for relative in ("datasets/manifest.json", "datasets/README.md", "misc/dataset-workbench/README.md"):
            shutil.copy2(RUN / "before" / relative, ROOT / relative)
        assert inventory() == baseline["dataset_files"], "Rollback did not restore the parent"
        raise


if __name__ == "__main__":
    if sys.argv[1:] == ["--apply"]:
        apply()
    elif sys.argv[1:] == ["--audit"]:
        print(json.dumps({"audit": "passed", "registry_version": audit(read(RUN / "baseline.json"))["registry_version"]}))
    else:
        raise SystemExit("Use --apply once or --audit after application")
