# 接续说明

实验 51 已冻结授权风险流水线的阶段职责和机器可读数据契约，并完成旧 GT 预分类的复用审计。未运行模型，未修改数据集、GT 或正式分类。

下一步应另开实验 52，创建 `FormalRiskMapping` 草案：

1. 从 `misc/writing/semantic-preclassification.json` 自动继承 173 条稳定 finding 身份和旧语义字段；
2. 将旧 `primary` 保留为 protected-control/business tag，不直接当作新风险主类；
3. 为每条 finding 人工裁决四种风险机制、发现路径、方向和复杂度标签；
4. 优先 Review 10 条 `relation_only`、25 条 medium confidence、`eligibility_policy` 候选及排除集边界；
5. 分类冻结后才选择首个类别的 development / validation / legal-neighbor / cross-category-sentinel 数据。

不得在实验 51 中追加新的分类结果，也不得回写实验 27 的 `authorization-claim-v1`、实验 44 的 IR v4 或实验 50 的历史判决。
