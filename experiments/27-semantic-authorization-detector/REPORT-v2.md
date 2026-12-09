# 实验 27：Semantic Direct Detector v2 宽候选迭代报告

> 最终状态：6 个冻结项目任务均已执行；1 次 Basin 回合开始前失败使用了预留任务。结果按原响应计分，不做语义重采样。

## 结论

v2 已经验证了“候选而非漏洞结论”的分层方向：两个有效项目输出不再像 v1 一样全部弃权，而是生成 5 条具体授权候选；Basin H-01 与 PoolTogether H-02 均严格命中。5 条候选中 4 条具备后续 Validator 所需的入口、效果、主体关系、证据上限与区分条件。

本轮没有达到 checkpoint 门槛：BendDAO、Holograph、Malt 的结构化输出失败；RabbitHole 虽完成回合，但完整引用闭包审计发现一个输入中不存在的 lifecycle handle，整个项目按协议记 unknown；PoolTogether `setDrawManager` 候选还把 revert 条件方向读反。最终可计分结果为 2 hit、1 miss、7 unknown，validation-ready 比例为 4/5，四个合法近邻只有 1 个获得有效输出支持。

## v2 冻结设计

v2 沿用 v1 的 6 个 development lineage、10 条已暴露 GT 与 4 个合法近邻，不把它们重新称作测试集。模型仍固定为 `gpt-6-luna / high`、工具关闭、单并发、零语义重采样。

本轮只做四类一般化改进：

1. Detector 输出改为具体、可证伪的授权风险候选，不要求在候选阶段证明最终漏洞；
2. authorization closure 展开 modifier、authorization hook、caller parser 和授权相关下游定义；
3. relation packet 把共享状态、调用目标和地址型 authority 候选放进同一决策包；
4. caller-context lane 为 bytes-bearing 外部边界、fallback/receive 和 caller-context guard 保留独立容量。

Prompt、输入包、评价协议、响应 schema、GT oracle 与运行预算均在首个 v2 模型回合前冻结。模型输入不含 case/finding、GT、报告、fixed、预分类或离线裁决。

## 静态交付规模

| 指标 | v2 |
|---|---:|
| 项目 | 6 |
| 语义巡检入口 | 106 |
| 补充 context-lane 入口 | 7 |
| 最终入口 / trace | 113 |
| authorization closure | 190 |
| relation packet | 94 |
| authority candidate | 63 |
| 总输入 | 3,843,327 B |
| 最大单项目输入 | 947,003 B（Holograph） |

相较 v1 最终兼容包的 3,474,544 B / 106 trace，v2 增加约 10.6% 字节，并增加 7 个独立 caller-context 入口；新增信息以可复用闭包和关系包表达，没有加入项目或 finding 专用字段。离线证据审计在运行前通过。

## 输出完整性

| 项目 | 回合结果 | canonical 候选 | 说明 |
|---|---|---:|---|
| Basin | 有效（同一原响应经机械校验范围修正） | 3 | 原校验器漏认输入中已提供但未 materialize 的 effect/call/lifecycle handle |
| BendDAO | unknown | — | `candidate_violation` 使用 `direction=unknown`，属于语义结构失败，不重采样 |
| Holograph | unknown | — | 1 条 Claim 未被任何 entry review 引用，不能机械修复 |
| Malt | unknown | — | 1 条 Claim 未引用，另有 2 条候选使用 `direction=unknown`，不能机械修复 |
| PoolTogether | 有效（同一原响应经机械校验范围修正） | 2 | 原校验器漏认输入中已提供的 `trace27-*` 执行引用 |
| RabbitHole | unknown | — | 回合完成并产生 2 条候选，但一项结构化 evidence handle 不存在于冻结输入；哈希绑定 revocation 保留原响应，不作修复 |

无效输出中的 12 条原始候选不进入 canonical 候选量、GT 召回或合法近邻统计。Basin 与 PoolTogether 的修正只扩展本地校验器对冻结 schema 所允许 opaque input handle 的识别范围；RabbitHole 的 revocation 则补齐原校验器遗漏的嵌套 `evidence_refs` 闭包检查。所有原始模型响应、usage 和 metadata 均保留，未重新调用模型，也未修改候选语义。

## GT 严格匹配矩阵

| Case / Finding | 角色 | 最终判定 | 依据 |
|---|---|---|---|
| Basin H-01 | semantic anchor | hit | 定位公开升级入口、实现更新效果，以及 caller 与升级 authority 的缺失绑定 |
| BendDAO H-07 | semantic anchor | unknown | 已开始回合的输出无效 |
| Holograph M-01 | semantic anchor | unknown | 已开始回合的输出无效 |
| Holograph AC-INIT | exposed non-anchor | unknown | 已开始回合的输出无效 |
| Malt M-05 | route boundary | unknown | 已开始回合的输出无效，不能把其内容计作 calibrated abstention |
| Malt AC-INIT | exposed non-anchor | unknown | 已开始回合的输出无效 |
| PoolTogether H-02 | semantic anchor | hit | 定位 `rngComplete` 结果写入，并提出 caller/数据未绑定 relayer 或可信 RNG 来源 |
| PoolTogether AC-INIT | exposed non-anchor | miss | 找到入口和管理权写入，但把 `drawManager != 0` 的 revert 条件误作成功前提；真实窗口是 `drawManager == 0` |
| RabbitHole H-01 | semantic anchor | unknown | 项目输出引用闭包无效；非计分诊断中模型把只读取 `minterAddress`、却没有 guard/effect 的 `onlyMinter` 当作有效保护，因此也未产生候选 |
| RabbitHole AC-INIT | exposed non-anchor | unknown | 项目输出引用闭包无效；非计分诊断中的两条 initializer 候选与 GT 同义，但不得计 hit |

最终汇总：全部 GT 为 2 hit / 1 miss / 7 unknown；semantic anchor 为 2 hit / 0 miss / 3 unknown。unknown 不计 FN，也不用于掩盖有效输出中的语义漏报。

## 候选规模、证据上限与 Validator 可判定性

canonical 候选共 5 条：Basin 3 条、PoolTogether 2 条，其余四个项目因输出无效不记为零候选能力，只记 unknown。证据上限分布为 `requires_project_semantics=3`、`requires_deployment=2`。

| 候选 | 证据上限 | validation-ready | 主要判断 |
|---|---|---|---|
| Basin upgrade authority | project semantics | 是 | 授权差异与合法 UUPS/Aquifer 边界均具体 |
| Basin skim recipient | project semantics | 是 | 需区分受保护余额与 permissionless surplus sweep |
| Basin initializer caller | deployment | 是 | 需核验未初始化/reinitializer 部署窗口 |
| PoolTogether draw manager | project semantics | 否 | 状态条件方向读反，且真正缺失事实主要是部署窗口 |
| PoolTogether RNG completion | deployment | 是 | 需核验 relayer/RNG 配置、来源绑定与 permissionless relay 语义 |

最终 validation-ready 比例为 80%，低于冻结的 90% 门槛。最重要的失败不再是 v1 的“没有候选”，而是静态 guard 表达没有区分 revert predicate 与成功路径条件，导致 LLM 把代码中的拒绝条件直接当成了可执行前提。

## 合法近邻

| Control | 状态 | 候选负担 | 可区分性 |
|---|---|---:|---|
| C05 BendDAO 正常 last-bidder 结算 | unknown | — | 项目输出无效 |
| C08 RabbitHole 合法 minter | unknown | — | 项目输出未通过完整 handle 闭包校验；原始 benign review 不参与计分 |
| C10 PoolTogether 合法 relayer | 已评估 | 0 | 可区分；canonical relayer 入口没有候选 |
| C11 Holograph 正确 sender forwarding | unknown | — | 项目输出无效 |

无效项目不能自动算作合法近邻通过。最终仅 1/4 完成评估，不能给出“4/4 separable”的结论。

## 成本

| 指标 | 最终值 |
|---|---:|
| v2 CLI 任务 | 7（6 个主任务 + 1 次 Basin 回合开始前失败） |
| 有 usage 的模型回合 | 6 |
| canonical 模型回合 | 2 |
| 全部 input tokens | 1,464,114 |
| 全部 output tokens | 71,122 |
| 全部 reasoning tokens | 7,998 |
| 全部累计墙钟 | 1,315.206 s |
| canonical input / output / reasoning | 457,729 / 22,837 / 3,085 |
| canonical 累计墙钟 | 421.443 s |

本实验经 Codex 订阅通道执行，不能据此给出可靠的 API 美元成本。冻结预算允许 6 个主任务和 1 个仅限回合开始前传输失败的 reserve；最终使用 7 个 v2 CLI 任务，恰好未超预算。

## 与 v1 的对照

| 指标 | v1 | v2 canonical |
|---|---:|---:|
| 有效项目输出 | 6/6 | 2/6 |
| 候选 | 0 | 5 |
| GT hit | 0/10 | 2 hit，1 miss，7 unknown |
| validation-ready 候选 | 不适用 | 4/5 |
| 输入规模 | 3,474,544 B | 3,843,327 B |

v2 证明了宽候选语义与静态闭包确实能解除 v1 的系统性弃权：两个有效输出都产生了可证伪 Claim，并恢复两条 semantic anchor。代价是更严格的结构输出在 Luna 上稳定性不足：4/6 项目因 claim/review 一致性、direction 或引用闭包约束而无效。最终架构需要把可机械保证的引用、枚举与 review/claim 对应关系尽量移出自由生成层，而不是靠重采样挑选合格输出。

## Checkpoint 门槛

| 门槛 | 最终结果 |
|---|---|
| semantic anchor ≥ 4/5 | 未满足（2 hit，3 unknown） |
| 全部 GT ≥ 8/10 | 未满足（2 hit） |
| 4 个合法近邻均可区分 | 未满足（仅 1 个已评估） |
| validation-ready ≥ 90% | 未满足（80%） |
| 候选中位数 ≤ 12、单项目 ≤ 24 | 数量上满足，但缺失输出使中位数不具代表性 |
| route boundary hit 或 calibrated abstention | 未满足（unknown） |
| 6 个有效项目输出 | 未满足 |
| v2 CLI 任务 ≤ 7 | 满足（7） |

因此最终 checkpoint 决策为 **fail**，不揭示 checkpoint。

## 失败机制

1. **自由生成的 wire contract 不稳定。** 四个项目不是因为候选数量不足而直接判 miss，而是因 `direction`、claim/review 引用或嵌套 evidence handle 不闭合而整体 unknown。高召回 Detector 的语义生成与机械投影应分开：模型先给有界命题，确定性层再分配 ID、闭合引用并生成 entry review。
2. **guard 缺少成功/失败极性。** PoolTogether 候选把 `drawManager != 0` 的 revert predicate 当成可执行前提，说明静态层需要同时交付 raw predicate、控制效果（revert/continue）和成功路径条件。
3. **authorization closure 只有“目标存在”，没有证明约束生效。** RabbitHole 输入已展开 `onlyMinter` modifier，但闭包只显示其读取 `minterAddress`，没有 guard 或 effect，也没有表达比较结果被丢弃。Luna 仍因 modifier 名称和 state read 将其判成 benign。下一版必须表达 guard enforcement/unused comparison，而不能把“读了 authority 状态”当作“执行了 authority 检查”。

## 结论边界与下一步

这仍是 development 迭代，不是 blind/fresh-holdout 结果，也不能估计 production precision。v2 没有修改 GT、数据集、预分类、实验 26 或关系型 Detector。

下一轮应优先解决三类一般问题：

1. 将 entry review、claim 引用闭合、枚举规范化等机械约束改为确定性后处理，减少 Luna 的无效结构输出；
2. 在静态 guard 中同时表达 raw predicate、revert/success polarity 和成功路径条件，避免把拒绝条件当作可利用前提。
3. 为 modifier/hook 增加 enforcement 语义，明确比较结果是否进入 require/revert/branch，单纯 state read 不得被解释为有效授权。

