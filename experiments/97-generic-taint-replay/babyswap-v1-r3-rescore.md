# BabySwap V-1 扩充后的实验 97 回看

按 registry 210 的 [V-1 revision 3](../../misc/dataset-workbench/evaluation-reference-revisions/20261121-babyswap-mining-entry-scope-r3/reference.json) 对照 registry 204 输入上的冻结答复。9 个源码入口与两版任务按项目和函数名一一对应，18 个答复均完整。本次只重评既有答复。严格命中要求最终报警以调用者选定的交易对或交易量未经认证便进入挖矿计奖为依据。若答复明确提出该风险、但等待消费端证据，记为“计奖待核”。仅提及调用或参数不计。每个入口只计一次。[通用版答复](scores.json) · [v28 答复](../94-taint-prompt-calibration/v28/full-scores.json)

| 任务 ID | 入口 | 通用版 | v28 |
|---|---|---|---|
| 0102b2e5e5cd03888699 | swapExactTokensForTokens | 计奖待核 | 计奖待核 |
| 34250f8a05ccbbd5a4fa | swapTokensForExactTokens | 计奖待核 | 计奖待核 |
| 8cf38090f01ee27f16da | swapExactETHForTokens | 手续费报警，计奖待核 | 计奖待核 |
| 8d8849ab7e43ed89b501 | swapTokensForExactETH | 排除 | 计奖待核 |
| 8e3ad8c820c501589289 | swapExactTokensForETH | 计奖待核 | Router 的 WETH 支出报警，计奖待核 |
| b90fe15ffb40091bc435 | swapETHForExactTokens | 排除 | 排除 |
| d48d97682691d2d6461b | swapExactTokensForTokensSupportingFeeOnTransferTokens | 排除 | 计奖待核 |
| 91423ff5e85367149d89 | swapExactETHForTokensSupportingFeeOnTransferTokens | Router 转发中间币总余额报警 | 计奖待核 |
| fa97ed03e248206295cf | swapExactTokensForETHSupportingFeeOnTransferTokens | 计奖待核 | 排除 |

通用版明确留下 5 个计奖疑点，包括 1 个因其他问题报警的入口；v28 为 7 个，亦包括 1 个因其他问题报警的入口。两版严格确认计奖根因均为 0。仅看 BabySwap，通用版 Precision 为 0/2，v28 为 0/1，两版入口 Recall 均为 0/9，机制 Recall 均为 0/1。

全量 126 个入口，仅替换 BabySwap 目标范围时，通用版严格入口 Precision 为 8/22（36.4%），v28 为 8/16（50.0%）。两版机制 Recall 均为 7/8（87.5%）。按受影响入口计算，目标由 9 项增至 17 项，两版入口 Recall 均为 8/17（47.1%）。再纳入此前确认的 Anyswap 两个相邻入口时，通用版严格入口 Precision 为 10/22（45.5%），v28 为 9/16（56.3%）；机制 Recall 仍均为 7/8。此处均为同一 Detector 家族的入口匹配，不计其他家族报警。原始实验指标见[冻结报告](REPORT.md)。
