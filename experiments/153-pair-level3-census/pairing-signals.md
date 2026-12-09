# 16 个已知函数对的静态配对依据

基于实验 153 更正后的 registry 236 正例，按机制计数。先给定已登记的 A/B，再从源码找一条无需使用权限差异就成立的联系。每项只按一条最直接的证据归类。同一入口两次调用时，mapping 的实际键值可以不同；配对依据是两端操作同一声明下、按相应业务键定位的一类记录。继承字段按声明解析，局部 `storage` 引用按来源解析。下表是人工复核，未据此运行新排序器。[样本范围](REPORT.md) · [冻结清单](manifest.json)

| GT | A ↔ B | 不比较权限就能核对的源码关系 |
|---|---|---|
| #38 | `transferOwnership ↔ renounceOwnership` | 两端直接写同一 `_owner`，分别写入新地址和零地址。[源码](../../datasets/test_cases/dc-bsc-0xe48b75dc1b131fd3a8364b0580f76efd04cf6e9c-01-report/buggy/MainContractFlattened.sol#L179) |
| #48、#54、#61、#73、#111 | A 分别是 `owned`、`quaker`、`ToOwner / Mining24`、`XBornID`、`NETM`；各自的 B 为 `transferOwnership` | A 能另外写余额或发行状态。每对都有一个直接共同写入的 `owner` 声明。[逐项源码](../../misc/planning/paired-function-source-witnesses-r235.md#16-项能指向同一实例中的具体状态) |
| #22 RewardVault | `initialize ↔ setDistributor / setExpireDuration` | 初始化函数写两个配置，两个维护函数各自直接覆盖其中一个字段。[初始化](../../datasets/test_cases/dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/buggy/RewardVault.sol#L54) · [维护](../../datasets/test_cases/dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/buggy/RewardVault.sol#L149) |
| #112 NFTX | `assignFees ↔ setFactoryFees` | 默认值和调用参数直接写进相同的五个费率字段。[源码](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3357) |
| #140 Vader | `init ↔ changeUTILS / setRewardAddress` | `init` 直接写入的 `UTILS` 和 `rewardAddress`，分别由两个维护入口改写。[初始化](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3525) · [维护](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3635) |
| #89 INIT | `updateOrder ↔ cancelOrder` | 两端用外部给定的订单 ID 取 `__orders[_orderId]`，再按发起人和仓位号查 `initPosIds`。更新写价格等字段，撤单写状态。共同点在整条订单记录和两种键的来源。[更新](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3403) · [撤单](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3251) |
| #97 Maia BranchPort | `manage ↔ replenishReserves` | 两端共同改动 token 总债务、策略与 token 的分项债务，变动方向相反。策略在 A 来自调用者，在 B 来自实参。[借出](../../datasets/test_cases/maia-2023-05-h1/buggy/BranchPort.sol#L1253) · [归还](../../datasets/test_cases/maia-2023-05-h1/buggy/BranchPort.sol#L1272) |
| #171 yAxis | `addStrategy / removeStrategy ↔ reorderStrategies` | 三者均按传入的 vault 改写同一策略数组和索引，包括 push、pop、按下标赋值。remove、reorder 使用局部 storage 引用。[增](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L118) · [删](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L182) · [排](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L227) |
| #2 Backd | `executeInflationRateUpdate ↔ mint` | 前者直接调用内部 `_executeInflationRateUpdate`，后者经 `_mint` 调用它。共享的是更新发行时间和累计发行额度的同一段代码。[A](../../datasets/test_cases/backd-h1/buggy/Minter.sol#L2117) · [B 的内部路径](../../datasets/test_cases/backd-h1/buggy/Minter.sol#L2219) |
| #53 LAND | `_burn ↔ transferFrom` | B 经内部 `_transferFrom` 改写与 A 相同的 `_owners[id]`，并同样扣减 `_numNFTPerAddress[from]`。两端的业务效果可以由写入本身对齐。[A](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/buggy/MainContractFlattened.sol#L524) · [B 的内部写入](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/buggy/MainContractFlattened.sol#L202) |
| #7 Centrifuge | `deposit / mint ↔ withdraw / redeem` | 池入口调用同一 `investmentManager` 字段上的不同方法。管理器两侧都按 `orderbook[user][liquidityPool]` 定位记录并扣减额度，入金扣 maxDeposit/maxMint，出金扣 maxWithdraw/maxRedeem。B 自身在池入口施加 `withApproval(owner)`。若只使用池内写入证据，此项缺少可见的共同记录。[池入口](../../datasets/test_cases/centrifuge-m4/buggy/centrifuge-LiquidityPool.sol#L176) · [两侧的额度扣减](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L885) |
| #101 Maia VirtualAccount | `payableCall ↔ call` | 两端循环读取每项的 target 和 callData，从当前账户发起调用，将返回值放入同一索引，失败则回滚。另一路为每项附带 value 并核对总额。授权以外，共同效果由有序的数据流给出。[普通调用](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1792) · [带款调用](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1811) |

## 数量与区分能力

两个入口的函数体内可见共同写入的有 12 项，含同一标量或配置的 9 项、按键修改同一记录或集合的 3 项。将同一合约上下文的内部函数效果归回入口后，Backd 和 LAND 也可找到共同写入，合计 14/16。若把 6 个 owner 机制只算一种观察，则为 9/11。Centrifuge 的权益账本位于另一个组件；VirtualAccount 的可比操作主要体现为外部调用序列。

既有家族未覆盖的四项中，INIT、Maia BranchPort、yAxis 三项的相关记录都在入口内直接修改。用同一 mapping 的声明作索引时，仍要保留记录键来源与写入方向。INIT 的 `fillOrder` 也写已有订单，却从订单取仓位；新建订单会查调用者仓位，却自行生成新订单号。yAxis 正好有三个直接写策略数组的业务入口，单靠共同写入会产生三对，其中增与删两端都缺少目标 vault 准入检查。Maia BranchPort 的两本债务账在给定源码中只有上述两个入口同时直接写入，交集可把它们直接放在一起。[INIT 的成交与建单](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3262) · [之前的排序对照](../146-chiral-path-retrieval/REPORT.md)

这些数量衡量已知参照中的结构可见性。未知入口能生成多少候选、哪些参照能在每合约一至两对的预算内选中，以及最终报警的 precision，均须另外测量。
