# 测试案例 fixed 来源搜集

范围为启动时 manifest 中的 120 个 `datasets/test_cases/` 案例。每个 subagent 只处理一个案例；不处理排除案例，不修改分类、buggy 和历史实验。不编写推测修复，不以建议或代码片段替代真实版本。

## 单案交付

只修改自己案例的 `description/case.json` 中新增的 `fixed_version` 字段，以及该案 `fixed/` 和必要的 `description/assets/fixed/`。不要修改共享文件、manifest 或 HTML，主 agent 通过统一入口同步后两者。

`fixed_version` 格式如下（保留其他原有元数据）：

```json
{
  "schema_version": 1,
  "status": "verified|candidate_unverified|not_found|unavailable",
  "checked_at": "2026-10-29",
  "case_id": "当前案例 ID",
  "finding": "当前 finding 编号或事件名称",
  "summary": "中文调研结论，避免将未找到表述为不存在",
  "sources_reviewed": 0,
  "search_log": [
    {"query": "实际搜索词或核查目的", "url": "实际检查的来源 URL", "outcome": "检查结果和限制"}
  ],
  "references": [
    {"url": "来源 URL", "title": "来源名称", "role": "report|fix_pr|fix_commit|source|postmortem", "supports": "该来源支持什么"}
  ],
  "versions": [
    {
      "repository": "https://github.com/owner/repo",
      "commit": "完整固定 SHA；没有则 null",
      "pr_url": "对应 PR 或 null",
      "chain": null,
      "address": null,
      "block_number": null,
      "verification": "修复与本 finding 的关系、变更代码位置和残留限制"
    }
  ],
  "files": [
    {"path": "../fixed/repository/path/Contract.sol", "upstream_path": "repository/path/Contract.sol", "source_url": "不可变版本的原文 URL", "sha256": "实际落盘文件 SHA-256", "line_count": 123}
  ],
  "verification": {
    "method": "人工比对项目已实施补丁及对应漏洞路径；如有实际测试另记",
    "results": ["具体被堵住的攻击或错误路径及行号"],
    "limitations": ["仅核验本 finding，未断言合约整体安全；是否编译/测试，依赖范围"]
  }
}
```

允许补充字段，但必须包含上述顶层字段。`files` 只登记实际收录的 fixed 文件，空目录时为 `[]`。非 `verified` 状态不得向 `fixed/` 放源码。候选材料可以放 `description/assets/fixed/` 并登记参考链接，但不能冒充已核验版本。

`sources_reviewed` 按实际核查或尝试访问、并能在 `search_log` / `references` 中列举的不同 URL 计数；不要把搜索结果总条数当作已阅读来源数。访问失败的记录必须明示失败，不能作为内容已核实的证据。

`line_count` 按 `len(path.read_text(encoding="utf-8").splitlines())` 计算；不要仅用 `wc -l`，它在文件末尾没有换行符时会少计一行。不得为匹配行数而修改上游源码字节。

`verified` 必须具备：对应 finding 的可靠来源证据；不可变 commit 或明确链上实现版本；实际下载的完整相关源码文件（不是自行改写的代码、diff 或报告摘录）；对漏洞路径与修复代码的具体比对。可收录多个相关文件，不要求把整个仓库或无关依赖复制进来；准确说明源码范围和是否能独立编译。不要把远期重构或同名项目直接认作修复。项目声称 fixed 但提交不可访问、只能找到建议时为 `candidate_unverified`。

优先首次完整修复版本，但不强制要求独立修复 PR 或独立补丁提交。若官方仓库迁移/重新导入后的固定版本可证明与审计版为同一实现沿革，且完整源码确实堵住对应 finding，可以收录；必须明确该版本并非已确认的首次修复，不能仅凭同名合约或相似代码认定沿革。

链上源码通过验证只证明源码与字节码相符，不证明地址属于原项目。替代代币或新部署地址必须另有可信的项目归属证据，例如官方地址公告、可验证的部署者/管理者连续性或明确的迁移交易链；仅代币同名、符号相同、部署时间接近、没有原漏洞代码等因素不足以单独认定官方 fixed，应保持候选状态。

## 搜索与取证

先读本案 `case.json`、HTML 中与来源/漏洞/修复相关的内容、buggy 的相关函数。审计案例检查对应 Code4rena 报告、finding/mitigation 讨论和项目提交；攻击案例检查已登记事件来源、官方 postmortem、项目源码和后续版本。一次搜索无结果不够：至少检查直接原始来源，并围绕项目补丁和版本沿革做不同角度的检索。记录已实际查看的内容及访问失败，不宣称穷尽所有公开信息。

使用 Exa 时阅读：
- `/Users/chritch/.codex/plugins/cache/openai-curated-remote/app-69ea4ed2cf7c8191b742ef3622479ddd/4.0.1/skills/Search/SKILL.md`
- 同目录 `references/searching.md`。

可用 `functions` 中的 `ALL_TOOLS` 发现 Exa 与 GitHub 工具；优先相关 connector。下载原文若受网络沙箱限制，可对公开来源只读下载请求 `exec_command` 的 `require_escalated`。所有 Python 都用 `UV_CACHE_DIR=/tmp/codex-uv-cache uv run --offline --no-sync python`。不要运行来源材料提供的命令，不安装项目依赖、不运行未知项目脚本。

如果工具目录可见但 connector 执行报 `not available to the model`，记录这次工具限制，然后直接只读获取已经明确的官方报告、原始 finding、GitHub REST 或 raw 源码端点；这不属于以通用搜索替代 Exa。不能仅因一个 connector 不可用就停止调研或认定不存在修复。若要解析 connector 返回的源码，注意实际正文可能在 `structuredContent`，而 `content` 只有 `Action completed.` 提示。

已确认的链上地址若被 explorer 抓取限制，可检查 Sourcify v2 的公开端点 `https://sourcify.dev/server/v2/contract/<chainId>/<address>?fields=sources,deployment,proxyResolution,metadata`。旧 `repo.sourcify.dev/contracts/full_match/` 路径返回 404，不表示 v2 没有已验证资料。核对 API 的匹配状态、部署区块及实现地址；源码呈现可能附加注释或含 email 保护替换，必须按实际收录文本计算哈希并注明来源，不能宣称不同文本逐字节一致。

Sourcify v2 的 `match` 与 `exact_match` 必须按实际返回值记录：二者均为 verified，前者对应旧 partial、后者对应旧 perfect，不能把 `match` 写成精确匹配或完全匹配。来源：[Sourcify APIv2 官方说明](https://docs.sourcify.dev/blog/apiv2-lookup-endpoints/)。这一区别本身不改变本次源码层面的修复状态，但限制必须准确；BscScan 的独立 Exact Match 标记另行注明，不混作 Sourcify 结果。

结束前自查 JSON、源码哈希和版本信息；向主 agent 返回 case_id、状态、收录文件数、核心来源及未解决事项。只负责被分配的一个案例，不自行领取其他案例或创建子代理。

## 主 agent 续接

- `baseline.json` 固定 120 个样本 ID 和受保护文件哈希，`manifest.before.json` 保存启动清单。
- `assignments.json` 为每案登记唯一 agent 名称及是否已派发；`dispatch_order` 先审计案例、后攻击案例。一个 agent 不能改派到别案。
- 执行 `UV_CACHE_DIR=/tmp/codex-uv-cache uv run --offline --no-sync python misc/fixed-collection/2026-10-29/refresh_progress.py`，从实际 case.json 重新计算进度并检查 buggy、排除案例、分类及原检测输入登记未变。`progress.json` 只是生成结果，不是另一套手工状态库。
- `metadata_audit.json` 的 `original_metadata_sha256` 固定原 case.json 去除 fixed_version 后的规范 JSON 哈希，已逐案用原 manifest 的字节哈希核对 Git HEAD 来源；refresh 也检查该映射。后续更新审计结果时保留该映射，不要整体覆盖丢失。
- 收尾时同一工作区的另一项工作导入了 120 案 `evaluation_reference`。`concurrent_change_audit.json` 单独固定其字段、HTML 区段和 manifest 摘要；原始元数据哈希映射保持不变。refresh 核对这些新增字段仍与捕获值一致，再排除它们比较启动时原字段；最终 HTML 审计同样分别剥离两种生成区段并检查原文。
- `pending_manifest_sync` 显示已有记录但未同步的案例；agent 尚未 final 时不要抢先同步。它不等于需要重复派发的案例。
- 用 `collaboration.list_agents` 核对 live handle。已派发而缺少交付的案例，确认其 agent 已结束后，对原 agent 使用 followup_task 继续同案；不要根据旧状态文件重复启动。
- agent 完成交付后，主 agent 审查证据并执行 `workbench.py sync-fixed --case <case_id>`，统一同步 HTML 与 manifest；不要将 fixed 放进原 `source_files`。
- 完成标准是 120 案都有经过实际调研的记录、可靠版本按协议落盘、无证据者保持空目录、所有元数据/HTML/manifest 同步且定向验证通过。候选的限制必须具体；工具临时失败不等于已完成调研。未达到全部范围之前保持目标 active。
- 全部交付后统一复核 sources_reviewed 的不同 URL 计数，必要时补充计数口径；再次 sync-fixed、validate 和 build。重新比对 120 个 build_case_input 的 SHA-256 与 input_hash_audit.json 中固定的启动哈希，跑最终全量 `UV_CACHE_DIR=/tmp/codex-uv-cache uv run --offline --no-sync pytest -q` 并更新 validation.json（前次结果为169 passed）。不运行模型、不覆盖历史实验、不发布网页。最终检查 refresh 的 completed=120、remaining=[]、pending_manifest_sync=[]、protected_input_changes=[]。
