from pathlib import Path
import hashlib
import json
import re
import shutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
CID = HERE.name
CASE = ROOT / "datasets/test_cases" / CID
OUT = HERE / "prepared/datasets/test_cases" / CID


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tokens(text):
    pattern = r'"(?:\\.|[^"\\])*"|\x27(?:\\.|[^\x27\\])*\x27|//[^\n]*|/\*[\s\S]*?\*/|[^\s]'
    return [s for s in re.findall(pattern, text) if not s.startswith(("//", "/*"))]


def main():
    assert not OUT.exists()
    shutil.copytree(CASE / "fixed", OUT / "fixed")
    detail = json.loads((CASE / "description/assets/fixed-version.json").read_text())
    files = []
    sources = []
    roots = []
    byte_checks = []
    versions = []
    bundles = [
        ("exchange-v5", "sourcify-exchange-v5.json", "0x3f9da045b0f77d707ea4061110339c4ea8ecfa70", 13707640, ""),
        ("royalty-registry", "sourcify-royalty.json", "0x40a863955742dd6cfc873a7d69dc85113fa8085f", 2708092, "context/registries/"),
        ("cancellation-registry", "sourcify-cancellation.json", "0x522149e80bcef74de8592a48a4698e195c38ad37", 3387027, "context/registries/"),
    ]
    for name, evidence, address, block, prefix in bundles:
        packet = json.loads((HERE / "evidence" / evidence).read_text())
        assert int(packet["chainId"]) == 10 and packet["address"].lower() == address
        assert int(packet["deployment"]["blockNumber"]) == block
        version = {"chain": 10, "address": address, "block_number": block,
                   "source_verification": f"Sourcify v2: match={packet['match']}; creationMatch={packet['creationMatch']}; runtimeMatch={packet['runtimeMatch']}",
                   "verification": "部署元数据绑定的源代码版本；配置关系另记录历史区块快照，不将 match 写为 exact_match。"}
        versions.append(version)
        url = f"https://sourcify.dev/server/v2/contract/10/{address}?fields=sources,deployment,proxyResolution,metadata"
        units = []
        for unit, value in packet["sources"].items():
            raw = value["content"].encode()
            relative = prefix + unit
            path = OUT / "fixed" / relative
            existed = path.exists()
            if existed:
                old = path.read_bytes()
                assert tokens(old.decode()) == tokens(raw.decode()), unit
                byte_checks.append({"path": relative, "exact_bytes": old == raw,
                                    "solidity_tokens_equal": True, "upstream_sha256": sha(raw),
                                    "preserved_dataset_sha256": sha(old)})
                content = old
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
                content = raw
            dataset_path = f"datasets/test_cases/{CID}/fixed/{relative}"
            row = {"path": "../fixed/" + relative, "upstream_path": unit, "source_url": url,
                   "sha256": sha(content), "line_count": len(content.decode().splitlines()),
                   "source_version": {"chain": 10, "address": address, "block_number": block}}
            if not existed:
                row["role"] = "authorization_context"
            if content != raw:
                row.update({"provenance": "verified_source_whitespace_normalized",
                            "upstream_content_sha256": sha(raw),
                            "normalization": "保留原登记文本；与 Sourcify 原文的 Solidity token 序列一致，仅空白与注释排版不同。"})
            files.append(row)
            sources.append({"path": dataset_path, "sha256": sha(content), "line_count": row["line_count"],
                            "upstream_path": unit, "source_version": row["source_version"], "source_url": url})
            units.append({"source_unit_path": unit, "dataset_path": dataset_path, "sha256": sha(content)})
        settings = packet["metadata"]["settings"]
        roots.append({"name": name, "solidity": packet["metadata"]["compiler"]["version"],
                      "entry_points": list(settings["compilationTarget"]), "effective_remappings": settings.get("remappings", []),
                      "optimizer": settings.get("optimizer"), "evm_version": settings.get("evmVersion"), "source_units": units})
    wiring = json.loads((HERE / "evidence/historical-wiring.json").read_text())
    assert len(wiring["observations"]) == 7
    assert all("result" in row for row in wiring["observations"])
    context = {"schema_version": 1, "case_id": CID, "source_files": sources, "versions": versions, "compiler_roots": roots,
               "role_wiring": {
                   "exchange": "ExchangeV5 继承 Ownable、Pausable、ReentrancyGuard。owner 管理 Registry、maker wallet、暂停状态及遗留 ETH。setRoyalty 查询 NFT 合约的 owner 身份；cancelPreviousSellOrders 使用 seller 或 Exchange owner 身份。Registry 调用方为 ExchangeV5 地址。",
                   "registries": "ExchangeRegistry 与 CancellationRegistry 的 addRegistrant/removeRegistrant 仅 owner；写入版税、撤单状态只允许 registrants。ExchangeV5 调用 Registry 时，Registry 的 caller 为 ExchangeV5。"},
               "configuration_observation": {"chain": 10, "block_number": 14000000,
                   "block_hash": wiring["header"]["result"]["hash"], "exchange": bundles[0][2],
                   "owner": "0xec1557a67d4980c948cd473075293204f4d280fd", "paused": False,
                   "royalty_registry": bundles[1][2], "cancellation_registry": bundles[2][2],
                   "registry_owner": "0xec1557a67d4980c948cd473075293204f4d280fd",
                   "exchange_is_registrant_in_both": True,
                   "exchange_storage_slots": {"owner_and_paused": 0, "royalty_registry": 5, "cancellation_registry": 6},
                   "registrant_mapping_slot": 1, "registrant_storage_key": wiring["mapping_slot"]},
               "source_text_binding": byte_checks}
    dump(OUT / "description/assets/fixed/source-context.json", context)
    detail["checked_at"] = "2026-10-30"
    detail["versions"] = versions
    detail["files"] = files
    detail["sources_reviewed"] = len(files)
    detail["summary"] = "已补齐 ExchangeV5 完整导入链及实际配置的两个 Registry 实现，原 ERC-20 未授权扣款路径已关闭。但签名域仅含 name/version，未绑定 chainId/verifyingContract；跨同域部署重放的授权范围尚未确认，本案暂不作为严格 TN。"
    for _, evidence, address, _, _ in bundles[1:]:
        detail["references"].append({"url": f"https://sourcify.dev/server/v2/contract/10/{address}?fields=sources,deployment,proxyResolution,metadata",
                                     "title": "Quix V5 配置的 Registry 源码与部署", "role": "source_context", "supports": "实际配置的 Registry 实现与 onlyOwner/onlyRegistrants 约束；Sourcify 为 match，非 exact_match。"})
    detail["search_log"] = [{"query": "核对固定版本的完整源码与 Registry 接线", "url": files[0]["source_url"], "outcome": "完整来源、版本、源码身份及配置范围见 references、versions、files 与中性 source-context。"}]
    detail["verification"] = {"method": "以 Sourcify 完整源包补齐 imports，并在 Optimism 历史区块 14000000 读取配置与 Registry 授权。",
        "results": ["ExchangeV5 编译根 16 个 source units，两个 Registry 各自为完整扁平源码；保留原三份 fixed 的文本与 SHA。",
                    "历史配置中两个 Registry 均登记 ExchangeV5 为 registrant，三份合约 owner 一致。",
                    "原三份文本与重新取得的 Sourcify 源文 token 序列一致，差异仅空白/注释排版；已明确标注，未宣称原文件字节与 Sourcify 原文相同。"],
        "limitations": ["Registry 的 Sourcify 等级是 match，非 exact_match。", "签名域未绑定链与 Exchange 地址；若另一同域部署可操作同一 seller 的同地址 NFT/相同 tokenId 并已获其授权，卖单可能重放。未定位并验证第二部署，不将其记作已实现的攻击。", "本次为静态权限复核与只读链上配置取证，未编译或执行 EVM。", "不宣称该合约当前仍营业。"]}
    detail["authorization_review"] = {"checked_at": "2026-10-30", "reviewer_type": "agent", "scope": "registered_fixed_contract_authorization",
        "tn_eligibility": "inconclusive", "assumptions": ["Exchange/Registry owner 与获准 registrants 按设计可信。", "NFT 合约实现标准 ERC721/ERC1155 与真实 owner 身份语义。"],
        "reason": "源码与 Registry 上下文已齐，原 ERC-20 付款越权路径已修复；但 EIP-712 domain 未绑定 chainId/verifyingContract，跨部署重放边界仍需确认，因此不自动提升为严格 TN。"}
    dump(OUT / "description/assets/fixed-version.json", detail)
    dump(HERE / "result.json", {"case_id": CID, "original_file_count": 3, "fixed_file_count": len(files), "new_source_files": len(files)-3,
        "source_unit_counts": {r["name"]: len(r["source_units"]) for r in roots}, "import_closure_complete": True,
        "tn_eligibility": "inconclusive", "source_text_binding": byte_checks,
        "reviewed_paths": ["ExchangeV5 public/admin functions, inherited Ownable/Pausable/ReentrancyGuard/ECDSA", "both Registry onlyOwner/onlyRegistrants and all writes", "historical registry identity and actual Exchange registrant bindings"],
        "remaining_assumptions": detail["authorization_review"]["assumptions"], "compile_or_evm_run": False})
    print(json.dumps({"case_id":CID,"files":len(files),"new":len(files)-3,"eligibility":detail["authorization_review"]["tn_eligibility"]}))


if __name__ == "__main__":
    main()
