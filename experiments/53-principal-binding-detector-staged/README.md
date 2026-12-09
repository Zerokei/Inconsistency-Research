# 实验 53：Principal Binding Detector 分阶段开发

> **终态：PB-0 未通过，已按门控计划停止。** 静态候选目标为 3/3，但三个 Luna High 目标回合仅恢复 2/3；TraitForge M17 暴露了 Claim 将多个主体、效果与授权 consumer 合并的问题。其余 33 个 Claim 及 PB-1 至 PB-3 均未运行。详见 [REPORT.md](REPORT.md) 与 [CONTINUE.md](CONTINUE.md)。

本实验实现实验 52 冻结的 PB-0 至 PB-3 路线。生产路径只读取登记 buggy Solidity、中性 `target_scope`、Authorization IR 和确定性派生事实；GT、报告、fixed、人工 Oracle 与预分类仅供隔离评估。

流水线为：

```text
buggy source
  -> authorization-program-ir-v4
  -> effect-decision-catalog-v1
  -> principal-slot-index-v1
  -> semantic_direct / relational_consistency Detector
  -> authorization-risk-claim-v2
  -> taint-task-v1
  -> gpt-6-luna / high + read-only evidence queries
  -> authorization-risk-verdict-v1
  -> validated-risk-record-v1
```

阶段顺序固定：

- PB-0：Ethena M-01、Lens M-08、TraitForge M17；
- PB-1：增加 TraitForge H6、Malt M-05、Olas H-02；
- PB-2：增加 BendDAO H-07、Vault H-04；
- PB-3：增加去重后的 Vader USDV/VADER origin 家族。

每阶段必须保持此前家族零回退，并通过合法近邻和跨类哨兵。Detector 不使用 Top-K；结构去重后若单项目超过 256 个 Claim，阶段以 candidate overflow 失败，不抽样。

PB-3 即使达到当前 GT 10/10，也只构成 current-GT coverage prototype。根据用户决定，至少六个独立项目的外部 validation 在 PB-3 后另开实验，不在本实验内补样或回写 GT。

实际执行在 PB-0 首个失败门槛结束，后续阶段规划仅作为冻结设计保留，不能视为已实施结果。

