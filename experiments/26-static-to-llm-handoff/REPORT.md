# 实验 26：静态层交付验收报告

## 结论

**Static-to-LLM Handoff v1 通过当前 registry 203 上的零模型交付验收。**

这里的“通过”有一个严格限定：静态层已经可以作为后续 Decision API 或 `gpt-6-luna/high` 的**可查询事实服务**，但不能把完整事实库或所有候选一次性塞入 prompt，也不能由静态层恢复 expected authorization 或作漏洞结论。

最终生产侧 117/117 项目成功，完整保留 6,704 个规范入口；独立 evaluator 恢复 117/117 个已知案例、195/195 条修复后入口路径、1,374/1,374 条 typed obligations，以及跨文件/跨合约子集的 1,065/1,065 条 obligations。12/12 合法对照仍可交付，26/26 development 项目在反转 shard 输入顺序后语义输出一致，生产信息隔离违规为 0，模型调用为 0。

117 个项目都参与过历史实验，因此这是一项当前数据集上的工程验收，不是 fresh-holdout 泛化率，也不是 Detector recall。

## 最终架构

静态层不再承担“用一个 Top-k 决定哪些函数有资格被看见”的职责，而是形成以下结构：

1. 实验 22 的 301,691,298 B 项目级共享事实库保存完整、可寻址的机器事实；
2. 实验 20 的 focus-free 候选队列只决定阅读顺序；
3. 实验 24 的 exact alias、conservative virtual dispatch 和 lifecycle entry 修复补全入口与调用图；
4. 实验 26 生成完整入口尾部，并提供 `expand_entry`、`list_effects`、`trace_to_target` 和 comparison-neighbor 查询；
5. LLM 层只在需要时读取候选、effect、具体 trace 或 continuation 页面。

`Relation Stub` 和固定 Top-k 均不再是硬过滤器。`unresolved`、合成 dispatch 假设和未闭合 frontier 必须显式保留，不能静默解释为安全。

## 候选队列

实验 20 原队列包含 6,369 个函数级候选。按精确实现身份合并后，得到 6,325 个已排序的规范入口；实验 24 的通用图修复和 lifecycle 覆盖又补出 379 个入口，最终完整尾部为 6,704 个入口。

| 指标 | 结果 |
|---|---:|
| 项目 | 117/117 |
| 规范入口 | 6,704 |
| 继承软排序的入口 | 6,325 |
| 完整尾部新增入口 | 379 |
| 有 caller principal 的入口 | 6,704/6,704 |
| 精确源码引用有效 | 6,704/6,704 |
| 队列总字节 | 8,552,573 B |
| 每项目队列中位 | 45,383 B |
| P95 / 最大 | 236,680 B / 509,840 B |

相同 117 项目的实验 20 候选 JSON 为 15,642,545 B；v1 队列减少 45.3%。这来自实现身份合并和把完整路径延迟到按需查询，不来自删除候选。

## 已知路径与 typed obligation 交付

最终严格 evaluator 不只检查“入口和 focus 是否存在”。它重新恢复每条 typed obligation 的 owner function，并要求 handoff 实际提供相应类别的 `function`、`guard`、`effect`、`call_edge`、`argument_binding`、`data_edge`、`lifecycle_fact`、`unresolved` 或 `variable` 证据。

| 验收项 | 结果 |
|---|---:|
| 已知案例可恢复 | 117/117 |
| 修复后入口 trace | 195/195 |
| 旧 oracle roots 保留 | 179/179 |
| trace 主体可见 | 195/195 |
| trace 源码引用有效 | 195/195 |
| owner trace | 223 条去重 trace |
| typed obligations | 1,374/1,374 |
| 跨边界 cases | 64/64 |
| 跨边界 typed obligations | 1,065/1,065 |

四种历史基础图缺口均由通用规则覆盖：BendDAO 的精确 alias、P404 和 Ethena 的 virtual override、Stader 的 constructor lifecycle entry。Ethena 的旧 declared entry 已失效，最终 evaluator 通过修复后的源码图恢复 2 个入口；没有为案例名写分支。

## 一次失败揭示的接口缺口

严格验收的第一次运行保存为 `acceptance-v3.json`，只交付 1,160/1,374 obligations，跨边界为 885/1,065。214 个缺口全部属于：

- 108 个 `call_edge`；
- 106 个 `argument_binding`。

根因不是图中没有这些事实，而是最初的 trace 只附带“最短路径上被走过的调用边”，没有附带每个已交付 frame 内的其他直接 outgoing calls。

最终修复是通用的：每个 frame 同时交付其完整直接 `call_facts`，保留 caller-context、目标、参数绑定和源码引用。没有增加案例、函数名、合约名或锚点条件。修复后的 `acceptance-v4` 和增加描述性审计的最终 `acceptance-v5` 均达到 1,374/1,374。

## 主体、对象、效果与近邻

- 34,652/34,652 条 call edge 都保留 caller-context 字段和 argument-binding 字段；字段可以为空，但不会因表示层丢失。
- 17,829 个敏感 effect 全部得到对象句柄；其中 17,778 个（99.71%）有明确变量或 target expression，51 个只能使用 effect-kind fallback，必须保留不确定性。
- 195 条已知 trace 中，136 条产生至少一个基于共享对象的 comparison neighbor，共 1,006 条；comparison 只描述 guard、modifier 和 caller-context 的可观察差异，不标记哪一条安全。
- 12 个合法对照全部保留并可交付；11 个能在首个 8-frame 页面中得到 comparison neighbor，ERC2771 正常转发对照首屏为 0，但其入口和实际事实仍完整保留。
- 全事实库中的 6,901 条 unresolved 均保持可寻址；它们不会被当成闭合或安全证据。

## Continuation 与数据量

五个高负载样本的 continuation 均精确闭合，没有重复或静默截断：

| sample | 最终函数数 | 32-frame 页数 |
|---|---:|---:|
| Holograph M-01 (`sample-054`) | 523 | 17 |
| Maia M-19 (`sample-063`) | 257 | 9 |
| TraitForge H6 (`sample-079`) | 26 | 1 |
| TraitForge M17 (`sample-080`) | 183 | 6 |
| Vader M-01 (`sample-083`) | 273 | 9 |

这说明静态层解决了“证据丢失”，没有解决“模型应该一次读多少”。如果把 195 条已知 trace 全部物化，其 handoff 中位为 33,304 B，P95 为 216,259 B，最大为 550,935 B；去掉 comparison、只为 typed obligation 定位 owner 的 223 条 trace，中位为 38,146 B，P95 为 164,740 B，最大为 237,551 B。

因此，后续 LLM 层必须把 Static-to-LLM Handoff 当成查询协议，而不是静态大 JSON：先读候选摘要，再按 effect/trace 请求证据；comparison、完整 outgoing calls 和 continuation 应按任务需要加载。

## 验收矩阵

所有硬门最终通过：

- 117/117 生产构造；
- 100% 完整入口尾部；
- 100% caller principal 与入口源码引用；
- 117/117 已知案例和 195/195 root trace；
- 1,374/1,374 typed obligations；
- 1,065/1,065 跨边界 typed obligations；
- 12/12 合法对照；
- 26/26 development 反序稳定；
- 5/5 高负载 continuation 精确闭合；
- 0 生产信息隔离违规；
- 0 模型调用。

详细逐案矩阵见 `evaluation/acceptance-v5.json`，第一次严格失败见 `evaluation/acceptance-v3.json`。

## 对后续系统设计的含义

静态层现在应冻结在“事实完备、软排序、可按需查询”的职责上，不继续尝试在这里判断 expected authorization。下一层需要完成的工作是：

1. 从候选事实中选择值得判断的 entry/effect/trace；
2. 恢复“谁本应有权造成该效果”的语义条件；
3. 比较实际事实与预期条件；
4. 对高风险命题做确定性验证或 PoC。

Decision API 与 `gpt-6-luna/high` 都应面对同一模型无关契约。模型选择、升级路由和 token 预算属于下一实验，不应回写本次静态层结论。实验 25 继续保持延后，不因本实验通过而自动恢复。
