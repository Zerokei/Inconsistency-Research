"""Correct an overconfident fixed-review statement without changing source or GT."""
from pathlib import Path
import hashlib
import json
import shutil

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]
CID = "yaxis-m13"
CASE = ROOT / "datasets/test_cases" / CID


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


assert not (RUN / "applied.json").exists()
parent = json.loads((ROOT / "datasets/manifest.json").read_text())
paths = [ROOT / "datasets/manifest.json", ROOT / "datasets/ac_categories.json"] + [p for p in CASE.rglob("*") if p.is_file()]
baseline = {str(path.relative_to(ROOT)): {"sha256": sha(path), "bytes": path.stat().st_size} for path in sorted(paths)}
for path in paths:
    destination = RUN / "before" / path.relative_to(ROOT)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, destination)
dump(RUN / "baseline.json", {"registry_version": parent["registry_version"], "files": baseline})
path = CASE / "description/assets/fixed-version.json"
fixed = json.loads(path.read_text())
summary = "原 M-13 的 addStrategy/removeStrategy 修复及本地 setCap 目标 Vault 许可检查有效。setConverter 缺少同类目标检查，但现有证据未证明独立的安全影响，不能直接判为额外权限漏洞。setCap 的策略与目标 Vault 归属关系仍有待核实的隔离/记账影响；完整权限控制 TN 资格暂不确认。"
fixed["summary"] = summary
fixed["verification"] = {
    "method": "结合原 finding、修复 PR、公开评论及登记源码重新核对权限语义。",
    "results": [
        "Code4rena finding #50 和 PR #36 仅报告、修复 addStrategy/removeStrategy 的 Vault 许可检查；公开评论未裁决 setCap/setConverter 是否也需该检查。",
        "setCap 在另一 finding #1 中讨论过余额会计问题；该讨论不能当作 Vault 许可检查已被裁决的证据。",
        "setConverter 受 onlyStrategist 与 allowedConverters 限制；allowedVaults 撤销不会冻结既有 Vault 的退出路径。缺少目标检查本身不足以证明独立越权影响。",
        "本地 setCap 目标检查不等价于策略与 Vault 配对校验；该函数可提取策略资产并更新传入 Vault 的账目，错配参数的权限/资金隔离影响仍需单独确认。",
    ],
    "limitations": ["原 finding 修复确认不等于整个项目权限安全；也不能因相邻函数缺少相同 require 就判定其存在漏洞。", "未执行编译、EVM 验证或错配参数 PoC；完整权限 TN 结论保留为待核实。"],
}
fixed["authorization_review"]["tn_eligibility"] = "inconclusive"
fixed["authorization_review"]["reason"] = summary
fixed["authorization_review"]["assumptions"] = ["治理可信；strategist 的实际目标与策略操作边界按协议定义判断，不自动假设所有 setter 共用完全相同的许可政策。"]
fixed["references"].append({"url": "https://github.com/code-423n4/2021-09-yaxis-findings/issues/1", "title": "set cap breaks vault's Balance", "role": "related_finding", "supports": "setCap 曾有独立余额会计问题的讨论；不涉及 allowedVaults 检查的裁决。"})
for reference in fixed["references"]:
    if reference["role"] == "source_context":
        reference["supports"] = "Manager、Vault、策略和 Converter 的同版本源码与角色关系。"
dump(path, fixed)
dump(RUN / "applied.json", {"case_id": CID, "parent_registry_version": parent["registry_version"], "change": "confirmed setConverter authorization-gap claim corrected to unproven impact; whole-contract TN remains inconclusive", "solidity_modified": False, "classification_modified": False})
print(json.dumps({"case_id": CID, "tn_eligibility": "inconclusive", "solidity_modified": False}, ensure_ascii=False))
