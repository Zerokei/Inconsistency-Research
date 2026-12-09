# 实验 48：人工任务组织下的两阶段授权判断上限

本实验手工模拟位于静态闭包与 LLM Detector 之间的任务组织器：对实验 47 的同一批
14 条 ACTaint 漏报 finding 和 10 条合法对照，逐案只保留一个候选授权关系所需的
入口、受保护效果、主体传播、guard 与最小对照/consumer 子图，然后运行冻结的
`Sink Agent -> Taint Agent`。

本实验回答的是：**如果候选 effect 与相关结构已经被理想地聚焦，两阶段架构是否
具备判断能力？** 它不测自动候选生成、自动子图剥离或项目级 recall。

实验已完成：严格 finding 9/14，目标 Sink 14/14，`focus_solvable` 8/11，合法对照
5 TN / 4 弃权 / 1 FP；由于主门槛要求至少 9/11，最终验收失败。聚焦相对实验 47
CLOSURE 新增 Stax 一条严格 TP，但 Gondi M-10、Malt M-05、Spartan M-03 仍暴露
Taint 授权语义缺口。

具体设计见 [DESIGN.md](DESIGN.md)，结果见 [REPORT.md](REPORT.md)，当前状态见
[CONTINUE.md](CONTINUE.md)。
