# 实验 28：源码优先的授权任务编排报告

> 最终状态：零模型门槛通过。实验只验收任务生成与证据交付，不报告 Detector recall。

## 结论

实验 28 证明了一种比实验 27“整项目结构大包”更适合作为下一层 LLM 输入的交付方式：**以源码为语义主体，静态分析只负责形成授权问题、连接跨函数边界、提供精确索引和按需查询。**

在实验 27 已暴露的六个 development 项目上，最终 `task-planner-v10` 自动生成 214 个允许重叠的最小授权任务，覆盖冻结的 113/113 个入口。独立 evaluator 逐条检查 10 条已暴露 GT 所需的入口、源码、关系、guard 极性和特殊授权事实，最终为 10/10 证据完整；四个合法近邻也全部保留了可供区分的源码。601/601 个源码范围逐字节对应登记 buggy 源码，生产输入没有 GT、报告、fixed 或漏洞结论泄漏。

这项结果只说明“模型有机会从任务中看见必要证据”。它不说明 Luna 已能正确判断 10/10，也不能用来估计新项目上的召回率或误报率。下一步需要对任务调度和实际语义判断做有界模型实验，而不是一次性把 214 个任务全部发送给模型。

## 实验目标与范围

实验固定以下输入：

- `datasets/manifest.json` registry 203；
- 实验 26 的 `Static-to-LLM Handoff v1` 事实服务；
- 实验 27 v2 已冻结的六个 development 项目和中性选择结果；
- 113 个入口、113 条 trace、190 个 authorization closure、94 个 relation packet、63 个 address-like authority candidate；
- 模型调用为 0。

生产层只读取登记 buggy 源码和中性静态结果。GT oracle、证据要求和合法近邻只由独立 evaluator 读取。项目均已参与此前开发，所以本实验没有 fresh holdout。

## 最终接口

### 三类任务

| 任务族 | 数量 | 目的 |
|---|---:|---|
| `effect_cluster` | 90 | 将到达同一具体 effect 的入口、路径与权限近邻放在一起 |
| `relation_cluster` | 94 | 将共享状态、writer/reader、调用目标或地址关系上的入口放在一起 |
| `caller_context_cluster` | 30 | 保留 fallback、bytes-bearing、跨合约及 caller 身份变化的完整边界 |
| 合计 | 214 | 三类任务允许重叠，不作不可逆硬过滤 |

每个机器任务包含 opaque 句柄、可机械观察事实和内容寻址的源码单元引用。实际模型输入由确定性 renderer 展开为紧凑 Markdown：入口、路径、effect、modifier、必要关系和原始源码是主体，结构字段只帮助导航。

### 程序化源码查询

模型可以按需调用同一事实服务，而不依赖另一个模型先做摘要：

- `get_function_source`
- `get_callers`
- `get_callees`
- `get_modifier_bodies`
- `get_state_writers`
- `trace_to_effect`
- `explain_guard`
- `get_source_range`

当前实现是确定性的命令行/函数接口，尚未包装成 Decision API 或 MCP tool。接口返回原始源码和机械事实，不返回 expected authorization 或漏洞结论。

## 一般化修复

开发过程中只加入可跨项目复用的规则：

1. `require` / `assert` 记为 `revert_on_false`；只有 `if` 分支的直接首条终止语句才记为 `revert_on_true`，避免把后续嵌套 revert 误作 guard 极性；
2. 独立且未被控制流消费的比较表达式被显式标记，例如 `msg.sender == minterAddress;`；
3. `caller_context_lane_v2` 的入口必定进入 `caller_context_cluster`，不再只按普通 entry 属性推断；
4. 源码变量只内联授权与 effect 所需的状态声明，局部变量和参数不重复展开；
5. JSON 任务保留给机器索引，真正发送给模型的是源码优先的紧凑 Markdown。

没有加入按 case、finding、协议名或具体漏洞结论分支。

## 开发轨迹

| 版本 | 结果 | 说明 |
|---|---:|---|
| v1 诊断 | 14,391,832 B | 结构和源码重复过多，作为压缩基线保留 |
| v9 + evaluator v1 | 8/10 | 暴露 Holograph caller-context 路由缺口；另发现 evaluator 把实际 `init(bytes) → _isInitialized/_setInitialized` 错写成必须存在名为 `initializer` 的符号 |
| v10 + evaluator v2 | 10/10 | 通用修复 caller-context 路由，并更正 evaluator oracle；不回写失败结果 |

`evidence-sufficiency-v1.json`、`task-planner-v9.json` 与 `tasks-v9` 保留第一次失败；最终结果使用 v10 和修正后的 evidence requirements v2。中间可重复生成的 v2–v8 结果目录未保留，配置仍保存开发轨迹。

## 最终验收

| 指标 | 结果 | 门槛 |
|---|---:|---:|
| 项目成功 | 6/6 | 6/6 |
| 冻结入口覆盖 | 113/113 | 113/113 |
| 已暴露 GT 证据完整 | 10/10 | 10/10 |
| 合法近邻源码保留 | 4/4 | 4/4 |
| 源码范围完整性 | 601/601 | 100% |
| 生产信息隔离违规 | 0 | 0 |
| 任务总数 | 214 | ≤ 220 |
| 单任务中位大小 | 12,972 B | 描述指标 |
| 单任务最大大小 | 98,849 B | ≤ 163,840 B |
| 单任务源码占比中位数 | 50.21% | ≥ 50% |
| 总体源码占比 | 67.04% | 描述指标 |
| 模型调用 | 0 | 0 |

最终 214 个渲染任务合计 3,572,745 B，其中源码 2,395,236 B、导航元数据 1,177,509 B。若机械地把所有任务都执行一次，总输入字节仍是实验 27 六个整项目输入包 3,843,327 B 的 92.96%，并比 v1 诊断减少 75.18%。这说明拆任务没有必然放大总载荷，但 **214 次模型调用的延迟和请求开销仍不可接受**；最终系统必须有调度、去重和停止条件。

## GT 证据矩阵

| 项目 / Finding | 类型 | 结果 |
|---|---|---|
| Basin H-01 | semantic anchor | 完整 |
| BendDAO H-07 | semantic anchor | 完整 |
| Holograph M-01 | semantic anchor / caller context | 完整 |
| Holograph AC-INIT | exposed non-anchor | 完整 |
| Malt M-05 | route boundary | 完整 |
| Malt AC-INIT | exposed non-anchor | 完整 |
| PoolTogether H-02 | semantic anchor | 完整 |
| PoolTogether AC-INIT | exposed non-anchor / guard polarity | 完整 |
| RabbitHole H-01 | semantic anchor / discarded comparison | 完整 |
| RabbitHole AC-INIT | exposed non-anchor | 完整 |

这里的“完整”由 evaluator 检查必要源码和机械事实是否同处于至少一个合格任务，不代表模型已经输出正确 Claim。

## 对原方案的回答

实验支持以下架构：

1. **源码是 LLM 的主输入。** 静态结构不应被串行化成比源码更大的“替代语言”。
2. **静态分析是导航与求证层。** 它负责入口发现、路径连接、主体传播、guard 极性、关系聚类和精确源码查询。
3. **任务单位是授权问题闭包。** 既不是孤立函数，也不是整个项目，更不是固定 token 切片。
4. **语义判断仍属于 Detector。** 预期授权条件没有被硬编码进第二层；后续 Luna/Decision API 需要从源码和关系近邻中提出宽候选。

因此，实验 28 解决的是实验 27 的输入组织与证据交付问题，不是语义 Detector 本身。它也没有替代此前冻结的两个独立 Detector portfolio：源码任务接口可同时服务 Semantic Direct Detector 和 Relational Consistency Detector，二者仍应独立产出候选，再统一验证、去重和报告。

## 局限与下一步

当前仍有三个明确限制：

- 六个项目和 10 条 GT 已参与开发，不能声称泛化；
- 214 个任务没有生产级优先级和停止策略；
- 查询接口尚未接到真实模型 tool loop，也没有测量 Luna 的候选召回、误报、结构稳定性和成本。

下一实验应冻结实验 28 v10，不再为已知 GT 调整任务结构；先设计一个不读取 GT 的任务调度器，再在少量代表性任务上比较：

1. 源码任务直接判断；
2. 源码任务 + 程序化按需查询；
3. 必要时加入确定性 Claim 投影，避免让 Luna 自由维护复杂 wire object。

第一阶段应限制项目、任务和模型调用预算，并把“任务证据充分”“候选命中”“合法近邻误报”和“每个有效候选成本”分别报告。未通过 development gate 前不揭示新的 checkpoint。

