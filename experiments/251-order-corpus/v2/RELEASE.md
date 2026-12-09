# E2 未授权代扣指令 V2

2026-11-27 定版，registry_version 247。E2 验证付款人授予路由的代扣许可是否覆盖提交者选择的本笔业务指令。V2 新增识别直接传给 token.call 的内联 ERC-20 代扣编码。付款人、资产、数量、收款方及执行者均由静态层绑定，Taint 沿用实验 233 的提示。[冻结实现与逐报警依据](release.json) · [全库差分](../REPORT.md)

| 冻结指标 | 结果 |
|---|---:|
| 枚举的公开可变入口 | 3,360 |
| 生产候选 | 27（V1 为 24） |
| 有终审的入口 / confirmed | 23 / 16 |
| 去重 TP / Other_TP / FP / 预设目标 FN | 8 / 0 / 2 / 0 |
| 已裁决根因 Precision | 8/10（80.0%），另有 3 条历史报警待裁 |
| 预设家族目标 Recall | 8/8（100%） |

覆盖 #4、#8、#26、#55、#77、#95、#166 及 Anyswap AC-PERMIT-ORDER-01。新增的三个 Anyswap 入口归入同一项源链业务授权缺口。原 Scanner 矩阵据此从 130/171 增至 131/171，剩余 40 项。[按根因计分](../results.json)

23 份终审中，20 份沿用仅输出预算不同的历史结果，1 份复用完全相同的请求，2 份为本次新增审查。4 个未变候选缺少可用历史回执。全部 27 个候选的 Precision 和留出项目 Recall 均待测。

以下命令在仓库根目录只读核对输入、实现和回执指纹，并复算计分。

```sh
shasum -a 256 -c experiments/251-order-corpus/v2/files.sha256
uv run --offline python experiments/251-order-corpus/score.py verify
```
