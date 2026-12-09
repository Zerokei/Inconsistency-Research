from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
RUN = Path(__file__).resolve().parent
CASE = ROOT / "datasets/test_cases/yaxis-m13"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    before = RUN / "before"
    after = RUN / "after"
    after.mkdir(exist_ok=True)
    for rel in [
        "description/assets/fixed-version.json",
        "description/case.json",
        "description/index.html",
    ]:
        src = CASE / rel
        dst = after / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    manifest_path = ROOT / "datasets/manifest.json"
    shutil.copy2(manifest_path, after / "manifest.json")

    archived = json.loads((before / "inventory.json").read_text(encoding="utf-8"))["files"]
    original_manifest = json.loads((before / "manifest.json").read_text(encoding="utf-8"))
    current_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    before_case = json.loads((before / "description/case.json").read_text(encoding="utf-8"))
    current_case = json.loads((CASE / "description/case.json").read_text(encoding="utf-8"))
    old_row = next(row for row in original_manifest["cases"] if row["case_id"] == "yaxis-m13")
    new_row = next(row for row in current_manifest["cases"] if row["case_id"] == "yaxis-m13")
    detail = json.loads((CASE / "description/assets/fixed-version.json").read_text(encoding="utf-8"))
    old_reference_asset = next(item for item in old_row.get("assets", []) if item.get("path", "").endswith("evaluation-reference.json"))
    new_reference_asset = next(item for item in new_row.get("assets", []) if item.get("path", "").endswith("evaluation-reference.json"))
    old_rows = {row["case_id"]: row for row in original_manifest["cases"]}
    new_rows = {row["case_id"]: row for row in current_manifest["cases"]}

    checks = {
        "all_archived_before_files_intact": all(
            (RUN / item["path"]).is_file() and digest(RUN / item["path"]) == item["sha256"]
            for item in archived
        ),
        "active_fixed_directory_absent": not (CASE / "fixed").exists(),
        "active_fixed_context_absent": not (CASE / "description/assets/fixed").exists(),
        "candidate_unverified_with_no_registered_files": detail.get("status") == "candidate_unverified" and detail.get("files") == [],
        "manifest_has_no_fixed_files": new_row.get("fixed_version_status") == "candidate_unverified" and new_row.get("fixed_source_files") == [],
        "manifest_has_no_fixed_context_assets": not any("/description/assets/fixed/" in item.get("path", "") for item in new_row.get("assets", [])),
        "buggy_source_registry_unchanged": old_row.get("source_files") == new_row.get("source_files"),
        "compact_case_metadata_unchanged": before_case == current_case,
        "evaluation_reference_unchanged": old_reference_asset == new_reference_asset,
        "other_case_rows_unchanged": all(
            old_rows[case_id] == new_rows[case_id]
            for case_id in old_rows.keys() - {"yaxis-m13"}
        ),
    }
    if not all(checks.values()):
        raise SystemExit("审核失败：" + json.dumps({k: v for k, v in checks.items() if not v}, ensure_ascii=False))

    after_files = []
    for path in sorted(after.rglob("*")):
        if path.is_file():
            after_files.append({
                "path": path.relative_to(RUN).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": digest(path),
            })
    (after / "inventory.json").write_text(json.dumps({"files": after_files}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    audit = {
        "case_id": "yaxis-m13",
        "parent_registry_version": original_manifest["registry_version"],
        "current_registry_version": current_manifest["registry_version"],
        "parent_manifest_sha256": digest(before / "manifest.json"),
        "current_manifest_sha256": digest(manifest_path),
        "archived_file_count": len(archived),
        "archived_fixed_files": sum(item["path"].startswith("before/fixed/") for item in archived),
        "archived_fixed_context_files": sum(item["path"].startswith("before/description/assets/fixed/") for item in archived),
        "active_fixed_source_count": len(new_row.get("fixed_source_files", [])),
        "fixed_version_status": detail["status"],
        "checks": checks,
    }
    (RUN / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (RUN / "applied.json").write_text(json.dumps({
        "case_id": "yaxis-m13",
        "action": "withdraw_active_fixed_sources",
        "parent_registry_version": audit["parent_registry_version"],
        "registry_version": audit["current_registry_version"],
        "active_fixed_source_count": 0,
        "status": "candidate_unverified",
        "audit": "audit.json",
        "archive_before": "before/",
        "archive_after": "after/",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
