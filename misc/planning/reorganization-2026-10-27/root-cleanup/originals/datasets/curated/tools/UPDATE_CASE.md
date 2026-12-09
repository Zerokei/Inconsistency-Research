# 本地复核与分类更新

从 2026-10-17 起，每条分类先保存到本地并更新预览；只有用户明确说“发布”
或“部署上线”时才将积累的修改统一发布。该命令不访问 Sites、不提交 Git、
不推送源码，也不修改父仓库冻结数据。

在父研究仓库中执行：

```sh
uv run python vulnerability-atlas/tools/update_case.py --input /private/tmp/review.json
```

命令只输出一份 JSON 摘要：保存结果、全局统计、本地案例 URL、预览状态，以及
固定的 `published: false`。端口可用时自动启动或复用 `127.0.0.1:8765`；
页面刷新即可读取新数据。若运行环境禁止监听端口，保存和检查仍可完成，输出会
明确给出 `preview.state: unavailable`；修复监听权限后可单独启动预览。

## 输入

```json
{
  "caseId": "example-m1",
  "status": "classified",
  "patternIds": ["unauthorized-asset-disposition", "inconsistent-authorization-constraints"],
  "summary": "用户已确认的具体问题描述。",
  "reason": "采用该分类的证据和依据。"
}
```

- `classified` 的 `patternIds` 至少包含一个已存在的 Pattern ID，不可重复。
  多个标签地位相同，不分主次；保存时按 Pattern 顺序排列，输入顺序不表达优先级。
  每个标签都应有明确依据，说明中写清不同检测视角及其重叠，不能仅因存在经济损失就增添标签。
  Authorization Enforcement Gap 限于能从鉴权约束及其执行机制本身识别的实现错误；
  现有检查正常执行、仅依业务分工推断还需额外角色检查时，不据此增加该标签。
- `unclassified` 用于只确认地址、源码或漏洞描述修正、尚未决定分类的案例，
  不自动赋予 Pattern，也不等同于“疑难”。`difficult`、`excluded`、`unclassified`
  的 `patternIds` 应省略或为 `[]`，指定任何 Pattern 都会被拒绝。
  兼容旧输入 `patternId`（单个 ID 或 `null`），但保存和模板统一使用 `patternIds`。
  不要同时传入相互冲突的新旧字段。本命令不自动创建 Pattern，也不自动判断分类。
- 已有正式案例只需这几个字段；`shortDescription` 会同步为 `summary`。
  `unclassified` 仍需 `summary` 和 `reason`；`reason` 应说明本次核验和分类待定的范围。
- 可用 `patternSummaries` 为各标签分别提供漏洞简述，例如
  `{"authorization-enforcement-gap": "来源比较后的控制流错误。"}`。
  键只能是本次已选的 Pattern，值必须为非空文本；分类列表和分类详情使用各自简述，
  未提供的标签继续显示通用 `summary`。编辑模板、分类历史和 Markdown 下载保留这些简述。
- 已准备的报告会自动提供背景、角色、说明、源码注释、修复和来源，转成正式案例。
- 可用 `record` 覆盖案例字段；`record.detail` 按章节浅合并。修改某个章节时
  提供该章节完整数组，其余章节及已有来源、修复提交等保留。若更换 Pattern，
  应一并修正文中原分类表述，脚本不做机械替换或重新撰写漏洞分析。
  已有源码片段不可删除、调换顺序或缩小范围，以保留旧代码锚点；新增代码追加到后面。
- 暂缓或尚无报告的条目需要完整 `record`：`project`、`audit`、`ref`、
  `severity`、`dataset`、`candidateKeys`、`title`、`snippets`、`detail`。
  `detail` 必须包含 `background`、`roles`、`description`、`steps`、`fix`、
  `primarySources`。`snippets` 沿用现有 `file/contract/start/end/notes` 格式。
  候选身份从 catalog 复制，不得新造；一次可关联同一 finding 的多个候选。
- `evidence` 可补充 `verification`、`fixCommit`、来源评论链接等证据字段，
  不能覆盖案例身份和分类状态。新报告可指定已有 `batchId`，否则自动归入
  对应全量补充批次，或“逐例人工复核”批次。
- 原始报告编号、评级和来源沿用已有材料。需要纠正时在 `record` 显式提供，
  底层 catalog 的冻结登记值保留用于追溯。

导出已有案例或准备报告的最小编辑模板：

```sh
uv run python vulnerability-atlas/tools/update_case.py --template ondo-m1 > /private/tmp/review.json
uv run python vulnerability-atlas/tools/update_case.py --input /private/tmp/review.json --dry-run
```

`--dry-run` 仅校验转换和候选关联，不写内容、不构建、不启动预览；真正保存时
才执行源码片段、页面和链接检查。相同输入重复运行不会重复追加历史或更新日期。
默认日期按 Asia/Shanghai 生成，也可用 `--date YYYY-MM-DD` 指定复核日期。

## 自动同步与检查

脚本统一更新分类决定、案例和详情、候选关联、准备报告引用、暂缓记录、
证据登记和 `content/review-history.json`。已复核报告引用正式案例，不再复制
一份相同说明。历史批次和所有候选路径保留；拒绝覆盖其他案例已经占用的候选。

接着依次运行现有构建、全站完整性检查及数据库筛选测试，日志写入忽略的
`.sites-runtime/update.log`。任一步失败会恢复原数据并重建旧预览。
`content/progress.json`、`dist/data/progress.json` 和 README 自动统计区块随
构建生成。多标签案例会出现在每个所属 Pattern 分组，列表筛选按任一所选标签匹配；
独立漏洞、候选、复核进度只计一次，标签关联数单独统计。不要手动修改这些统计。

升级旧单标签数据（幂等，不增加或推断分类，不改动历史复核快照）：

```sh
uv run python vulnerability-atlas/tools/update_case.py --migrate-patterns --no-preview
```

该命令通过同一保存、回滚和全站检查流程，将当前分类及证据登记中的 `patternId`
转换为 `patternIds`，单标签变为单元素数组，未归类状态使用空数组。

## 预览与发布

```sh
uv run python vulnerability-atlas/tools/preview.py start
uv run python vulnerability-atlas/tools/preview.py status
uv run python vulnerability-atlas/tools/preview.py stop
```

预览只监听回环地址。已有同一网站预览会复用；其他程序占用端口时不会被停止，
可传 `--port 8766`（更新命令对应 `--preview-port 8766`）。预览不缓存内容，
日志和运行信息放在忽略的 `.sites-runtime/`，持续复核期间保持运行。
CI 或测试环境可用 `--no-preview`，静态文件仍然重建。

本地修改不会自动发布。用户明确要求发布时，统一使用现有 Sites 工作流同步
本地源码、打包并发布所有已积累修改，保留现有私有访问设置。
