# 跨合约来源授权 Detector 本轮定版 · 实验 142

本轮最终选用实验 142。配置采用[实验 139 的逐效果提示词](../139-receiver-effect-verdict/prompt.txt)，首轮输出上限 10,000，截断项补跑上限 20,000。[冻结配置清单](manifest.json)

用户确认 `vader-h14/AC-REDEEM-COOLDOWN-01` 为跨合约来源授权家族的独立 GT。正区块延迟下，USDV 在正常赎回返回后记录交易发起者的冷却区块。直接进入 Vader 成功赎回会省略该写入，导致下一次成熟度检查仍使用旧记录。审计版本的默认延迟为零，具体历史部署的配置与损失未核实。[参考与源码证据](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) · [准入事务](../../misc/dataset-workbench/evaluation-reference-extensions/20261124-vader-redemption-cooldown-v1/applied.json)

| 同一批 32 个入口 | TP | FP | Other_TP | FN | Precision | 扩充目标 Recall | 原开发集 Recall |
|---|---:|---:|---:|---:|---:|---:|---:|
| 142，本轮定版 | 10 | 6 | 3 | 1 | 62.50% | 10/11（90.91%） | 9/10 |
| 149，补入接收端声明 | 9 | 3 | 3 | 2 | 75.00% | 9/11（81.82%） | 9/10 |

142 复用实验 139 的第二项效果。它明确指出同一 `tx.origin` 后续可能以旧记录通过冷却检查，该项从 FP 转为 TP。149 在这个入口确认的两个效果同属余额归属 M-17，只计一次家族外命中，因此漏掉新 GT。两版都漏掉 Decent M-02。原开发集的 10 项沿用实验 148 的家族边界，新增 GT 来自同一队列的报警。本次按根因重评历史答复，模型调用数为 0。[142 采用的原始回执](../139-receiver-effect-verdict/receipts/2050591493d11094ba05ff659a9375e78392d80f09fe9bef98086dd1e57b6c65-taint.json) · [149 原始回执](../149-receiver-declaration-evidence/receipts/9cc839f306ec3070b3e4003ba1e318077a8098afb43646b220fcaa08041904ef-taint.json) · [逐根因结果与来源哈希](finding-rescore-r237.json)
