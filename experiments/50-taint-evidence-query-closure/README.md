# 实验 50：Taint 按需证据查询与闭包增强

本实验为冻结的 Sink→Taint 架构增加隔离只读证据查询，使 Taint 能在完整登记 buggy 源码和 Authorization IR 上按需补齐主体绑定、调用边界、状态 writer、跨入口序列及 evidence ceiling。

零模型侧通过 27/27 输入审计、17/17 证据任务和 23/23 obligations；最终 v1.5 development 为 6/6 有效。正式运行 27 条 pipeline，其中 1 条 Sink 过滤，26 个 `gpt-6-luna / high` 回合得到 24 个有效输出、2 个 unknown。

8 条历史未解决 finding 中 strict TP 为 `1/8`，正式正确机制恢复 `3/8`；10 条稳定合法关系为 6 TN、1 条 no-sink TN、3 abstain、0 FP。实现验收通过，但判断效果仅部分改善：当前瓶颈是 Taint 对精确主体角色、跨入口状态影响和风险政策的判断，不是静态事实不可达。

- [设计与冻结协议](DESIGN.md)
- [最终报告](REPORT.md)
- [逐案裁决](evaluation/adjudication-v1.json)
- [模型与成本汇总](results/model-summary-v1.json)
- [接续说明](CONTINUE.md)

本实验不修改数据集、GT、分类、网页或实验 48/49，也不把人工 focus 结果表述为自动 Detector recall。
