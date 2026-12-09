"""Snapshot the upstream fixed source and prepare the user-requested local patch."""

from pathlib import Path
import difflib
import hashlib
import json
import shutil

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]
CASE = ROOT / "datasets/test_cases/yaxis-m13"
OLD_NAME = "Controller.f745a360.sol"
NEW_NAME = "Controller.f745a360.local-allowedvaults-check.sol"
ASSET_BASE = "assets/fixed/local-patch-20261030"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def inventory(folder):
    return {str(p.relative_to(ROOT)): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(folder.rglob("*")) if p.is_file()}


if __name__ == "__main__":
    assert not (RUN / "baseline.json").exists(), "Baseline already exists"
    frozen = ["misc/fixed-review/2026-10-29", "misc/fixed-withdrawal/2026-10-30-three-unconfirmed", "misc/fixed-context-supplement/2026-10-30-seven-cases", "misc/fixed-scope-review/2026-10-30-user-scope-and-traces"]
    baseline = {"datasets": inventory(ROOT / "datasets"), "frozen_runs": {folder: inventory(ROOT / folder) for folder in frozen}, "manifest_sha256": sha(ROOT / "datasets/manifest.json")}
    shutil.copytree(CASE, RUN / "before/datasets/test_cases/yaxis-m13")
    for name in ["manifest.json", "ac_categories.json"]:
        target = RUN / "before/datasets" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "datasets" / name, target)
    write(RUN / "baseline.json", baseline)
    original = (CASE / "fixed" / OLD_NAME).read_text()
    anchor = "    {\n        _vaultDetails[_vault].caps[_strategy] = _cap;"
    assert original.count(anchor) == 1
    patched = original.replace(anchor, '    {\n        require(manager.allowedVaults(_vault), "!_vault");\n        _vaultDetails[_vault].caps[_strategy] = _cap;', 1)
    prepared = RUN / "prepared"
    prepared.mkdir()
    (prepared / NEW_NAME).write_text(patched)
    patch = "".join(difflib.unified_diff(original.splitlines(keepends=True), patched.splitlines(keepends=True), fromfile=OLD_NAME, tofile=NEW_NAME))
    (prepared / "setcap-allowedvaults.patch").write_text(patch)
    local = {
        "schema_version": 1, "case_id": "yaxis-m13", "version_id": "yaxis-m13-local-setcap-allowedvaults-20261030",
        "provenance": "locally_patched", "user_authorized": True,
        "upstream_commit": "f745a360fc14cfec4d58a8af9a0fe7c1b169268e",
        "upstream_path": "contracts/v3/controllers/Controller.sol",
        "upstream_source_url": "https://raw.githubusercontent.com/code-423n4/2021-09-yaxis/f745a360fc14cfec4d58a8af9a0fe7c1b169268e/contracts/v3/controllers/Controller.sol",
        "parent_source_sha256": sha(CASE / "fixed" / OLD_NAME),
        "source_sha256": sha(prepared / NEW_NAME),
        "patch_sha256": sha(prepared / "setcap-allowedvaults.patch"),
        "change": "在 setCap 写入 cap 前增加 require(manager.allowedVaults(_vault), \"!_vault\");",
        "scope": "只补目标 Vault 治理许可检查；不是上游原始源码，不声称上游发布或链上部署。",
        "upstream_archive": ASSET_BASE + "/upstream/" + OLD_NAME,
        "patch_file": ASSET_BASE + "/setcap-allowedvaults.patch",
        "local_source": "../fixed/" + NEW_NAME,
    }
    write(prepared / "local-version.json", local)
    fixed = json.loads((CASE / "description/assets/fixed-version.json").read_text())
    record = fixed["files"][0]
    assert record["path"] == "../fixed/" + OLD_NAME
    assert record["sha256"] == local["parent_source_sha256"]
    record.update({"path": "../fixed/" + NEW_NAME, "sha256": local["source_sha256"], "line_count": len(patched.splitlines()), "provenance": "locally_patched", "source_url_role": "upstream_base_not_exact_local_bytes", "derived_from_sha256": local["parent_source_sha256"], "local_version": ASSET_BASE + "/local-version.json"})
    fixed["provenance"] = "upstream_fix_with_user_requested_local_patch"
    fixed["local_derivation"] = local
    fixed["summary"] = "当前 fixed 是本地派生补丁版：基于上游 PR #36 合并提交 f745a360fc14cfec4d58a8af9a0fe7c1b169268e，按用户要求在 setCap 写入状态前补充 manager.allowedVaults(_vault) 检查。上游原有 addStrategy/removeStrategy 修复保持；未获治理许可的 Vault 现在无法由 strategist 通过 setCap 修改额度。改后文件不再声称是上游原文；上游基线及一行补丁另行归档。"
    fixed["checked_at"] = "2026-10-30"
    fixed["versions"].append({"version_id": local["version_id"], "provenance": "locally_patched", "parent_commit": local["upstream_commit"], "parent_source_sha256": local["parent_source_sha256"], "source_sha256": local["source_sha256"], "verification": "用户明确授权的本地补丁，仅新增 setCap 的 allowedVaults 检查；不是上游发布版本或已部署版本。"})
    fixed["verification"]["method"] += " 本轮按用户明确要求制作本地派生补丁，保存上游原件、父哈希与差异，并核对新增许可检查先于状态写入；由 agent 完成。"
    fixed["verification"]["results"].append("本地补丁在 setCap 函数首行执行 require(manager.allowedVaults(_vault), \"!_vault\")；任何未获准 Vault 均在 cap 写入、策略余额读取及提现前回滚，包括 cap=0 的纯配置路径。")
    fixed["verification"]["limitations"] = [
        "此为用户授权的本地派生版本；files[0].source_url 指向上游基线而非改后字节，原文件和差异均归档。",
        "本次仅修复 setCap 目标 Vault 的许可检查，不改策略与 Vault 的配对逻辑、余额记账、换币或转账行为。",
        "本地没有可用的 Solidity 0.6.12 编译与 EVM 测试环境；不声称已执行 EVM 回放。",
    ]
    fixed["authorization_review"] = {"schema_version": 1, "checked_at": "2026-10-30", "status": "requested_vault_permission_gap_closed", "reviewer_type": "agent", "scope": "setCap_target_vault_allowlist", "run": str(RUN.relative_to(ROOT)), "compiler_or_evm_executed": False}
    write(prepared / "fixed-version.json", fixed)
    print(json.dumps({"source_before": local["parent_source_sha256"], "source_after": local["source_sha256"], "new_name": NEW_NAME}, ensure_ascii=False))
