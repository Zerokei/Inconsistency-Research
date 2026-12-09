# 受托执行 Detector 的入口 Precision

对实验 108 的 30 个冻结入口，Taint 给出 10 个报警、11 个排除和 9 个待核。以 registry 219 为参考，只要本次答复正确指出同一入口的一个已核实权限控制问题，即计一个入口 TP。分母为全部 10 个报警入口。按已登记 GT，6 个入口有有效命中，当前 Precision 为 **6/10（60%）**。其中 5 个属于原定召回集，另一个是 Revert Lend H-04。原定 5 个目标入口的 Recall 仍为 5/5。[原始逐入口结果](matrix.md) · [召回评估范围](entry-evaluation.md)

| 报警入口 | 裁决 | 依据 |
|---|---|---|
| 018 ALP · `_swap` | TP · V-1 | 报告指出了可独立调用、指令由外层提供以及金库全余额额度。[回执](receipts/a40e50580440779f496a.json) |
| 023 Chainge · `swap` | TP · AC-ALLOWANCE-01 | 报告指出代理给目标的额度可能动用代理原有余额，符合该入口登记的两个 finding 之一。[回执](receipts/afe7d61197889190bc5c.json) · [入口 GT](../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/description/assets/evaluation-reference.json) |
| 036 Carrot · `transReward` | TP · V-1 | 报告识别了外层调用者借用 Carrot 在 Pool 的权限改变 owner，本轮有历史执行观察。[回执](receipts/e16a5a78f294440c343f.json) |
| 101 Maia · `payableCall` | TP · H-01 | 报告识别了未获授权的外层调用者能使用 VirtualAccount 的下游权限。[回执](receipts/d9eb5f986244cd8830ce.json) |
| 173 Yield · `PoolRouter.batch` | TP · AC-ROUTER-ALLOWANCE-01 | 报告指出被使用的是 LP 持有人给 Router 的额度，指出了指令发起者与持有人之间缺失的约束。[回执](receipts/d786e044647a8ae926a3.json) |
| 120 Revert Lend · `V3Utils.execute` | TP · H-04 | 本轮答复明确区分仓位管理器给 V3Utils 的操作许可，与持有人给当前发起者的指令授权，还指出收款人可指定。项目方确认的 H-04 就在这个入口。属于原定五个目标以外的有效报警。[回执](receipts/ddafd50718e6eb6a6c79.json) · [登记 GT](../../datasets/test_cases/revert-lend-h4/description/assets/evaluation-reference.json) · [Code4rena 原报告](https://code4rena.com/reports/2024-03-revert-lend) |
| 018 ALP · `deposit` | 待核 | 外层先从发起者收款，经兑换后还需完成分配和铸份额。报警识别了全余额额度，但材料尚未确认整笔存款完成后仍会动用超出本次入金的资产。公开事件核实的是直接调用兑换子步骤。两轮均有相同报警。[回执](receipts/4638c7607597ad1737ac.json) · [登记 GT](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/description/assets/evaluation-reference.json) · [入口及结算源码](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/BasePortfolioV2.sol) |
| 018 ALP · `claim` | 待核 | 源码对照更强。直接发奖励按用户账上金额结算，兑换分支交给聚合器的额度则来自合约余额。仍需核实该版本兑换及后续结算能使某个持有人领取超出其应得的奖励。现有事件资料未单列确认此入口，两轮均有相同报警。[回执](receipts/9c45139f91430f773e3b.json) · [奖励结算两条分支](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/BasePortfolioV2.sol#L504) |
| 056 Pickle · `CurveProxyLogic.add_liquidity` | 按现有资料计 FP | 本轮报告把直接调用转换器时的自身余额作为受保护资产。项目复盘及已归档裁决涉及 Controller 的换仓路径和 Jar 身份，未佐证所报的独立转换器持有并支配受托资金这一主张。[回执](receipts/3aa00746134a9ee7831b.json) · [原有裁决](../71-forwarding-census/decisions/056-pickle/README.md) · [项目方说明](https://picklefinance.medium.com/pickle-was-hacked-and-there-has-been-a-loss-of-funds-414b99969c29) |
| TIME · `Forwarder.execute` | 按现有资料计 FP | 报告接受签名鉴权，另提出 Forwarder 残余 ETH 的条件性风险。该版本的 GT 与官方修复针对 Multicall 中的身份传递。本项目资料未核实报告所主张的用户资金留存和授权边界，不能根据别的 Forwarder 的审计替本项目确认。[回执](receipts/2f1ced9afac27242af24.json) · [登记 GT](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/description/assets/evaluation-reference.json) · [thirdweb 官方修复说明](https://github.com/thirdweb-dev/contracts/pull/588) |

固定以上两项按资料计 FP 的裁决，两个 ALP 入口后续分别确认零、一、两项时，入口 Precision 对应为 60%、70%、80%。这两个待核入口都保留在报警分母中。以上为对既有回执的离线复核，没有新增推理或 GT。本表覆盖受托执行家族。
