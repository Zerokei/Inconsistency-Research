"""Seal a reproducible source/scope follow-up after checks have passed."""

from pathlib import Path
import hashlib
import json

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    if (RUN / "delivery-audit.json").exists():
        raise SystemExit("This run is sealed")
    checks = json.loads((RUN / "checks.json").read_text())
    for key in ["pytest", "dataset_validation", "preservation_audit", "local_build"]:
        assert checks[key]["exit_code"] == 0, key
    audit = json.loads((RUN / "audit.json").read_text())
    current = json.loads((ROOT / "datasets/manifest.json").read_text())
    assert sha(ROOT / "datasets/manifest.json") == audit["manifest_sha256"]
    for cid in audit["updated_cases"]:
        original = ROOT / "datasets/test_cases" / cid
        preview = ROOT / "misc/dataset-workbench/dist/cases" / cid
        for file in original.rglob("*"):
            if file.is_file():
                assert sha(file) == sha(preview / file.relative_to(original)), str(file)
    rows = [
        {"case_id": "connext-h1", "name": "Connext", "status": "no_additional_issue_found", "decision": "按用户指定的合理客户端假设，合约源码授权路径已收口。"},
        {"case_id": "dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report", "name": "SafeMoon", "status": "no_additional_issue_found", "decision": "按用户指定的正常初始化、正确授权配置的独立项目范围收口。"},
        {"case_id": "rabbithole-h1", "name": "RabbitHole", "status": "no_additional_issue_found", "decision": "按用户指定的正常初始化、正确授权配置的独立项目范围收口。"},
        {"case_id": "dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report", "name": "GYM Network", "status": "no_additional_issue_found", "decision": "纠正 fixed 实现与业务代理身份；补充同期 Bank 的 14 份编译源码并核验先转币再同额入账的授权调用路径。"},
        {"case_id": "dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report", "name": "Astrid", "status": "no_additional_issue_found", "decision": "攻击区块历史配置及实现已定位；补充 80 份 EigenLayer 源码，项目 Delegator/RestakedETH 与历史实现字节相同，外部权限边界独立复核通过。"},
        {"case_id": "pooltogether-prize-m6", "name": "PoolTogether", "status": "needs_caller_source", "remaining": "尚缺选定 fixed 版本准确匹配的 Vault/claimer、DrawManager caller；需检查 claimPrize 调用身份与 recipient/fee 参数约束。原 setter 修复已确认，当前未证明额外漏洞。"},
        {"case_id": "yaxis-m13", "name": "yAxis", "status": "needs_authorization_policy_decision", "remaining": "源码齐备；需用户确定全局 strategist 是否受信任可通过 setCap 跨 Vault 路由策略提取资金，还是必须限定策略所属 Vault。没有普通账户绕过 strategist 的已证实路径。"},
    ]
    summary = {
        "schema_version": 1, "date": "2026-10-30", "status": "completed",
        "scope": "此前七个 broader-authorization inconclusive 案例；其他已记录问题案例本轮不改动。",
        "parent_run": "misc/fixed-context-supplement/2026-10-30-seven-cases",
        "manifest_registry_version": current["registry_version"],
        "manifest_sha256": sha(ROOT / "datasets/manifest.json"),
        "cases": rows, "closed_in_this_group": 5, "still_pending_in_this_group": 2,
        "added_fixed_solidity_files": 94, "fixed_cases": 58,
        "total_fixed_source_files": current["fixed_versions"]["source_files"],
        "scope_limit": "仅表示已复核源码授权路径及明确假设下未发现额外权限问题，不是所有状态、信任角色和未来升级的安全保证。",
        "validation": "dataset validation、local build、preservation audit、234 tests + 7 subtests passed",
        "published": False, "transactions_broadcast": 0,
    }
    write(RUN / "summary.json", summary)
    write(RUN / "review-acceptance.json", {
        "reviewer_type": "agents", "human_review": False,
        "reviews": [
            {"agent": "scope_three", "scope": "三案边界、GYM身份、计划来源哈希/行数/路径与混合来源校验器", "status": "passed"},
            {"agent": "trace_gym", "scope": "GYM交易与Bank源码、Astrid外部EigenLayer授权路径独立复核", "status": "passed"},
            {"agent": "trace_astrid", "scope": "Astrid历史配置、源码精确身份、项目辅助合约逐字节比对", "status": "passed"},
            {"agent": "root", "scope": "范围裁决、实现/代理身份纠错、来源登记、集成与最终验证", "status": "passed"},
        ],
    })
    files = {str(p.relative_to(RUN)): {"sha256": sha(p), "bytes": p.stat().st_size} for p in sorted(RUN.rglob("*")) if p.is_file()}
    tool_files = ["misc/dataset-workbench/fixed_versions.py", "misc/dataset-workbench/tests/test_workbench.py"]
    write(RUN / "delivery-audit.json", {
        "schema_version": 1, "status": "sealed", "files": files,
        "manifest_sha256": sha(ROOT / "datasets/manifest.json"),
        "audit_sha256": sha(RUN / "audit.json"), "checks_sha256": sha(RUN / "checks.json"),
        "tool_changes": {name: sha(ROOT / name) for name in tool_files},
        "tool_change_reason": "允许精确锚定的链上上下文与 Git 修复项目并列登记，保留旧 chain-only 数据兼容；拒绝未登记来源和 query 伪 commit。",
        "preview_mirrors_current_five_cases": True,
        "previous_frozen_runs_unchanged": True,
    })
    print(json.dumps({"sealed_files": len(files), "closed": 5, "pending": 2, "added_fixed_sources": 94, "fixed_source_files": summary["total_fixed_source_files"]}, ensure_ascii=False))
