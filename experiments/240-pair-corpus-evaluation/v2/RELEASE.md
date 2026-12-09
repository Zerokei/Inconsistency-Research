# 权限参照函数对 Detector V2

2026-11-26 定版。V2 合并 [V1 按键配对](../../235-a-first-pair-corpus/v1/RELEASE.md)与[代办持有人策略](../../../misc/planning/pair-holder-policy.md)。静态层先从公开入口的业务效果定位 A，再查找操作同一记录、且约束可对齐的独立入口 B。持有人分支识别 A 已经执行的业务策略，以及 B 对受影响持有人执行同一策略的证据。Task Builder 为终审提供两端的权限检查、主体与状态来源。Taint 沿用实验 228 提示，分别评估权限差异是否值得报告以及严重程度。

| 实验 240 · registry_version 249 | V2 |
|---|---:|
| 纳入案例 / 去重源码输入 | 117 / 113 |
| 静态有向对 / 有效终审 / 报警 | 25 / 20 / 10 |
| 去重根因 TP / FP / Other_TP / FN | 6 / 3 / 0 / 2 |
| 按预设八项按键语义目标的 Recall | 75.0%（6/8） |
| 根因 Precision / 逐报警 Precision | 66.7%（6/9） / 70.0%（7/10） |

相对 V1，新增 Ethena M-01 和 LensHandles M-08 两个开发目标，新增误报为 0。范围复核把 #53 Land 和 #76 ReaperVaultV2 保留为冻结规则外的语义邻例。原有八项中符合规则的六项全部命中。持有人分支在 20 份源码输入上缺少完整的类型 AST，独立新项目的召回与泛化效果未测。[全库评测](../REPORT.md) · [范围复核](../scope-review.md)

Scanner 按登记 finding 身份将实验 240 结果投影到现有 registry 247 覆盖矩阵。六个命中均为 Scanner 新增根因，联合覆盖由 121/171 提升到 127/171，剩余 44 个。

## 核验

V2 归档保存持有人分支、全库输出、回执和相关清单，V1 材料使用上面的冻结基线。请在原工作区用下列命令核对文件和复算回执及统计。复算使用同一登记快照、归档 Solidity 源码和 Scanner 根因映射。

```sh
shasum -a 256 -c experiments/240-pair-corpus-evaluation/v2/archive.sha256
shasum -a 256 -c experiments/240-pair-corpus-evaluation/v2/files.sha256
uv run --offline python experiments/240-pair-corpus-evaluation/score.py
```

[本地 V2 归档](../../../misc/archives/pair-detector-v2.zip) · [逐文件 SHA-256](files.sha256)
