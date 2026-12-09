"""Register an exact, coherent upstream source bundle; preserve the previous bundle."""
from pathlib import Path
import hashlib
import json
import shutil
from check_imports import check_root

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]
CID = "pooltogether-prize-m6"
CASE = ROOT / "datasets/test_cases" / CID
ASSET = CASE / "description/assets/fixed/remediation-20261030"
PREPARED = RUN / "prepared"


def read(path):
    return json.loads(path.read_text())


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def key(item):
    return item["repository"], item["commit"], item["upstream_path"]


assert not (RUN / "applied.json").exists()
baseline = read(RUN / "baseline.json")
assert sha(ROOT / "datasets/manifest.json") == baseline["manifest_sha256"]
old = read(CASE / "description/assets/fixed-version.json")
pool = read(RUN / "prize-pool/handoff.json")
callers = read(RUN / "vault-claimer/handoff.json")
resolved = read(RUN / "vault-claimer/resolved-compiler-roots.json")
assert all(not root["unresolved_imports"] for root in resolved["compiler_roots"])
clearance = read(RUN / "scope/registration-clearance.json")
assert clearance["status"] == "passed"
for checked in clearance["checked_manifests"]:
    assert sha(RUN / checked["path"]) == checked["sha256"]
assert all(not check_root(root)["errors"] for root in resolved["compiler_roots"])
records = {}
copies = {}


def register(item, source, destination):
    data = source.read_bytes()
    assert hashlib.sha256(data).hexdigest() == item["sha256"], str(source)
    assert len(data.decode().splitlines()) == item["line_count"]
    blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    assert blob == item["git_blob_sha"], str(source)
    identity = key(item)
    if identity in records:
        assert records[identity]["sha256"] == item["sha256"]
        return records[identity]
    record = {name: item[name] for name in ["repository", "commit", "upstream_path", "source_url", "sha256", "line_count", "git_blob_sha"]}
    record.update(path="../fixed/" + destination, role="primary" if destination == "PrizePool.sol" else "source_context")
    assert destination not in copies
    records[identity] = record
    copies[destination] = source
    return record


for item in pool["files"]:
    unit = item["source_unit_path"]
    destination = unit[4:] if unit.startswith("src/") else unit
    register(item, RUN / "prize-pool/sources" / item["local_path"], destination)
for compiler_root in resolved["compiler_roots"]:
    for item in compiler_root["files"]:
        project = {"GenerationSoftware/pt-v5-vault": "vault", "GenerationSoftware/pt-v5-claimer": "claimer"}.get(item["repository"])
        destination = "context/" + project + "/" + item["upstream_path"] if project else "context/dependencies/" + item["repository"] + "/" + item["commit"] + "/" + item["upstream_path"]
        register(item, RUN / item["local_path"], destination)

roots = [{
    "name": "prize-pool", "repository": pool["snapshot"]["repository"],
    "commit": pool["snapshot"]["commit"], "entry_points": ["src/PrizePool.sol"],
    "upstream_remappings": (RUN / "prize-pool/remappings.txt").read_text().splitlines(),
    "source_units": [{"source_unit_path": item["source_unit_path"], "dataset_path": str((CASE / "description" / records[key(item)]["path"]).resolve().relative_to(ROOT)), "sha256": item["sha256"]} for item in pool["files"]],
}]
for compiler_root in resolved["compiler_roots"]:
    unique_units = {}
    for item in compiler_root["files"]:
        unit = {"source_unit_path": item["source_unit_path"], "dataset_path": str((CASE / "description" / records[key(item)]["path"]).resolve().relative_to(ROOT)), "sha256": item["sha256"]}
        if unit["source_unit_path"] in unique_units:
            assert unique_units[unit["source_unit_path"]] == unit
        unique_units[unit["source_unit_path"]] = unit
    roots.append({name: value for name, value in compiler_root.items() if name not in {"files", "unresolved_imports"}} | {
        "repository": "GenerationSoftware/pt-v5-" + compiler_root["name"],
        "commit": callers["coherent_snapshot"][compiler_root["name"]],
        "entry_points": ["src/Vault.sol", "src/VaultFactory.sol"] if compiler_root["name"] == "vault" else ["src/Claimer.sol"],
        "source_unit_count": len(unique_units),
        "source_units": list(unique_units.values()),
    })
context = {
    "schema_version": 1, "case_id": CID, "kind": "upstream_source_context",
    "snapshot_date": "2023-08-30",
    "identity": "Official post-mitigation prod-deploy-1 source chain; repository snapshots, not deployed-instance identities.",
    "project_chain": callers["coherent_snapshot"],
    "source_files": [dict(item, dataset_path=str((CASE / "description" / item["path"]).resolve().relative_to(ROOT))) for item in records.values()],
    "compiler_roots": roots,
    "compiler_root_note": "Source units are resolved per repository root with its pinned dependency versions. Shared physical files may have different source-unit aliases. Keep roots separate. The upstream remappings are provenance; use the resolved source-unit maps when reading the bundle.",
    "archive": "pr31-archive/fixed-version.json",
}
dump(PREPARED / "source-context.json", context)

fixed = dict(old)
fixed.update(checked_at="2026-10-30", status="verified", summary=(
    "已沿原审计及项目修复仓库补齐 Vault、Claimer 与依赖。当前采用项目 2023-08-30 的 prod-deploy-1 后续源码链：Claimer@1fd9899106c73c4272d982bceec0615eedf7f31f → Vault@375f110e78542956bc38259f8df93c0b63c2ec1b → PrizePool@10365960d9d4e087afd62b6d19a7ad9f69450557，各连接均由直接 gitlink 固定。"
    "该 PrizePool 的 setDrawManager 为 onlyOwner，阻止普通调用者抢配；owner 可以更换 manager，不能沿用旧 PR31 的一次性 immutable deployer 描述。"
    "当前调用链未发现额外未授权调用路径；结论以可信 owner/DrawManager、正确接线和合理费用配置为范围。同提交测试使用 50% 的不可变领取费用上限；源码没有强制上限低于 100%。"
    "此包晚于 mitigation review 截止时间，是官方后续源码，不宣称它是审计快照或具体链上部署。原 PR31 的 42 份源码及原记录已完整归档。"
), files=list(records.values()))
fixed["search_log"] = old["search_log"] + [{
    "query": "Original audit scope, mitigation repositories and exact post-mitigation gitlink chain",
    "url": "https://github.com/GenerationSoftware/pt-v5-claimer/tree/1fd9899106c73c4272d982bceec0615eedf7f31f",
    "outcome": "确认 2023-08-30 Claimer→Vault→PrizePool 的精确 gitlink，补齐实际 caller 与各编译根依赖；修正此前要求范围外 DrawManager 源码及瞬时 PR31 精确配对的阻塞判断。历史检索结果按当时版本保留，当前结论以本次记录为准。",
}]
for reference in fixed["references"]:
    if "/06d2eee" in reference["url"]:
        reference["supports"] = "历史 PR31 源码来源；当前已归档，现用官方后续配套源码链，不能将旧语义套到当前版本。"
new_refs = [
    ("https://github.com/GenerationSoftware/pt-v5-claimer/tree/1fd9899106c73c4272d982bceec0615eedf7f31f", "Claimer official post-mitigation snapshot", "Claimer 源码及直接 Vault gitlink。"),
    ("https://github.com/GenerationSoftware/pt-v5-vault/tree/375f110e78542956bc38259f8df93c0b63c2ec1b", "Vault official post-mitigation snapshot", "Vault 源码及直接 PrizePool/TwabController gitlink。"),
    ("https://github.com/GenerationSoftware/pt-v5-prize-pool/tree/10365960d9d4e087afd62b6d19a7ad9f69450557", "PrizePool official post-mitigation snapshot", "当前 onlyOwner 配置权限及按 msg.sender 隔离 vault 的源码。"),
    ("https://github.com/GenerationSoftware/pt-v5-claimer/blob/1fd9899106c73c4272d982bceec0615eedf7f31f/test/Claimer.t.sol", "Same-snapshot Claimer test fixture", "同版本项目测试使用 0.5e18 即 50% 的最大费用比例；不是生产参数证明。"),
    ("https://github.com/GenerationSoftware/pt-v5-vault/pull/40", "Vault PR40 removes sponsorWithPermit", "当前 Vault 已移除此前不安全的 sponsorWithPermit 入口。"),
]
fixed["references"] += [{"url": url, "title": title, "role": "source_context", "supports": supports} for url, title, supports in new_refs]
versions = sorted({(item["repository"], item["commit"]) for item in records.values()})
fixed["versions"] = [{
    "repository": "https://github.com/" + repository, "commit": commit,
    "chain": None, "address": None, "block_number": None,
    "verification": "官方固定提交源码；按各 compiler root 的 gitlink/remapping 保留版本身份，逐文件 SHA-256 与 Git blob 相符。完整配对证据见本案 remediation-20261030 附件。",
} for repository, commit in versions]
fixed["verification"] = {
    "method": "核对原 finding 与修复 PR 的沿革；复核官方后续提交链、完整调用方、角色实现及递归导入；逐文件核对 upstream Git blob、SHA-256 和行数。独立 agent 复核调用链及来源范围。",
    "results": [
        "当前 PrizePool.setDrawManager 受 onlyOwner 限制且拒绝零地址；owner 可再次配置。withdrawReserve/closeDraw 受 onlyDrawManager 限制。原 M-06 的普通调用者抢配路径已关闭。",
        "PrizePool 使用 msg.sender 作为 vault 身份计算中奖资格及领取记账；TwabController 使用调用者自己的 vault 命名空间。",
        "Vault.claimPrize 受 onlyClaimer 限制，owner 才能更换 Claimer；默认收款人为 winner，hook 只能由 winner 为自己设置。",
        "Claimer.claimPrizes 对外开放，但领取费用由合约按不可变配置和算法计算；外部 caller 的最低费用参数不能抬高费用，不能绕过 Vault 的配置角色。",
        "Vault.depositWithPermit 将签名资产来源与份额接收方绑定为同一 owner；当前版本已移除 sponsorWithPermit；mintYieldFee 使用固定收益收款方。",
        "同提交 Claimer 测试采用 50% 最大费用比例，源码未强制小于 100%；达到或超过 100% 的部署配置可能让整份奖品成为领取费用，属于显式配置边界，未发现 caller 自行提高不可变上限的路径。",
        "原 July 审计和 mitigation review 将未完成的 Draw Auction 置于范围之外，按可信特权 DrawManager 处理；不再因缺少该组件或生产部署证明而判本案 caller 源码不足。",
        f"当前登记 {len(records)} 份不可变来源 Solidity 文件，并保留独立编译根映射；历史 PR31 的 42 份源码及原 metadata 完整归档。",
    ],
    "limitations": [
        "审查范围是所选官方后续源码链与上述角色信任边界，不是对所有配置、外围协议或经济逻辑的完整安全保证。",
        "未绑定具体链上部署和实际构造参数；50% 来自同版本测试 fixture，不能宣称是生产部署值。",
        "未运行 Solidity 编译、项目测试或 EVM 回放；导入闭包及源码身份的静态核对不等于编译成功。",
    ],
}
fixed["source_context"] = "assets/fixed/remediation-20261030/source-context.json"
fixed["source_selection"] = {
    "kind": "official_post_mitigation_source_bundle",
    "selected_snapshot_date": "2023-08-30",
    "original_fix_commit": "06d2eee7c7530a12629ef7eb44bf392ae2713343",
    "original_fix_archive": "assets/fixed/remediation-20261030/pr31-archive/archive-index.json",
    "mitigation_review_snapshot": False,
    "deployed_instance_proven": False,
}
fixed["authorization_review"] = {
    "status": "caller_context_completed",
    "source_path_result": "no_additional_unauthorized_call_path_found_under_stated_assumptions",
    "scope": "PrizePool / Vault / Claimer / TwabController source call paths; trusted owner and scoped DrawManager; intended sub-100% fee configuration (same-commit fixture: 50%).",
    "negative_case_use": "eligible_under_explicit_source_and_configuration_scope",
    "configuration_boundary": "Claimer immutable maxFeePortionOfPrize is not restricted below 1e18 by constructor; >=100% settings must not be silently included in this negative-case scope.",
    "review_artifact": "assets/fixed/remediation-20261030/authorization-review.json",
}
fixed["sources_reviewed"] = len({item["source_url"] for item in records.values()} | {item["url"] for item in fixed["references"]})
fixed["sources_reviewed_basis"] = "当前不可变来源源码 URL 与已核对历史/当前参考 URL 去重；历史搜索日志按当时事实保留，不作为当前尚缺上下文的判断。"
dump(PREPARED / "fixed-version.json", fixed)
dump(PREPARED / "copy-plan.json", {destination: str(source.relative_to(RUN)) for destination, source in copies.items()})

# Only now mutate the current dataset, after the entire plan has been checked.
assert not ASSET.exists()
archive = ASSET / "pr31-archive"
shutil.copytree(CASE / "fixed", archive / "source-files")
shutil.copyfile(CASE / "description/assets/fixed-version.json", archive / "fixed-version.json")
for item in old["files"]:
    relative = Path(item["path"]).relative_to("../fixed")
    assert sha(archive / "source-files" / relative) == item["sha256"]
dump(archive / "archive-index.json", {
    "kind": "superseded_upstream_source_bundle", "case_id": CID,
    "original_metadata": "fixed-version.json",
    "path_note": "The archived metadata retains its historical paths. Use this index to locate the archived bytes.",
    "files": [{"original_path": item["path"], "archived_path": "source-files/" + str(Path(item["path"]).relative_to("../fixed")), "sha256": item["sha256"]} for item in old["files"]],
})
for destination, source in copies.items():
    target = CASE / "fixed" / destination
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
for path in (CASE / "fixed").rglob("*"):
    if path.is_file() and str(path.relative_to(CASE / "fixed")) not in copies:
        path.unlink()
shutil.copyfile(PREPARED / "fixed-version.json", CASE / "description/assets/fixed-version.json")
shutil.copyfile(PREPARED / "source-context.json", ASSET / "source-context.json")
for source, destination in [
    ("scope/post-mitigation-chain.json", "evidence/post-mitigation-chain.json"),
    ("scope/source-snapshot.json", "evidence/audit-scope.json"),
    ("scope/integration-scope-review.json", "evidence/integration-scope-review.json"),
    ("scope/registration-clearance.json", "evidence/registration-clearance.json"),
    ("scope/vault-pr40.json", "evidence/vault-pr40.json"),
    ("prize-pool/claimer-fee-config-research.json", "evidence/claimer-fee-config.json"),
    ("prize-pool/Claimer.t.sol", "evidence/Claimer.t.sol"),
    ("prize-pool/vault-claimer-independent-review.json", "authorization-review.json"),
    ("prize-pool/analysis.json", "evidence/prize-pool-review.json"),
    ("vault-claimer/resolved-compiler-roots.json", "evidence/resolved-compiler-roots.json"),
]:
    target = ASSET / destination
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(RUN / source, target)
dump(RUN / "applied.json", {
    "case_id": CID, "primary_commit": pool["snapshot"]["commit"],
    "old_source_count": len(old["files"]), "new_source_count": len(records),
    "compiler_roots": [root["name"] for root in roots],
    "old_source_archive": str(archive.relative_to(ROOT)),
    "local_solidity_edits": False,
})
print(json.dumps(read(RUN / "applied.json"), ensure_ascii=False))
