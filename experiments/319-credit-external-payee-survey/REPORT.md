# v1 面板及项目源码中，收款角色与权益记账角色何时分离

同一笔业务中，U 为用户，R 为源码给这笔权益安排的资产去向，S 为登记该权益的合约。S 取实际写账者；Router 只转发时不占用 S。销毁地址、池子和协议指定的其他地址都可承担 R。按成功业务路径比较角色，未逐一还原历史部署地址或链上执行。只向外部付过手续费不能自动证明 E3 的权益有出资依据。

## 当前 GT 与合法对照

从 registry_version 412 修订 2 的 123 个独立根因中，取[冻结矩阵](../312-role-graph-coverage/MATRIX.md)全部 10 个标作“直接 E3”的根因。唯一明确在正常配套的同笔操作中将用户资产付向外部并由另一合约记账的是 #31。该项在实验 318 已命中，所以实际观测到的召回需求为零。其余根因的分类如下。

| 根因 | 对当前问题的判断 |
|---|---|
| #31 GFA | 主代币在同一调用内从用户账上划向销毁地址和配置地址，再调用独立创建的 Reward 给同一用户登记。独立的 setReward 入口缺少正常前序；这是实际的 E3 GT。[源码](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L972) |
| #11 TSURU、#13 GYM、M-17 Vader | 包装合约接收原资产并自行发行；正常 GYM 入金由 Pool 收款并记仓；USDV 把资金转到 VADER 后由 VADER 自行铸币。外部调用帧与收款、发行角色分离是两个问题。[TSURU](../../datasets/test_cases/dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/buggy/MainContractFlattened.sol#L1833) · [GYM](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/GymVaultsBank.sol#L701) · [Vader](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3114) |
| #99 Maia | Pool 扣 Router 的余额、在 Pool 内入账。另一用户事先转钱到 Router 属于跨交易暂存；不能当作本次 caller 给指定 R 出资。[源码](../../datasets/test_cases/maia-2023-05-h30/buggy/UlyssesRouter.sol#L2714) |
| #6 BendDAO | 竞价时转给当前执行宿主且记录 bidder，后续结算应兑现给对应的最后出价人。重点是先前托管记录的归属。[托管](../../datasets/test_cases/benddao-h7/buggy/IsolateLogic.sol#L4279) · [出价人记录](../../datasets/test_cases/benddao-h7/buggy/IsolateLogic.sol#L6101) |
| #27、#35、#118、#168 | 分别是发行权限、签名批准、minter 权限、既有费用归属。登记根因没有要求提供“本笔用户付给另一角色”的证明。逐项证据见[冻结矩阵](../312-role-graph-coverage/MATRIX.md)。 |

[实验 318](../318-role-only-credit-funding/REPORT.md) 的 9 笔已核合法写入中，0 笔需要外部收款角色才能解释。5 笔得到增记语义标签，其中两笔为普通同账本划拨，剩余三笔是 GYM 两笔和 Vader Vault 一笔；其余四笔为辅助记录。仍在报警的 Vader Vault 对照由一个未抽取的转入分支引起。该面板按已知业务选取，不能估计总体误报发生率。

## 扩大到同库生产项目

从实验 315 的冻结 IR 遍历 91 个审计场景、100 个配置、5,515 条入口记录。只对有宿主字节码和 IR 的入口匹配。筛选条件为直接来源是入口 caller 的 ERC-20 转入，符号目的地不同于 self/caller，随后出现受用户或参数影响的账本加写或发行。这里的符号不等不证明运行时地址不等；枚举也没有用顺序代替路径可行性证明。逐项回到源码，检查付款是否与权益有同一业务依据。7 个不同候选入口共 28 对原始位置，复核 4 个符合，涉及 3 个项目；这四个入口的对应增记在 314 的回执里均有风险标记，未实测加入新规则能消除几组独立 FP。[输入筛法](screen.py) · [完整机器候选](candidates.json)

| 项目与操作 | R | S 与判断依据 |
|---|---|---|
| Behodler 的 FlanBackstop.purchasePyroFlan | 按 stablecoin 查配置的两个 LP | 用户分别向 LP 付款，随后 PyroFlan 给 caller 铸币。见 [FlanBackstop 的冻结生产源码](../303-scanner-037-full-rescan/sources/c0/c04cb1cf6a2e2b6b5d3caf12f186aa732d1d7b4dfde837f83e603a7f8b3f422d.gz)，第 75–112 行。 |
| Lybra 的 EUSDMiningIncentives.purchaseOtherEarnings，EUSD 支路 | configurator | 购买待结算收益的人向 configurator 支付购买费用，再由 esLBR 给该买方铸币。见 [EUSDMiningIncentives](../303-scanner-037-full-rescan/sources/03/036cd6cb542c25f312275164b6a791207897963ddf4dd2f048efd74fb7e04c63.gz)，第 202–222 行。 |
| Vader V1 的 Router.addLiquidity | POOLS | 本金交给 POOLS；Router 本地登记成员本金，该记录参与无常损失保护。此处只计 Router 的保护权益本金记录，Pool 自己发行的流动性份额另有记账位置。[入口](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2518) · [权益用途](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3289) |
| Vader V1 的 Vader.upgrade | burnAddress | 用户把 Vether 转至固定去向，Vader 给 caller 铸造新币。[源码](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3679) |

排除的三个入口中，MintableAutoCompundRelockBonus.stake 的外部转入付手续费，实际质押本金转给质押合约本身。Router.repay 和 repayForMember 的候选写入更新利息与结息时间，未对应给还款人建立新的可主张权益。[费用](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L3013) · [本金](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L2833) · [逐项机器候选](candidates.json)

定向核对还确认四种未被上述语法筛出的同笔流程：

- GFA 的 _toPawn → Reward.setReward，用户付款在主代币的内部余额划拨实现，见上表 #31。
- Gro 的 depositGToken，用户直接付款到按币种配置的 vault adapter，Controller 随后指令 GToken 给该用户铸份额。[付款](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L1984) · [同次存款](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L1937) · [发行方](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L1753)
- Vader V2 的 Converter.convert，用户将旧币付给销毁地址，一部分兑换权益由独立的 vesting 合约登记给用户。[同次操作](../../datasets/test_cases/vader-v2-m21/buggy/BasePoolV2.sol#L11917) · [归属账本](../../datasets/test_cases/vader-v2-m21/buggy/BasePoolV2.sol#L12575)
- BabySwap 单跳计奖，用户向交易对付款，SwapMining 给交易者记奖。其关联 #25 的根因归 C2；实际成交池与计奖采用的池需绑定。该例同时说明“只要是外部池就放行”会放宽错误的对象。[支付](../../datasets/test_cases/dc-bsc-0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32-01-report/buggy/MainContractFlattened.sol#L2277) · [跨实例生产路径与历史绑定](../311-production-role-graphs/REPORT.md)

以上按不同业务入口或用途去重，合计至少 8 条、6 个协议（Vader 两个版本合为一个协议）。这是源码支持的角色分工下界，并非链上地址抽样频率、漏洞数或已确认的新增误报数。Centrifuge 的请求先向 escrow 付款，待后续结算更新 InvestmentManager 的 orderbook，属于跨阶段，未加入八条。[付款](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L402) · [结算](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L513)

## 对 v1 的含义

保留收款角色的位置和值来源。当前证据支持把已核实的外部收款业务用作专项回归，再决定是否推广；只有与本次权益独立绑定的指定去向可以作为出资反证。通用识别的净增 GT、已确认 FP 减少和新增 FN 均未测量。

复核机器筛选可在仓库根目录运行以下命令。回放核对来源清单、编译图和 IR 指纹，逐行比对冻结候选；同一部署的时间点地址与人工业务解释未由命令重新验证。

```sh
uv run --offline python experiments/319-credit-external-payee-survey/screen.py
```
