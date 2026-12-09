# 实验 156 · 核对未决主张的权益依据

从 152 保守策略的 7 个 open 主张开始，仅在这 4 个入口上进行第三次源码复核。若受保护权利确实需要额外假定且缺乏独立依据，撤回该效果。其他第一、二轮决定保持原样。输入仅含生产源码与效果描述。4 次 10k 请求全部通过校验。[冻结清单](manifest.json) · [结果](results.json)

在 registry_version 236 的原 32 项上得到 9 TP、1 FP、2 Other_TP、1 FN，家族 Precision 和 Recall 均为 90%。与 152 相比，额外 4 次模型调用没有减少家族误报，还撤回了一个原审 H-10 关于空入金建立 Anchor 的家族外命中。继续将 152 作为开发首选。

剩余误报位于 Vader.addLiquidity。模型证明了新 LP 份额铸出后，记名成员有权赎回它。但待验证的是铸造前的池内余额差额是否已经属于某个特定主体，以及这次记账是否侵犯该主体权益。新份额的可赎回性不能为原有差额建立归属依据。另三个入口的 GYM、GFA 和 Decent 桥后执行根因均得到保留。[既有评审依据](../149-receiver-declaration-evidence/README.md) · [复核答复](results.json)

```sh
uv run --offline python experiments/156-receiver-entitlement-review/trial156.py verify
uv run --offline python experiments/156-receiver-entitlement-review/trial156.py score | diff - experiments/156-receiver-entitlement-review/results.json
```
