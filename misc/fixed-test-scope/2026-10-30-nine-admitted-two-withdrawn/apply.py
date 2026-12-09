"""Apply the user's fixed-test admission and two fixed-version withdrawals."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RUN = Path(__file__).resolve().parent
DECISION = json.loads((RUN / "decision.json").read_text())
BASELINE = json.loads((RUN / "baseline.json").read_text())
ADMITTED = DECISION["admitted_case_ids"]
WITHDRAWN = DECISION["withdrawn_case_ids"]
SELECTED = ADMITTED + WITHDRAWN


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


def command(name, *args):
    result = subprocess.run([sys.executable, "misc/dataset-workbench/workbench.py", *args], cwd=ROOT, capture_output=True, text=True)
    (RUN / f"{name}.log").write_text(result.stdout + result.stderr)
    if result.returncode:
        raise RuntimeError(f"{name} failed; see {name}.log")
    return {"command": "workbench.py " + " ".join(args), "exit_code": result.returncode, "log": f"{name}.log"}


def update_details():
    for cid in ADMITTED:
        detail_path = ROOT / "datasets/test_cases" / cid / "description/assets/fixed-version.json"
        detail = read(detail_path)
        assert detail["status"] == "verified" and detail["files"]
        assert detail["authorization_review"]["tn_eligibility"] == "eligible_with_assumptions"
        assert detail["authorization_review"]["assumptions"]
        detail["test_admission"] = {"included": True, "expected_label": "TN", "decision_by": "user", "decided_at": DECISION["decided_at"]}
        dump(detail_path, detail)
    issues = {
        "dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report": "签名域缺少 chainId/verifyingContract 绑定，跨部署签名重放的授权范围未获确认。",
        "pooltogether-draw-h2": "同版本 PrizePool 的 drawManager 为零时允许任意调用者首次设置，缺少可信初始化的部署证据。",
    }
    for cid in WITHDRAWN:
        case = ROOT / "datasets/test_cases" / cid
        assert case.parent == ROOT / "datasets/test_cases" and cid in issues
        detail_path = case / "description/assets/fixed-version.json"
        detail = read(detail_path)
        assert detail["status"] == "verified" and detail["files"]
        detail["status"] = "candidate_unverified"
        detail["checked_at"] = DECISION["decided_at"]
        detail["summary"] = "原 finding 的修复来源仍有记录；但完整 fixed 版本的授权安全性未获确认。" + issues[cid] + "按用户决定撤下活动 fixed 源码与专用上下文，不纳入 fixed 测试。"
        detail["files"] = []
        detail.pop("test_admission", None)
        detail.pop("source_context", None)
        detail["verification"] = {
            "method": "保留既有修复来源与授权复核限制，按用户决定撤下活动 fixed 版本。",
            "results": ["当前数据集不再保留本案 fixed Solidity 文件或 fixed 专用上下文。", "本案不纳入 fixed TN 测试。"],
            "limitations": [issues[cid], "原 finding 的修复确认不等于完整合约可作为权限安全负例。"],
        }
        detail["authorization_review"]["tn_eligibility"] = "not_available"
        detail["authorization_review"]["reason"] = "用户决定撤下该 fixed 版本；" + issues[cid]
        dump(detail_path, detail)
        for directory in (case / "fixed", case / "description/assets/fixed"):
            if directory.exists():
                assert directory.is_dir() and not directory.is_symlink()
                shutil.rmtree(directory)


def update_documentation():
    paragraph = "- fixed 测试准入：用户明确批准后，在 `assets/fixed-version.json` 的 `test_admission` 登记 `included: true`、`expected_label: TN`、决定者和日期，并保留 `authorization_review` 的适用前提。此次九案的源码、哈希与评估范围见[固定选样清单](../misc/fixed-test-scope/2026-10-30-nine-admitted-two-withdrawn/selection.json)。该清单只列明确准入的九案，不能用全部 `verified` 版本替代；默认 buggy 输入规则保持不变。\n"
    path = ROOT / "datasets/README.md"
    text = path.read_text()
    anchor = next(line for line in text.splitlines(keepends=True) if line.startswith("- 修复来源与核验："))
    assert paragraph not in text
    path.write_text(text.replace(anchor, anchor + paragraph, 1))
    path = ROOT / "misc/dataset-workbench/README.md"
    backup = RUN / "before/misc/dataset-workbench/README.md"
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, backup)
    text = path.read_text()
    anchor = "A verified fix concerns the registered finding and does not certify the whole contract as a clean negative."
    paragraph = '\n\nAn explicit user admission may be stored as `test_admission: {"included": true, "expected_label": "TN", "decision_by": "user", "decided_at": "YYYY-MM-DD"}`. It requires a verified fixed version with source files and an `authorization_review` of `eligible_with_assumptions` with nonempty assumptions. Validation checks the admission and the case page displays its assumptions; the decision is not a human security audit. Freeze an explicit source/hash selection for the intended fixed test cohort, such as the [nine-case selection](../fixed-test-scope/2026-10-30-nine-admitted-two-withdrawn/selection.json), rather than selecting every verified version. Admission and review fields are evaluation metadata and must stay out of detector input.'
    assert text.count(anchor) == 1
    path.write_text(text.replace(anchor, anchor + paragraph, 1))


def audit():
    parent = BASELINE["dataset_files"]
    current = inventory()
    added = sorted(current.keys() - parent.keys())
    removed = sorted(parent.keys() - current.keys())
    changed = sorted(path for path in current.keys() & parent.keys() if current[path] != parent[path])
    assert not added, added
    allowed_changes = {"datasets/manifest.json", "datasets/README.md"}
    for cid in SELECTED:
        allowed_changes.update({f"datasets/test_cases/{cid}/description/assets/fixed-version.json", f"datasets/test_cases/{cid}/description/index.html"})
    assert set(changed) <= allowed_changes, set(changed) - allowed_changes
    assert all(any(path.startswith(f"datasets/test_cases/{cid}/fixed/") or path.startswith(f"datasets/test_cases/{cid}/description/assets/fixed/") for cid in WITHDRAWN) for path in removed), removed
    removed_solidity = [path for path in removed if path.endswith(".sol")]
    assert len(removed_solidity) == 70
    assert len([path for path in removed if path.endswith("source-context.json")]) == 2
    old_manifest = read(RUN / "before/datasets/manifest.json")
    manifest = read(ROOT / "datasets/manifest.json")
    assert manifest["registry_version"] == BASELINE["registry_version"] + 1
    assert manifest["fixed_versions"]["by_status"] == {"candidate_unverified": 24, "not_found": 41, "verified": 55}
    assert manifest["fixed_versions"]["source_files"] == 725
    assert manifest["fixed_versions"]["fixed_are_clean_negatives"] is False
    old_rows = {row["case_id"]: row for row in old_manifest["cases"]}
    rows = {row["case_id"]: row for row in manifest["cases"]}
    assert rows.keys() == old_rows.keys()
    allowed_fields = {"assets", "description_sha256", "detail_sha256", "fixed_version_status", "fixed_source_files"}
    for cid, row in old_rows.items():
        if cid not in SELECTED:
            assert rows[cid] == row, cid
        else:
            assert {key: value for key, value in row.items() if key not in allowed_fields} == {key: value for key, value in rows[cid].items() if key not in allowed_fields}, cid
    for cid in WITHDRAWN:
        case = ROOT / "datasets/test_cases" / cid
        assert not (case / "fixed").exists()
        assert not (case / "description/assets/fixed").exists()
        assert rows[cid]["fixed_source_files"] == []
        assert rows[cid]["fixed_version_status"] == "candidate_unverified"
    admitted_sources = 0
    for cid in ADMITTED:
        case = ROOT / "datasets/test_cases" / cid
        detail = read(case / "description/assets/fixed-version.json")
        assert detail["test_admission"] == {"included": True, "expected_label": "TN", "decision_by": "user", "decided_at": DECISION["decided_at"]}
        old_detail = read(RUN / "before/datasets/test_cases" / cid / "description/assets/fixed-version.json")
        assert {key: value for key, value in detail.items() if key != "test_admission"} == old_detail
        for file in detail["files"]:
            path = (case / "description" / file["path"]).resolve()
            assert sha(path) == file["sha256"]
        assert sha(case / "description/assets/fixed/source-context.json") == parent[f"datasets/test_cases/{cid}/description/assets/fixed/source-context.json"]["sha256"]
        assert "已按用户决定纳入真阴性（TN）测试" in (case / "description/index.html").read_text()
        admitted_sources += len(detail["files"])
    sys.path.insert(0, str(ROOT / "experiments/_shared"))
    from src.detection import curated
    registry = curated.load_registry()
    input_hashes = {case["case_id"]: hashlib.sha256(registry.build_input(case["case_id"]).encode()).hexdigest() for case in registry.cases}
    assert input_hashes == BASELINE["buggy_input_sha256"]
    mirror_files = 0
    for cid in SELECTED:
        source = ROOT / "datasets/test_cases" / cid
        mirror = ROOT / "misc/dataset-workbench/dist/cases" / cid
        expected = {path.relative_to(source).as_posix(): sha(path) for path in source.rglob("*") if path.is_file()}
        actual = {path.relative_to(mirror).as_posix(): sha(path) for path in mirror.rglob("*") if path.is_file()}
        assert expected == actual, cid
        mirror_files += len(actual)
    result = {"registry_version": manifest["registry_version"], "parent_registry_version": BASELINE["registry_version"], "manifest_sha256": sha(ROOT / "datasets/manifest.json"), "admitted_case_ids": ADMITTED, "admitted_fixed_source_files": admitted_sources, "withdrawn_case_ids": WITHDRAWN, "removed_fixed_source_files": len(removed_solidity), "added_dataset_files": added, "removed_dataset_files": removed, "changed_dataset_files": changed, "admitted_source_and_context_bytes_preserved": True, "classification_and_ground_truth_unchanged": True, "other_cases_unchanged": True, "buggy_input_count": len(input_hashes), "all_buggy_inputs_unchanged": True, "preview_mirror_files_verified": mirror_files, "fixed_versions": manifest["fixed_versions"]}
    dump(RUN / "audit.json", result)
    return result


def freeze_selection(audit_result):
    cases = []
    for cid in ADMITTED:
        case = ROOT / "datasets/test_cases" / cid
        detail_path = case / "description/assets/fixed-version.json"
        detail = read(detail_path)
        sources = []
        for file in detail["files"]:
            path = (case / "description" / file["path"]).resolve()
            relative = path.relative_to(ROOT).as_posix()
            sources.append({"path": relative, "sha256": file["sha256"], "line_count": file["line_count"], "frozen_path": "before/" + relative})
        sources.sort(key=lambda item: item["path"])
        source_identity = [{key: item[key] for key in ("path", "sha256")} for item in sources]
        digest = hashlib.sha256(json.dumps(source_identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        context = case / "description/assets/fixed/source-context.json"
        relative_context = context.relative_to(ROOT).as_posix()
        cases.append({"case_id": cid, "sample_id": f"{cid}:fixed:{digest}", "source_set_sha256": digest, "source_files": sources, "neutral_context": {"path": relative_context, "sha256": sha(context), "frozen_path": "before/" + relative_context}, "fixed_detail": {"path": detail_path.relative_to(ROOT).as_posix(), "sha256": sha(detail_path), "frozen_path": "after/" + detail_path.relative_to(ROOT).as_posix()}, "expected_label": "TN", "expected_authorization_findings": [], "assumptions": detail["authorization_review"]["assumptions"]})
        for rel in ("description/assets/fixed-version.json", "description/index.html"):
            destination = RUN / "after/datasets/test_cases" / cid / rel
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(case / rel, destination)
    for cid in WITHDRAWN:
        for rel in ("description/assets/fixed-version.json", "description/index.html"):
            source = ROOT / "datasets/test_cases" / cid / rel
            destination = RUN / "after/datasets/test_cases" / cid / rel
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
    for rel in ("datasets/manifest.json", "datasets/README.md"):
        destination = RUN / "after" / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, destination)
    selection = {"schema_version": 1, "selection_id": "fixed-tn-20261030-nine", "decided_at": DECISION["decided_at"], "decision_by": "user", "scope": "authorization_control", "case_count": len(cases), "source_file_count": sum(len(case["source_files"]) for case in cases), "dataset_manifest": {"path": "datasets/manifest.json", "registry_version": audit_result["registry_version"], "sha256": audit_result["manifest_sha256"], "frozen_path": "after/datasets/manifest.json"}, "selection_policy": {"case_ids": ADMITTED, "fixed_status": "verified", "test_admission_included": True, "tn_eligibility": "eligible_with_assumptions", "model_input": "registered fixed Solidity source files and neutral source-context only", "evaluation_only": ["test_admission", "authorization_review", "expected_label", "expected_authorization_findings", "assumptions"], "buggy_evaluation_reference": "must not be used as the expected findings for these fixed samples"}, "withdrawn_case_ids": WITHDRAWN, "cases": cases}
    dump(RUN / "selection.json", selection)
    assert selection["case_count"] == 9 and selection["source_file_count"] == 354
    for case in cases:
        for item in case["source_files"] + [case["neutral_context"], case["fixed_detail"]]:
            assert sha(RUN / item["frozen_path"]) == item["sha256"]


def apply():
    assert not (RUN / "applied.json").exists(), "Already applied"
    assert inventory() == BASELINE["dataset_files"], "Dataset changed since the archived baseline"
    try:
        update_details()
        update_documentation()
        args = ["sync-fixed", "--refresh-context"]
        for cid in SELECTED:
            args.extend(["--case", cid])
        checks = [command("sync-fixed", *args), command("validate", "validate"), command("build", "build")]
        result = audit()
        freeze_selection(result)
        dump(RUN / "applied.json", {"registry_version": result["registry_version"], "parent_registry_version": BASELINE["registry_version"], "manifest_sha256": result["manifest_sha256"], "admitted_cases": len(ADMITTED), "withdrawn_cases": len(WITHDRAWN), "checks": checks})
        print(json.dumps({"registry_version": result["registry_version"], "admitted_cases": len(ADMITTED), "admitted_source_files": result["admitted_fixed_source_files"], "withdrawn_cases": len(WITHDRAWN), "removed_source_files": result["removed_fixed_source_files"], "all_buggy_inputs_unchanged": True}, ensure_ascii=False))
    except BaseException:
        for cid in SELECTED:
            for name in ("description", "fixed"):
                current = ROOT / "datasets/test_cases" / cid / name
                backup = RUN / "before/datasets/test_cases" / cid / name
                if current.exists():
                    shutil.rmtree(current)
                if backup.exists():
                    shutil.copytree(backup, current)
        for rel in ("datasets/manifest.json", "datasets/README.md", "misc/dataset-workbench/README.md"):
            backup = RUN / "before" / rel
            if backup.exists():
                shutil.copy2(backup, ROOT / rel)
        assert inventory() == BASELINE["dataset_files"], "Rollback did not restore the baseline"
        raise


if __name__ == "__main__":
    if sys.argv[1:] == ["--apply"]:
        apply()
    elif sys.argv[1:] == ["--audit"]:
        print(json.dumps({"audit": "passed", "registry_version": audit()["registry_version"]}))
    else:
        raise SystemExit("Use --apply once or --audit after application")
