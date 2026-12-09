# 实验 17 接续说明

2026-11-12 后完成四个原基础设施失败的版本化重测。入口为 [infrastructure-retest-manifest-v1.json](infrastructure-retest-manifest-v1.json)、[计划索引](plans/infrastructure-retest-plan-index-v1.json)、[成功运行](results/infrastructure-retest-v2/run-index.json)和[覆盖结果](evaluation/infrastructure-retest-coverage-v2.json)。AnySwap、PoolTogether、Wallet、Yield 均已编译和提取成功；当前源码 Oracle 共 17 个锚点，baseline 15/17，冻结 lane v3 与 portfolio 均 17/17，4/4 案例完整。Yield 的四个 dependency-only 段共 7 个函数均未成为 detector target。首轮 runner 启动环境失败保留在 `results/infrastructure-retest-v1/`；原实验 17/18 输入、失败、汇总和指标未覆盖，0 模型调用，未修改数据集、GT、分类或网页。

2026-11-11 后完成修复：PoolTogether H-02（`sample-071`）的活动单案计划为 [sample-071-plan-v2.json](plans/sample-071-plan-v2.json)，它只把两个 Relayer 编译单元切换到已经验证的 `20261030-import-fix-v1` 上下文。旧 `sample-071-plan-v1.json`、`plan-index-v1.json`、实验 17/18 运行和汇总均保持冻结。新版计划 3/3 编译单元成功；基础 capsule 为 3/5 锚点，冻结 evidence-lane v3 的单 capsule 和 union 均为 5/5。入口见 [修复清单](context-repair-manifest-v1.json)、[计划切换记录](plans/context-repair-plan-index-v1.json)和[覆盖结果](evaluation/context-repair-coverage-lane-v3.json)。未修改数据集、GT 或分类，0 模型调用；未用单案修复重算原全量指标。

实验已完成。入口为 [REPORT.md](REPORT.md) 和 [evaluation/summary-v1.json](evaluation/summary-v1.json)。

已完成：

- 冻结实验 16 v2 扩张器/物化器；
- 使用固定 registry 全部剩余 91 个纳入案例，无结果导向抽样；
- 325 个登记源码 span 在运行前通过 SHA、行号和 quote 字节核验；
- 规则级无专案分支审计通过；
- 3 个代表案例匿名 `case_id` 后归一化事实逐字节一致；
- 第一轮 82/91 success 保持，版本化通用导航 fallback 后统一重跑为 87/91 success；
- 原始覆盖 291/325、74/91；缺口人工复核后为 291/320、78/91；
- 9 个成功案例仍缺 12 个 witness 必需锚点，全部已索引但未详细展开，且全部触发统一截断；
- 4 个环境/编译失败保留在分母；
- 0 模型调用，未修改数据集、GT、分类、实验 16 或网页。

不要误读：

- “通用性通过”只表示代码和配置没有案例专用条件，不表示当前规则对所有 GT 证据充分；
- 78/91 是已知 focus 后的证据完整，不是 Detector recall；
- 91 条是 code-frozen registry remainder，但不是整个研究项目从未见过的 epistemic blind holdout；
- 只有未覆盖的 17 个 span 获得本轮新语义复核，其余 covered anchors 只做了字节核验；
- 未来 v3 若使用这 9 条失败改规则，必须把它们标记为 development，并另找新验证 GT。
