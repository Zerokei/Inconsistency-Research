# 实验 19：lane-only 全量统一回放报告

## 结论

冻结实验 18 的 lane v3、放弃 baseline/portfolio 并集后，统一回放的 117 个案例全部完成编译和静态提取。lane-only 覆盖 418/419 个有效源码锚点（99.76%），116/117 个案例证据完整（99.15%）。

唯一缺口仍是 ALP / StableCoinVault V-1 的 `E-code-3`：`AggregationRouterV5.sol:2888-2900` 中 Router 以金库为 `caller()` 消耗授权并执行 `transferFrom` 的效果。没有为该案例增加专用规则，也没有用 baseline capsule 补图。

因此 lane-only 可以冻结为下一阶段的默认静态证据子图。portfolio 保留为历史覆盖上界和调试材料，不进入默认流水线。

## 统一结果

| cohort | 提取成功 | 锚点覆盖 | 完整案例 |
|---|---:|---:|---:|
| 实验 16 原 26 案 | 26/26 | 99/99 | 26/26 |
| 实验 17 完整余集 | 91/91 | 319/320 | 90/91 |
| 合计 | **117/117** | **418/419** | **116/117** |

实验 17 原四个基础设施失败均使用已版本化的 active plan：AnySwap 与 Yield 使用真实 Solidity 0.8.1，PoolTogether 使用补齐 import closure 的 v2 计划，Wallet 使用登记的 0.4.17 规范化源码。Yield 四段 `target_scope` 依赖代码参与编译但不作为检测目标。

## 数据量

117 案共物化 136 个 lane capsules；99 案一个 capsule、17 案两个、1 案三个。

| 指标 | 中位数 | P95 | 最大值 | 总量 |
|---|---:|---:|---:|---:|
| 每案 lane capsule 合计 | 782,495 B | 1,864,838 B | 3,122,211 B | 96,789,201 B |
| 每案最大单 capsule | 759,249 B | 1,353,815 B | 1,408,866 B | 83,411,991 B |
| facts | 934,628 B | 2,341,375 B | 2,735,064 B | 121,111,234 B |

该数据不能与实验 18 的 87 案分布直接视为同一总体，但它给出了当前统一 117 案的实际下游输入规模。与 portfolio 相比，默认流水线只发送 lane capsules，不再为一个锚点承担 baseline 并集的累计数据量。

## 未解析边界

完整 facts 中保存了以下 unresolved 标记：`deployment_binding` 2,907、`assembly_semantics` 452、`low_level_target` 300、`truncation` 153、`dynamic_dispatch` 51。它们是需要下游保留证据上限的结构标记，不能直接解释为漏洞、漏报或 3,863 个独立问题。

ALP 案例自身保留了 8 个 `low_level_target` 和 1 个 `truncation` 标记。因此即使 Router 效果没有进入 lane capsule，下游也不应把缺少该效果解释为已经证明安全。

## 证据等级与限制

- lane v3、配置、117 案计划清单和 evaluator 均在完整回放前冻结；
- 正式清单生成前只修复了清单构建脚本中的布尔常量拼写；两案 smoke 与完整回放之间没有修改 runner、evaluator 或 lane 规则；
- 正式运行 117/117 成功，保存的 117 份 facts 和 136 份 lane capsules 共 253 个文件全部通过 SHA-256 与字节数核验；
- coverage evaluator 第二次运行与保存结果逐字节一致；
- 0 模型调用，未修改数据集、GT、分类、历史实验或网页；
- focus 仍来自已知评估导航，自动候选发现、授权语义恢复与漏洞判断均未测量；
- 实验 16 样本参与过 v2 缺口修复，实验 18 也使用过实验 17 缺口案开发，因此本实验是统一工程基线，不是严格盲测泛化证据。

## 下一阶段

静态证据保留已经达到可接受水平，下一实验应停止继续围绕 418/419 调整构图，转而移除已知 focus。输入只保留登记源码与中性编译上下文，静态层自动生成候选入口和 lane capsule，主要指标为：

1. GT 入口进入候选集合的比例；
2. GT 路径在 top-1、top-5、top-10 中的比例；
3. 每项目候选数、capsule 总量和大项目尾部规模；
4. 候选中是否保留入口、主体边界、敏感效果和 unresolved 证据上限。

该阶段测量 candidate recall 与候选负担，仍不要求漏洞结论。只有候选生成稳定后，才把 AI 用于主体角色、受保护对象、效果和调用帧的结构化恢复。

实验 20 不能把现有计划中的 `focus_locations` 简单删除后称为盲测：实验 16 的 optimized plan 曾依据已知缺口补入独立编译根，实验 17 的计划也以登记导航组织上下文。应从 manifest 登记源码和确定性 import closure 重建中性编译上下文；若首轮仍复用现有 compilation units，只能称为 context-conditioned candidate pilot，并单独披露该限制。

## 结果入口

- `config/plan-index-v1.json`：117 案冻结执行清单；
- `results/lane-only-v1/run-index.json`：完整运行、编译器与逐文件哈希；
- `evaluation/coverage-v1.json`：419 锚点逐案覆盖与数据量；
- `tools/verify_saved_results.py`：只读核验入口；
- `manifest.json`：输入、策略、运行和结果身份。

