"""Add the contemporaneous Bank implementation after resolving proxy identity."""

from pathlib import Path
import hashlib
import json

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]
CID = "dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report"
BANK = "0x74fa4cf554b2c9a29faf043356cece250c9d591a"
UPGRADE = "0xbd55c02bfc9a9940df2a4a82ea0e7edb0ee765f31bdfedc4df2c91581e95c01c"
SOURCE_URL = f"https://sourcify.dev/server/v2/contract/56/{BANK}?fields=sources,metadata,deployment,proxyResolution"
UPGRADE_URL = "https://bscscan.com/address/0xa8987285e100a8b557f06a7889f79e0064b359f2#upgrades"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    source_root = RUN / "gym/sources/bank-74fa"
    source_map = json.loads((source_root / "neutral-source-map.json").read_text())
    data = json.loads((RUN / "before/datasets/test_cases" / CID / "description/assets/fixed-version.json").read_text())
    additions = []
    indexed = []
    compiler_root = f"fixed/context/chain-56/{BANK}"
    for item in source_map["files"]:
        source = source_root / item["path"]
        assert sha(source) == item["sha256"]
        assert len(source.read_bytes().decode().splitlines()) == item["line_count"]
        relative = f"{compiler_root}/{item['path']}"
        additions.append({"source": str(source.relative_to(RUN)), "destination": f"datasets/test_cases/{CID}/{relative}", "sha256": item["sha256"]})
        record = {"path": "../" + relative, "upstream_path": item["path"], "source_url": SOURCE_URL, "sha256": item["sha256"], "line_count": item["line_count"], "role": "authorization_context"}
        data["files"].append(record)
        indexed.append({**record, "compiler_source_path": item["path"], "registered_path": relative})
    data["summary"] = "原 depositFromOtherContract 任意入账漏洞已由 onlyBank 修复。升级记录确认 fixed 地址 0x7df0…328b 是受害代理 0xa898…359f2 在区块 18502357 接入的实现合约，纠正此前将其视为独立新业务池的判断。本轮补入同期 Bank 实现的 14 份 exact-match 编译源码；Bank 先转入真实代币，再登记同额及 msg.sender 受益人，在已复核的源码授权路径中未发现额外权限问题。"
    data["checked_at"] = "2026-10-30"
    data["sources_reviewed"] += 2
    data["versions"][0]["role"] = "implementation"
    data["versions"][0]["verification"] = "Sourcify creation/runtime exact_match 对应 fixed 实现 0x7df0…328b，部署区块 18502252；BscScan 的受害代理升级记录显示，该实现经交易 " + UPGRADE + " 于区块 18502357 装入原业务代理 0xa8987285e100a8b557f06a7889f79e0064b359f2，直到下一次升级区块 18503449。它的独立 storage 不是业务代理 storage，不能用直接调用实现 initialize 的成功模拟推断业务代理可接管。"
    data["versions"].extend([
        {"chain": 56, "address": "0xa8987285e100a8b557f06a7889f79e0064b359f2", "block_number": 18502357, "role": "business_proxy", "implementation": "0x7df0bc661b6a239ae2f41f9548f6b17f7bd8328b", "upgrade_transaction": UPGRADE, "verification": "BscScan EIP-1967 upgrades table；原业务代理延续，不是新独立业务池。"},
        {"chain": 56, "address": BANK, "block_number": 18389812, "role": "authorization_context", "proxy": "0x82917471d087bf0b4e3ab7a4c9c4dfe3a1e495de", "proxy_implementation_window": {"from_block": 18389843, "to_block_exclusive": 19169255}, "source_verification": "Sourcify creation/runtime exact_match", "verification": "Bank 实现在 pool fixed 升级时段服务于 Bank 代理；当前 pool 代理 getter 与后期正常交易均指向该 Bank 代理。未声称后期交易仍由本实现执行，也未声称已读取精确升级区块的 pool getter。"},
    ])
    data["references"].extend([
        {"url": UPGRADE_URL, "title": "原受害池代理的 EIP-1967 升级记录", "role": "deployment_context", "supports": "原代理先使用 buggy 0x0288…，随后于区块 18502357 升级至 fixed 0x7df0…。"},
        {"url": SOURCE_URL, "title": "同期 GymVaultsBank 的 exact-match 编译输入", "role": "source_context", "supports": "Bank 主合约、授权实现及依赖的 14 个源单元；先转币再为同额及同一受益人登记。"},
    ])
    data["search_log"].append({"query": "沿攻击交易、原代理升级记录和正常 claim/deposit 交易定位 fixed caller", "url": UPGRADE_URL, "outcome": "确认 fixed 为原代理升级实现而非新业务实例；补入同期 Bank 源码，关闭 caller 源码缺口。精确升级块的历史 getter 未取得，后期交易不冒称同期实现执行。证据和独立复核见 " + str(RUN.relative_to(ROOT))})
    verification = data["verification"]
    verification["method"] = "沿攻击交易、BscScan 原代理升级记录、已有 Bank 升级收据及正常业务收据解析地址身份，逐字节提取已归档 Sourcify exact-match Bank 编译输入并复核付款、受益人与入口授权。由 agent 完成并独立复核，不标为人工审核。"
    verification["results"] = [item for item in verification["results"] if "只与攻击时期旧pool关联" not in item]
    verification["results"].extend([
        "原业务代理 0xa898…359f2 于区块 18502357 接入 fixed 实现 0x7df0…328b；此前“独立新池”的来源解释撤回。实现自身未初始化不等于代理未初始化。",
        "Bank proxy 0x829174…95de 的实现 0x74fa…591a 在 18389843–19169255 区间生效，覆盖 pool fixed 运行时段；当前 pool getter 与后期 20282866 正常业务收据支持同一 Bank→pool 代理调用关系，但后期交易已不在该 Bank 实现时段内。",
        "GymVaultsBank.sol:686–711 仅按 userInfo[_pid][msg.sender] 计算 pending，先 safeTransfer 给 singlePoolAddress，再以相同剩余金额及 msg.sender 为受益人调用 depositFromOtherContract；固定 pool 的 onlyBank 限制普通调用者直接入账。",
        "本轮新增 Bank 的 14 份 exact-match compiler sources；原有 fixed 文件字节保持不变。在该 Bank/pool 调用路径中未发现额外可利用的权限绕过。",
    ])
    verification["limitations"] = [
        "未独立读取区块 18502357 的 vaultContractAddress 历史 storage；当前 getter 与后期收据不冒充该精确时点的直接读取。此限制不再作为已复核源码调用路径的阻塞项。",
        "此结论覆盖已登记 fixed 实现与补充的同期 Bank 授权路径，不外推后续升级；外部 MLM、token、router 的完整行为未作为新的安全保证。",
        "本轮未编译或执行本地 EVM fork；公开 RPC 的 initialize eth_call 只模拟 0x7df 实现合约自身 storage，不代表 0xa898 代理状态，没有广播任何交易。",
    ]
    data["authorization_review"] = {"schema_version": 1, "checked_at": "2026-10-30", "status": "no_additional_issue_found", "scope": "fixed_pool_and_contemporaneous_bank_source_paths", "pending_user_confirmation": False, "reviewer_type": "agent", "run": str(RUN.relative_to(ROOT)), "historical_getter_at_upgrade_block": "not_retrieved", "interpretation": "源码 caller 缺口已补；不把未初始化实现的独立 storage 当作业务代理接管。"}
    output = RUN / "prepared-chain"
    output.mkdir(exist_ok=True)
    (output / (CID + ".json")).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    context = {
        "schema_version": 1, "case_id": CID, "chain_id": 56, "address": BANK,
        "role": "bank_implementation_source", "compiler_source_root": compiler_root,
        "import_resolution": "Bank compiler input 的 source unit 名相对于 compiler_source_root 解析；该编译根独立于 Pool 编译输入，不混用两者的 OpenZeppelin 版本。",
        "source_url": SOURCE_URL, "source_match": "exact_match", "deployment_block": 18389812,
        "bank_proxy": "0x82917471d087bf0b4e3ab7a4c9c4dfe3a1e495de",
        "bank_implementation_window": {"from_block": 18389843, "to_block_exclusive": 19169255},
        "pool_proxy": "0xa8987285e100a8b557f06a7889f79e0064b359f2",
        "pool_implementation": "0x7df0bc661b6a239ae2f41f9548f6b17f7bd8328b",
        "pool_upgrade_transaction": UPGRADE, "pool_upgrade_block": 18502357,
        "historical_vault_getter_at_pool_upgrade_block": "not_retrieved", "files": indexed,
    }
    prepared_assets = RUN / "prepared-assets/gym"
    prepared_assets.mkdir(parents=True, exist_ok=True)
    index = prepared_assets / "source-context.json"
    index.write_text(json.dumps(context, ensure_ascii=False, indent=2) + "\n")
    asset_base = f"datasets/test_cases/{CID}/description/assets/fixed/context-20261030-followup"
    additions.append({"source": str(index.relative_to(RUN)), "destination": asset_base + "/source-context.json", "sha256": sha(index)})
    for name in ["bscscan-proxy-upgrades-exa.txt", "bscscan-attack-tx-exa.txt"]:
        source = RUN / "gym" / name
        additions.append({"source": str(source.relative_to(RUN)), "destination": asset_base + "/evidence/" + name, "sha256": sha(source)})
    target_plan = RUN / "additional-files-plan.json"
    existing = json.loads(target_plan.read_text()) if target_plan.exists() else []
    existing = [item for item in existing if not item["destination"].startswith(f"datasets/test_cases/{CID}/")]
    target_plan.write_text(json.dumps(existing + additions, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"case_id": CID, "new_bank_sources": len(indexed), "new_files": len(additions)}, ensure_ascii=False))
