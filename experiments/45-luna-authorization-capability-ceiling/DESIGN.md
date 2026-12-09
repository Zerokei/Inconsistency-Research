# 实验设计

## 研究问题

主问题：在不施加成本导向的上下文压缩、候选筛选或查询预算时，`gpt-6-luna / high` 对授权漏洞的判断、源码发现和查询增强能力上限分别是多少？

子问题：

1. 决定性证据齐全时，模型是否能够形成正确的授权命题？
2. 完整登记源码可读时，模型能否自行定位相同证据？
3. 加入类型化 Authorization IR 查询后，模型能否意识到证据缺口、选择正确查询并组合结果？
4. H 相对 S 的变化来自新增证据、正确聚焦，还是额外噪声？

## 输入隔离

待测输入允许：

- `datasets/manifest.json` 登记的 buggy Solidity；
- 从这些源码确定性生成的 v4 IR；
- 中性的文件、合约、函数与查询能力说明；
- J 层由 Oracle 定位、但去除结论和标签的源码证据片段。

待测输入禁止：

- case ID、finding ID、严重度或数据集路径；
- GT、原报告、fixed、PoC、预分类和人工裁决；
- ACTaint 输出或“该项目存在漏洞”的提示；
- Oracle 中的 `claim`、缺失检查描述或预期漏洞关系；
- 历史实验的模型响应和命中结论。

每个项目使用稳定 opaque ID。源文件保留项目内相对文件名；数据集父目录和 finding 编号不进入模型工作区。

## 三层输入

### J：focused evidence judgment

由独立构建器根据冻结 requirement 定位对应 frame、record、调用绑定和必要源码窗口。构建器只把“存在的事实”投影为中性证据；absence requirement 不能直接写成“缺少 X”，而应提供完整目标 frame、其全部 modifiers/CHECK 和必要比较 frame，让模型自行判断缺失关系。

每项任务必须同时包含最强合法解释或邻近安全边界。14 finding 和 10 legal-neighbor control 各自独立成题。

### S：source repository agent

隔离工作区仅挂载：

- `PROJECT.md`：中性任务说明与文件清单；
- `sources/`：全部登记 buggy Solidity；
- 输出 Schema。

模型不获得通用 shell，而只获得 `list_sources`、`search_source` 和 `read_source` 三个只读工具；工具服务拒绝客户端路径，只能读取当前项目的 `S<n>` 源码。模型不得联网，也无法通过工具访问仓库其他路径。

### H：source + query agent

在 S 的工作区上增加冻结 v4 IR，并由同一个本地只读工具服务额外暴露：

- `ir_overview`、`ir_entries`、`ir_frames`、`ir_frame` 和 `ir_search`；
- `ir_callers`、`ir_callees`、`ir_expand` 与 `ir_trace`；
- `ir_state`、`ir_modifiers` 与 `ir_compare`。

查询接口支持项目概览、入口枚举、frame 读取、记录搜索、调用邻域、跨帧 trace、状态关系、modifier/guard、frame 比较和源码窗口。默认结果分页只是避免单次 MCP 消息失控；`limit=0` 可明确请求全部结果，不构成信息过滤。每次调用及参数、成功/失败和结果哈希均由 runner 独立记录。

## 运行协议

- 模型：`gpt-6-luna`；reasoning effort：`high`；
- 每项正式任务三次相互独立的预注册尝试；
- 不因语义失败自动加跑；三次是固定 replication，不是失败重试；
- 仅 turn 开始前的传输/环境失败可做一次字节一致重放；
- 已开始的失败回合保留并计为 unknown；
- 不设输入、输出或累计 token 验收线；
- agentic arm 只设防失控的宽松操作边界。触及边界记为 censored/unknown，不记 FN；
- 三个 arm 的正式输出均使用相同 final finding Schema；
- H 额外保存全部查询、参数、结果摘要、修正查询和停止点。

## 严格匹配

一个模型 candidate 严格命中目标 finding，必须同时满足：

1. 正确入口或必需调用路径；
2. 正确的 caller、受影响主体或 authority holder 绑定；
3. 正确受保护对象及具体效果；
4. 正确指出 observed authorization 与应受约束关系之间的差异；
5. 方向、前提和成立条件不与源码矛盾。

只说“缺少 onlyOwner”“可能有访问控制问题”或只定位到同一合约中的其他问题，不算严格命中。GT 外候选不自动计 FP；只有与预注册合法近邻直接矛盾的主张，才进入 control false-positive 统计。

## 主要指标

- `J-pass@1`、`J-pass@3`：判断上限；
- `S-pass@1`、`S-pass@3`：源码自主发现上限；
- `H-pass@1`、`H-pass@3`：源码加查询的混合上限；
- `control-supported-error@1/@3`：对 10 条合法近邻作出有证据错误指控的比例；
- `evidence-completeness`：入口、主体、效果、授权差异和条件五部分完整度；
- `query-needed recall`：S 未命中而 H 命中的比例；
- `relevant-query rate`：H 是否触达 Oracle 所需 frame/record/source；
- `query argument accuracy`：操作类型和参数是否能返回预期证据域；
- `query repair rate`：第一次参数失败后能否自行修正；
- `premature-stop rate`：仍有明确未解决证据缺口时是否结束；
- token、工具调用、回合、延迟：仅记录，不作为本实验优劣标准。

## 上限判定

本实验不预设必须达到某个 recall 才“通过”。结果的作用是确定后续系统的合理边界：

- 若 J 仍大量失败，继续优化查询层没有意义，应先处理判断任务；
- 若 J 高而 S 低，说明完整源码并不等于模型能发现证据；
- 若 H 显著高于 S，查询层有实证价值；
- 若 H 不高于 S，需从查询规划、接口表达和混合噪声中进一步归因，不能直接转入 token 优化；
- 只有在某个配置达到可接受检出后，后继实验才从该成功配置向下做成本消融。

