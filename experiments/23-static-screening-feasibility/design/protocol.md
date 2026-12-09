# 实验 23 协议：静态候选筛选可行性

## 研究问题

本实验不以“提高 Top-10”为目标，而检验三个相互独立的问题：

1. **可抽取性**：source-confirmable GT 的入口、路径事实、敏感效果及主体—对象—效果关系是否存在于 focus-free 静态事实全集；
2. **可分辨性**：不读取答案的静态候选范式，能否在可接受负担下优先保留正确入口；
3. **适当角色**：静态分析更适合作为硬过滤器、高召回排序器，还是不做语义排除的事实索引。

## 固定输入与隔离

- 数据登记：`datasets/manifest.json` registry 203；
- 完整事实：实验 22 三个项目事实库运行，共 117 案；
- 入口基线：实验 20 `authorization-lanes-v3` 的冻结顺序，只作为一个被比较的既有范式；
- Oracle：实验 19 GT-focused facts、实验 16/17 anchors，以及实验 22 审计后的 call-connected entrypoint 规则；
- 生产侧只读取 buggy 源码派生事实、neutral plans、事实库和实验 20 的 focus-free 排名，不读取 GT、报告、分类、fixed、focus 或 evaluator 输出；
- evaluator 才能读取 Oracle。生产输出中禁止保存 oracle 标记、匹配结果或漏洞结论。

117 案都在实验 20/21 暴露过。本实验可以证明回顾性可行或不可行，但不能证明新项目泛化。

## 候选范式

v1 同时保存自然候选单位，不强制都退化为函数：

1. `all_entries`：所有 implemented、target-scope、外部可达入口；无硬筛选，单位为 function；
2. `frozen_entry_rank`：沿用实验 20 冻结的入口排序，单位为 function；
3. `effect_backward`：敏感 effect 到公开入口的 resolved/dispatch 反向对应，单位为 effect-path；
4. `state_object`：状态对象的 writer/reader 与可达入口关系，单位为 state-object path；
5. `authority_propagation`：从 caller-bound guard/modifier 出发，检查共享对象或效果的其他入口，单位为 authority-to-relation group；
6. `relation_discrepancy`：同一对象/效果上存在不同 guard/modifier/caller-context profile 的入口组，单位为 principal-object-effect relation；
7. `poe_relation`：显式保存 principal candidates、object 和 effect 的关系单位；
8. `static_portfolio`：按固定 lane 顺序轮转上述五类非基线候选，用于观察多范式联合代价，不作为优化后的新 Detector。

敏感 effect 是除 `return_value` 之外的 `state_write`、`external_call`、`low_level_call`、`delegate_call`、`contract_creation`、`asset_send`、`selfdestruct`。v1 不使用函数名、变量名、项目分类或漏洞标签作为特征。

## 预算与测量

不把固定 Top-10 当作唯一口径。每个范式报告：

- 完整候选全集；
- Top-1/5/10/25/50/100；
- 每项目候选 item 的 1%/5%/10%/20%/50%/100%；
- 完整项目事实库字节预算的 1%/5%/10%/20%/50%/100%。

每个点记录 candidate items、去重入口、去重证据函数、候选表示字节、事实分片字节、oracle case/root recall、若交给完整下游查询时的 obligation-owner ceiling，以及候选原生 evidence path 的 obligation-owner coverage。

Top-k 是辅助观察；跨候选单位的主要比较使用项目事实字节比例和入口去重数。

## 理论上限

`all_entries` 与完整事实库单独审计：

- call-connected oracle root 是否存在于 eligible entry universe；
- typed source obligations 是否存在于完整事实库；
- oracle root 的 entry caller principal 是否存在；
- oracle-root-reachable sensitive effects 是否具有对象表达；
- oracle root 到 obligation owner 是否存在 resolved/dispatch 路径；
- 跨文件、跨合约或 caller-context 变化路径是否可恢复。

这里的“对象候选”只是静态表达，不等于已经证明它在语义上受保护。

## 合法近邻与扰动

- 非 oracle 入口只能记作 downstream workload，不能当作 clean negative 或 FP；
- 统计与 oracle root 静态 profile 完全相同的非 oracle 近邻，衡量仅靠静态特征的可分辨性上限；
- synthetic fixture 验证输入顺序置换不改变输出；
- 注入零 effect/零 guard 的 inert entry 时，既有候选相对顺序不得变化；
- 在共享对象上移除一个 synthetic caller guard 时，关系差异候选必须单调出现。

## 裁决规则

实验不预注册一个人为的单点通过线，而依据 Pareto 结果裁决角色：

- 只有当硬过滤范式在各主要分层都保持接近完整入口全集的覆盖，并显著降低负担时，才支持 hard filter；
- 若排序能改善前段覆盖但完整性依赖保留全集，则支持 high-recall ranker；
- 若正确入口与大量合法近邻静态不可区分，或不同范式互补且没有稳定的小集合，则静态分析只适合事实索引/按需查询；
- context/deployment-dependent 案例单列，不将语义缺失伪计为静态提取失败。

看到 evaluator 结果后不得修改 v1 规则；任何新字段、权重或筛选条件必须另开 v2。

