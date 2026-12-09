# 实验 97 按 finding 复算（registry 212）

Vader 用原审计编号分别登记兑换入口 `Pools.swap`（H-11）与发行入口 `Pools.mintSynth`（H-13）。两版冻结答复都在各自入口指出了基础资产身份检查缺失及其对应的结算或发行效果。四份答复逐一匹配后，每版在 Vader 计 2 TP。BabySwap V-1 是唯一漏报。

| 126 个入口 | 通用版 | v28 |
|---|---:|---:|
| 报警入口 | 22 | 16 |
| 独立 TP / FP / FN | 9 / 2 / 1 | 9 / 0 / 1 |
| 同家族待裁决报警根因 | 6 | 3 |
| 已裁决部分的 Precision | 9/11（81.8%） | 9/9（100%） |
| 若待裁决项全部为 FP | 9/17（52.9%） | 9/12（75.0%） |
| 目标集 Recall | 9/10（90.0%） | 9/10（90.0%） |

本次复算使用实验 97 的原始模型答复，沿用 [registry 211 复核](vader-registry211-finding-rescore.md) 对其他主张的裁决。两个版本都各有两项家族外主张，单列统计。输入哈希、每条报警的原话及对应 finding 见[逐项复算记录](vader-registry212-finding-rescore.json)。旧 ID 到两个新 ID 的映射见[GT 拆分事务](../../misc/dataset-workbench/evaluation-reference-revisions/20261121-vader-h11-h13-split-r8/applied.json)。
