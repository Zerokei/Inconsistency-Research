from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
RUN = Path(__file__).resolve().parent
CASE = ROOT / "datasets/test_cases/yaxis-m13"
EXPECTED_PARENT_MANIFEST = "e20489265c854ab05311d585834a12e20abc3fa936025b05d1079142d444c79f"
EXPECTED_REGISTRY_VERSION = 117


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    decision = json.loads((RUN / "decision.json").read_text(encoding="utf-8"))
    manifest_path = ROOT / "datasets/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("registry_version") != EXPECTED_REGISTRY_VERSION:
        raise SystemExit("拒绝应用：manifest registry_version 与封存基线不同")
    if sha256(manifest_path) != decision["parent_manifest_sha256"]:
        raise SystemExit("拒绝应用：manifest 与封存基线不同")

    inventory = json.loads((RUN / "before/inventory.json").read_text(encoding="utf-8"))
    for entry in inventory["files"]:
        archived = RUN / entry["path"]
        if not archived.is_file() or sha256(archived) != entry["sha256"]:
            raise SystemExit("封存文件损坏：" + entry["path"])
        if entry["path"].startswith("before/fixed/"):
            current = CASE / "fixed" / Path(entry["path"]).relative_to("before/fixed")
        elif entry["path"].startswith("before/description/assets/fixed/"):
            current = CASE / "description/assets/fixed" / Path(entry["path"]).relative_to("before/description/assets/fixed")
        elif entry["path"].startswith("before/description/"):
            current = CASE / "description" / Path(entry["path"]).relative_to("before/description")
        elif entry["path"].startswith("before/"):
            current = ROOT / "datasets" / Path(entry["path"]).relative_to("before")
            if entry["path"] == "before/manifest.json":
                current = manifest_path
        else:
            continue
        if not current.is_file() or sha256(current) != entry["sha256"]:
            raise SystemExit("拒绝应用：活动文件与封存基线不一致：" + str(current))

    detail_path = CASE / "description/assets/fixed-version.json"
    detail = json.loads(detail_path.read_text(encoding="utf-8"))
    if detail.get("case_id") != "yaxis-m13" or detail.get("status") != "verified":
        raise SystemExit("拒绝应用：fixed 详情不符合预期父版本")
    detail["status"] = "candidate_unverified"
    detail["summary"] = (
        "上游 PR #36 确认修复原 M-13 的 addStrategy/removeStrategy 目标许可检查；"
        "但本地 fixed 版本的整体策略与 Vault 归属安全性仍未确认。按用户决定撤下活动 fixed 源码，不作为 TN。"
    )
    detail["versions"] = [
        version for version in detail["versions"]
        if version.get("version_id") != "yaxis-m13-local-vault-allowlist-20261030"
    ]
    detail["files"] = []
    detail["verification"] = {
        "method": "核对上游 M-13 修复记录与整体 Controller 的策略/Vault 归属关系；依据用户决定撤下活动 fixed 源码。",
        "results": [
            "上游 PR #36 的修复仍记录为解决原 M-13 addStrategy/removeStrategy 许可遗漏。",
            "当前数据集不再保留 yaxis-m13 的 fixed Solidity 文件或 fixed 专用上下文。",
            "本案不作为权限安全 TN 样本。",
        ],
        "limitations": [
            "setCap/removeStrategy 的策略与 Vault 归属检查尚未完成安全确认。",
            "上游原始修复存在不等于当前完整 Controller 可作为干净负例。",
        ],
    }
    detail_path.write_text(json.dumps(detail, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for path in (CASE / "fixed", CASE / "description/assets/fixed"):
        if path.exists():
            shutil.rmtree(path)

    print(json.dumps({
        "case_id": "yaxis-m13",
        "status": detail["status"],
        "active_fixed_files": 0,
        "removed_directories": ["fixed/", "description/assets/fixed/"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
