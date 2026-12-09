"""Register exact historical external implementations without copying buggy Astrid."""

from pathlib import Path
import hashlib
import json

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]
CID = "dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report"
BLOCK = 18448168
ROLES = {
    "0x5d25eef8cfedaa47d31fe2346726de1c21e342fb": "StrategyManager",
    "0xf97e97649da958d290e84e6d571c32f4b7f475e4": "DelegationManager",
    "0xef31c292801f24f16479dd83197f1e6aebb8d6d8": "Slasher",
    "0xdfda04f980be6a64e3607c95ca26012ab9aa46d3": "StrategyBaseTVLLimits",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    base = RUN / "astrid"
    manifest = json.loads((base / "sources/source-manifest.json").read_text())
    contracts = {record["address"].lower(): record for record in manifest["contracts"]}
    observations = json.loads((base / "chain-observations.json").read_text())
    data = json.loads((RUN / "before/datasets/test_cases" / CID / "description/assets/fixed-version.json").read_text())
    additions = []
    groups = []
    for address, role in ROLES.items():
        contract = contracts[address]
        assert all(contract[field] == "exact_match" for field in ["match", "creationMatch", "runtimeMatch"])
        url = f"https://sourcify.dev/server/v2/contract/1/{address}?fields=sources,metadata,deployment,proxyResolution"
        version = {"chain": 1, "address": address, "block_number": BLOCK}
        data["versions"].append({**version, "role": "authorization_context", "contract": role, "source_verification": "Sourcify creation/runtime exact_match", "verification": "Astrid 攻击区块的 getter 与代理 EIP-1967 slot 绑定此外部实现；作为 fixed 源码调用边界的历史协议上下文，不声称 fixed 提交已部署到事故代理。"})
        root = f"fixed/context/chain-1/{address}"
        entries = []
        for item in contract["sources"]:
            source = base / "sources" / address / item["path"]
            assert sha(source) == item["sha256"]
            count = len(source.read_text().splitlines())
            relative = f"{root}/{item['path']}"
            entry = {"path": "../" + relative, "upstream_path": item["path"], "source_url": url, "sha256": item["sha256"], "line_count": count, "role": "authorization_context", "source_version": version}
            data["files"].append(entry)
            entries.append({**entry, "registered_path": relative, "compiler_source_path": item["path"]})
            additions.append({"source": str(source.relative_to(RUN)), "destination": f"datasets/test_cases/{CID}/{relative}", "sha256": item["sha256"]})
        groups.append({"address": address, "contract": role, "block_number": BLOCK, "source_url": url, "source_match": "exact_match", "compiler_source_root": root, "compiler_version": contract["metadata"]["compiler"]["version"], "compiler_settings": contract["metadata"]["settings"], "files": entries})
        data["references"].append({"url": url, "title": f"{role} 攻击时实现的 exact-match 编译输入", "role": "source_context", "supports": "历史代理实现已由同区块 storage 读取绑定；完整编译输入作为外部调用授权上下文。"})
    data["checked_at"] = "2026-10-30"
    data["sources_reviewed"] += 4
    data["summary"] = "原伪造 restaked 凭证漏洞已由 withdraw、处理和 claim 的身份映射校验修复。本轮通过攻击区块 18448168 的历史 getter/storage 定位了真实受害代理、Delegator、凭证代币及 EigenLayer 管理器和策略实现，补入四类外部实现的 80 份 exact-match 编译源码；Delegator 与 RestakedETH 两份项目源码和历史实现逐字节一致。在已复核源码调用路径及设计中的受信任角色边界内，未发现额外权限问题。"
    v = data["verification"]
    v["method"] += " 本轮通过历史公开 RPC getter/storage 和 Sourcify exact-match 编译输入补齐外部实现，由另一 agent 独立复核其 deposit、queue、complete、withdrawer 与策略授权边界；不标为人工审核。"
    v["results"].extend([
        "受害代理为 0xbAa87546cF87b5De1b0b52353A86792D40b8BA70；攻击区块 EIP-1967 implementation 为 0x4d5b4b9ccf52bbcfe7b71b3038d8577293779e0c。登记地址 0xa9f08…是另一源码合约，并非该受害代理；不修改原样本身份。",
        "同区块读取了 StrategyManager、DelegationManager、Slasher、三种 strategy、两个 Delegator 和三种 RestakedETH 代理的绑定及实现；中性来源索引见 assets/fixed/context-20261030-followup/source-context.json。",
        "固定项目 Delegator.sol 与历史实现 0x0e71…61d1、RestakedETH.sol 与历史实现 0x39f3…4ccb 的主源码逐字节相同，原 fixed 文件字节保持不变。",
        "新增四个 EigenLayer 实现的 80 份编译源单元，各自编译根和 remappings 独立保留；旧漏洞 AstridProtocol 实现 0xa9f08…及 0x4d5b…未放入 fixed。",
        "StrategyManager 的 deposit 使用 caller 资产；queue/complete 与 withdrawer 校验、Strategy 的 onlyStrategyManager、Delegator 的 ASTRID_ROLE 和 RestakedETH 的 MINTER_ROLE 未给出普通调用者动用协议或 Delegator 资产的绕过路径。",
    ])
    v["limitations"] = [
        "MINTER_ROLE 可 mint/burn 指定账户余额、治理可配置映射并升级，属于设计中受信任角色能力；本轮未将角色能力本身认定为漏洞。",
        "外部实现绑定来自攻击区块；尚未证明 fixed 项目提交实际部署到原事故代理，此部署历史限制不再作为已复核源码路径的 caller 缺口。",
        "本轮为源码、历史只读 RPC 和验证来源复核，未执行本地 EVM fork 或广播交易；结论不覆盖所有外部协议行为及未来升级。",
    ]
    data["search_log"].append({"query": "通过 Astrid 攻击区块历史配置定位外部调用地址、实现与 exact-match source", "url": "https://etherscan.io/tx/0x8af9b5fb3e2e3df8659ffb2e0f0c1f4c90d5a80f4f6fccef143b823ce673fb60", "outcome": "成功读取攻击区块的配置与实现 slot；补齐四种 EigenLayer 实现源码并完成独立权限复核。原始请求/响应及明确标注的请求复原记录保存于 " + str(RUN.relative_to(ROOT)) + "/astrid。"})
    data["authorization_review"] = {"schema_version": 1, "checked_at": "2026-10-30", "status": "no_additional_issue_found", "scope": "fixed_project_source_and_historical_eigenlayer_call_boundaries", "pending_user_confirmation": False, "reviewer_type": "agent", "run": str(RUN.relative_to(ROOT)), "external_context_block": BLOCK, "fixed_commit_deployment_to_victim_proxy": "not_asserted", "assumptions": ["治理、ASTRID_ROLE、MINTER_ROLE 等角色按协议设计受信任。"]}
    output = RUN / "prepared-chain"
    output.mkdir(exist_ok=True)
    (output / (CID + ".json")).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    context = {"schema_version": 1, "case_id": CID, "chain_id": 1, "reference_block": BLOCK, "bindings": observations["attack_block_18448168_bindings"], "scope": "historical_external_protocol_context_for_fixed_source_review", "fixed_commit_deployment_to_victim_proxy": "not_asserted", "compiler_inputs": groups, "import_resolution": "每个 compiler_source_root 为独立输入，使用各自 compiler_settings.remappings；保留精确 source unit 名称，不混用 Git 项目的标准依赖。", "project_source_comparison": {"Delegator.sol": "byte_identical_to_historical_implementation_0x0e71a63a94ce1792c4cd13a5003258c1bcab61d1", "RestakedETH.sol": "byte_identical_to_historical_implementation_0x39f3e1a8cfb38e750732d1e99c76979f91574ccb"}}
    def rebase_evidence(value):
        if isinstance(value, dict):
            return {key: rebase_evidence(child) for key, child in value.items()}
        if isinstance(value, list):
            return [rebase_evidence(child) for child in value]
        if isinstance(value, str) and value.startswith("rpc-") and value.endswith(".json"):
            return "evidence/" + value
        return value
    context["bindings"] = rebase_evidence(context["bindings"])
    context["bindings"]["source_bundle_manifest"] = "evidence/sources/source-manifest.json"
    context["bindings"]["request_record"] = {"path": "evidence/rpc-attack-block-request-reconstruction.json", "provenance": "reconstructed exact params; not raw request file"}
    context["source_bundle_manifest_archive"] = str(RUN.relative_to(ROOT)) + "/astrid/sources/source-manifest.json"
    context["evidence_archive_root"] = str(RUN.relative_to(ROOT)) + "/astrid"
    context["evidence_archive_path_rule"] = "evidence/source-chain-map.json 中的归档相对路径以 evidence_archive_root 为根；本索引内 rpc 响应路径则相对于本索引。"
    assets = RUN / "prepared-assets/astrid"
    assets.mkdir(parents=True, exist_ok=True)
    index = assets / "source-context.json"
    index.write_text(json.dumps(context, ensure_ascii=False, indent=2) + "\n")
    asset_root = f"datasets/test_cases/{CID}/description/assets/fixed/context-20261030-followup"
    additions.append({"source": str(index.relative_to(RUN)), "destination": asset_root + "/source-context.json", "sha256": sha(index)})
    # Preserve requests and raw responses, including explicitly labelled request reconstruction.
    for source in sorted(base.glob("rpc-*.json")):
        additions.append({"source": str(source.relative_to(RUN)), "destination": asset_root + "/evidence/" + source.name, "sha256": sha(source)})
    for source in [base / "source-chain-map.json", base / "delegator-restakedeth-fixed-source-comparison.json"]:
        additions.append({"source": str(source.relative_to(RUN)), "destination": asset_root + "/evidence/" + source.name, "sha256": sha(source)})
    # The archived raw responses embed all source-unit text. Historical buggy
    # Astrid is retained only as provenance here, never as a fixed source file.
    for source in sorted((base / "sources").glob("*.json")):
        additions.append({"source": str(source.relative_to(RUN)), "destination": asset_root + "/evidence/sources/" + source.name, "sha256": sha(source)})
    target = RUN / "additional-files-plan.json"
    existing = json.loads(target.read_text()) if target.exists() else []
    existing = [item for item in existing if not item["destination"].startswith(f"datasets/test_cases/{CID}/")]
    target.write_text(json.dumps(existing + additions, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"case_id": CID, "added_solidity": sum(len(x["files"]) for x in groups), "new_files": len(additions)}, ensure_ascii=False))
