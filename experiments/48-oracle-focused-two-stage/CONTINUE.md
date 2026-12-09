# 接续

实验已完成。24 个手工 focus relation 运行了 48 个 `gpt-6-luna / high` 无工具回合，
全部成功、0 重试、0 工具事件。严格 finding 为 9/14，较实验 47 CLOSURE 增加 Stax
一条；Sink 目标覆盖 14/14。合法对照为 5 TN / 4 弃权 / 1 FP。主门槛因
`focus_solvable` 仅 8/11（要求至少 9/11）而失败。

接续入口：

- [最终报告](REPORT.md)
- [严格裁决](evaluation/adjudication-v1.json)
- [逐案人工决定](evaluation/manual-decisions-v1.json)
- [原始模型汇总](results/model-summary-v1.json)
- [输入审计](results/input-audit-v1.json)

下一步若继续，应另开实验，仅修改 Taint 授权判断与 guard-provenance 最小闭包；先在
Gondi M-10、Malt M-05、Spartan M-03 及合法近邻上开发，冻结后再回放全部 24 包。
不得回写本实验输入、Prompt、响应或裁决，也不得把手工 Oracle focus 表述为自动
Detector 能力。
