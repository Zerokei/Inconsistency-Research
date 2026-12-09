# 实验 51：授权风险流水线接口冻结

本实验是零模型设计冻结，不运行 Detector、Taint 或新的 GT 分类。

它完成两件事：

1. 冻结从静态事实到最终报告的处理边界，以及 Detector、任务组织、Taint、确定性验证和 Portfolio 合并之间的数据契约；
2. 盘点此前已经完成的 GT 分类成果，判断哪些内容可以直接继承到下一轮形式化预分类，避免重新从头理解 173 条 finding。

核心决定：

- `Sink` 保留为 IR 中的 Effect/Decision 语义对象，不作为独立 LLM Agent 或硬过滤器；
- 两个独立 Detector 均输出 `authorization-risk-claim-v2`；
- `AuthorizationRiskClaim` 是 Detector 的标准化候选，不是新的处理阶段，也不是已确认 finding；
- 任务组织器只能收集证据，不能修改或预先裁决 Claim；
- Taint 分开判断源码机制与授权政策；
- 确定性验证器只检查结构、引用和自洽性，不重新作安全判断；
- 旧预分类继续作为研究草案，只读复用，不回写 `datasets/ac_categories.json`。

入口：

- [冻结设计](DESIGN.md)
- [GT 预分类复用审计](PRECLASSIFICATION-REUSE-AUDIT.md)
- [机器可读接口](schema/authorization-risk-pipeline-v1.schema.json)
- [既有成果绑定清单](references/preclassification-source-inventory-v1.json)
- [接续说明](CONTINUE.md)

本实验不修改数据集、GT、正式分类、网页及实验 27、44、50 的历史文件。
