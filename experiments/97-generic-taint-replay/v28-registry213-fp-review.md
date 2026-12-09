# v28 家族内 FP 结案（registry 213）

以[逐参数裁决](vader-registry212-finding-rescore.json)的 v28 组为底表。冻结答复覆盖 126 个入口，其中 16 个入口报警。按[快速裁决规则](../../misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md#未匹配报警的快速裁决)对三条原待核报警作如下更新。

| 任务与入口 | 裁决 | 依据 |
|---|---|---|
| `225c014ffb1e3efce017` Vader `harvest` | 家族外命中 H-19 | 领取资格由会员与 synth 的存款关系决定。v28 指出领取时间键与会员总权重不匹配。详见[H-19 专项复核](vader-h19-registry213-review.md)。 |
| `7160c4400f2c2465856d` Vader `addLiquidity` | FP，未获根因佐证 | v28 报的是自选 token 的余额参与本池 LP 份额计算，缺少独立身份认证。原审计 H-08 确认了份额公式错误，H-10 讨论了锚定池登记资格；都没有证实本条报警声称的授权缺陷。[原审计报告](https://code4rena.com/reports/2021-04-vader) |
| `8e3ad8c820c501589289` BabySwap `swapExactTokensForETH` | FP，未获根因佐证 | v28 报的是按报价支付可能花掉 Router 预存且另有归属的 WETH。BlockSec 复盘确认可控工厂参与了事件，未证实这项存量 WETH 主张；CertiK 的 BRB-02 讨论另一版 Router 选择 factory 的索引问题。已登记的挖矿计奖根因也不能为该报警计分。[事件复盘](https://blocksec.com/blog/how-we-recover-the-stolen-funds-for-transit-swap-and-baby-swap) · [CertiK 审计](https://certik-public-assets.s3.amazonaws.com/CertiK-Audit-for-BabySwap-X-v18.pdf) |

去重后家族内 9 TP、2 FP、1 FN、0 待核；Precision 为 9/11（81.8%），Recall 为 9/10（90.0%）。另有 3 个家族外根因：Vader H-19、NOVO 的代扣授权缺失和 Behodler 的条件性配置窗口。此处保留原有家族外归属。上述两项 FP 的理由均为检索后未获佐证，可在出现同版本新证据时重开。
