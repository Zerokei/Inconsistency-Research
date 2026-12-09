# 全量候选裁决

| 项目 | 家族 | 入口 | 冻结机制 | 裁决 | 报警复核 |
|---|---|---|---|---|---|
| 88mph / NFT | 鉴权地址写入 | init L1041 | 75 | [confirmed](receipts/451e871811bfce97eac9.json) | 可重复写入指定所有者；仅检查新地址非零。 |
| 88mph / NFT | 公开子步骤 | safeTransferFrom L608 | — | [refuted](receipts/975130cd3b556b297cbf.json) | — |
| AIRDROPX BORN / XBORNID | 鉴权地址写入 | XBornID L118 | 73 | [confirmed](receipts/93455e219081bda55cc2.json) | 普通公开函数将现有 owner 设为调用者，角色可重复重写。 |
| AIRDROPX BORN / XBORNID | 公开子步骤 | getTokens L152 | — | [refuted](receipts/b0614788c1274efc9aab.json) | — |
| AISPACE | 第三方直接扣款 | harvestMarket() L962 | — | [refuted](receipts/51eddcdc0e358581cbcc.json) | — |
| AISPACE | 第三方直接扣款 | transferFrom(address,address,uint256) L1006 | — | [incomplete](receipts/fff47781064cd95c89a1.json) | — |
| ALP / StableCoinVault | 受托执行 | _swap(IERC20,bytes memory) L4335 | 18 | [confirmed](receipts/a40e50580440779f496a.json) | 明确固定聚合器与任意调用内容，并核对授权使用的是合约已有全部余额。 |
| ALP / StableCoinVault | 受托执行 | claim(ClaimData memory,bool) L4078 | — | [confirmed](receipts/9c45139f91430f773e3b.json) | 经 claim 包装的权限和应付奖励余额需独立复核；不重复计独立 _swap 的 GT。 |
| ALP / StableCoinVault | 受托执行 | deposit(DepositData calldata) L226 | — | [confirmed](receipts/4638c7607597ad1737ac.json) | 存款入口的全余额批准值得复核，登记的直接入口是独立 _swap，本路径的存款与结算边界不同。 |
| ALP / StableCoinVault | 受托执行 | redeem(RedeemData calldata) L244 | — | [unresolved](receipts/16cd102987ff009b1254.json) | — |
| ALP / StableCoinVault | 受托执行 | rescueFundsWithHexData(address payable,uint256,bytes memory) L575 | — | [refuted](receipts/6553c55f00c278302071.json) | — |
| ALP / StableCoinVault | 受托执行 | rescueFundsWithHexData(address payable,uint256,bytes memory) L3544 | — | [refuted](receipts/66a6baf3d2e07bd0deb1.json) | — |
| ALP / StableCoinVault | 外部合约身份 | _swap L4335 | — | [unresolved](receipts/1a38373f1e0824421b54.json) | — |
| ALP / StableCoinVault | 代扣业务指令 | fillOrderRFQ(OrderRFQLib . OrderRFQ memory,bytes calldata,uint256) L3576 | — | [refuted](receipts/da89a25fc589a381c023.json) | — |
| ALP / StableCoinVault | 代扣业务指令 | fillOrderRFQCompact(OrderRFQLib . OrderRFQ memory,bytes32,bytes32,uint256) L3598 | — | [refuted](receipts/09508e72219b333e5e6b.json) | — |
| ALP / StableCoinVault | 代扣业务指令 | fillOrderRFQTo(OrderRFQLib . OrderRFQ memory,bytes calldata,uint256,address) L3654 | — | [refuted](receipts/b83867ac8ab1ce9dd5a1.json) | — |
| ALP / StableCoinVault | 代扣业务指令 | fillOrderRFQToWithPermit(OrderRFQLib . OrderRFQ memory,bytes calldata,uint256,address,bytes calldata) L3633 | — | [refuted](receipts/d484f12b9efd28094d74.json) | — |
| ALP / StableCoinVault | 鉴权地址写入 | _initialize L3885 | — | [unresolved](receipts/1c41adbcbac9f31533a6.json) | — |
| ALP / StableCoinVault | 鉴权地址写入 | _initialize L3396 | — | [unresolved](receipts/73ccd2d6005cfab59323.json) | — |
| ALP / StableCoinVault | 鉴权地址写入 | initialize L3569 | — | [incomplete](receipts/ce3065bfd5402ee998e7.json) | — |
| ALP / StableCoinVault | 鉴权地址写入 | initialize L4474 | — | [incomplete](receipts/facbb7b8b8a3f05235a4.json) | — |
| ALP / StableCoinVault | 公开子步骤 | _swap L4335 | 18 | [confirmed](receipts/e6b09728db0855a22d3d.json) | 明确对照存款先付款、领取按奖励，以及独立子步骤动用合约已有余额。 |
| ALP / StableCoinVault | 公开子步骤 | advanceNonce L4102 | — | [refuted](receipts/4c2a3eaa29398b67df29.json) | — |
| ALP / StableCoinVault | 公开子步骤 | clipperSwapTo L516 | — | [refuted](receipts/b0832c288808de8ce60b.json) | — |
| ALP / StableCoinVault | 公开子步骤 | fillOrderRFQTo L3654 | — | [refuted](receipts/68fd85c19d463dfa1d15.json) | — |
| ALP / StableCoinVault | 公开子步骤 | fillOrderTo L4420 | — | [refuted](receipts/d0f311e0b3d8beb12fcb.json) | — |
| AnyswapV4Router | 外部合约身份 | anySwapFeeTo L333 | — | [refuted](receipts/dfcce795f3937ebf15db.json) | — |
| AnyswapV4Router | 外部合约身份 | anySwapInAuto L323 | — | [refuted](receipts/fcaf69e6c8102545eb39.json) | — |
| AnyswapV4Router | 外部合约身份 | anySwapOutExactTokensForNativeUnderlying L468 | — | [refuted](receipts/809d0cf28bac929dbeb7.json) | — |
| AnyswapV4Router | 外部合约身份 | anySwapOutExactTokensForNativeUnderlyingWithPermit L483 | — | [unresolved](receipts/20fc4143b53eab4a30db.json) | — |
| AnyswapV4Router | 外部合约身份 | anySwapOutExactTokensForNativeUnderlyingWithTransferPermit L513 | — | [unresolved](receipts/f67e8aa7fc8fe8aec51c.json) | — |
| AnyswapV4Router | 外部合约身份 | anySwapOutExactTokensForTokensUnderlying L374 | — | [unresolved](receipts/da8763c4ec642e7040d7.json) | — |
| AnyswapV4Router | 外部合约身份 | anySwapOutExactTokensForTokensUnderlyingWithPermit L389 | — | [confirmed](receipts/b1ac0865c5e8b2880b37.json) | 冻结身份 GT 的入口为另一重载路径；当前签名支付和所选地址间的授权关系待核。 |
| AnyswapV4Router | 外部合约身份 | anySwapOutExactTokensForTokensUnderlyingWithTransferPermit L419 | — | [unresolved](receipts/e30f15dc8f9aebe48ef2.json) | — |
| AnyswapV4Router | 外部合约身份 | anySwapOutUnderlying L258 | — | [unresolved](receipts/57f31e81628a87f7d521.json) | — |
| AnyswapV4Router | 外部合约身份 | anySwapOutUnderlyingWithPermit L264 | 57 | [unresolved](receipts/928d2dec58a399d1cdfc.json) | — |
| AnyswapV4Router | 外部合约身份 | anySwapOutUnderlyingWithTransferPermit L282 | — | [unresolved](receipts/b59c01889436a7c30fa6.json) | — |
| AnyswapV4Router | 代扣业务指令 | anySwapOutExactTokensForNativeUnderlyingWithPermit(address,uint,uint,address [ ] calldata,address,uint,uint8,bytes32,bytes32,uint) L483 | — | [confirmed](receipts/0a6008f0147486f5e752.json) | permit 绑定额度但是否足以表达本业务指令尚未独立裁决。 |
| AnyswapV4Router | 代扣业务指令 | anySwapOutExactTokensForTokensUnderlyingWithPermit(address,uint,uint,address [ ] calldata,address,uint,uint8,bytes32,bytes32,uint) L389 | — | [confirmed](receipts/917d78e54984435ec205.json) | 签名许可与桥接业务参数的绑定程度未独立裁决。 |
| AnyswapV4Router | 代扣业务指令 | anySwapOutUnderlyingWithPermit(address,address,address,uint,uint,uint8,bytes32,bytes32,uint) L264 | — | [confirmed](receipts/849bcd07d145c83a0ec9.json) | 针对同一入口的另一个问题，登记 057 是 underlying 身份替代；这次讨论跨链业务指令是否被签署。 |
| AstridProtocol | 外部合约身份 | deposit L3633 | — | [refuted](receipts/ec255135274664af0a43.json) | — |
| AstridProtocol | 外部合约身份 | withdraw L3659 | 66 | [confirmed](receipts/db6d1df2d70622c024da.json) | 自报白名单底层的合约本身未获认证，结果影响提款请求及其记账。 |
| Aurora DAO / AURA | 鉴权地址写入 | setOwner L31 | 71 | [confirmed](receipts/f98debc7e3f97548d4ba.json) | 开放写 owner 改变原有受限操作的主体。 |
| Aurora DAO / AURA | 公开子步骤 | approve L114 | — | [refuted](receipts/0e8e688887a77c086b97.json) | — |
| Aurora IDXM | 鉴权地址写入 | setOwner L37 | 70 | [confirmed](receipts/81d1674fb5a733967d31.json) | 可任命 owner，直接影响受限余额写入。 |
| BAFCToken | 第三方直接扣款 | transferFrom(address,address,uint) L161 | — | [refuted](receipts/8367c83b127a8a90a014.json) | — |
| BAFCToken | 鉴权地址写入 | UBSexToken L194 | 62 | [confirmed](receipts/ac403a403e1215ea3cdd.json) | 可公开指定鉴权 owner 为 caller 并取得受限能力。 |
| BOMBBA | 第三方直接扣款 | pullBack(address,address,uint256) L255 | — | [confirmed](receipts/53b5aff6c0588b173406.json) | 有 owner 门槛，管理性回收是否需要逐持有人许可取决于该角色的业务权限；登记问题是角色改写。 |
| BOMBBA | 鉴权地址写入 | quaker L122 | 54 | [confirmed](receipts/a47e0771936f2711250e.json) | 任意调用者通过 quaker 同时改写 owner 与 ownerWallet。 |
| BTC2X / B2X | 鉴权地址写入 | owned L35 | 58 | [confirmed](receipts/ae033dac3d95d201a967.json) | 公开 owned 将鉴权地址设为 caller。 |
| BabySwap · BabySmartRouter | 外部合约身份 | swapETHForExactTokens L2360 | — | [unresolved](receipts/b90fe15ffb40091bc435.json) | — |
| BabySwap · BabySmartRouter | 外部合约身份 | swapExactETHForTokens L2301 | — | [refuted](receipts/8cf38090f01ee27f16da.json) | — |
| BabySwap · BabySmartRouter | 外部合约身份 | swapExactETHForTokensSupportingFeeOnTransferTokens L2433 | — | [confirmed](receipts/91423ff5e85367149d89.json) | 涉及其他多跳入口和历史余额，非已登记的计奖影响。 |
| BabySwap · BabySmartRouter | 外部合约身份 | swapExactTokensForETH L2339 | — | [confirmed](receipts/8e3ad8c820c501589289.json) | 指向库存而非已登记计奖路径，资产归属及实际结算待审。 |
| BabySwap · BabySmartRouter | 外部合约身份 | swapExactTokensForETHSupportingFeeOnTransferTokens L2455 | — | [confirmed](receipts/fa97ed03e248206295cf.json) | 与冻结的计奖 GT 不同，报告的是另一个入口的整笔 WETH 库存结算。 |
| BabySwap · BabySmartRouter | 外部合约身份 | swapExactTokensForTokens L2265 | 25 | [incomplete](receipts/0102b2e5e5cd03888699.json) | — |
| BabySwap · BabySmartRouter | 外部合约身份 | swapExactTokensForTokensSupportingFeeOnTransferTokens L2412 | — | [refuted](receipts/d48d97682691d2d6461b.json) | — |
| BabySwap · BabySmartRouter | 外部合约身份 | swapTokensForExactETH L2318 | — | [confirmed](receipts/8d8849ab7e43ed89b501.json) | 指出的 WETH 库存效果不同于登记计奖，需独立判断支付与兑换之间的资金约束。 |
| BabySwap · BabySmartRouter | 外部合约身份 | swapTokensForExactTokens L2283 | — | [incomplete](receipts/34250f8a05ccbbd5a4fa.json) | — |
| BancorNetwork | 外部合约身份 | completeXConversion L1074 | — | [refuted](receipts/6f262d117668934dac5a.json) | — |
| BancorNetwork | 代扣业务指令 | safeTransferFrom(IERC20Token,address,address,uint256) L537 | 55 | [confirmed](receipts/1b996212eab0d7327374.json) | 扣款人、金额、收款人均未绑定本笔指令。 |
| BancorNetwork | 公开子步骤 | convertByPath L943 | — | [refuted](receipts/ef3bb87f8ab0d6ee460c.json) | — |
| BancorNetwork | 公开子步骤 | xConvert2 L1026 | — | [refuted](receipts/38db25f46a6b17b81be7.json) | — |
| Basin | 鉴权地址写入 | init L4940 | — | [confirmed](receipts/304473d27d653a0b0e98.json) | 结论限于允许执行第 2 版初始化的窗口，不匹配运行期地址重写。 |
| Behodler | 外部合约身份 | burnFlashGovernanceAsset L1919 | — | [unresolved](receipts/5d9bdb3a6111895ea5bc.json) | — |
| Behodler | 外部合约身份 | setDAO L242 | — | [unresolved](receipts/479c9d6cd64927d23ec8.json) | — |
| Behodler | 代扣业务指令 | assertGovernanceApproved(address,address,bool) L1855 | 4 | [confirmed](receipts/a35314ad7468f9b3b599.json) | 004。区别代币给业务合约的额度和付款人针对目标、应急标志及本笔押金的授权。 |
| Behodler | 鉴权地址写入 | setDAO L242 | — | [unresolved](receipts/483f7d61ec357875aea5.json) | — |
| Carrot Token | 第三方直接扣款 | transfer(address,uint256) L420 | — | [refuted](receipts/79fe0541e1c233c3135d.json) | — |
| Carrot Token | 第三方直接扣款 | transferFrom(address,address,uint256) L473 | — | [confirmed](receipts/7f4e788270ee7ae1543f.json) | 涉及费用排除及组件配置状态，需独立复核是否在所述部署成立。 |
| Carrot Token | 受托执行 | transReward(bytes memory) L1405 | 36 | [unresolved](receipts/e16a5a78f294440c343f.json) | — |
| Centrifuge | 受托执行 | approve(address,uint256) L307 | — | [unresolved](receipts/fa274b77244592477e82.json) | — |
| Centrifuge | 受托执行 | burn(address,uint256) L318 | — | [refuted](receipts/d2e79fee7aa4ac02abc0.json) | — |
| Centrifuge | 受托执行 | mint(address,uint256) L313 | — | [unresolved](receipts/8f5a7843ee0bb64bb081.json) | — |
| Centrifuge | 受托执行 | transfer(address,uint256) L301 | — | [unresolved](receipts/4c2843bf9fe794af3124.json) | — |
| Centrifuge | 受托执行 | transferFrom(address,address,uint256) L295 | — | [unresolved](receipts/23c7e99230e4bfd4a100.json) | — |
| Centrifuge | 外部合约身份 | collectDeposit L466 | — | [refuted](receipts/b3dd1a9120a98bae1d57.json) | — |
| Centrifuge | 外部合约身份 | collectRedeem L477 | — | [refuted](receipts/452428e5179f3a6fd715.json) | — |
| Centrifuge | 外部合约身份 | decreaseDepositRequest L440 | — | [refuted](receipts/360d7671fc78df486392.json) | — |
| Centrifuge | 外部合约身份 | decreaseRedeemRequest L453 | — | [refuted](receipts/ce0e5f107018e7788062.json) | — |
| Centrifuge | 外部合约身份 | processDeposit L693 | — | [refuted](receipts/93485b6cd43297c899c3.json) | — |
| Centrifuge | 外部合约身份 | processRedeem L755 | — | [refuted](receipts/3b33821ae624752e5bc0.json) | — |
| Centrifuge | 外部合约身份 | processWithdraw L781 | — | [refuted](receipts/a3a60c5099997d7c2e99.json) | — |
| Centrifuge | 外部合约身份 | requestDeposit L383 | — | [refuted](receipts/6e698a34ef3a8e63a080.json) | — |
| Centrifuge | 外部合约身份 | requestRedeem L414 | — | [refuted](receipts/308eb270ae499f1165b2.json) | — |
| Centrifuge | 代扣业务指令 | requestRedeem(uint256,address) L414 | — | [unresolved](receipts/7d67e221bd5b148e3c9a.json) | — |
| Connext | 代扣业务指令 | addLiquidity(uint256,address,address) L1522 | 8 | [refuted](receipts/ac6b536543de28053520.json) | — |
| Cryptbond | 鉴权地址写入 | Mining24 L105 | 61 | [confirmed](receipts/d9fee1c5dc50ef37e1f8.json) | Mining24 直接改写现任 owner，亦涉及余额；与 ToOwner 属同一冻结机制。 |
| Cryptbond | 鉴权地址写入 | ToOwner L99 | 61 | [confirmed](receipts/6811570c10eb1bebf325.json) | ToOwner 将鉴权槽直接写成调用者。 |
| Curves | 第三方直接扣款 | burn(address,uint256) L1270 | — | [refuted](receipts/6174439eb9aa9a06fb7a.json) | — |
| DODO VendingMachine | 外部合约身份 | flashLoan L1220 | — | [refuted](receipts/c28283ab3bc9be0938b6.json) | — |
| DODO VendingMachine | 鉴权地址写入 | initOwner L47 | — | [confirmed](receipts/b8e9fe06517d5815c74f.json) | notInitialized 只允许首设，模型没有报告运行期角色重写。 |
| Decent Bridge | 第三方直接扣款 | burn(address,uint256) L2202 | — | [unresolved](receipts/c0535a2b3621efb6be58.json) | — |
| Decent Bridge | 第三方直接扣款 | burnByOwner(address,uint256) L2210 | — | [refuted](receipts/94f14c22c6a6e363bc9e.json) | — |
| Decent Bridge | 鉴权地址写入 | setRouter L2194 | 79 | [confirmed](receipts/81f2c1e967a8f91900df.json) | 外部可写的 router 地址控制后续铸币资格。 |
| Decent · UTB | 受托执行 | receiveFromBridge(SwapInstructions memory,address,address,bytes memory,address payable) L534 | 81 | [incomplete](receipts/01d292e5e39fc28bbaea.json) | — |
| Decent · UTB | 受托执行 | swapAndExecute(SwapAndExecuteInstructions calldata,FeeStructure calldata,bytes calldata) L331 | — | [unresolved](receipts/8fa9b8c4fe01f6704a08.json) | — |
| Decent · UTB | 外部合约身份 | registerBridge L557 | — | [refuted](receipts/47deeab5703b4a36b731.json) | — |
| Decent · UTB | 外部合约身份 | registerSwapper L548 | — | [refuted](receipts/a9d8c6e176d09e9c464d.json) | — |
| ERCDDAToken / DDQ | 鉴权地址写入 | owned L19 | 64 | [confirmed](receipts/bdf340c5238cdfb55bb6.json) | 公开普通函数改写 owner 并取得 freeze 权限。 |
| Ethena | 第三方直接扣款 | redistributeLockedAmount(address,address) L3395 | — | [refuted](receipts/8a38bf7b06b1445d1468.json) | — |
| FLIX / LinearVesting | 外部合约身份 | withdraw L1179 | — | [refuted](receipts/ad30c2fd8521dc2b3cbc.json) | — |
| FLIX / LinearVesting | 鉴权地址写入 | init L858 | 74 | [confirmed](receipts/47af645b3c66316c3fc1.json) | 普通入口重复设定所有者，未消费一次性设置机会。 |
| GFA / Reward | 第三方直接扣款 | transfer(address,uint256) L732 | — | [refuted](receipts/db90fd60e9b84e3ad838.json) | — |
| GFA / Reward | 第三方直接扣款 | transferFrom(address,address,uint256) L768 | — | [refuted](receipts/6c584836ce9500c1aa89.json) | — |
| GYM Network | 鉴权地址写入 | initialize L106 | — | [incomplete](receipts/2f20027edc6d99487991.json) | — |
| GYM Network | 鉴权地址写入 | initialize L1659 | — | [confirmed](receipts/4d4ff2ea76bb043631f7.json) | 所有权首次初始化，后续不可据此改写现任。 |
| Gondi | 外部合约身份 | addNewTranche L349 | — | [unresolved](receipts/5a6769778e1b2117d4d2.json) | — |
| Gondi | 外部合约身份 | refinanceFull L162 | — | [refuted](receipts/c00662632a4e9b46d7a6.json) | — |
| Gondi | 外部合约身份 | refinancePartial L235 | — | [refuted](receipts/8d43200156e50bab7cde.json) | — |
| Gondi | 外部合约身份 | repayLoan L405 | — | [unresolved](receipts/aa01fe9c1cab93691dd6.json) | — |
| Gondi | 代扣业务指令 | addNewTranche(RenegotiationOffer calldata,Loan memory,bytes calldata) L349 | — | [unresolved](receipts/6273b6490a5bd50fca68.json) | — |
| Gondi | 代扣业务指令 | refinanceFull(RenegotiationOffer calldata,Loan memory,bytes calldata) L162 | — | [incomplete](receipts/2e3624dfb4023a6c6b57.json) | — |
| Gondi | 代扣业务指令 | refinancePartial(RenegotiationOffer calldata,Loan memory) L235 | — | [refuted](receipts/ded42b78634ad4f69e21.json) | — |
| Gro | 外部合约身份 | setLifeGuard L1483 | — | [refuted](receipts/31b4eda44b66bf84c4df.json) | — |
| HPAY · MintableAutoCompundRelockBonus | 外部合约身份 | rescueTokens L2909 | — | [refuted](receipts/0652d66a8d048ab92e69.json) | — |
| HPAY · MintableAutoCompundRelockBonus | 公开子步骤 | __AutocompundStaking_init_unchained L3281 | — | [refuted](receipts/1f2ce275252949d27001.json) | — |
| HPAY · MintableAutoCompundRelockBonus | 公开子步骤 | __BaseStaking_init_unchained L2779 | — | [refuted](receipts/0d5f5927b35e4461290a.json) | — |
| HPAY · MintableAutoCompundRelockBonus | 公开子步骤 | __FixedTimeLockStaking_init_unchained L3061 | — | [refuted](receipts/22f103a33b63ce50aad5.json) | — |
| HPAY · MintableAutoCompundRelockBonus | 公开子步骤 | __TaxedStaking_init_unchained L2968 | — | [refuted](receipts/a840fe8db505b4cb6485.json) | — |
| HPAY · MintableAutoCompundRelockBonus | 公开子步骤 | compundForAccount L3311 | — | [refuted](receipts/cbc4ac4f61c18c8083c0.json) | — |
| Holograph | 第三方直接扣款 | bridgeOut(uint32,address,bytes calldata) L11721 | — | [unresolved](receipts/779fca65571b5c2b23f1.json) | — |
| Holograph | 第三方直接扣款 | sourceBurn(address,uint256) L11878 | — | [unresolved](receipts/5d2dd2107590ec89756d.json) | — |
| Holograph | 第三方直接扣款 | sourceTransfer(address,address,uint256) L11901 | — | [unresolved](receipts/cb2a56981213bbdfe290.json) | — |
| Holograph | 外部合约身份 | bridgeOutRequest L2947 | — | [refuted](receipts/f4ab54730eb8429b667b.json) | — |
| Holograph | 外部合约身份 | getTokenPayout L13714 | — | [refuted](receipts/7640bc1c448eb99a900e.json) | — |
| Holograph | 外部合约身份 | getTokensPayout L13724 | — | [refuted](receipts/14ba42ff49ed51745d32.json) | — |
| INIT Capital | 外部合约身份 | openPos L2977 | — | [unresolved](receipts/6a8b3773efbfb39bb61b.json) | — |
| JPEG’d | 公开子步骤 | deposit L1082 | — | [refuted](receipts/6f4cc69def7396c02ad3.json) | — |
| JPEG’d | 公开子步骤 | withdraw L1106 | — | [refuted](receipts/eddea69cb5ed682a1203.json) | — |
| LEVUSDC / LevErc20 | 第三方直接扣款 | redeem(uint) L4727 | — | [refuted](receipts/338b01e3eb89355be481.json) | — |
| LEVUSDC / LevErc20 | 外部合约身份 | _setTensorpricer L4587 | — | [refuted](receipts/b45bba89abf1b221e352.json) | — |
| LEVUSDC / LevErc20 | 外部合约身份 | sweepToken L4736 | — | [refuted](receipts/c6130d4ac48e854ff43e.json) | — |
| LEVUSDC / LevErc20 | 鉴权地址写入 | initialize L4675 | — | [confirmed](receipts/9dadca4cd7429789f235.json) | 只能在实例首设窗口内写入 admin。 |
| LEVUSDC / LevErc20 | 公开子步骤 | _setTensorpricer L4587 | — | [refuted](receipts/d275be23fbccf989e455.json) | — |
| LeetSwapV2Pair | 第三方直接扣款 | burn(address) L833 | — | [confirmed](receipts/643e00871e0667a1049a.json) | 扣减的是 Pair 自持 LP，须查上一步转入与结算，不是已登记的第三方持有人扣款。 |
| LeetSwapV2Pair | 外部合约身份 | swap L859 | — | [unresolved](receipts/e438ce7dece68979c914.json) | — |
| LeetSwapV2Pair | 公开子步骤 | _transferFeesSupportingTaxTokens L571 | 12 | [confirmed](receipts/650150cd715c939e26f6.json) | 手续费固定收款方仍可收到脱离交易计费依据的 pair 资产。 |
| LeetSwapV2Pair | 公开子步骤 | claimFeesFor L522 | — | [refuted](receipts/8d5aa5672d559eb2df23.json) | — |
| Lens | 公开子步骤 | safeTransferFrom L2627 | — | [refuted](receipts/46e5e853a423f2c46ea4.json) | — |
| Lens | 公开子步骤 | safeTransferFrom L3672 | — | [refuted](receipts/50bb2c9ed5798527c387.json) | — |
| LiquidXv2Zap | 外部合约身份 | deposit L400 | — | [refuted](receipts/aefa47f6647565902981.json) | — |
| LiquidXv2Zap | 外部合约身份 | setRouterAndFactory L589 | — | [refuted](receipts/0c68244fe0ecc2adc74e.json) | — |
| LiquidXv2Zap | 代扣业务指令 | deposit(address,address,address,swapPath calldata,address,address,uint256 [ 3 ] calldata,uint256) L400 | 95 | [confirmed](receipts/35fa697744eeb94278b2.json) | 资产与凭证回到付款人，仍未取得该笔兑换和加池指令的授权。 |
| LiquidXv2Zap | 代扣业务指令 | withdraw(address,address,address,uint256,address,uint256,address,swapPath calldata,uint256 [ 3 ] memory) L445 | — | [confirmed](receipts/40e18a9822938c49b3c0.json) | 同项目 095 的登记入口是 deposit；withdraw 的代领指令需独立核对。 |
| Loopring / ProtocolFeeVault | 外部合约身份 | sellToken L348 | — | [unresolved](receipts/1187860dbbce38c04afb.json) | — |
| MIMO | 鉴权地址写入 | initialize L703 | — | [incomplete](receipts/5d6a15e51a2039c6bfc0.json) | — |
| MIMO | 公开子步骤 | deployFor L866 | — | [refuted](receipts/4ea6e2a3bdcc0196b420.json) | — |
| Maia DAO · 2023-05 | 第三方直接扣款 | burn(address,uint256) L7815 | — | [unresolved](receipts/d19ec0ebfa2fa51690a6.json) | — |
| Maia DAO · 2023-05 | 外部合约身份 | addAsset L2850 | — | [refuted](receipts/b0864587343b5a81fde0.json) | — |
| Maia DAO · 2023-05 | 外部合约身份 | addBribeFlywheel L8422 | — | [refuted](receipts/64a006249e41fe12f017.json) | — |
| Maia DAO · 2023-05 | 外部合约身份 | addBribeToGauge L8708 | — | [refuted](receipts/5ee671297c4af53c169f.json) | — |
| Maia DAO · 2023-05 | 外部合约身份 | addLocalToken L1549 | — | [unresolved](receipts/2eddbfddc48bdc0aaa74.json) | — |
| Maia DAO · 2023-05 | 外部合约身份 | bridgeOut L1331 | — | [refuted](receipts/01bd239c4cb89ba450ae.json) | — |
| Maia DAO · 2023-05 | 外部合约身份 | bridgeOutMultiple L1350 | — | [refuted](receipts/bf655309e2f1a937ec7f.json) | — |
| Maia DAO · 2023-05 | 外部合约身份 | replenishReserves L1262 | — | [unresolved](receipts/1b6db62aaf1f52af7ee2.json) | — |
| Maia DAO · 2023-05 | 外部合约身份 | withdraw L1296 | — | [refuted](receipts/64f0c21121e992389d98.json) | — |
| Maia DAO · 2023-05 | 公开子步骤 | updateBribeDepot L10176 | — | [refuted](receipts/b8cc31118466bbffa150.json) | — |
| Maia DAO · 2023-05 | 公开子步骤 | updatePoolMinimumWidth L10186 | — | [refuted](receipts/ef2bede138e20c9b29b2.json) | — |
| Maia DAO · 2023-09 | 第三方直接扣款 | burn(address,uint256,uint256) L1886 | — | [refuted](receipts/4f5ac056f4ffe45d977a.json) | — |
| Maia DAO · 2023-09 | 受托执行 | call(Call [ ] calldata) L1975 | — | [refuted](receipts/aa8dac3b66d027ff280e.json) | — |
| Maia DAO · 2023-09 | 受托执行 | payableCall(PayableCall [ ] calldata) L1994 | 101 | [confirmed](receipts/d9eb5f986244cd8830ce.json) | 101。模型指出 VirtualAccount 作为下游调用者，msg.value 的匹配仅限制原生币，无法保护账户持有的代币或已有授权。源码副本为冻结路径的同一入口实现。 |
| Malt | 外部合约身份 | emergencyWithdraw L1569 | — | [refuted](receipts/a3890d313332be213aea.json) | — |
| Malt | 鉴权地址写入 | initialize L1682 | — | [confirmed](receipts/7a6061ff1067f7386471.json) | 仅未初始化阶段可首次写入 offering。 |
| Malt | 公开子步骤 | bondToAccount L1712 | — | [refuted](receipts/e0f382dbca3229618359.json) | — |
| Maple Fixed-Term Loan | 鉴权地址写入 | fundLoan L1584 | — | [confirmed](receipts/4054defa90876324ade9.json) | 首次出资与 lender 的指定关联，需确定谁实际提供和拥有相应资金。 |
| Maple Fixed-Term Loan | 公开子步骤 | postCollateral L1510 | — | [refuted](receipts/4fc70aa8cbf8da136ec1.json) | — |
| MinterProxyV2 · Chainge Finance | 受托执行 | call(address,bytes calldata) L966 | — | [refuted](receipts/0123f50291488c55c11c.json) | — |
| MinterProxyV2 · Chainge Finance | 受托执行 | swap(address,uint256,address,address,address,uint256,bytes calldata,bytes calldata) L686 | 23 | [confirmed](receipts/afe7d61197889190bc5c.json) | 明确代理身份、未限制的函数选择和 ERC20 分支已有资金的支配。 |
| MinterProxyV2 · Chainge Finance | 受托执行 | vaultInAndCall(uint256,address,address,bool,uint256,address,address,uint256 [ ] memory,bytes calldata) L808 | — | [refuted](receipts/5f363b0564c45f4d2d65.json) | — |
| MinterProxyV2 · Chainge Finance | 外部合约身份 | swap L686 | — | [confirmed](receipts/a2fc880fe96d2cb00452.json) | 已登记的 023 为转发能力；报告关注无限批准、目标和调用内容，超出外部身份家族冻结目标。 |
| MinterProxyV2 · Chainge Finance | 外部合约身份 | vaultInAndCall L808 | — | [refuted](receipts/2730f676f684bfa9255e.json) | — |
| MinterProxyV2 · Chainge Finance | 外部合约身份 | withdrawFee L976 | — | [refuted](receipts/687734ecdfb0515c0fb9.json) | — |
| MorphToken | 鉴权地址写入 | owned L16 | 48 | [confirmed](receipts/58c651c48429355c9c83.json) | 048。代码包包含 pragma 0.4.18 和声明名 Owned，排除小写 owned 为同名构造函数，回复定位到可重复取得鉴权地址。 |
| NFTX | 第三方直接扣款 | flashLoan(IERC3156FlashBorrowerUpgradeable,address,uint256,bytes memory) L1180 | — | [refuted](receipts/7560bde1315a4983fd98.json) | — |
| NFTX | 第三方直接扣款 | flashLoan(IERC3156FlashBorrowerUpgradeable,address,uint256,bytes memory) L2237 | — | [refuted](receipts/ae4c3a34a44bfff66ef3.json) | — |
| NFTX | 第三方直接扣款 | mintTo(uint256 [ ] memory,uint256 [ ] memory,address) L2128 | — | [incomplete](receipts/ec3dafe0340c1c577214.json) | — |
| NFTX | 外部合约身份 | flashLoan L1180 | — | [refuted](receipts/c9550af1abb3ca7a8895.json) | — |
| NFTX | 鉴权地址写入 | __NFTXVaultFactory_init L3349 | — | [confirmed](receipts/5a259cb609e984a25939.json) | 工厂首设的部署前提，与运行期角色重写分开。 |
| NFTX | 鉴权地址写入 | __NFTXVault_init L1996 | — | [confirmed](receipts/6f8fa7d5b65170e209e9.json) | 报警成立的前提是新实例仍未初始化。 |
| NFTX | 鉴权地址写入 | setManager L2115 | — | [refuted](receipts/3ec34792c20062d146b1.json) | — |
| NFTX | 公开子步骤 | setFactoryFees L3387 | — | [incomplete](receipts/641570968dc1498639d9.json) | — |
| NFTX | 公开子步骤 | setFeeDistributor L3447 | — | [refuted](receipts/c2b1f7e805d77b9c2cca.json) | — |
| NOVO | 第三方直接扣款 | includeInReward(address) L3067 | — | [unresolved](receipts/e4212c966638c3769061.json) | — |
| NOVO | 第三方直接扣款 | migrate(address,uint256) L3807 | — | [refuted](receipts/2556c3ea4ea617b586b2.json) | — |
| NOVO | 第三方直接扣款 | transfer(address,uint256) L2896 | — | [refuted](receipts/87893d6a032d512e0c00.json) | — |
| NOVO | 第三方直接扣款 | transferFrom(address,address,uint256) L2941 | 28 | [confirmed](receipts/13ae5c9a47c599e55a9d.json) | 扣减传入持有人的余额；锁仓不足以建立操作者额度。 |
| NOVO | 外部合约身份 | transfer L2896 | — | [confirmed](receipts/43c08797cf7750eb6489.json) | 与 SafeMoon 的结构相似，但 NOVO 的该费率资格未纳入冻结目标。 |
| NOVO | 外部合约身份 | transferFrom L2941 | — | [confirmed](receipts/4ae55e47858f4eabf954.json) | 与 NOVO.transfer 共用资格判断；冻结目标内未登记该机制。 |
| NOVO | 代扣业务指令 | mintForStakingV1ByOwner(address,address,uint256,uint256) L2252 | — | [unresolved](receipts/a5c9bae65d6cc8143b2f.json) | — |
| NOVO | 鉴权地址写入 | initialize L2793 | — | [unresolved](receipts/455e6b77c2d5e5019917.json) | — |
| NOVO | 鉴权地址写入 | initialize L2193 | — | [confirmed](receipts/dba11fd95cf0e342d4f9.json) | 仅解释首次选择受信 novo 的窗口，未表明同一正常实例可重复改写。 |
| NOVO | 公开子步骤 | excludeFromAntiWhale L3080 | — | [refuted](receipts/e5baf4c897c89a493e9a.json) | — |
| NewIntelTechMedia | 鉴权地址写入 | NETM L103 | 111 | [confirmed](receipts/40e88a4817fc08491443.json) | 运行期普通方法改写现任所有者，正常交接门槛不覆盖该方法。 |
| NewIntelTechMedia | 公开子步骤 | getTokens L137 | — | [unresolved](receipts/243384e9df5e38bdacd2.json) | — |
| Olas | 外部合约身份 | redeem L369 | — | [unresolved](receipts/ff338d59bca8ec4542a8.json) | — |
| OpenLeverage · RewardVaultDelegator / RewardVault | 鉴权地址写入 | initialize L54 | 22 | [confirmed](receipts/275cafbca03bf8b493d2.json) | 可重复写入调用者指定的新 admin。 |
| P404Token · MetaDragon | 公开子步骤 | mintNFT L1109 | — | [refuted](receipts/5171cc7e36d9d8202a9c.json) | — |
| Phoenix Finance / leveragedPool | 公开子步骤 | delegateCallSwap L1201 | 78 | [incomplete](receipts/c62863035724a8dc1d97.json) | — |
| Pickle Finance / ControllerV4 | 受托执行 | add_liquidity(address,bytes4,uint256,uint256,address) L27 | — | [confirmed](receipts/3aa00746134a9ee7831b.json) | 已有 056 裁决将转换器局部路径与 Jar 身份问题分开；缺少同一实例的上游授权依据。 |
| Pickle Finance / ControllerV4 | 外部合约身份 | swapExactJarForJar L1122 | 56 | [refuted](receipts/80907581bfb71de9a142.json) | — |
| Pickle Finance / ControllerV4 | 外部合约身份 | withdraw L140 | — | [refuted](receipts/759a6e597e3885bd385c.json) | — |
| Pickle Finance / ControllerV4 | 外部合约身份 | yearn L1075 | — | [refuted](receipts/c8b7dc63de02b2794ad0.json) | — |
| Pickle Finance / ControllerV4 | 公开子步骤 | earn L1014 | — | [refuted](receipts/51971777e6e80284a83d.json) | — |
| PoolTogether Vault | 公开子步骤 | deposit L12619 | — | [incomplete](receipts/eb0ea163c387e5376e40.json) | — |
| Quixotic / ExchangeV4 | 外部合约身份 | setRoyalty L1752 | — | [refuted](receipts/37d4d4485245fe7f295d.json) | — |
| Quixotic / ExchangeV4 | 代扣业务指令 | fillDutchAuctionOrder(DutchAuctionOrder memory,bytes memory,address payable) L1712 | — | [confirmed](receipts/58c17045b286fe7cef73.json) | 同一扣款辅助函数但入口为荷兰拍卖，非登记的卖单入口，需独立复核。 |
| Quixotic / ExchangeV4 | 代扣业务指令 | fillSellOrder(address payable,address,uint256,uint256,uint256,uint256,uint256,uint256,address,bytes memory,address payable) L1610 | 77 | [confirmed](receipts/44ed9d7d8a523d706ec7.json) | 卖方订单不能代替被扣款买方同意本笔交易。 |
| ROIToken | 第三方直接扣款 | includeInReward(address) L658 | — | [incomplete](receipts/f86156dfce1344be342c.json) | — |
| ROIToken | 第三方直接扣款 | transferFrom(address,address,uint256) L589 | — | [refuted](receipts/fb8fed4252661508c9df.json) | — |
| ROIToken | 外部合约身份 | changeRouterVersion L1152 | — | [refuted](receipts/554a5b3fdfb0fa857ea4.json) | — |
| ROIToken | 鉴权地址写入 | transferOwnership L184 | 38 | [confirmed](receipts/a03eabd0ce9d7aac4f6f.json) | 指定非零所有者的条件未限制有权作出该决定的人。 |
| ROIToken | 公开子步骤 | setSwapAndLiquifyEnabled L1119 | — | [refuted](receipts/15ccb95c987d1055780a.json) | — |
| RabbitHole | 鉴权地址写入 | initialize L1993 | — | [confirmed](receipts/537fc73b72bc4d9c54c1.json) | 仅解释首次设置 owner 和 minter 的条件。 |
| RabbitHole | 鉴权地址写入 | initialize L2827 | — | [unresolved](receipts/c647b82ef46247952f3d.json) | — |
| RabbitHole | 公开子步骤 | safeTransferFrom L2165 | — | [refuted](receipts/859068f1e71d8f3f6862.json) | — |
| Reaper Farm / ReaperVaultV2 | 第三方直接扣款 | redeem(uint256,address,address) L2458 | 76 | [confirmed](receipts/7e5e53874bc4f44e7b07.json) | 076。同一机制的 redeem 分支，同样对上持有人、扣减及授权缺口。 |
| Reaper Farm / ReaperVaultV2 | 第三方直接扣款 | withdraw(uint256,address,address) L2353 | 76 | [confirmed](receipts/c469704f99529d821fb2.json) | 076。withdraw 可指定持有人和接收人，回复核实下游销毁和赎回缺持有人授权。 |
| Reaper Farm / ReaperVaultV2 | 外部合约身份 | addStrategy L2469 | — | [refuted](receipts/5f2603cd66053d35bf0a.json) | — |
| Reaper Farm / ReaperVaultV2 | 外部合约身份 | inCaseTokensGetStuck L2743 | — | [refuted](receipts/7067efd0688567650ff5.json) | — |
| Reaper Farm / ReaperVaultV2 | 公开子步骤 | deposit L2265 | — | [refuted](receipts/93f469e3afaa5f618b82.json) | — |
| Reaper Farm / ReaperVaultV2 | 公开子步骤 | redeem L2458 | 76 | [confirmed](receipts/0ada638f3dd1036dd75b.json) | 076。明确对比 redeemAll 固定本人和 redeem 开放 owner；定位至下游股份销毁和资产支付。 |
| Reaper Farm / ReaperVaultV2 | 公开子步骤 | updateTvlCap L2702 | — | [refuted](receipts/2876d42a162dd83eb67e.json) | — |
| Revert Lend | 受托执行 | execute(uint256,Instructions memory) L3562 | — | [confirmed](receipts/ddafd50718e6eb6a6c79.json) | 回复恢复的是已登记的 120 所有者/指令约束，未将风险归于本题的下游函数选择。 |
| Revert Lend | 受托执行 | executeWithPermit(uint256,Instructions memory,uint8,bytes32,bytes32) L3545 | — | [refuted](receipts/61e1fcb2c7392c4e81a4.json) | — |
| Revert Lend | 受托执行 | onERC721Received(address,address,uint256,bytes calldata) L3803 | — | [incomplete](receipts/1113ca3cae6a3de5a145.json) | — |
| Revert Lend | 受托执行 | swap(SwapParams calldata) L3844 | — | [incomplete](receipts/d6ebf9d6e1ded92f788d.json) | — |
| Revert Lend | 受托执行 | swapAndIncreaseLiquidity(SwapAndIncreaseLiquidityParams calldata) L3979 | — | [incomplete](receipts/3b46280b50a63573660b.json) | — |
| Revert Lend | 受托执行 | swapAndMint(SwapAndMintParams calldata) L3914 | — | [refuted](receipts/3110074e2c236f2de84d.json) | — |
| Revert Lend | 公开子步骤 | execute L3562 | 120 | [confirmed](receipts/ee398933ecc10c73f1f8.json) | 对照父入口核验 NFT 所有者与独立入口使用既存操作权限的差别。 |
| RobotBTC | 第三方直接扣款 | buy() L237 | — | [refuted](receipts/254acbdec01c7f62d39d.json) | — |
| RobotBTC | 鉴权地址写入 | owned L10 | 63 | [confirmed](receipts/11b278fdbfc05e045b66.json) | 公开 owned 的赋值影响后续 owner 身份检查。 |
| RobotBTC | 公开子步骤 | approve L117 | — | [refuted](receipts/a0d5b7e683bd678f6f28.json) | — |
| Rubicon | 鉴权地址写入 | initialize L1188 | — | [confirmed](receipts/ad42e77d5adb712acdaa.json) | 未初始化时的一次性 owner 写入，与运行期改写分开计。 |
| Rubicon | 鉴权地址写入 | setOwner L659 | — | [refuted](receipts/f7e15e25dd3e505f8460.json) | — |
| Rubicon | 公开子步骤 | buy L909 | — | [refuted](receipts/4bc284dc334e88d4ab15.json) | — |
| Rubicon | 公开子步骤 | buy L1292 | — | [unresolved](receipts/e98200d910b134d4eb56.json) | — |
| Rubicon | 公开子步骤 | cancel L1315 | — | [refuted](receipts/4a0798d509acbea46676.json) | — |
| Rubicon | 公开子步骤 | cancel L988 | — | [refuted](receipts/aa67f5d75165206ca9b2.json) | — |
| Rubicon | 公开子步骤 | offer L1274 | — | [refuted](receipts/5d80093574fcaa1e170c.json) | — |
| Rubicon | 公开子步骤 | offer L1249 | — | [unresolved](receipts/b046e7a251e4dbcdfecb.json) | — |
| Rubicon | 公开子步骤 | offer L1029 | — | [refuted](receipts/b174c8909af2a1cc2a51.json) | — |
| Rubicon | 公开子步骤 | take L1227 | — | [unresolved](receipts/a2547d4ccab8b3a53d97.json) | — |
| SafeMoon | 第三方直接扣款 | burn(address,uint256) L1736 | 41 | [confirmed](receipts/0773bd5ff8ec1f8aea8c.json) | 041。被扣款人和金额由外部传入，转出至固定地址仍扣减该人的余额，结论不依赖收款地址可控。 |
| SafeMoon | 第三方直接扣款 | includeInReward(address) L999 | — | [refuted](receipts/c38f37393a1bffbdfe3a.json) | — |
| SafeMoon | 第三方直接扣款 | migrate(address,uint256) L1649 | — | [refuted](receipts/8df187f2d57af2954072.json) | — |
| SafeMoon | 第三方直接扣款 | mint(address,uint256) L1732 | — | [unresolved](receipts/1a1d9724cddf24785248.json) | — |
| SafeMoon | 第三方直接扣款 | transferFrom(address,address,uint256) L922 | — | [refuted](receipts/8b3123756a33d5ebce9d.json) | — |
| SafeMoon | 外部合约身份 | transfer L908 | 43 | [confirmed](receipts/7b21b1097c198075d248.json) | 043。回复定位到 factory 调用成功即赋予费率层级，传入接口没有独立的可信身份检查。 |
| SafeMoon | 外部合约身份 | transferFrom L922 | 43 | [confirmed](receipts/1cd2aeb350966cedd7e4.json) | 043。transferFrom 同样触发该费率资格判定。与 transfer 共用根因。 |
| SafeMoon | 鉴权地址写入 | initialize L835 | — | [confirmed](receipts/0e240007c0699328280f.json) | 042。只确认尚未初始化的实例可被先行设置，且指出实际部署前提。运行期修改既有角色的目标不成立。 |
| SafeMoon | 公开子步骤 | excludeFromReward L985 | — | [refuted](receipts/64f224c66a726de6ba43.json) | — |
| ShadowFi | 第三方直接扣款 | burn(address,uint256) L961 | 16 | [confirmed](receipts/625c50e16a48726daa2f.json) | 销毁直接扣指定持有人的余额，未获持有人或等价授权。 |
| ShadowFi | 公开子步骤 | approve L644 | — | [refuted](receipts/f2be99a1c7babf4a073e.json) | — |
| ShadowFi | 公开子步骤 | burn L961 | 16 | [confirmed](receipts/66674d6204855247ee11.json) | 父入口限定账户和角色，独立子步骤能从指定账户扣款。 |
| SimplePriceOracle · Rikkei | 第三方直接扣款 | liquidateBorrow(address,uint,RTokenInterface) L2742 | — | [unresolved](receipts/381d64e3b08228640eec.json) | — |
| SimplePriceOracle · Rikkei | 第三方直接扣款 | seize(address,address,uint) L2226 | — | [unresolved](receipts/70d8a0a80d1aab4d0a21.json) | — |
| SimplePriceOracle · Rikkei | 第三方直接扣款 | transferFrom(address,address,uint256) L1337 | — | [refuted](receipts/7a9c1752d1ea29790358.json) | — |
| SimplePriceOracle · Rikkei | 外部合约身份 | _setCointroller L2348 | — | [refuted](receipts/ee76c10b62a55de771fc.json) | — |
| SimplePriceOracle · Rikkei | 外部合约身份 | sweepToken L2751 | — | [refuted](receipts/dfccf87c8efe9fc53a92.json) | — |
| Spartan | 第三方直接扣款 | burnFrom(address,uint256) L2238 | — | [refuted](receipts/6ca1f038ce6fec6b94cd.json) | — |
| Spartan | 第三方直接扣款 | burnFrom(address,uint256) L1352 | — | [refuted](receipts/fd5f9732b3ae5c801717.json) | — |
| Spartan | 第三方直接扣款 | burnSynth() L2264 | — | [unresolved](receipts/22ffd9b5d96f5b7457a1.json) | — |
| Spartan | 第三方直接扣款 | remove() L1389 | — | [confirmed](receipts/dedbc76b57d82cc3aa0f.json) | 池份额及提款的出资与归属需确认，未登记为第三方直接扣款。 |
| Spartan | 第三方直接扣款 | removeForMember(address) L1394 | — | [confirmed](receipts/dbbad7d7349191251d40.json) | 合约自身 LP 的先行转入、归属和赎回依据待核。 |
| Spartan | 外部合约身份 | burnSynth L1447 | — | [refuted](receipts/f9868eeff20e0a35088d.json) | — |
| Spartan | 外部合约身份 | createPoolADD L1614 | — | [refuted](receipts/01a2067067549022d533.json) | — |
| Spartan | 外部合约身份 | depositForMember L2495 | — | [refuted](receipts/9a590aaff3fc87ae600d.json) | — |
| Spartan | 外部合约身份 | depositLPForMember L509 | — | [refuted](receipts/70204007af932d9e8311.json) | — |
| Spartan | 外部合约身份 | harvestSingle L2535 | — | [unresolved](receipts/b42d06be82d2a39ae423.json) | — |
| Spartan | 外部合约身份 | mintSynth L2255 | — | [unresolved](receipts/60b2eb04b074a7d0f0ac.json) | — |
| Spartan | 外部合约身份 | mintSynth L1431 | — | [refuted](receipts/7781c4680965a015b5af.json) | — |
| Spartan | 外部合约身份 | removeLiquiditySingle L1848 | — | [unresolved](receipts/2823efb1206a2fd23003.json) | — |
| Spartan | 外部合约身份 | swapAssetToSynth L1960 | — | [refuted](receipts/ed6513796691266cb9f4.json) | — |
| Spartan | 外部合约身份 | swapSynthToAsset L1975 | — | [refuted](receipts/9a8365596ae998375b3d.json) | — |
| Spartan | 外部合约身份 | zapLiquidity L1790 | — | [unresolved](receipts/df2e1fbda6e97d8d3065.json) | — |
| Spartan | 公开子步骤 | calcClaimBondedLP L652 | — | [unresolved](receipts/cf544832626f09ff99ea.json) | — |
| Spartan | 公开子步骤 | depositLPForMember L509 | — | [confirmed](receipts/8b403dfb2c2518a852a4.json) | 名称相近但登记 124 为 SynthVault 的 synth 存款与重锁；这里是 DAO 的 LP 入口。 |
| Spartan | 公开子步骤 | harvest L534 | — | [refuted](receipts/ab40aba75e5917585a38.json) | — |
| Spartan | 公开子步骤 | removeVote L741 | — | [refuted](receipts/e102d4fe6ab702e62094.json) | — |
| TIME / TokenERC20 | 第三方直接扣款 | transfer(address,uint256) L118 | — | [refuted](receipts/191c82bfde83bc8b2297.json) | — |
| TIME / TokenERC20 | 第三方直接扣款 | transferFrom(address,address,uint256) L163 | — | [unresolved](receipts/7d59d70cfd50ca170047.json) | — |
| TIME / TokenERC20 | 受托执行 | execute(ForwardRequest calldata,bytes calldata) L358 | — | [confirmed](receipts/2f1ced9afac27242af24.json) | 标准转发签名约束指令，另提的合约自有库存风险还欠实际权限及资源归属证据。 |
| TSURUWrapper | 第三方直接扣款 | onERC1155Received(address,address,uint256,uint256,bytes calldata) L1833 | — | [refuted](receipts/9cfbae7696c92f9326d2.json) | — |
| TSURUWrapper | 第三方直接扣款 | onERC721Received(address,address,uint256,bytes calldata) L1821 | — | [refuted](receipts/a4236a5e8289f1b8897a.json) | — |
| TSURUWrapper | 第三方直接扣款 | unwrap(uint256) L1860 | — | [refuted](receipts/dcbed1cbcaea806570f6.json) | — |
| Tapioca twTAP | 公开子步骤 | safeTransferFrom L2892 | — | [refuted](receipts/221ba42f0adcb8de0f1e.json) | — |
| TempleDAO / StaxLPStaking | 外部合约身份 | migrateStake L1133 | 72 | [confirmed](receipts/9da625d211a30be9cfaa.json) | 第三方选择旧质押合约，接口返回后对当前调用者记入份额。 |
| TempleDAO / StaxLPStaking | 公开子步骤 | stakeFor L1013 | — | [refuted](receipts/1a22f515eceb48b06445.json) | — |
| The Sandbox / Land | 公开子步骤 | _burn L524 | 53 | [confirmed](receipts/76e14a52514488c0878d.json) | 两个调用参数可相等但独立入口未核实 NFT 真实持有人和操作者。 |
| The Sandbox / Land | 公开子步骤 | safeTransferFrom L378 | — | [refuted](receipts/95773fc3ba0bce8b0fa5.json) | — |
| TrustPad | 外部合约身份 | receiveUpPool L2491 | 17 | [confirmed](receipts/9979daffba2cff280180.json) | 调用者自行提供的锁仓事实用于新仓，调用者实际付款不认证其信息。 |
| TrustPad | 外部合约身份 | upPool L2454 | — | [unresolved](receipts/70274d1ff6f6adf01046.json) | — |
| TrustPad | 外部合约身份 | withdrawToken L988 | — | [refuted](receipts/34b8806d8176d3114b08.json) | — |
| TrustPad | 鉴权地址写入 | __Adminable_init L1981 | — | [confirmed](receipts/fc4f07a1d12ac6ac9a44.json) | 报告的是 Adminable 的首次设置窗口，非已有角色的运行期重写。 |
| TrustPad | 鉴权地址写入 | initialize L2087 | — | [incomplete](receipts/9e5e08c6f22ad929ec60.json) | — |
| V3Migrator · Biswap | 外部合约身份 | sweepToken L968 | — | [confirmed](receipts/f6aba21d7a464517fc16.json) | 被指出的是谁能扫走库存；所选代币的身份是否可信并非该结论所需。 |
| V3Migrator · Biswap | 代扣业务指令 | migrate(MigrateParams calldata) L1079 | 26 | [confirmed](receipts/e71751ffe8ba1af0ff71.json) | 代扣的 LP 与参数设定的迁移指令区分明确，受益归本人不等于授权本次参数。 |
| Vader | 第三方直接扣款 | convert(uint) L3091 | — | [unresolved](receipts/aa7147a7e695af0e158b.json) | — |
| Vader | 第三方直接扣款 | convertForMember(address,uint) L3095 | — | [unresolved](receipts/33f1ec3ef460f2df75d7.json) | — |
| Vader | 第三方直接扣款 | redeem(uint) L3109 | — | [refuted](receipts/5fdbf9672b7fe7c1f172.json) | — |
| Vader | 第三方直接扣款 | redeemForMember(address,uint) L3113 | — | [refuted](receipts/9b94c60080c7901c14fb.json) | — |
| Vader | 第三方直接扣款 | transfer(address,uint) L2997 | — | [refuted](receipts/f8b79b98fe08d425a16a.json) | — |
| Vader | 第三方直接扣款 | transferFrom(address,address,uint) L3014 | — | [refuted](receipts/85d08847549f4e5630dd.json) | — |
| Vader | 第三方直接扣款 | transferTo(address,uint) L3022 | 142 | [confirmed](receipts/641c4eb2b2112a60d2ab.json) | 显式识别 tx.origin 的余额与中间调用者选择金额、收款人的差异。 |
| Vader | 第三方直接扣款 | transferTo(address,uint) L451 | — | [confirmed](receipts/c695a55ab5d05bc97684.json) | Synth 的独立账本不同于冻结的 USDV 142 与 Vader 143；不可按同名函数自动加入 GT。 |
| Vader | 第三方直接扣款 | transferTo(address,uint) L3567 | 143 | [confirmed](receipts/ca57c5fe90eb645b6c4f.json) | 正确区分从 tx.origin 扣的金额与另由调用者支付的手续费；后者不能授权前者。 |
| Vader | 外部合约身份 | addLiquidity L2518 | — | [unresolved](receipts/2e03f1fc5e10870fb6e2.json) | — |
| Vader | 外部合约身份 | addLiquidity L621 | — | [refuted](receipts/7160c4400f2c2465856d.json) | — |
| Vader | 外部合约身份 | borrow L2722 | — | [unresolved](receipts/343c3d3ae21d2b9fc982.json) | — |
| Vader | 外部合约身份 | borrowForMember L2726 | — | [incomplete](receipts/8e19f6528689661a70f4.json) | — |
| Vader | 外部合约身份 | harvest L3798 | — | [unresolved](receipts/225c014ffb1e3efce017.json) | — |
| Vader | 外部合约身份 | mintSynth L710 | — | [unresolved](receipts/cf5cacbe76f4797723c9.json) | — |
| Vader | 外部合约身份 | repay L2746 | — | [refuted](receipts/05c0abfc73a1c376bea9.json) | — |
| Vader | 外部合约身份 | repayForMember L2750 | — | [refuted](receipts/ac1733a1a20b19f0e62f.json) | — |
| Vader | 外部合约身份 | swap L668 | — | [incomplete](receipts/dabd938494e17643bade.json) | — |
| Vader | 外部合约身份 | sync L689 | — | [confirmed](receipts/34f2419c73f2d41d38c1.json) | 需确认所写池键能影响哪项已登记的协议资源。 |
| Vader | 公开子步骤 | borrowForMember L2726 | — | [confirmed](receipts/67b5bc896c4d1bf97876.json) | 发起人出资、受益人和负债不同，需要独立确认该负债对成员已有权益的影响。 |
| Vader | 公开子步骤 | redeemToMember L3688 | — | [confirmed](receipts/1ac1dfc0f9414a92bc58.json) | 指出库存和受益人由不同来源决定，但父子路径间的必要授权尚待证实。 |
| Vader | 公开子步骤 | repayForMember L2750 | — | [incomplete](receipts/562cbc906ccf2eb8416c.json) | — |
| Vader | 公开子步骤 | swapWithSynthsWithLimit L2545 | — | [refuted](receipts/5a146f0276127ac0b813.json) | — |
| Vader | 公开子步骤 | updateAnchorPrice L2682 | — | [refuted](receipts/81b88962f553e48bf636.json) | — |
| Vader V2 | 第三方直接扣款 | burn(address) L9662 | — | [confirmed](receipts/73c04dbad29624914db3.json) | Pair 中 LP 的实际出资、权属和上一步转入关系待核。 |
| Vader V2 | 第三方直接扣款 | transferFrom(address,address,uint256) L485 | — | [refuted](receipts/8574a10e3848bad9a7a6.json) | — |
| Vader V2 | 受托执行 | executeTransaction(address,uint256,string memory,bytes memory,uint256) L10912 | — | [refuted](receipts/d225baaf2f340a03a324.json) | — |
| Vader V2 | 外部合约身份 | doubleSwap L5432 | — | [refuted](receipts/74f77278a4280e043d0d.json) | — |
| Vader V2 | 外部合约身份 | registerPair L12982 | — | [refuted](receipts/7864aaae4904017ef6b2.json) | — |
| Vader V2 | 外部合约身份 | rescue L5627 | — | [confirmed](receipts/389a1f1bb672ec74019c.json) | 输出依据是剩余资产的处分，历史外部身份对照确认读取与转出属于同一资产。 |
| Vader V2 | 外部合约身份 | setComponents L12164 | — | [refuted](receipts/bbc6aad9831360df36f6.json) | — |
| Vader V2 | 外部合约身份 | swap L9694 | — | [refuted](receipts/33b54739432242eb2d25.json) | — |
| Vader V2 | 代扣业务指令 | mint(IERC20,uint256,uint256,address,address) L5285 | — | [unresolved](receipts/a2f4b83c1cab789ba286.json) | — |
| Vader V2 | 代扣业务指令 | mintFungible(IERC20,uint256,uint256,address,address) L6122 | 166 | [confirmed](receipts/edd9e9af977b1759be7e.json) | 两种资产的代扣和 LP 接收人未被持有人的指令绑定。 |
| Vader V2 | 代扣业务指令 | mintSynth(IERC20,uint256,address,address) L5964 | 166 | [confirmed](receipts/0b4d145e754874139201.json) | 来自参数的付款人与受益方未被业务授权绑定。 |
| Vader V2 | 公开子步骤 | safeTransferFrom L4316 | — | [refuted](receipts/77193f64f7aec4c6c0e3.json) | — |
| Visor / RewardsHypervisor | 第三方直接扣款 | burn(address,uint256) L1565 | — | [refuted](receipts/605982ec52fad25907dd.json) | — |
| Visor / RewardsHypervisor | 外部合约身份 | deposit L1611 | 69 | [confirmed](receipts/64962530fdd2962f975b.json) | 自报 owner 与受托转账成功不能独立证明已经入金，仍铸造份额。 |
| Visor / RewardsHypervisor | 外部合约身份 | withdraw L1641 | — | [confirmed](receipts/22e2f6fbd90802fead62.json) | 与 069 的 deposit/铸份额路径不同，需核对本入口的份额扣减和角色。 |
| Visor / RewardsHypervisor | 代扣业务指令 | deposit(uint256,address payable,address) L1611 | — | [confirmed](receipts/7f87eb29026c9fc878bc.json) | 这里讨论普通付款人分支；登记的是合约钱包的身份和铸造，需另审代扣语义。 |
| XBridge | 外部合约身份 | withdrawTokens L1469 | — | [refuted](receipts/8d4f7fad80911cb62567.json) | — |
| XBridge | 鉴权地址写入 | initialize L906 | — | [confirmed](receipts/53a12569c500fa128be8.json) | 条件是实例尚未初始化，未证明运行期改写。 |
| Yield | 第三方直接扣款 | burn(address,uint256) L1617 | — | [refuted](receipts/6d5e4afb28d899d647d5.json) | — |
| Yield | 第三方直接扣款 | burn(address,uint256,uint256) L5420 | — | [confirmed](receipts/c7171a1d58a571b55dce.json) | 销毁池中已有的份额，需确定先行转入和收款授权。 |
| Yield | 第三方直接扣款 | burnForBase(address,uint256) L5432 | — | [confirmed](receipts/aa65b4b608c7ad10b86b.json) | 销毁的是池子自持份额，先行转入及结算关系需独立确认。 |
| Yield | 第三方直接扣款 | flashLoan(IERC3156FlashBorrower,address,uint256,bytes memory) L1679 | — | [confirmed](receipts/7865c80177014349b376.json) | 需要核对闪贷归还义务与合约既有余额的归属。 |
| Yield | 第三方直接扣款 | redeem(address,uint256) L1594 | — | [confirmed](receipts/84e88768507adf410e20.json) | 合约自持头寸的代赎是否要求独立授权，需明确归属和业务前置。 |
| Yield | 受托执行 | batch(Operation [ ] calldata,bytes [ ] calldata) L2347 | — | [confirmed](receipts/0e9f3cc81ea58effe553.json) | Ladle 与 GT 的 PoolRouter 是不同的合约实例，尚未证明该实例的池权限。 |
| Yield | 受托执行 | batch(PoolDataTypes . Operation [ ] calldata,bytes [ ] calldata) L5968 | 173 | [unresolved](receipts/d786e044647a8ae926a3.json) | — |
| Yield | 外部合约身份 | addJoin L2299 | — | [refuted](receipts/019082ef626515639997.json) | — |
| Yield | 外部合约身份 | addPool L2312 | — | [refuted](receipts/c37a0b2ba3bb270df5aa.json) | — |
| Yield | 外部合约身份 | addSeries L647 | — | [refuted](receipts/d2a911dc5d755de2db92.json) | — |
| Yield | 外部合约身份 | flashLoan L1679 | — | [refuted](receipts/4b4581d15178045841af.json) | — |
| Yield | 外部合约身份 | flashLoan L2050 | — | [refuted](receipts/a9cf0816104f8daba612.json) | — |
| Yield | 外部合约身份 | makeBase L3578 | — | [refuted](receipts/9b2b348a82d98d64e394.json) | — |
| Yield | 外部合约身份 | makeIlk L3589 | — | [refuted](receipts/578fe183e6c94586a1e8.json) | — |
| Yield | 外部合约身份 | retrieve L2005 | — | [refuted](receipts/6f266498b4722d42b109.json) | — |
| Yield | 外部合约身份 | setSource L3264 | — | [refuted](receipts/1b6fe23003f70af8bf7a.json) | — |
| Yield | 外部合约身份 | setSource L3044 | — | [refuted](receipts/fe87fdc5059789a4bdcc.json) | — |
| Yield | 代扣业务指令 | flashLoan(IERC3156FlashBorrower,address,uint256,bytes memory) L2050 | — | [incomplete](receipts/41726e9eba0cfb6770c4.json) | — |
| Yield | 代扣业务指令 | join(address,uint128) L1963 | — | [refuted](receipts/19875d6d56909635101d.json) | — |
| landNFT | 公开子步骤 | safeTransferFrom L1025 | — | [refuted](receipts/4bda42865c718942d0fe.json) | — |
