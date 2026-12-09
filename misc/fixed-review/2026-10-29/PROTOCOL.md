# Fixed 代码与授权路径复核

本轮只复核 manifest.snapshot.json 中 61 个已实际收录 fixed 的测试案例（103 个文件）。其他 59 个测试案例没有已核验 fixed，不能作为安全样本。每个独立 reviewer agent 只审一个案例；主 agent 统一汇总及复查发现。数据集、分类、实验、此前搜集结果保持冻结，发现错误也先形成复核结论，不改写原证据。

## 单案工作

1. 读取本协议、assignments.json 中自己的条目、该案 description/case.json、index.html 的原漏洞解释，及全部已登记 buggy/fixed 源码。核对实际字节 SHA-256。以 frozen manifest 和实际 fixed 为对象，不借另一版本替代。
2. 代码上下文：逐项记录 imports、继承、modifier、库、代理/工厂/路由/回调、外部角色配置和部署初始化。区分本地文件是否齐全、能否独立编译、判断原 finding 是否足够、全面检查授权是否足够。不要仅凭 import 存在即停止分析，也不要把只含 interface 当作外部实现已复核。路径被扁平化但文件存在也应明确。
3. 必要上下文优先从已登记的同一 immutable commit、锁文件/gitlink 或已确认链上版本只读取得，保存在本案 context 子目录，不放回 datasets。不能用最新分支、同名合约或其他审计版本补洞。登记 URL、SHA-256、版本及确切读取范围。GitHub/Exa connector 可发现则优先；失败可直接只读获取明确官方 REST/raw/Sourcify。对新奇/不确定技术结论和来源归属须核查原始来源。不执行外来项目脚本/安装命令、不访问私钥、不发送链上交易。
4. 原漏洞修复：具体跟踪攻击者可控输入、调用链、授权主体与状态写入/资产影响，检查新增 guard 是否可绕过、是否只改局部而存在替代入口。给出 buggy 和 fixed 的确切行号。别把项目的 Fixed 标记当成结论；分别记录 confirmed / refuted / inconclusive。
5. 其他授权风险：读完所有已收录 fixed，列出关键 public/external 入口及继承/委托入口，核查初始化与升级、owner/role 管理、mint/burn/transfer/withdraw/sweep、签名/permit/replay、multicall/forwarder/delegatecall/callback、跨链来源/代理身份及混淆代理路径（按项目适用）。有证据才报漏洞；需给出攻击者能力、可达性、具体操作、受害状态/资产、违反的既有权限政策和行号。合法管理员功能和既定信任假设本身不是漏洞。
6. 反证/验证：有实际可执行的回归测试或最小 PoC 时可运行并完整记录。所有 Python 必须通过 `UV_CACHE_DIR=/tmp/codex-uv-cache uv run --offline --no-sync python`。本机 solc 0.8.28 因缺 z3 动态库启动失败，forge 不存在；不能宣称已编译或运行 Solidity 测试。若需要其他可信、隔离的编译器/测试环境，先向主 agent 描述具体需要；不要修系统环境或安装项目依赖。不编写仅模仿实现的伪测试代替 Solidity 行为验证。
7. 未发现其他问题只表示给定代码、依赖和假设下的静态复核结果。禁止宣称全局无漏洞或 guaranteed_safe=true。上下文不完整必须明确哪些判断受影响，不能写成安全。每案都给出是否适合作为本研究授权检测负例的限定建议，但主 agent 不自动更改分类或 clean-negative 标记。

## 输出与边界

只写 `misc/fixed-review/2026-10-29/reviews/<case_id>.json` 及 `context/<case_id>/`。不修改 datasets、共享工具、他案或历史结果，不创建子代理。最终向主 agent 返回原 finding 判定、上下文问题和具体新发现。

JSON 至少包含：

```json
{
  "schema_version": 1,
  "case_id": "...",
  "reviewer": "review_NNN",
  "manifest_sha256": "baseline.json 中的固定值",
  "reviewed_files": [{"path": "仓库相对路径", "sha256": "...", "all_lines_read": true}],
  "context": {
    "local_import_closure": "complete|incomplete|not_applicable",
    "sufficient_for_original_finding": true,
    "sufficient_for_broader_access_control": false,
    "missing_files_or_assumptions": ["具体文件、版本/部署角色限制"],
    "additional_context": [{"path": "本轮 context 内路径", "url": "https://...", "sha256": "...", "version": "...", "read_ranges": ["全部或确切行范围"]}]
  },
  "original_fix": {
    "verdict": "confirmed|refuted|inconclusive",
    "reason": "具体修复效果与可达性",
    "buggy_evidence": [{"path": "...", "start_line": 1, "end_line": 2, "explanation": "..."}],
    "fixed_evidence": [{"path": "...", "start_line": 1, "end_line": 2, "explanation": "..."}]
  },
  "authorization_review": {
    "entrypoints": [{"path": "...", "start_line": 1, "function": "...", "policy": "...", "assessment": "..."}],
    "findings": [{"severity": "high|medium|low", "confidence": "high|medium", "title": "...", "path": "...", "start_line": 1, "end_line": 2, "preconditions": ["..."], "attack_path": ["..."], "impact": "...", "evidence": ["..."], "validation": "..."}],
    "unresolved_questions": ["..."],
    "result": "issues_found|no_additional_issue_found_in_reviewed_scope|inconclusive"
  },
  "validation": {"commands": [], "results": [], "limitations": []},
  "references": [{"url": "...", "supports": "实际核查内容；失败须明示"}],
  "negative_sample_recommendation": "exclude_due_to_issue|needs_more_context|bounded_candidate_only",
  "guaranteed_vulnerability_free": false,
  "summary": "中文结论"
}
```

空 findings 可为 []。布尔字段按实际判断，不照抄示例。确认原 finding 已修复不要求整个项目的编译闭包均已收集，但不得把这个窄结论升级为全合约安全。主 agent 检查文件哈希、证据行范围、每案入口清单和结论是否一致，复查所有新漏洞及 refuted/inconclusive 判断后汇总。
