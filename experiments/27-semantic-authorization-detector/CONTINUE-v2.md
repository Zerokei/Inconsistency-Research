# 实验 27 v2 接续

`semantic-direct-v2` 已完成宽候选语义、authorization closure、relation packet、caller-context lane、离线证据审计和全部 6 个项目回合。Basin 与 PoolTogether 的原始响应经哈希绑定的机械校验范围修正后有效；BendDAO、Holograph、Malt 的已开始回合按冻结协议保留为 unknown，不重采样。RabbitHole 回合完成，但完整引用闭包审计发现一个输入中不存在的 lifecycle handle，已用 `validation-revocation.json` 哈希绑定原响应并将项目记为 unknown。

最终严格裁决为 2 hit、1 miss、7 unknown；5 条 canonical 候选中 4 条 validation-ready；4 个合法近邻仅 1 个获得有效输出支持。7 个 v2 CLI 任务使用 1,464,114 input、71,122 output、7,998 reasoning tokens，恰好不超冻结预算。checkpoint gate 失败，不揭示 checkpoint。最终入口为 [REPORT-v2.md](REPORT-v2.md) 与 [decision-evaluation-v2.json](evaluation/decision-evaluation-v2.json)。

若继续下一版，应把自由语义生成与确定性 wire 投影拆开，给 guard 增加 revert/success polarity，并为 modifier/hook 表达 comparison 是否真正进入 enforcement；不要重跑本轮输出或把本 development 结果称为 blind/fresh-holdout。

v1 的冻结入口保持为 [CONTINUE.md](CONTINUE.md) 与 [REPORT.md](REPORT.md)，不得因 v2 覆盖其哈希绑定内容。
