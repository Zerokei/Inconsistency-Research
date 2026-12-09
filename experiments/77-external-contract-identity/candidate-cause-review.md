# 实验 77　聚焦候选的主因复核

沿用 registry 204 和实验 77 的 96 个去重入口；输入结果 SHA-256 为 50f670f595f98f595a4719e7f1daedfa92ca321b677fbcfbeb39fa9fff46cf8c。按冻结顺序核对入口及已输出的调用见证。人工判断只针对外部合约身份这一机制；同一入口其他类型的风险另议。每个入口只计一个主因，优先采用具体目标的资格证据；同资产回收同时有管理权限时归入同资产一组。数字为在此范围内可解释的候选，没有部署或独立端到端安全验证。

- 待核·下游或效果范围：10
- 待核·相邻实现：8
- 已有 GT：6
- 待核·上游授权范围：14
- 目标已有资格：14
- 待核·配置阶段：1
- 回调开放且独立结算：6
- 获授权的配置者选址：19
- 读取和处置限于同一资产：13
- 类型误识别：4
- 仅取展示元数据：1

| 冻结序号 | 项目 | 源码入口 | 主因 | 归因依据或未决事实 |
|---:|---|---|---|---|
| 1 | ALP / StableCoinVault | [BasePortfolioV2._swap](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/MainContractFlattened.sol#L4335) | 待核·下游或效果范围 | 局部调用证据不足以确定最终结算、下游限制或受影响对象。 |
| 2 | AnyswapV4Router | [AnyswapV4Router.anySwapOutUnderlying](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/buggy/MainContractFlattened.sol#L258) | 待核·相邻实现 | 与同协议已知机制有类似的数据流；登记匹配没有覆盖该入口。各自的签名、扣款与下游语义需独立裁决。 |
| 3 | AnyswapV4Router | [AnyswapV4Router.anySwapOutUnderlyingWithPermit](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/buggy/MainContractFlattened.sol#L264) | 已有 GT | 已按实验 77 原有的入口及效果见证核对。 |
| 4 | AnyswapV4Router | [AnyswapV4Router.anySwapOutUnderlyingWithTransferPermit](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/buggy/MainContractFlattened.sol#L282) | 待核·相邻实现 | 与同协议已知机制有类似的数据流；登记匹配没有覆盖该入口。各自的签名、扣款与下游语义需独立裁决。 |
| 5 | AnyswapV4Router | [AnyswapV4Router.anySwapInAuto](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/buggy/MainContractFlattened.sol#L323) | 待核·上游授权范围 | 入口有角色或流程约束。需确认该主体是否获准为这项业务选择目标，或其上游如何绑定输入。 |
| 6 | AnyswapV4Router | [AnyswapV4Router.anySwapFeeTo](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/buggy/MainContractFlattened.sol#L333) | 待核·上游授权范围 | 入口有角色或流程约束。需确认该主体是否获准为这项业务选择目标，或其上游如何绑定输入。 |
| 7 | AnyswapV4Router | [AnyswapV4Router.anySwapOutExactTokensForTokensUnderlying](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/buggy/MainContractFlattened.sol#L374) | 待核·相邻实现 | 与同协议已知机制有类似的数据流；登记匹配没有覆盖该入口。各自的签名、扣款与下游语义需独立裁决。 |
| 8 | AnyswapV4Router | [AnyswapV4Router.anySwapOutExactTokensForTokensUnderlyingWithPermit](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/buggy/MainContractFlattened.sol#L389) | 待核·相邻实现 | 与同协议已知机制有类似的数据流；登记匹配没有覆盖该入口。各自的签名、扣款与下游语义需独立裁决。 |
| 9 | AnyswapV4Router | [AnyswapV4Router.anySwapOutExactTokensForTokensUnderlyingWithTransferPermit](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/buggy/MainContractFlattened.sol#L419) | 待核·相邻实现 | 与同协议已知机制有类似的数据流；登记匹配没有覆盖该入口。各自的签名、扣款与下游语义需独立裁决。 |
| 10 | AnyswapV4Router | [AnyswapV4Router.anySwapOutExactTokensForNativeUnderlying](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/buggy/MainContractFlattened.sol#L468) | 待核·相邻实现 | 与同协议已知机制有类似的数据流；登记匹配没有覆盖该入口。各自的签名、扣款与下游语义需独立裁决。 |
| 11 | AnyswapV4Router | [AnyswapV4Router.anySwapOutExactTokensForNativeUnderlyingWithPermit](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/buggy/MainContractFlattened.sol#L483) | 待核·相邻实现 | 与同协议已知机制有类似的数据流；登记匹配没有覆盖该入口。各自的签名、扣款与下游语义需独立裁决。 |
| 12 | AnyswapV4Router | [AnyswapV4Router.anySwapOutExactTokensForNativeUnderlyingWithTransferPermit](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/buggy/MainContractFlattened.sol#L513) | 待核·相邻实现 | 与同协议已知机制有类似的数据流；登记匹配没有覆盖该入口。各自的签名、扣款与下游语义需独立裁决。 |
| 13 | AstridProtocol | [AstridProtocol.deposit](../../datasets/test_cases/dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report/buggy/MainContractFlattened.sol#L3633) | 目标已有资格 | 以接收地址为键加载 stakedTokens，检查结构体的 whitelisted。 |
| 14 | AstridProtocol | [AstridProtocol.withdraw](../../datasets/test_cases/dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report/buggy/MainContractFlattened.sol#L3659) | 已有 GT | 已按实验 77 原有的入口及效果见证核对。 |
| 15 | Behodler | [Governable.setDAO](../../datasets/test_cases/behodler-h1/buggy/FlashGovernanceArbiter.sol#L242) | 待核·配置阶段 | 可配置阶段与调用权限有多个分支，不能仅凭该函数设置 DAO 就归入正常管理配置。 |
| 16 | Behodler | [FlashGovernanceArbiter.burnFlashGovernanceAsset](../../datasets/test_cases/behodler-h1/buggy/FlashGovernanceArbiter.sol#L1919) | 待核·上游授权范围 | 入口有角色或流程约束。需确认该主体是否获准为这项业务选择目标，或其上游如何绑定输入。 |
| 17 | Centrifuge | [InvestmentManager.requestDeposit](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L383) | 待核·上游授权范围 | 入口有角色或流程约束。需确认该主体是否获准为这项业务选择目标，或其上游如何绑定输入。 |
| 18 | Centrifuge | [InvestmentManager.requestRedeem](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L414) | 待核·上游授权范围 | 入口有角色或流程约束。需确认该主体是否获准为这项业务选择目标，或其上游如何绑定输入。 |
| 19 | Centrifuge | [InvestmentManager.decreaseDepositRequest](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L440) | 待核·上游授权范围 | 入口有角色或流程约束。需确认该主体是否获准为这项业务选择目标，或其上游如何绑定输入。 |
| 20 | Centrifuge | [InvestmentManager.decreaseRedeemRequest](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L453) | 待核·上游授权范围 | 入口有角色或流程约束。需确认该主体是否获准为这项业务选择目标，或其上游如何绑定输入。 |
| 21 | Centrifuge | [InvestmentManager.collectDeposit](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L466) | 待核·上游授权范围 | 入口有角色或流程约束。需确认该主体是否获准为这项业务选择目标，或其上游如何绑定输入。 |
| 22 | Centrifuge | [InvestmentManager.collectRedeem](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L477) | 待核·上游授权范围 | 入口有角色或流程约束。需确认该主体是否获准为这项业务选择目标，或其上游如何绑定输入。 |
| 23 | DODO VendingMachine | [DVMTrader.flashLoan](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/buggy/MainContractFlattened.sol#L1220) | 回调开放且独立结算 | 接收者由发起人指定。回调结束后在协议控制的余额、储备约束或铸销账本核销，回调成功本身不足以完成结算。 |
| 24 | Decent · UTB | [UTB.registerSwapper](../../datasets/test_cases/decent-utb-m3/buggy/UTB.sol#L548) | 获授权的配置者选址 | onlyOwner 的职责是登记新适配器；合约读取新组件的 ID 来建立登记。 |
| 25 | Decent · UTB | [UTB.registerBridge](../../datasets/test_cases/decent-utb-m3/buggy/UTB.sol#L557) | 获授权的配置者选址 | onlyOwner 的职责是登记新适配器；合约读取新组件的 ID 来建立登记。 |
| 26 | FLIX / LinearVesting | [LinearVesting.withdraw](../../datasets/test_cases/dc-eth-0xe58acb560fc33e283ab70c700a0f2eed0e333e0a-01-report/buggy/MainContractFlattened.sol#L1179) | 读取和处置限于同一资产 | 余额来自 token，操作仍由同一 token 转出其资产。入口另有各自的回收、收款或额度规则，本裁决只针对接收合约身份。 |
| 27 | Gondi | [MultiSourceLoan.refinanceFull](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L162) | 类型误识别 | 产生候选的调用为结构体的 hash 或整数扩展 mulDivUp；这些调用没有外部合约接收地址。 |
| 28 | Gondi | [MultiSourceLoan.refinancePartial](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L235) | 类型误识别 | 产生候选的调用为结构体的 hash 或整数扩展 mulDivUp；这些调用没有外部合约接收地址。 |
| 29 | Gondi | [MultiSourceLoan.addNewTranche](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L349) | 类型误识别 | 产生候选的调用为结构体的 hash 或整数扩展 mulDivUp；这些调用没有外部合约接收地址。 |
| 30 | Gondi | [MultiSourceLoan.repayLoan](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L405) | 类型误识别 | 产生候选的调用为结构体的 hash 或整数扩展 mulDivUp；这些调用没有外部合约接收地址。 |
| 31 | Gro | [Controller.setLifeGuard](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L1483) | 获授权的配置者选址 | 有权更换组件的角色指定新地址，再从选定组件读取配套信息或兼容性标记。 |
| 32 | HPAY · MintableAutoCompundRelockBonus | [BaseStaking.rescueTokens](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L2909) | 读取和处置限于同一资产 | 余额来自 token，操作仍由同一 token 转出其资产。入口另有各自的回收、收款或额度规则，本裁决只针对接收合约身份。 |
| 33 | Holograph | [HolographBridge.bridgeOutRequest](../../datasets/test_cases/holograph-m1/buggy/ERC721H.sol#L2947) | 目标已有资格 | 目标须由 registry 认可或等于协议 factory。 |
| 34 | INIT Capital | [MarginTradingHook.openPos](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L2977) | 待核·下游或效果范围 | 局部调用证据不足以确定最终结算、下游限制或受影响对象。 |
| 35 | LEVUSDC / LevErc20 | [LevToken._setTensorpricer](../../datasets/test_cases/dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/buggy/MainContractFlattened.sol#L4587) | 获授权的配置者选址 | 有权更换组件的角色指定新地址，再从选定组件读取配套信息或兼容性标记。 |
| 36 | LEVUSDC / LevErc20 | [LevErc20.sweepToken](../../datasets/test_cases/dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/buggy/MainContractFlattened.sol#L4736) | 读取和处置限于同一资产 | 余额来自 token，操作仍由同一 token 转出其资产。入口另有各自的回收、收款或额度规则，本裁决只针对接收合约身份。 |
| 37 | LeetSwapV2Pair | [LeetSwapV2Pair.swap](../../datasets/test_cases/dc-base-0x94dac4a3ce998143aa119c05460731da80ad90cf-01-report/buggy/MainContractFlattened.sol#L859) | 回调开放且独立结算 | 接收者由发起人指定。回调结束后在协议控制的余额、储备约束或铸销账本核销，回调成功本身不足以完成结算。 |
| 38 | LiquidXv2Zap | [LiquidXv2Zap.setRouterAndFactory](../../datasets/test_cases/liquidx-v1/buggy/MainContractFlattened.sol#L589) | 获授权的配置者选址 | 有权更换组件的角色指定新地址，再从选定组件读取配套信息或兼容性标记。 |
| 39 | Loopring / ProtocolFeeVault | [UniswapTokenSeller.sellToken](../../datasets/test_cases/dc-eth-0x4b89f8996892d137c3de1312d1dd4e4f4ffca171-01-report/buggy/UniswapTokenSeller.sol#L348) | 待核·下游或效果范围 | 局部调用证据不足以确定最终结算、下游限制或受影响对象。 |
| 40 | Maia DAO · 2023-05 | [UlyssesToken.addAsset](../../datasets/test_cases/maia-2023-05-h30/buggy/UlyssesRouter.sol#L2850) | 获授权的配置者选址 | 资产、激励或策略准入发生在这个管理入口；操作由 owner 或新增策略所需管理角色执行。 |
| 41 | Maia DAO · 2023-05 | [BranchPort.replenishReserves](../../datasets/test_cases/maia-2023-05-h1/buggy/BranchPort.sol#L1262) | 目标已有资格 | 分别检查 strategy/token 组合、activeGauges[gauge]。 |
| 42 | Maia DAO · 2023-05 | [BranchPort.withdraw](../../datasets/test_cases/maia-2023-05-h1/buggy/BranchPort.sol#L1296) | 待核·上游授权范围 | 入口有角色或流程约束。需确认该主体是否获准为这项业务选择目标，或其上游如何绑定输入。 |
| 43 | Maia DAO · 2023-05 | [BranchPort.bridgeOut](../../datasets/test_cases/maia-2023-05-h1/buggy/BranchPort.sol#L1331) | 待核·上游授权范围 | 入口有角色或流程约束。需确认该主体是否获准为这项业务选择目标，或其上游如何绑定输入。 |
| 44 | Maia DAO · 2023-05 | [BranchPort.bridgeOutMultiple](../../datasets/test_cases/maia-2023-05-h1/buggy/BranchPort.sol#L1350) | 待核·上游授权范围 | 入口有角色或流程约束。需确认该主体是否获准为这项业务选择目标，或其上游如何绑定输入。 |
| 45 | Maia DAO · 2023-05 | [BaseV2Gauge.addBribeFlywheel](../../datasets/test_cases/maia-2023-05-m19/buggy/UniswapV3Staker.sol#L8422) | 获授权的配置者选址 | 资产、激励或策略准入发生在这个管理入口；操作由 owner 或新增策略所需管理角色执行。 |
| 46 | Maia DAO · 2023-05 | [BaseV2GaugeFactory.addBribeToGauge](../../datasets/test_cases/maia-2023-05-m19/buggy/UniswapV3Staker.sol#L8708) | 目标已有资格 | 分别检查 strategy/token 组合、activeGauges[gauge]。 |
| 47 | Maia DAO · 2023-05 | [CoreBranchRouter.addLocalToken](../../datasets/test_cases/maia-2023-05-h24/buggy/CoreBranchRouter.sol#L1549) | 仅取展示元数据 | 输入资产提供名称与符号，凭证实例由配置工厂创建；另一侧的登记机制另算。 |
| 48 | Malt | [Permissions.emergencyWithdraw](../../datasets/test_cases/malt-m5/buggy/Bonding.sol#L1569) | 读取和处置限于同一资产 | 余额来自 token，操作仍由同一 token 转出其资产。入口另有各自的回收、收款或额度规则，本裁决只针对接收合约身份。 |
| 49 | MinterProxyV2 · Chainge Finance | [MinterProxyV2.swap](../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/buggy/MainContractFlattened.sol#L686) | 待核·下游或效果范围 | 局部调用证据不足以确定最终结算、下游限制或受影响对象。 |
| 50 | MinterProxyV2 · Chainge Finance | [MinterProxyV2.vaultInAndCall](../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/buggy/MainContractFlattened.sol#L808) | 待核·上游授权范围 | 入口有角色或流程约束。需确认该主体是否获准为这项业务选择目标，或其上游如何绑定输入。 |
| 51 | MinterProxyV2 · Chainge Finance | [MinterProxyV2.withdrawFee](../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/buggy/MainContractFlattened.sol#L976) | 读取和处置限于同一资产 | 余额来自 token，操作仍由同一 token 转出其资产。入口另有各自的回收、收款或额度规则，本裁决只针对接收合约身份。 |
| 52 | NFTX | [ERC20FlashMintUpgradeable.flashLoan](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L1180) | 回调开放且独立结算 | 接收者由发起人指定。回调结束后在协议控制的余额、储备约束或铸销账本核销，回调成功本身不足以完成结算。 |
| 53 | Olas | [DefaultTargetDispenserL2.redeem](../../datasets/test_cases/olas-h2/buggy/GnosisTargetDispenserL2.sol#L369) | 目标已有资格 | 间接绑定。分别经已验证目标的队列记录、以输入代币查表并验证所得池。 |
| 54 | Pickle Finance / ControllerV4 | [StrategyBase.withdraw](../../datasets/test_cases/dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report/buggy/strategy-base.sol#L140) | 读取和处置限于同一资产 | 余额来自 token，操作仍由同一 token 转出其资产。入口另有各自的回收、收款或额度规则，本裁决只针对接收合约身份。 |
| 55 | Pickle Finance / ControllerV4 | [ControllerV4.yearn](../../datasets/test_cases/dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report/buggy/MainContractFlattened.sol#L1075) | 待核·上游授权范围 | 入口有角色或流程约束。需确认该主体是否获准为这项业务选择目标，或其上游如何绑定输入。 |
| 56 | Pickle Finance / ControllerV4 | [ControllerV4.swapExactJarForJar](../../datasets/test_cases/dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report/buggy/MainContractFlattened.sol#L1122) | 已有 GT | 已按实验 77 原有的入口及效果见证核对。 |
| 57 | Quixotic / ExchangeV4 | [ExchangeV4.setRoyalty](../../datasets/test_cases/dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report/buggy/MainContractFlattened.sol#L1752) | 待核·下游或效果范围 | 局部调用证据不足以确定最终结算、下游限制或受影响对象。 |
| 58 | ROIToken | [ROIToken.changeRouterVersion](../../datasets/test_cases/dc-bsc-0xe48b75dc1b131fd3a8364b0580f76efd04cf6e9c-01-report/buggy/MainContractFlattened.sol#L1152) | 获授权的配置者选址 | 有权更换组件的角色指定新地址，再从选定组件读取配套信息或兼容性标记。 |
| 59 | Reaper Farm / ReaperVaultV2 | [ReaperVaultV2.addStrategy](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L2469) | 获授权的配置者选址 | 资产、激励或策略准入发生在这个管理入口；操作由 owner 或新增策略所需管理角色执行。 |
| 60 | Reaper Farm / ReaperVaultV2 | [ReaperVaultV2.inCaseTokensGetStuck](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L2743) | 读取和处置限于同一资产 | 余额来自 token，操作仍由同一 token 转出其资产。入口另有各自的回收、收款或额度规则，本裁决只针对接收合约身份。 |
| 61 | SimplePriceOracle · Rikkei | [RToken._setCointroller](../../datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/buggy/MainContractFlattened.sol#L2348) | 获授权的配置者选址 | 有权更换组件的角色指定新地址，再从选定组件读取配套信息或兼容性标记。 |
| 62 | SimplePriceOracle · Rikkei | [RBep20.sweepToken](../../datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/buggy/MainContractFlattened.sol#L2751) | 读取和处置限于同一资产 | 余额来自 token，操作仍由同一 token 转出其资产。入口另有各自的回收、收款或额度规则，本裁决只针对接收合约身份。 |
| 63 | Spartan | [Dao.depositLPForMember](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L509) | 目标已有资格 | 工厂检查本次使用的池子或 synth，同一入口只记一次。 |
| 64 | Spartan | [Pool.mintSynth](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L1431) | 目标已有资格 | 工厂检查本次使用的池子或 synth，同一入口只记一次。 |
| 65 | Spartan | [Pool.burnSynth](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L1447) | 目标已有资格 | 工厂检查本次使用的池子或 synth，同一入口只记一次。 |
| 66 | Spartan | [PoolFactory.createPoolADD](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L1614) | 待核·下游或效果范围 | 局部调用证据不足以确定最终结算、下游限制或受影响对象。 |
| 67 | Spartan | [Router.zapLiquidity](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L1790) | 目标已有资格 | 工厂检查本次使用的池子或 synth，同一入口只记一次。 |
| 68 | Spartan | [Router.removeLiquiditySingle](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L1848) | 目标已有资格 | 间接绑定。分别经已验证目标的队列记录、以输入代币查表并验证所得池。 |
| 69 | Spartan | [Router.swapAssetToSynth](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L1960) | 待核·下游或效果范围 | 局部调用证据不足以确定最终结算、下游限制或受影响对象。 |
| 70 | Spartan | [Router.swapSynthToAsset](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L1975) | 待核·下游或效果范围 | 局部调用证据不足以确定最终结算、下游限制或受影响对象。 |
| 71 | Spartan | [SynthVault.depositForMember](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2495) | 目标已有资格 | 工厂检查本次使用的池子或 synth，同一入口只记一次。 |
| 72 | Spartan | [SynthVault.harvestSingle](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2535) | 目标已有资格 | 工厂检查本次使用的池子或 synth，同一入口只记一次。 |
| 73 | TempleDAO / StaxLPStaking | [StaxLPStaking.migrateStake](../../datasets/test_cases/dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report/buggy/MainContractFlattened.sol#L1133) | 已有 GT | 已按实验 77 原有的入口及效果见证核对。 |
| 74 | TrustPad | [StandaloneTreasury.withdrawToken](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L988) | 读取和处置限于同一资产 | 余额来自 token，操作仍由同一 token 转出其资产。入口另有各自的回收、收款或额度规则，本裁决只针对接收合约身份。 |
| 75 | TrustPad | [LaunchpadLockableStaking.upPool](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L2454) | 目标已有资格 | 分别经管理方配置的地址列表、受支持资产的修饰器正向验证。 |
| 76 | TrustPad | [LaunchpadLockableStaking.receiveUpPool](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L2491) | 已有 GT | 已按实验 77 原有的入口及效果见证核对。 |
| 77 | V3Migrator · Biswap | [Base.sweepToken](../../datasets/test_cases/dc-bsc-0x839b0afd0a0528ea184448e890cbaaffd99c1dbf-01-report/buggy/MainContractFlattened.sol#L968) | 读取和处置限于同一资产 | 余额来自 token，操作仍由同一 token 转出其资产。入口另有各自的回收、收款或额度规则，本裁决只针对接收合约身份。 |
| 78 | Vader | [Vault.harvest](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3798) | 待核·下游或效果范围 | 局部调用证据不足以确定最终结算、下游限制或受影响对象。 |
| 79 | Vader V2 | [BasePoolV2.doubleSwap](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L5432) | 目标已有资格 | 分别经管理方配置的地址列表、受支持资产的修饰器正向验证。 |
| 80 | Vader V2 | [BasePoolV2.rescue](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L5627) | 读取和处置限于同一资产 | 余额来自 token，操作仍由同一 token 转出其资产。入口另有各自的回收、收款或额度规则，本裁决只针对接收合约身份。 |
| 81 | Vader V2 | [UniswapV2Pair.swap](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L9694) | 回调开放且独立结算 | 接收者由发起人指定。回调结束后在协议控制的余额、储备约束或铸销账本核销，回调成功本身不足以完成结算。 |
| 82 | Vader V2 | [Vader.setComponents](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L12164) | 获授权的配置者选址 | owner 选择初始组件或指定用于登记交易对的 factory。 |
| 83 | Vader V2 | [TwapOracle.registerPair](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L12982) | 获授权的配置者选址 | owner 选择初始组件或指定用于登记交易对的 factory。 |
| 84 | Visor / RewardsHypervisor | [RewardsHypervisor.deposit](../../datasets/test_cases/dc-eth-0xc9f27a50f82571c1c8423a42970613b8dbda14ef-01-report/buggy/MainContractFlattened.sol#L1611) | 已有 GT | 已按实验 77 原有的入口及效果见证核对。 |
| 85 | Visor / RewardsHypervisor | [RewardsHypervisor.withdraw](../../datasets/test_cases/dc-eth-0xc9f27a50f82571c1c8423a42970613b8dbda14ef-01-report/buggy/MainContractFlattened.sol#L1641) | 待核·下游或效果范围 | 局部调用证据不足以确定最终结算、下游限制或受影响对象。 |
| 86 | XBridge | [XBridge.withdrawTokens](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/buggy/MainContractFlattened.sol#L1469) | 读取和处置限于同一资产 | 余额来自 token，操作仍由同一 token 转出其资产。入口另有各自的回收、收款或额度规则，本裁决只针对接收合约身份。 |
| 87 | Yield | [Cauldron.addSeries](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L647) | 获授权的配置者选址 | Yield 的 auth 按 msg.sig、msg.sender 授予登记或配置职责；该操作本身建立组件绑定。 |
| 88 | Yield | [FYToken.flashLoan](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L1679) | 回调开放且独立结算 | 接收者由发起人指定。回调结束后在协议控制的余额、储备约束或铸销账本核销，回调成功本身不足以完成结算。 |
| 89 | Yield | [Join.retrieve](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L2005) | 读取和处置限于同一资产 | 余额来自 token，操作仍由同一 token 转出其资产。入口另有各自的回收、收款或额度规则，本裁决只针对接收合约身份。 |
| 90 | Yield | [Join.flashLoan](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L2050) | 回调开放且独立结算 | 接收者由发起人指定。回调结束后在协议控制的余额、储备约束或铸销账本核销，回调成功本身不足以完成结算。 |
| 91 | Yield | [Ladle.addJoin](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L2299) | 获授权的配置者选址 | Yield 的 auth 按 msg.sig、msg.sender 授予登记或配置职责；该操作本身建立组件绑定。 |
| 92 | Yield | [Ladle.addPool](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L2312) | 获授权的配置者选址 | Yield 的 auth 按 msg.sig、msg.sender 授予登记或配置职责；该操作本身建立组件绑定。 |
| 93 | Yield | [ChainlinkMultiOracle.setSource](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L3044) | 获授权的配置者选址 | Yield 的 auth 按 msg.sig、msg.sender 授予登记或配置职责；该操作本身建立组件绑定。 |
| 94 | Yield | [UniswapV3Oracle.setSource](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L3264) | 获授权的配置者选址 | Yield 的 auth 按 msg.sig、msg.sender 授予登记或配置职责；该操作本身建立组件绑定。 |
| 95 | Yield | [Wand.makeBase](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L3578) | 获授权的配置者选址 | Yield 的 auth 按 msg.sig、msg.sender 授予登记或配置职责；该操作本身建立组件绑定。 |
| 96 | Yield | [Wand.makeIlk](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L3589) | 获授权的配置者选址 | Yield 的 auth 按 msg.sig、msg.sender 授予登记或配置职责；该操作本身建立组件绑定。 |
