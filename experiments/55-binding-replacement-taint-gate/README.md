# 实验 55：Binding Replacement → Taint 聚焦集成门

本实验接续实验 54，但不修改其 184 条静态候选或任何历史结果。它只回答一个收窄问题：当五条已知目标原子关系已经由评估 Oracle 选中并与五条合法近邻配对时，统一 Claim/Task 接口和 `gpt-6-luna / high` Taint 能否判断准确的主体绑定方向。

```text
实验 54 原子 replacement Claim
  -> 确定性 adapter + Effect Catalog 解析
  -> authorization-risk-claim-v2
  -> taint-task-v1 + 只读源码/IR 查询
  -> Luna High Taint
  -> authorization-risk-verdict-v1
  -> 确定性 Validator 与配对评估
```

## 边界

- 五个目标：Lens M-08、TraitForge M17、TraitForge H6、Malt M-05、Olas H-02；
- 五个对照：每个目标各一个源码可证的合法近邻；
- 所有样本均为已知开发样本，目标候选由 Oracle 选中；
- 本实验测量的是 selected-claim Taint 能力，不是 Detector 全量 recall；
- 不处理 `missing`、`extra`，不运行实验 54 的全部 184 条候选；
- 不修改 GT、分类、数据集或网页。

验收门槛固定为目标机制与方向 5/5、合法对照 5/5、零误报，并要求 10/10 Claim、Task、Verdict 和验证记录有效。

## 结果

实验已完成，冻结门槛未通过：

- 目标机制与方向 2/5，完整漏洞确认 0/5；
- 合法对照 5/5，误报 0；
- 精确原子关系 10/10；
- 确定性验证记录 8/10；
- 10 个 Luna 回合，无语义重试。

主要问题不是实验 54 的目标候选缺失，而是统一 Task 尚未显式区分 target execution path 与 policy witness path，且 Malt 的 effect closure 停得过早。详见 [REPORT.md](REPORT.md)。
