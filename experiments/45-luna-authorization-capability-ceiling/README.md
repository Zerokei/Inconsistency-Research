# 实验 45：Luna 授权漏洞检出能力上限

本实验先回答一个比成本更基础的问题：在不以 token、候选数量或查询次数为优化目标时，`gpt-6-luna / high` 对当前授权漏洞究竟能做到什么程度，以及失败发生在判断、发现还是查询环节。

核心原则：

- 先测能力上限，再做成本消融；
- 不用 GT、报告、fixed、分类或历史裁决提示待测模型；
- 不做 Top-K、候选硬过滤或输入 token 压缩；
- 三个能力层使用同一批目标 finding，并分别测量；
- 所有正式任务预注册三次独立尝试，同时报告 `pass@1` 与“至少一次成功”的 `pass@3`；
- token、工具调用和耗时完整记录，但不参与本实验验收或停止判断。

## 三个能力层

### J：证据齐全后的判断上限

程序从冻结 Oracle 定位完整源码证据，但删除 finding 名称、漏洞结论、修复建议和预期答案。模型只需判断这组关系是否构成授权问题。

该层回答：**如果决定性证据已经在眼前，Luna 能否正确理解并作出安全判断？**

14 条 finding 与 10 条合法近邻都进入本层。合法近邻只作为关系级校准，不能被解释为整个项目的干净负例。

### S：完整源码中的自主发现上限

每个项目单独提供全部登记 buggy Solidity，并给予只读源码导航能力。没有 GT focus、目标函数、候选入口或静态排序。

该层回答：**在证据没有被人工定位时，Luna 能否从完整源码中主动发现目标关系？**

### H：完整源码加授权 IR 查询的混合上限

与 S 使用完全相同的源码、提示词目标和输出 Schema，额外提供冻结 `authorization-program-ir-v4` 的类型化查询接口。模型可以反复查询，也可以回看完整源码。

该层回答：**结构化事实和主动查询能否弥补源码发现中的遗漏，以及模型是否会正确使用查询能力？**

H 不是 token 优化实验。查询接口允许查看全部入口、函数、调用邻域、状态读写、guard、调用绑定和源码片段；程序不替模型预选目标关系。

## 正式样本

正式 finding 复用实验 44 首次模型前冻结的 14 条验证集。它们同时满足：

- 与实验 42/43 的 IR 开发、验证集合不重叠；
- 是 ACTaint 严格漏报；
- 根因不是 dynamic payload；
- 实验 44 已确认源码到 IR 的决定性 witness 为 14/14。

因此，H 层漏报不能在未经进一步审计时归因于“IR 中根本没有相应事实”。该集合曾用于零模型 IR 评估，不能声称对本研究人员未知；模型也可能具有公开报告记忆，所以结果表示**当前语料上的能力上限**，不是无污染泛化率。

三条已见案例用于 Prompt、查询接口与运行器 smoke，不进入正式分母。正式验证启动前冻结 Prompt、Schema、查询工具、源码快照和评估 Oracle。

## 失败归因

每个 finding 最终进入一个可解释状态：

| J | S | H | 主要解释 |
|---|---|---|---|
| 失败 | 任意 | 任意 | 证据齐全仍不能稳定判断，属于语义判断上限 |
| 成功 | 失败 | 成功 | IR 查询补足了源码中的发现或注意力缺口 |
| 成功 | 失败 | 失败，且未发起相关查询 | 查询规划或停止策略限制 |
| 成功 | 失败 | 失败，查询正确但返回缺证据 | 查询接口、IR 或源码闭包限制 |
| 成功 | 成功 | 失败 | 混合界面或查询噪声造成退化 |
| 成功 | 成功 | 成功 | 当前系统可检出；后续才进入成本消融 |

单次失败不直接判定能力不足；正式结论以三次独立尝试后的 `pass@3` 为上限观测，同时保留 `pass@1` 反映稳定性。

## 本实验不回答

- 最小 token 预算；
- 最优 Top-K 或任务拆分；
- IR 是否比源码更省；
- 全 GT recall 或 precision；
- dynamic payload、部署事实或缺失源码条件下的能力；
- 生产 Detector 的最终架构。

## 隔离 runner

runner 已实现并冻结九任务 smoke：Basin H-01、BendDAO H-07、Lens M-04 各运行 J/S/H 一次，采用交错顺序。J 无工具；S 只开放 `list_sources`、`search_source`、`read_source`；H 在这三个工具上增加 12 个 `ir_*` 工具。所有 arm 都禁用通用 shell、网络、浏览器、插件、skills、memory 和其他宿主工具。

每次执行在全新临时目录中物化精确视图：J 不挂载源码或 IR，S 不挂载 IR，H 才挂载 IR。MCP 工具不接受路径，只能读取当前工作区中已经校验的 `S<n>`；每次调用同时进入 Codex 原始事件流和独立 tool audit。只有 `turn_started=false` 的传输失败允许一次 `preturn1` 字节一致重放；已开始的失败不得重采样。

零模型 runner preflight 已完成。17 个源码/IR 项目包、3 个 smoke 判断包和 24 个正式中性判断包可确定性重建；9/9 smoke 请求已经物化，13/13 定向测试通过。

## Smoke v1 结果

九个 `gpt-6-luna / high` 回合均真实启动并完成，没有超时、传输失败或自动重试。但本轮暴露了两个实验接口问题，不能据此评价模型检出能力：

- 六个 S/H 回合都收到 `Code Mode is unavailable because code-mode host is disabled`，源码与 IR 工具调用均为 0。当前 CLI/模型组合通过 Code Mode host 交付 MCP 工具，而 runner 同时禁用了该 host；因此这是工具交付配置冲突，不是模型拿到证据后的漏报。
- Basin H-01 和 BendDAO H-07 的 J 包分别缺少外部调用者路径及外部入口/参数绑定。模型准确返回 `insufficient_evidence`，不计为判断能力失败。
- Lens M-04 的 J 回合返回一条漏洞 finding，但输出自身仍声明缺少 modifier 实现与下游效果，尚未人工裁决。

本轮共使用 257,692 input tokens（159,744 cached）、7,414 output tokens 和 4,647 reasoning output tokens，九项累计模型耗时 209.111 秒。原始结果保持冻结，完整记录见 [Smoke v1 执行记录](results/SMOKE-V1.md)。下一步应另存 runner/smoke v2：启用隔离的 Code Mode host，但继续禁用通用 shell、网络和其他宿主工具，只允许其编排只读 MCP；同时修复两个不完整的 J 包。

## Smoke v2 / v2.1 结果

smoke v2 启用 Code Mode 后，首个 S canary 能看到本地 MCP 并两次请求 `list_sources`，但调用在到达 server 前被 `approval_policy=never` 拒绝。该回合已经开始，保持冻结且不重试；其余八项没有启动。

v2.1 依据 Codex 的 server-specific approval 配置，只对当前 arm 的本地只读 `authz` 工具设置 `approve` 与 allowlist。两个 canary 均通过，随后完成全部九个逻辑任务：

- 三个 S 与三个 H 回合全部成功，合计 106 次源码调用和 15 次 IR 调用，工具错误为 0；
- 三个 J 回合也已开始并完成，但 v2 的通用检查错误地把 J 预期的 Code Mode disabled 诊断当作 fatal；最终 JSON 已从事件流无损恢复并通过冻结 Schema，原始结果不改写；
- 9 个回合共使用 2,002,319 input（1,476,480 cached）、23,439 output、14,690 reasoning output tokens，累计模型耗时 551.321 秒；
- 对三个已见 development GT 做事后严格对照，Basin H-01 在 S/H 命中，BendDAO H-07 与 Lens M-04 未命中，暂为 2/9 case-arm 命中。这不是正式验证指标。

本轮还暴露两个正式运行阻塞项：BendDAO 的 J v2 包仍未跨越动态 `Proxy -> dispatch -> delegatecall` 边界；J runner 的 arm 判定与 request materialization 需要重写。正式 156 回合暂不启动。详见 [Smoke v2.1 执行记录](results/SMOKE-V2.1.md)及[机器汇总](results/smoke-v2.1-execution-summary.json)。

