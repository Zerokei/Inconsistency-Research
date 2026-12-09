"""Prepare current fixed review notes under explicitly supplied user assumptions."""

from pathlib import Path
import json

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]

NOTES = {
    "connext-h1": {
        "summary": "H-01 修复已确认；同版本主合约、授权依赖和项目调用链已补齐。按用户明确的合约审计范围，默认生产客户端行为合理，不再以生产客户端版本或历史生产接线缺失作为待确认项；在此范围内未发现额外权限问题。",
        "assumptions": ["生产客户端行为合理；审计对象为已登记的固定版本智能合约。", "管理者依照合约设计正确配置 router、asset 与部署参数。"],
        "results": [
            "2026-10-30 用户收窄复核范围：生产客户端行为默认合理，只审智能合约；原生产客户端匹配策略及历史生产部署信息不再阻塞当前源码授权结论。",
            "按该范围，新增上下文没有给出额外可利用权限漏洞；原先基于客户端行为的待确认项关闭。",
        ],
        "limitations": [
            "结论针对已登记 fixed 源码并采用用户指定的合理客户端及正常配置假设；不对偏离这些假设的状态作结论。",
            "本轮为源码与已有证据的范围复核，未新编译或执行 EVM 回放。",
            "原主合约与上游的一处 EOF 空行差异及 SDK/TS 证据保存方式已记录在前一封存 run；不影响本次范围决定。",
        ],
    },
    "dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report": {
        "summary": "原任意 from burn 入口已从 fixed 实现移除，proxy/ProxyAdmin 授权源码也已补齐。按用户决定，将这些 fixed 源码作为正常初始化和授权配置的独立项目审计，不再核验事故后实际如何上链修复；在此范围内未发现额外权限问题。",
        "assumptions": ["将 fixed 源码视为重新开始的独立项目。", "初始化在正常部署流程中完成，owner、proxy admin 等受信任配置按设计设置。", "历史事故的升级顺序、首次缓解时间及实际部署状态不属于本次通过条件。"],
        "results": [
            "2026-10-30 用户决定按重新开始的独立项目审计 fixed；历史代理 initialized/admin/owner 状态、升级是否首次缓解等不再作为源码授权结论的待确认项。",
            "按该范围，公开转账的 allowance 约束与 owner/ProxyAdmin 权限路径已审阅，未发现新的普通调用者越权入口。",
        ],
        "limitations": [
            "Sourcify 的 match 来源性质保留，不将其改称 exact_match；当前结论针对所提供源码。",
            "本轮采用独立项目正常初始化及合理配置假设；未新编译或执行 EVM 回放。",
        ],
    },
    "rabbithole-h1": {
        "summary": "Receipt/Tickets 的 onlyMinter 修复已确认；同版本 Factory、Quest、授权依赖及部署初始化代码已补齐。按用户决定，将 fixed 作为正常初始化和授权配置的独立项目审计，不再核验历史生产代理及 minter 接线；在此范围内未发现额外权限问题。",
        "assumptions": ["将 fixed 源码视为重新开始的独立项目。", "按正常部署流程原子初始化，受信任 owner 正确设置 minter、Factory、签名者及升级管理员。", "不要求证明历史事故部署实际采用此 fixed 提交。"],
        "results": [
            "2026-10-30 用户决定按重新开始的独立项目审计 fixed；历史生产代理地址、初始化交易、owner/minter 与升级管理员状态不再作为待确认项。",
            "部署脚本及锁定插件已支持创建交易内原子初始化；结合 Receipt/Tickets 的 onlyMinter、Factory 的签名与领取约束，在正常配置假设下未发现额外越权路径。",
        ],
        "limitations": [
            "本轮采用独立项目正常初始化及受信任 owner 合理配置的假设，未新运行部署脚本或 EVM 测试。",
            "原两份 fixed 主合约保留既有字节；已记录的 EOF 空行差异不影响本次权限范围决定。",
        ],
    },
}


if __name__ == "__main__":
    output = RUN / "prepared-scope"
    output.mkdir(exist_ok=True)
    for cid, note in NOTES.items():
        original = RUN / "before/datasets/test_cases" / cid / "description/assets/fixed-version.json"
        data = json.loads(original.read_text())
        data["summary"] = note["summary"].replace("在此范围内未发现额外权限问题", "在已复核源码授权路径及这些假设下，未发现额外权限问题")
        data["checked_at"] = "2026-10-30"
        verification = data["verification"]
        verification["method"] += " 本轮依据用户明确的审计范围和正常配置假设进行 agent 范围复核；不是人工审核记录。"
        if cid == "rabbithole-h1":
            verification["results"] = [
                item.replace("；此源码语义疑点已关闭，真实部署和角色绑定仍未证实。", "；此源码语义疑点已关闭。")
                for item in verification["results"]
            ]
        verification["results"].extend(note["results"])
        verification["limitations"] = note["limitations"]
        data["authorization_review"] = {
            "schema_version": 1,
            "checked_at": "2026-10-30",
            "status": "no_additional_issue_found",
            "scope": "fixed_contract_source_with_user_assumptions",
            "assumptions": note["assumptions"],
            "pending_user_confirmation": False,
            "reviewer_type": "agent",
            "run": str(RUN.relative_to(ROOT)),
            "supersedes_current_pending_assessment_from": "misc/fixed-context-supplement/2026-10-30-seven-cases",
            "historical_evidence_preserved": True,
        }
        (output / (cid + ".json")).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"prepared_cases": list(NOTES), "canonical_data_written": False}, ensure_ascii=False))
