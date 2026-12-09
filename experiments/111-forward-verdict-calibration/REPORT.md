# 实验 111 · 受托执行 Taint 的确认门槛

**保留实验 108 作为该家族的基线。** 新提示词使 ALP 的 `deposit` 识别到后续结算约束，也撤回了 TIME 的残余余额报警。但 ALP 的公开 `_swap` 和 Maia 的 `payableCall` 同时从命中转为待核，直接目标入口召回从 5/5 降到 3/5。没有通过预定验收门槛。[预先冻结的实验设计](manifest.json) · [逐入口回执与裁决](matrix.md)

| 30 个入口、11 个项目 | 实验 108 | 实验 111 |
|---|---:|---:|
| 全部确定报警 | 10 | 7 |
| 经核实的入口 TP | 6 | 4 |
| 按项目资料计 FP | 2 | 1 |
| 已报警但复核证据不足 | 2 | 2 |
| 按已核实入口计算的 Precision（TP / 全部报警） | 6/10（60.0%） | 4/7（57.1%） |
| 5 个直接目标的入口 Recall | 5/5（100%） | 3/5（60%） |
| 5 个指定 finding 的根因 Recall | 4/5（80%） | 2/5（40%） |
| 模型自身给出待核 / 排除 | 9 / 11 | 15 / 8 |

入口 TP 要求答复说对该入口已核实的一项授权问题。023 的答复在两组都命中已登记的另一项额度问题，120 Revert Lend 属于原定五个直接目标以外的 TP。两组的已核实入口 TP 各自对应不同的 finding。081 是有已知条件的独立观察项。若排除两个仍待核的报警，仅在已裁决报警中计算，TP 占比从 6/8 升到 4/5。该口径忽略了两项丢失的真阳性，不能单独作为替换依据。[原始评分口径](../108-forward-recall-retest/entry-precision-r219.md) · [本轮计数](summary.json)

## 哪些判断改变了

- **ALP 的两个开发入口改善了一个。** `deposit` 从报警转待核。新版明确考虑兑换后的子金库存款，以及返回零份额引起的整笔回滚，能够说明缺失事实怎样影响结论。`claim` 仍然报警。它加上了兑换和转账均须成功的前提，但仍未证明持有人能动用超出个人奖励的资产，且把 `missing` 留空。[deposit 答复](receipts/4638c7607597ad1737ac.json) · [claim 答复](receipts/9c45139f91430f773e3b.json)
- **漏掉两个原有的真阳性。** 在 ALP `_swap`，模型因缺聚合器实现而保留“聚合器可能自行限制指令”的解释。在 Maia `payableCall`，它正确识别原生币总支出受本次 `msg.value` 约束，却要求更多证据判断谁有权使用账户身份。实际同合约里有绑定账户用户的字段，相邻的 `call` 也有显式调用者限制；这两段没有进入 `payableCall` 的冻结任务包。后一个例子说明，任务对“谁有权使用该账户”的证据覆盖也影响审慎裁决。[ALP 回执](receipts/a40e50580440779f496a.json) · [Maia 回执](receipts/d9eb5f986244cd8830ce.json) · [Maia 已登记源码](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol)
- **撤回一个按资料计的 FP，又出现一个证据不足的确定报警。** TIME 的签名范围被正确保留，模型将转发器是否另有受保护余额列为缺口。Pickle 的原报警仍在。Decent `receiveFromBridge` 从待核转为报警；已交付的实现含 `onlyOwner`，答复直接认定 UTB 为 owner，材料仅支持条件性路径。它既不计直接目标 TP，也不作为已证明安全的负例。[TIME](receipts/2f1ced9afac27242af24.json) · [Pickle](receipts/3aa00746134a9ee7831b.json) · [Decent](receipts/01d292e5e39fc28bbaea.json)
- **三个基线排除转为待核。** Revert Lend 的 `swapAndMint`、`swapAndIncreaseLiquidity`，以及 Centrifuge 的 `burn` 均须进一步复核。前两项已提供用户出资或金额限制，后一项可见固定函数选择器。没有把这三项当作已证明安全的负例。若待核也须送人工，报警加待核的总量从 19 升到 22。[完整矩阵](matrix.md)

## 对照与复核方法

两组都使用实验 108 在 registry 217 冻结的 30 份源码与上下文，输入文件字节完全一致。两组都用 `gpt-6-luna`、high、无工具、16,000 输出上限和同一 JSON 输出格式。新组只在原 prompt 末尾追加一段通用的证据裁决规则，无项目或函数名。新组 30 次独立请求全部完成，无重试。输入 / 输出 token 从 84,225 / 73,194 变为 87,705 / 79,980。按 registry 219 的同一入口口径核读所有报警和翻转，核对全部 60 份新旧请求哈希。该队列包含开发时已讨论的 ALP 样本，旧组复用历史回执，每组每项一次；差异是本次配对观察，无法估计跨项目泛化或单独排除采样波动。[冻结 prompt](prompt.txt) · [逐项复核](review.json)

离线复算（包含回执身份、标签分母与输出文件比对）：

```sh
uv run --offline python experiments/111-forward-verdict-calibration/compare.py
```
