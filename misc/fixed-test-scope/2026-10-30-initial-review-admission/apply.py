"""Reconcile accepted initial source reviews with the user's fixed-test scope."""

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
DECISION = json.loads((RUN / "decision.json").read_text())
SELECTED = DECISION["admitted_case_ids"]
INITIAL_PASSED = set(DECISION["initial_review_passed_case_ids"])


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


def update_details():
    bindings = {item["case_id"]: item for item in DECISION["initial_review_bindings"]}
    for cid in SELECTED:
        path = ROOT / "datasets/test_cases" / cid / "description/assets/fixed-version.json"
        detail = read(path)
        assert detail["status"] == "verified" and detail["files"]
        if cid in INITIAL_PASSED:
            binding = bindings[cid]
            review = read(RUN / binding["frozen_path"])
            assert sha(ROOT / binding["path"]) == sha(RUN / binding["frozen_path"]) == binding["sha256"]
            assert review["original_fix"]["verdict"] == "confirmed"
            assert review["authorization_review"]["result"] == "no_additional_issue_found_in_reviewed_scope"
            assert not review["authorization_review"]["findings"]
            detail["authorization_review"] = {
                "checked_at": DECISION["decided_at"],
                "reviewer_type": "agent",
                "method": "reconcile_existing_initial_review",
                "scope": "registered_fixed_source_and_initial_reviewed_authorization_paths",
                "tn_eligibility": "eligible_with_assumptions",
                "assumptions": [
                    "测试对象为登记的 fixed 源码及初审已覆盖的授权路径，结论按该源码范围使用。",
                    "初始化、代理接线、特权角色和外部组件按协议设计正常配置；不以具体生产部署或完整工程复原作为统一准入条件。",
                ],
                "reason": "初审已确认原漏洞修复，且在已审权限范围内未发现额外问题。依据用户认可的源码级测试标准纳入 fixed TN；本次复用既有审核结论，没有重新开展漏洞审计。",
                "initial_review": {"path": binding["path"], "sha256": binding["sha256"], "original_fix": "confirmed", "authorization_result": "no_additional_issue_found_in_reviewed_scope"},
                "scope_notes": review["authorization_review"].get("unresolved_questions", []),
            }
        assert detail["authorization_review"]["tn_eligibility"] == "eligible_with_assumptions"
        detail["test_admission"] = {"included": True, "expected_label": "TN", "decision_by": "user", "decided_at": DECISION["decided_at"]}
        dump(path, detail)


def update_docs():
    path = ROOT / "datasets/README.md"
    text = path.read_text()
    old = next(line for line in text.splitlines(keepends=True) if line.startswith("- fixed 测试准入："))
    new = "- fixed 测试准入：按用户认可的源码级标准，原漏洞修复已确认、初审在登记源码及相关授权路径内未发现额外权限问题，即可纳入 fixed TN；不统一要求完整编译闭包、全协议无漏洞证明或链上部署复原。在 `assets/fixed-version.json` 的 `test_admission` 登记用户决定，并保留 `authorization_review` 的适用前提与范围。当前[46案固定测试清单](../misc/fixed-test-scope/2026-10-30-initial-review-admission/selection.json)锁定源码与哈希；已有具体权限风险的案例另行处理。默认 buggy 输入规则保持不变。\n"
    path.write_text(text.replace(old, new, 1))
    path = ROOT / "misc/dataset-workbench/README.md"
    text = path.read_text()
    old = "such as the [nine-case selection](../fixed-test-scope/2026-10-30-nine-admitted-two-withdrawn/selection.json)"
    new = "such as the [46-case selection](../fixed-test-scope/2026-10-30-initial-review-admission/selection.json)"
    assert old in text
    text = text.replace(old, new, 1)
    anchor = "Admission and review fields are evaluation metadata and must stay out of detector input."
    addition = " The accepted source-level standard admits an initially reviewed fixed source when the original fix is confirmed and the reviewed authorization paths show no additional issue. Complete build closure, whole-protocol security proofs, and historical deployment reconstruction are not universal admission gates; retain scope assumptions without reopening passed reviews solely for those omissions. Specific recorded authorization risks remain outside that passed-review cohort."
    assert text.count(anchor) == 1
    path.write_text(text.replace(anchor, anchor + addition, 1))


def command(name, *args):
    result = subprocess.run([sys.executable, "misc/dataset-workbench/workbench.py", *args], cwd=ROOT, text=True, capture_output=True)
    (RUN / f"{name}.log").write_text(result.stdout + result.stderr)
    if result.returncode:
        raise RuntimeError(f"{name} failed; see {name}.log")
    return {"command": "workbench.py " + " ".join(args), "exit_code": 0, "log": f"{name}.log"}


def audit():
    before = BASELINE["dataset_files"]
    current = inventory()
    assert current.keys() == before.keys(), "No dataset source, context, or other file may be added or removed"
    changed = sorted(path for path in before if before[path] != current[path])
    allowed = {"datasets/manifest.json", "datasets/README.md"}
    for cid in SELECTED:
        allowed.update({f"datasets/test_cases/{cid}/description/assets/fixed-version.json", f"datasets/test_cases/{cid}/description/index.html"})
    assert set(changed) <= allowed, set(changed) - allowed
    parent_manifest = read(RUN / "before/datasets/manifest.json")
    manifest = read(ROOT / "datasets/manifest.json")
    assert manifest["registry_version"] == BASELINE["registry_version"] + 1
    assert manifest["fixed_versions"] == parent_manifest["fixed_versions"]
    old_rows = {row["case_id"]: row for row in parent_manifest["cases"]}
    rows = {row["case_id"]: row for row in manifest["cases"]}
    assert rows.keys() == old_rows.keys()
    allowed_fields = {"assets", "description_sha256", "detail_sha256"}
    for cid, row in old_rows.items():
        if cid not in SELECTED:
            assert rows[cid] == row, cid
        else:
            assert {key: value for key, value in row.items() if key not in allowed_fields} == {key: value for key, value in rows[cid].items() if key not in allowed_fields}, cid
    sources = 0
    for cid in SELECTED:
        case = ROOT / "datasets/test_cases" / cid
        detail = read(case / "description/assets/fixed-version.json")
        original = read(RUN / "before/datasets/test_cases" / cid / "description/assets/fixed-version.json")
        assert {key: value for key, value in detail.items() if key not in {"authorization_review", "test_admission"}} == {key: value for key, value in original.items() if key not in {"authorization_review", "test_admission"}}, cid
        if cid not in INITIAL_PASSED:
            assert detail["authorization_review"] == original["authorization_review"], cid
        assert detail["test_admission"] == {"included": True, "expected_label": "TN", "decision_by": "user", "decided_at": DECISION["decided_at"]}
        assert detail["authorization_review"]["tn_eligibility"] == "eligible_with_assumptions"
        assert "已按用户决定纳入真阴性（TN）测试" in (case / "description/index.html").read_text()
        sources += len(detail["files"])
    assert sources == 711
    sys.path.insert(0, str(ROOT / "experiments/_shared"))
    from src.detection import curated
    registry = curated.load_registry()
    inputs = {case["case_id"]: hashlib.sha256(registry.build_input(case["case_id"]).encode()).hexdigest() for case in registry.cases}
    assert inputs == BASELINE["buggy_input_sha256"]
    mirror_files = 0
    for cid in SELECTED:
        source = ROOT / "datasets/test_cases" / cid
        target = ROOT / "misc/dataset-workbench/dist/cases" / cid
        expected = {path.relative_to(source).as_posix(): sha(path) for path in source.rglob("*") if path.is_file()}
        actual = {path.relative_to(target).as_posix(): sha(path) for path in target.rglob("*") if path.is_file()}
        assert expected == actual, cid
        mirror_files += len(actual)
    result = {"registry_version": manifest["registry_version"], "parent_registry_version": BASELINE["registry_version"], "manifest_sha256": sha(ROOT / "datasets/manifest.json"), "admitted_cases": 46, "admitted_source_files": sources, "initial_review_passed_cases_reclassified_from_pending": 31, "initial_review_passed_source_files": 53, "existing_risk_case_ids": DECISION["existing_risk_case_ids"], "risk_cases": 9, "risk_source_files": 14, "changed_dataset_files": changed, "all_source_and_context_bytes_unchanged": True, "classification_and_ground_truth_unchanged": True, "other_cases_and_recorded_risks_unchanged": True, "all_120_buggy_inputs_unchanged": True, "preview_mirror_files_verified": mirror_files, "new_security_audit_performed": False}
    dump(RUN / "audit.json", result)
    return result


def freeze_selection(result):
    cases = []
    for cid in SELECTED:
        case = ROOT / "datasets/test_cases" / cid
        detail_path = case / "description/assets/fixed-version.json"
        detail = read(detail_path)
        sources = []
        for entry in detail["files"]:
            path = (case / "description" / entry["path"]).resolve()
            relative = path.relative_to(ROOT).as_posix()
            sources.append({"path": relative, "sha256": entry["sha256"], "line_count": entry["line_count"], "frozen_path": "before/" + relative})
        sources.sort(key=lambda item: item["path"])
        identity = [{key: entry[key] for key in ("path", "sha256")} for entry in sources]
        digest = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        context_path = case / "description/assets/fixed/source-context.json"
        context = None
        if context_path.exists():
            relative = context_path.relative_to(ROOT).as_posix()
            context = {"path": relative, "sha256": sha(context_path), "frozen_path": "before/" + relative}
        review = detail["authorization_review"]
        cases.append({"case_id": cid, "sample_id": f"{cid}:fixed:{digest}", "source_set_sha256": digest, "source_files": sources, "neutral_context": context, "fixed_detail": {"path": detail_path.relative_to(ROOT).as_posix(), "sha256": sha(detail_path), "frozen_path": "after/" + detail_path.relative_to(ROOT).as_posix()}, "expected_label": "TN", "expected_authorization_findings": [], "assumptions": review["assumptions"], "scope": review["scope"]})
        for rel in ("description/assets/fixed-version.json", "description/index.html"):
            destination = RUN / "after/datasets/test_cases" / cid / rel
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(case / rel, destination)
    for rel in ("datasets/manifest.json", "datasets/README.md", "misc/dataset-workbench/README.md"):
        destination = RUN / "after" / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, destination)
    selection = {"schema_version": 1, "selection_id": "fixed-tn-20261030-initial-review", "decided_at": DECISION["decided_at"], "decision_by": "user", "scope": "registered_fixed_source_authorization", "test_standard": DECISION["test_standard"], "case_count": len(cases), "source_file_count": sum(len(case["source_files"]) for case in cases), "dataset_manifest": {"path": "datasets/manifest.json", "registry_version": result["registry_version"], "sha256": result["manifest_sha256"], "frozen_path": "after/datasets/manifest.json"}, "selection_policy": {"case_ids": SELECTED, "fixed_status": "verified", "test_admission_included": True, "require_repeated_audit_of_passed_initial_reviews": False, "require_complete_compilation_project": False, "require_historical_deployment_reconstruction": False, "model_input": "registered fixed Solidity and any registered neutral source-context only", "evaluation_only": ["test_admission", "authorization_review", "expected_label", "expected_authorization_findings", "assumptions"], "buggy_evaluation_reference": "must not be used as expected findings for these fixed samples"}, "existing_risk_case_ids_not_admitted": DECISION["existing_risk_case_ids"], "cases": cases}
    assert selection["case_count"] == 46 and selection["source_file_count"] == 711
    for case in cases:
        items = case["source_files"] + [case["fixed_detail"]]
        if case["neutral_context"]:
            items.append(case["neutral_context"])
        for item in items:
            assert sha(RUN / item["frozen_path"]) == item["sha256"]
    dump(RUN / "selection.json", selection)


def apply():
    assert not (RUN / "applied.json").exists(), "Already applied"
    assert inventory() == BASELINE["dataset_files"], "Dataset changed since the archived parent"
    try:
        update_details()
        update_docs()
        args = ["sync-fixed"]
        for cid in SELECTED:
            args.extend(["--case", cid])
        checks = [command("sync-fixed", *args), command("validate", "validate"), command("build", "build")]
        result = audit()
        freeze_selection(result)
        dump(RUN / "applied.json", {"registry_version": result["registry_version"], "parent_registry_version": BASELINE["registry_version"], "manifest_sha256": result["manifest_sha256"], "admitted_cases": 46, "checks": checks})
        print(json.dumps({key: result[key] for key in ("registry_version", "admitted_cases", "admitted_source_files", "risk_cases", "all_source_and_context_bytes_unchanged", "all_120_buggy_inputs_unchanged")}, ensure_ascii=False))
    except BaseException:
        for cid in SELECTED:
            for rel in ("description/assets/fixed-version.json", "description/index.html"):
                shutil.copy2(RUN / "before/datasets/test_cases" / cid / rel, ROOT / "datasets/test_cases" / cid / rel)
        for rel in ("datasets/manifest.json", "datasets/README.md", "misc/dataset-workbench/README.md"):
            shutil.copy2(RUN / "before" / rel, ROOT / rel)
        assert inventory() == BASELINE["dataset_files"], "Rollback did not restore the parent"
        raise


if __name__ == "__main__":
    if sys.argv[1:] == ["--apply"]:
        apply()
    elif sys.argv[1:] == ["--audit"]:
        print(json.dumps({"audit": "passed", "registry_version": audit()["registry_version"]}))
    else:
        raise SystemExit("Use --apply once or --audit after application")
