# 实验 272 · E2 两项发现准入后的全表重评

registry_version 256 含 117 个纳入案例、193 条案例级 finding，按既有归并得到 173 个独立根因。两项均由 E2 在准入前报出。实验 271 已复核同版本源码与原事件范围，用户据此确认准入。每案保留原 V-1，新增独立 finding。此次重评使用冻结检测输出，新增模型调用和费用均为零。

| 准入 finding | 业务授权 | Scanner | ACTaint | TRACE GPT-4o | TRACE Luna 裸 JSON |
|---|---|---|---|---|---|
| [Visor · AC-EOA-DEPOSIT-CONSENT-01](../../misc/dataset-workbench/evaluation-reference-extensions/20261127-visor-eoa-deposit-authorization/applied.json) | 普通账户授权本次 VISR 存款及可赎回份额的归属 | E2 命中 | 无报告块 | 无报警 | 无报警 |
| [Quixotic · AC-DUTCH-AUCTION-BUYER-CONSENT-01](../../misc/dataset-workbench/evaluation-reference-extensions/20261127-quixotic-dutch-auction-authorization/applied.json) | 买方授权按当前拍卖价格以 ERC-20 成交 | E2 命中 | 无报告块 | 无报警 | 无报警 |

原始 Luna 在两案均有识别失败，记录为未观察到命中，逐案保留 partial。两组展示的 TRACE 在这两案均完成评估。两项准入均基于源码；原事件 V-1 分别对应合约付款人分支与挂牌卖单。本轮没有这两个新增分支的历史利用证据。

| 选版 | 命中根因 | 独立 FP | 未命中 | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| Scanner | 134 | 29 | 39 | 134/163（82.21%） | 134/173（77.46%） |
| ACTaint | 83 | 81 | 90 | 83/164（50.61%） | 83/173（47.98%） |
| TRACE 原始 GPT-4o | 16 | 48 | 157 | 16/64（25.00%） | 16/173（9.25%） |
| TRACE Luna 裸 JSON | 30 | 35 | 143 | 30/65（46.15%） | 30/173（17.34%） |

E2 有 8 个预设目标命中、2 个同家族新发现、3 个独立误报，Precision 为 10/13（76.92%）。预设目标 Recall 为 8/8。四组均无待裁。整体指标的分母包含由 Scanner 首先报出的这两项；这是补录后的回顾性重评。旧版结果见[实验 271](../271-pending-precision/REPORT.md)。

[清单、输入指纹及两项准入记录](manifest.json) · [逐根因结果及 Precision](results.json)。运行 `uv run --offline python experiments/272-e2-gt-rescore/rescore.py` 可只读核对冻结输入与本次评分产物。加 `--write` 重建本实验投影。
