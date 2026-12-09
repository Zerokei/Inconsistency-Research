"""Keep current fixed sources and concise provenance; archive production records externally."""
from pathlib import Path
import hashlib
import json
import shutil

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]


def read(path):
    return json.loads(path.read_text())


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


NAMES = {
    "connext-h1": "Connext", "rabbithole-h1": "RabbitHole", "yaxis-m13": "yAxis", "pooltogether-prize-m6": "PoolTogether",
    "dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report": "GYM Network",
    "dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report": "SafeMoon",
    "dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report": "Astrid",
}
SUMMARIES = {
    "Connext": "H-01 的交易数据绑定修复已确认；登记合约及调用依赖中未发现额外授权缺口。可在生产客户端行为合理、管理员按设计配置的合约审查范围内作为 TN。",
    "RabbitHole": "Receipt/Tickets 的铸造入口已受 minter 限制，Factory/Quest 调用链完整。按独立项目正常原子初始化和可信角色配置，可作为权限控制 TN。",
    "SafeMoon": "fixed 实现已移除任意 from 的 burn 入口；代币授权、迁移角色和代理升级边界已复核。按独立项目正常初始化及可信管理员配置，可作为权限控制 TN。",
    "GYM Network": "depositFromOtherContract 已受 onlyBank 限制；Bank 先接收代币再为实际调用者登记等额存款。固定 Pool 和配套 Bank 源码可在正常代理初始化及可信配置范围内作为权限控制 TN。",
    "Astrid": "withdraw/处理/claim 对凭证与资产身份的映射校验已修复原问题；Delegator、RestakedETH 与 EigenLayer 调用边界已补齐。按正常代理初始化与设计中的可信角色配置，可作为权限控制 TN。",
    "PoolTogether": "采用官方后续配套的 Claimer→Vault→PrizePool 源码链。setDrawManager 受 onlyOwner 限制；领取路径未发现额外越权。可在可信 owner/DrawManager 及 Claimer 最大费用比例为 50% 的配置范围内作为 TN。",
    "yAxis": "上游 addStrategy/removeStrategy 修复及本地 setCap 目标 Vault 许可检查有效，但 setConverter 仍缺少目标 Vault 许可检查，旧 Vault 的后续提现可以消费该配置。当前 fixed 不作为完整权限控制检测的 TN。",
}
ASSUMPTIONS = {
    "Connext": ["生产客户端行为合理；审计对象为登记的智能合约源码。", "管理员按协议设计配置 router、asset 和部署参数。"],
    "RabbitHole": ["作为独立项目正常部署，通过代理构造数据原子初始化。", "可信 owner 正确配置 Factory/minter、签名者及升级管理员。"],
    "SafeMoon": ["作为独立项目正常初始化。", "owner、migration caller 与 proxy admin 按设计可信配置。"],
    "GYM Network": ["代理在部署时原子初始化，治理及 Bank 配置按设计可信。"],
    "Astrid": ["代理在部署时原子初始化。", "治理、ASTRID_ROLE、MINTER_ROLE、REBASER_ROLE 按协议设计配置和信任。"],
    "PoolTogether": ["owner 与审计范围内的特权 DrawManager 按设计可信。", "Claimer 使用同版本官方测试中的 maxFeePortionOfPrize=0.5e18（50%）。"],
    "yAxis": ["治理可信；strategist 仍须遵守治理许可的目标范围。"],
}
WITHDRAWN = {
    "behodler-m13": "候选修复的提案参数锁仍可经公开失败清理分支解除，未确认原授权问题已消除；不登记 fixed 源码，不作为 TN。",
    "dc-eth-0x2ef27bf41236bd859a95209e17a43fbd26851f92-01-report": "候选源码属于 Morpheus.Network/MRPH，未证实它与本案 MorphToken/MORPH 的版本关系；不登记 fixed 源码，不作为 TN。",
    "decent-bridge-m2": "候选修复的非零 adapter 检查有效，但零地址为 permissionless 模式，缺少与原收费流程配套的版本及配置证据；不登记 fixed 源码，不作为 TN。",
}

assert not (RUN / "applied.json").exists()
baseline = read(RUN / "baseline.json")
assert sha(ROOT / "datasets/manifest.json") == baseline["manifest_sha256"]
plans = []
for cid in baseline["selected_cases"]:
    case = ROOT / "datasets/test_cases" / cid
    fixed = read(case / "description/assets/fixed-version.json")
    parent = RUN / "before/datasets/test_cases" / cid
    assert (case / "description/assets/fixed-version.json").read_bytes() == (parent / "description/assets/fixed-version.json").read_bytes()
    active = bool(fixed["files"])
    context = None
    if active:
        review = read(RUN / "reviews" / (cid + ".json"))
        context_path = RUN / "prepared/contexts" / (cid + ".json")
        context = read(context_path)
        name = NAMES[cid]
        fixed["summary"] = SUMMARIES[name]
        fixed["verification"] = {
            "method": "按登记源码逐项核对哈希、原修复、角色登记及关键调用链；复核结果为 agent 源码审查。",
            "results": [SUMMARIES[name]],
            "limitations": ["结论限于登记的源码、调用上下文及明确的角色/初始化配置前提；未执行本轮 Solidity 编译或 EVM 测试。"],
        }
        if name == "PoolTogether":
            fixed["verification"]["limitations"].append("Claimer 构造函数没有强制最大费用比例低于 100%；其他费用配置不自动纳入此 TN 范围。该包是审计后的官方配套源码，不证明生产部署状态。")
        fixed["authorization_review"] = {
            "checked_at": "2026-10-30", "reviewer_type": "agent",
            "scope": "registered_fixed_contract_authorization",
            "tn_eligibility": "not_eligible" if name == "yAxis" else "eligible_with_assumptions",
            "assumptions": ASSUMPTIONS[name],
            "reason": SUMMARIES[name],
        }
        fixed["source_context"] = "assets/fixed/source-context.json"
        if name == "yAxis":
            old = "Controller.f745a360.local-allowedvaults-check.sol"
            new = "Controller.sol"
            for item in fixed["files"]:
                if item["path"] == "../fixed/" + old:
                    item["path"] = "../fixed/" + new
                    item.pop("local_version", None)
            derivation = fixed["local_derivation"]
            for field in ["user_authorized", "upstream_archive", "patch_file", "version_id", "scope", "archive"]:
                derivation.pop(field, None)
            derivation["local_source"] = "../fixed/Controller.sol"
        fixed.pop("source_selection", None)
    else:
        assert fixed["status"] != "verified"
        fixed["summary"] = WITHDRAWN[cid]
        fixed["verification"] = {"method": "核对原漏洞与候选修复的对应证据。", "results": [WITHDRAWN[cid]], "limitations": ["候选修复不能直接视为干净负例。"]}
        fixed["authorization_review"] = {"checked_at": "2026-10-30", "reviewer_type": "agent", "tn_eligibility": "not_available", "reason": "没有经确认的 fixed 源码。"}
        fixed.pop("source_context", None)
    # The schema retains one source-verification record, rather than the search narrative.
    reference = next((item for item in fixed["references"] if item.get("role") in {"fix_pr", "source"}), fixed["references"][0])
    fixed["search_log"] = [{"query": "核对修复来源与登记源码", "url": reference["url"], "outcome": "来源、版本及结论见 references、versions 与 verification。"}]
    fixed.pop("sources_reviewed_basis", None)
    for version in fixed["versions"]:
        for field in list(version):
            if version[field] is None:
                version.pop(field)
        if "verification" in version:
            version["verification"] = "固定来源版本；逐文件身份见 files。"
    if cid == "pooltogether-prize-m6":
        fixed["references"] = [item for item in fixed["references"] if "/06d2eee" not in item["url"]]
    for item in fixed["references"]:
        if any(word in item.get("supports", "") for word in ["本次", "本轮", "归档", "逐案证据", "仍未找到"]):
            item["supports"] = "对应修复或配套源码的版本与来源。"
    dump(RUN / "prepared/metadata" / (cid + ".json"), fixed)
    plans.append((cid, fixed, context))

# Preparation and all required reports precede mutations.
old_asset_files = old_asset_bytes = 0
for cid, fixed, context in plans:
    case = ROOT / "datasets/test_cases" / cid
    assets = case / "description/assets/fixed"
    if assets.exists():
        for path in assets.rglob("*"):
            if path.is_file():
                saved = RUN / "before" / path.relative_to(ROOT)
                assert saved.is_file() and sha(saved) == sha(path)
                old_asset_files += 1
                old_asset_bytes += path.stat().st_size
        shutil.rmtree(assets)
    if context is not None:
        dump(assets / "source-context.json", context)
    if cid == "yaxis-m13":
        (case / "fixed/Controller.f745a360.local-allowedvaults-check.sol").rename(case / "fixed/Controller.sol")
    dump(case / "description/assets/fixed-version.json", fixed)
dump(RUN / "applied.json", {"cases": baseline["selected_cases"], "old_case_asset_files": old_asset_files, "old_case_asset_bytes": old_asset_bytes, "retained_neutral_indexes": len(NAMES), "source_byte_edits": False, "source_rename": {"case_id": "yaxis-m13", "from": "Controller.f745a360.local-allowedvaults-check.sol", "to": "Controller.sol"}, "external_archive": str((RUN / "before").relative_to(ROOT))})
print(json.dumps(read(RUN / "applied.json"), ensure_ascii=False))
