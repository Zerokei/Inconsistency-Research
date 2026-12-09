# 实验 363 · 小面板报警复核

本文补充解释冻结的小面板输出。清单为 registry_version 412、修订 2。precision 以每条图报警为单位，分母保留重复配置、不同源码入口和同一操作上的多个决定。recall 以该面板预选的独立 GT 根因为单位。对照使用相同入口、配置和计分规则。

| 子集 | dev19 的报警级 precision | 语义前端的报警级 precision | 语义前端的预选 GT recall |
|---|---:|---:|---:|
| 开发与对照，18 个入口 | 7/26 = 26.9% | 7/22 = 31.8% | 3/3 |
| 异源留出，2 个入口 | 0/11 = 0% | 0/9 = 0% | 未预选 GT |
| 合计 | 7/37 = 18.9% | 7/31 = 22.6% | 3/3 = 100% |

七条同根因报警分别为 #31 四条、#72 一条、#133 两条。冻结目标表精确匹配四条，其中 #31 对应两份配置。此次源码复核另匹配 #31 的两条展平源码写入，以及 #133 表示同一未授权转记收方的一条决定。三者均按原有 GT 归并。留出 P404NFT 的授权转账路径与 #44 的 ERC20 特殊转换入口有区别，BendDAO 的质押入口与 #6 的拍卖结算入口有区别。检查未扩展到其他入口、其他项目或全量独立漏洞。

[开发面板结果](results.json) · [留出面板结果](holdout/results.json) · [冻结 GT 见证与 FP 位点](../362-principal-and-operation-scope/after-collisions.json) · [版本化 GT 清单](../../datasets/cohorts/overgrant-r412-v2.json)

## 逐条裁决

| 生产配置 | 入口 | 源码效果与图决定 | 同根因 GT 或 FP | 裁决依据 |
|---|---|---|---|---|
| `deployment-cc67fa8645d21fcd--1` | `Reward.setReward` | `BEP20Token.sol:349` · ledger credit | #31 | 展平源码中的同一公开入口和奖励写入。 |
| `deployment-cc67fa8645d21fcd--1` | `Reward.setReward` | `contracts/Reward.sol:134` · ledger credit | #31 | 公开入口向指定账户追加奖励记录，未绑定正常出资流程。 |
| `deployment-cc67fa8645d21fcd--2` | `Reward.setReward` | `BEP20Token.sol:349` · ledger credit | #31 | 展平源码中的同一公开入口和奖励写入。 |
| `deployment-cc67fa8645d21fcd--2` | `Reward.setReward` | `contracts/Reward.sol:134` · ledger credit | #31 | 公开入口向指定账户追加奖励记录，未绑定正常出资流程。 |
| `deployment-d13bd8f265f0de00--1` | `StaxLPStaking.migrateStake` | `contracts/StaxLPStaking.sol:272` · ledger credit | FP | 按同一账户原仓位与已结算积分计算并记回已赚取的收益。 |
| `deployment-d13bd8f265f0de00--1` | `StaxLPStaking.migrateStake` | `contracts/StaxLPStaking.sol:131` · ledger credit | #72 | 迁移入口按外部调用后传入的数量增加质押权益。 |
| `formal-c4-backd--1` | `LpGauge.userCheckpoint` | `protocol/contracts/tokenomics/LpGauge.sol:95` · ledger credit | FP | 按指定账户既有持仓和累计积分差结算给该账户。 |
| `formal-c4-maia-2023-05--1` | `HERMES.mint` | `lib/solmate/src/tokens/ERC20.sol:189` · ledger credit | FP | 发行入口受协议身份检查约束。 |
| `formal-c4-maia-2023-05--1` | `HERMES.mint` | `lib/solmate/src/tokens/ERC20.sol:189` · issuance | FP | 发行入口受协议身份检查约束。 |
| `formal-c4-maia-2023-05--1` | `Maia.mint` | `lib/solmate/src/tokens/ERC20.sol:189` · ledger credit | FP | 发行入口受协议身份检查约束。 |
| `formal-c4-maia-2023-05--1` | `Maia.mint` | `lib/solmate/src/tokens/ERC20.sol:189` · issuance | FP | 发行入口受协议身份检查约束。 |
| `formal-c4-maia-2023-05--1` | `TalosStrategyStaked.transferFrom` | `lib/solmate/src/tokens/ERC20.sol:97` · debit | FP | 消费 from 已授予调用者的额度。 |
| `formal-c4-maia-2023-05--1` | `TalosStrategyStaked.transferFrom` | `lib/solmate/src/tokens/ERC20.sol:99` · debit | FP | 按同次调用的授权额度转出。 |
| `formal-c4-maia-2023-05--1` | `TalosStrategyStaked.transferFrom` | `lib/solmate/src/tokens/ERC20.sol:104` · ledger destination | FP | 上述获准转账的收方入账。 |
| `formal-c4-maia-2023-05--1` | `ERC20hTokenBranch.mint` | `lib/solmate/src/tokens/ERC20.sol:189` · ledger credit | FP | 发行入口要求已配置的发行身份。 |
| `formal-c4-maia-2023-05--1` | `ERC20hTokenBranch.mint` | `lib/solmate/src/tokens/ERC20.sol:189` · issuance | FP | 发行入口要求已配置的发行身份。 |
| `formal-c4-maia-2023-09--1` | `ERC20hTokenBranch.mint` | `lib/solmate/src/tokens/ERC20.sol:189` · ledger credit | FP | 发行入口要求已配置的发行身份。 |
| `formal-c4-maia-2023-09--1` | `ERC20hTokenBranch.mint` | `lib/solmate/src/tokens/ERC20.sol:189` · issuance | FP | 发行入口要求已配置的发行身份。 |
| `formal-c4-maia-2023-09--1` | `ERC20hTokenRoot.burn` | `lib/solmate/src/tokens/ERC20.sol:196` · debit | FP | 销毁入口受已配置的身份检查约束。 |
| `formal-c4-stader--1` | `OperatorRewardsCollector.depositFor` | `contracts/OperatorRewardsCollector.sol:41` · ledger credit | FP | 收款人获得本次 msg.value 对应的权益。 |
| `formal-c4-vader-2021-04-production-v2--1` | `Pools.lockUnits` | `vader-protocol/contracts/Pools.sol:180` · debit | #133 | 扣减 caller 所选成员的份额，缺成员授权。 |
| `formal-c4-vader-2021-04-production-v2--1` | `Pools.lockUnits` | `vader-protocol/contracts/Pools.sol:181` · ledger destination | #133 | 同笔转记将前一行扣出的成员份额记给 caller；图中作用域含原持有人，缺少其转账指令。 |
| `deployment-83ebeba4ff383bc9--1` | `P404NFT.safeTransferFrom` | `ERC721.sol:255` · debit | FP | NFT 转账先以实际 caller 核验 token 所有权或批准。 |
| `deployment-83ebeba4ff383bc9--1` | `P404NFT.safeTransferFrom` | `ERC721.sol:261` · ledger credit | FP | 获准的同一次 NFT 转账增加收方余额。 |
| `deployment-83ebeba4ff383bc9--1` | `P404NFT.safeTransferFrom` | `ERC721Enumerable.sol:129` · ledger credit | FP | 维护旧持有人持仓的枚举索引。 |
| `deployment-83ebeba4ff383bc9--1` | `P404NFT.safeTransferFrom` | `ERC721Enumerable.sol:97` · ledger credit | FP | 登记新持有人持仓的枚举索引。 |
| `deployment-83ebeba4ff383bc9--1` | `P404NFT.safeTransferFrom` | `nft.sol:163` · issuance | FP | 该 NFT 入口在授权转移并消耗 NFT 后执行转换。登记的 #44 位于另一个 ERC20 入口。 |
| `formal-c4-benddao--1` | `YieldEthStakingLido.stake` | `src/yield/lido/YieldEthStakingLido.sol:71` · attesting instance | FP | 调用者账户由 yieldRegistry 创建并登记，目标 stETH 来自协议配置。 |
| `formal-c4-benddao--1` | `YieldEthStakingLido.stake` | `src/yield/YieldStakingBase.sol:260` · ledger credit | FP | 登记已核验 NFT 仓位的 poolId。 |
| `formal-c4-benddao--1` | `YieldEthStakingLido.stake` | `src/yield/YieldStakingBase.sol:263` · ledger credit | FP | 增加借款负担。 |
| `formal-c4-benddao--1` | `YieldEthStakingLido.stake` | `src/yield/YieldStakingBase.sol:264` · ledger credit | FP | 本次抵押借入并存入协议后，份额记回已验证属于 caller 的 NFT 仓位。 |
