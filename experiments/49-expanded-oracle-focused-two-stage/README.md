# 实验 49：扩展人工聚焦两阶段验证

本实验保持实验 48 的 `gpt-6-luna / high`、Prompt、输出 Schema 与
`Sink Agent -> Taint Agent` 协议不变，只扩大评价范围。

新增样本为实验 42 已冻结的 18 条非 dynamic-payload ACTaint 严格漏报和 10 条合法
近邻；它们与实验 48 的 14 条 finding、10 条对照不重叠。新增严格命中 `5/18`，目标
Sink 覆盖 `17/18`；与实验 48 合并为 `14/32`，20 条合法对照为 10 TN、9 弃权、1 FP。

每条仍由人工模拟理想任务组织器，抽取一个中性的 entry/effect/support 子图。因此本
实验测量扩展后的架构能力上限，不测自动候选生成或自动子图剥离 recall。

实验总验收未通过。设计见 [DESIGN.md](DESIGN.md)，逐案结果与归因见
[REPORT.md](REPORT.md)，接续状态见 [CONTINUE.md](CONTINUE.md)。
