# 接续

实验 50 已完成，不再修改其冻结输入、Prompt、Schema、请求、模型响应和裁决。

已交付：

1. 24 个项目的完整登记源码、Authorization IR v4、证据索引与 27 条 focused-v2 输入；
2. 17/17 历史 evidence-insufficient 任务、23/23 静态证据 obligations 通过；
3. 隔离只读 evidence MCP，含主体绑定、角色别名、跨入口符号序列、共享状态 writer 和 evidence ceiling；
4. smoke v1–v1.5 的全部历史运行；最终 v1.5 为 6/6 有效；
5. 正式 27 pipeline：26 Taint started、24 有效、2 unknown、1 Sink-filtered；
6. finding strict `1/8`，正式机制恢复 `3/8`；10 条稳定对照 7 TN（含 no-sink）、3 abstain、0 FP；
7. 逐案人工裁决、运行成本、原始查询审计和窄范围引用归一化审计。

关键入口：

- 结论：[REPORT.md](REPORT.md)
- 设计：[DESIGN.md](DESIGN.md)
- 运行配置：[config/run-v1.json](config/run-v1.json)
- 汇总：[results/model-summary-v1.json](results/model-summary-v1.json)
- 裁决：[evaluation/adjudication-v1.json](evaluation/adjudication-v1.json)
- 正式原始结果：`results/raw/run-v1/`

若继续，应新建实验 51，不回写本实验。优先目标不是增加查询，而是冻结 v1.5 事实服务后改进判断协议：

1. 将 guard/effect key、role subtype、跨入口 sequence 与 shared writer 变成强制消费的候选骨架；
2. 独立报告 source-level mechanism 与 deployment/project-level verdict；
3. 对状态更新顺序做不变量/非可交换性判断；
4. 明确 relation-local 与 project-wide 两种任务边界及额外 GT 去重口径；
5. 判断稳定后才优化 token 与查询次数，并与 ACTaint 做同口径成本对标。

不得把本轮 `1/8` 外推为总体 recall，也不得把 control task 中发现的 sibling GT 机械计为 FP 或重复 TP。
