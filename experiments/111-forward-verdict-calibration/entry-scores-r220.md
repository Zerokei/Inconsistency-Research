# TIME 补录后，受托执行 Detector 的配对结果

registry 220 将 TIME `Forwarder.execute` 的转发金额授权缺口独立登记为 `AC-FORWARD-VALUE-01`。实验 108 对这项缺口给出了 confirmed，原来按资料计 FP 的一个入口转为 TP。实验 111 提到了同一金额检查，但最终给出 unresolved。两组均沿用原来的 30 个入口、11 个项目、60 份冻结回执，只重新匹配评估参考。[补录事务](../../misc/dataset-workbench/evaluation-reference-extensions/20261122-time-forward-value-v1/applied.json) · [上一版配对矩阵](matrix.md)

| 入口指标 | 108 原版 | 111 收紧版 |
|---|---:|---:|
| confirmed 报警 | 10 | 7 |
| 经核实 TP / 按资料计 FP / 报警中待核 | 7 / 1 / 2 | 4 / 1 / 2 |
| 已核实入口 Precision（TP / 全部报警） | 7/10（70.0%） | 4/7（57.1%） |
| 冻结的 5 个直接目标，入口 Recall | 5/5（100%） | 3/5（60.0%） |
| 同一批 5 个目标，报对指定 finding 的 Recall | 4/5（80.0%） | 2/5（40.0%） |
| 事后将 TIME 加入上述 5 项，入口 Recall | 6/6（100%） | 3/6（50.0%） |
| 同一扩充集，报对指定 finding 的 Recall | 5/6（83.3%） | 2/6（33.3%） |

两版入口 Precision 的差额为 **12.9 个百分点**。两项待核报警均留在各自分母中。108 的两项为 ALP deposit、claim，111 的两项为 ALP claim、Decent receiveFromBridge。两版各有一条 Pickle 报警按已有资料计 FP。Revert Lend H-04 在两版都贡献一个有效报警；它在本次直接目标集合之外。023 在入口上正确指出了另一个已登记的授权缺口，因此入口命中数与指定 finding 命中数相差一项。[108 的逐项复核](../108-forward-recall-retest/entry-precision-r219.md) · [111 的逐项复核](review.json)

## 补录之前，系统已经说对了什么

1. TIME 原始参考只登记了嵌套调用中的发送者身份问题 V-1。已归档的事件请求中，签名金额为零。本次补录的证据是该版本 Forwarder 的付款约束，历史 ETH 留存及损失尚未核实。[准入前的 GT](../../misc/dataset-workbench/evaluation-reference-extensions/20261122-time-forward-value-v1/before/datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/description/assets/evaluation-reference.json) · [事件记录](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/description/assets/payload-verification.json)
2. 实验 86 的冻结答复已区分签名者对指令的同意与支配 Forwarder 余额的权限，也注明实际持有余额是资金受影响的前提。实验 108 进一步明确指出没有绑定 `msg.value` 与 `req.value`。这两份答复共同指向一个独立根因，发现数计 **1**。[86 原答](../86-full-detector-e2e/receipts/2f1ced9afac27242af24.json) · [108 原答](../108-forward-recall-retest/receipts/2f1ced9afac27242af24.json)
3. 111 也指出了金额未绑定，因现有余额和受托权限缺少证据而停在 unresolved，按预定报警门槛未检出该项。补录后复核表明，实际余额决定损失能否发生，源码已足以判断该入口允许怎样使用既有资金。[111 原答](receipts/2f1ced9afac27242af24.json) · [同版本 GT 与源码证据](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/description/assets/evaluation-reference.json)

以上是对既有答复的离线复算。冻结目标上的 Recall 和后来主动发现的根因分别报告。补录后的扩充集用于比较两份既有答复，不能据此估算新项目召回率。registry 220 manifest SHA-256 为 `0692a449f4fe791cdec230fc290a1f15b5a8a964eea9669834143d9d21c2f8b6`。
