# 全库重找第③层的授权参照

registry 236 的 117 个纳入案例有 186 条 finding，去重为 166 个 GT 机制。按实验 151 的第③层定义给已知 A 重找 B，**16 个机制**有达标参照，其中 12 个已有其他家族的命中，**4 个在未覆盖集合**，比上轮多 1 个。初审曾把 TraitForge 的下游授权归给 B，多计一项。[冻结初审清单](manifest.json) · [范围更正](scope-correction.json) · [上次分层](../151-pair-evidence-levels/REPORT.md)

| 达到③或④的机制 | 上次给定的 22 个参照 | 本次全库重查 | 多找到 |
|---|---:|---:|---:|
| 其他 Detector 已覆盖 | 9 | 12 / 105 | 3 |
| 其他 Detector 未覆盖 | 3 | 4 / 61 | 1 |
| 合计 | 12 | 16 / 166 | 4 |

上轮三项为 #89 INIT（更新／取消同一订单）、#97 Maia（同一策略资产的借出／归还）、#171 yAxis（同一 vault 的策略增删／重排）。上轮已覆盖组的九项为 #38、#48、#54、#61、#73、#101、#111、#112、#140。本次保留这十二项的原裁决；新增项仅判定达到③，未重评④的数量。

对更正后的 16 项另作静态配对复核。12 项在入口函数体可见共同的状态写入或记录更新，展开同合约内部函数后为 14 项。该数量来自给定函数对的源码分析。[逐对静态证据](pairing-signals.md)

## 余集中新找到第③层参照的 GT

| GT | 有问题的 A | 独立参照 B | 能沿用的检查与边界 |
|---|---|---|---|
| #7 Centrifuge M-04 | `LiquidityPool.deposit / mint` | `LiquidityPool.withdraw / redeem` | 四个入口均消费某持有人已结算的 epoch 权益。入金侧由 `receiver` 消费并领取自己名下的份额；出金侧由 `owner` 消费权益，资产还可付给另一个 `receiver`。B 的 `withApproval(owner)` 实际执行 `msg.sender == owner`。按“被扣减权益的持有人”对齐，在 A 上对应 `withApproval(receiver)`。公开 `collectDeposit` 发起远端结算请求，和消费本地已结算额度可以区分。源码支持复用谓词，入金侧是否独占领取时机是阶段政策。它在实验 144 的条件组，先前没有进入 22 项。[入金结算](../../datasets/test_cases/centrifuge-m4/buggy/centrifuge-LiquidityPool.sol#L141) · [出金结算](../../datasets/test_cases/centrifuge-m4/buggy/centrifuge-LiquidityPool.sol#L176) · [谓词实现](../../datasets/test_cases/centrifuge-m4/buggy/centrifuge-LiquidityPool.sol#L97) |

四项为 #7 Centrifuge、#89 INIT、#97 Maia、#171 yAxis，占历史未覆盖集合的 **4/61（6.6%）**。本次只复核参照，实际检测效果待测。

**TraitForge M-17 回归第②层。** 对应的业务对是 `NukeFund.nuke` 与 `EntityTrading.listNFTForSale`。A 与 B 都检查本业务合约是否得到批准。B 另要求发起人等于真实 owner，A 则允许获批代办。把 B 的批准表达式移到 A 不会改变结果，照搬 owner 限制又会关闭合法代办。初审沿 B 的转账调用读取 `ERC721.transferFrom` 的授权，此时 NFT 认证的主体已经变成 EntityTrading。该检查超出原业务函数对的边界。[A 的批准检查](../../datasets/test_cases/traitforge-m17/buggy/NukeFund.sol#L4032) · [B 的 owner 前提和批准检查](../../datasets/test_cases/traitforge-m17/buggy/NukeFund.sol#L3467) · [范围更正](scope-correction.json)

## 已被其他 Detector 命中的三个新增参照

| GT | A 与 B | 裁决 |
|---|---|---|
| #2 Backd | `executeInflationRateUpdate` / `Minter.mint` | 两者结算同一发行时间线。B 先检查治理是否已经启动发行，`lastEvent == 0` 时返回；A 可沿用该门槛并保留运行期公开更新。该 GT 已被初始化家族报对。[治理启动](../../datasets/test_cases/backd-h1/buggy/Minter.sol#L2106) · [B 的检查](../../datasets/test_cases/backd-h1/buggy/Minter.sol#L2135) |
| #22 RewardVault | `initialize` / `setDistributor、setExpireDuration` | 维护入口以 `onlyAdmin` 保护相同字段。代理构造路径在委托初始化前设置当前 admin，现任 admin 检查在 A 有明确受检主体。复核同时参考了冻结的代理与存储布局依据。[初始化](../../datasets/test_cases/dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/buggy/RewardVault.sol#L54) · [维护入口](../../datasets/test_cases/dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/buggy/RewardVault.sol#L149) |
| #53 The Sandbox LAND | `_burn` / `transferFrom → _checkTransfer` | 转移与销毁改变同一 NFT 所有权。B 从账本解析 owner，核对 from，并验证发起者的操作资格；这些权限可用于 A。转账专用的目标地址检查不属于该权限。直接包裹 A 的 `burnFrom` 不充当 B。[A](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/buggy/MainContractFlattened.sol#L524) · [B 的谓词](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/buggy/MainContractFlattened.sol#L306) |

## 接近门槛的余集

- **#93 Lens M-04。** 两路都能解除现有关注关系，Hub 的 `unfollow` 显式使用 `whenNotPaused`，NFT 的共同子步骤还区分是否确有关注关系。登记源码给出 Hub 的状态接口，缺少该 modifier 本体。其他发布入口执行的暂停条件不能证明本谓词的精确语义，尤其涉及 `PublishingPaused`。保留待证。[Hub 入口](../../datasets/test_cases/lens-m4/buggy/LensHub.cdef6ebc.sol#L368) · [NFT 子步骤](../../datasets/test_cases/lens-m4/buggy/FollowNFT.sol#L4332)
- **#114 Olas H-02。** 两路都走同一消息处理逻辑。B 经 `AMB.messageSender()` 读取远端业务身份，而 A 是 token bridge 回调。现有证据不能证明在后一种调用上下文中，这个查询仍指同一远端业务主体。[两个入口](../../datasets/test_cases/olas-h2/buggy/GnosisTargetDispenserL2.sol#L658)
- **#127 Tapioca H-19。** 确有另一个入口按链 ID 限制发行，但 B 读取可修改的 `governanceChainIdentifier`，A 对应另一合约不可变的 `HOST_CHAIN_ID`。同类配置还不足以建立同一授权对象。[B](../../datasets/test_cases/tapioca-h19/buggy/TwTAP.sol#L5678) · [A 的配置](../../datasets/test_cases/tapioca-h19/buggy/TwTAP.sol#L6087)
- **#105 Maple。** 借款人与贷款额度都能对齐，照搬提款侧借款人检查会禁止协议已有的第三方代偿。恢复合法分支需要另外判断实际资金来源。[逐项依据](remaining.json)

## 取样、检索和验证

沿用实验 151 的历史覆盖基线。registry 235 的 185 条 finding 已映射为 165 个机制，104 个有确认命中。registry 236 的案例集合、登记生产源码与范围相同，只增加 Vader 的输出资产 finding。实验 142 的冻结报警已按其被判为 Other_TP，遂得 105 个已覆盖、61 个未覆盖。该新增 finding 涉及池与兑付资产的绑定，本轮未找到适用的授权谓词。这里的覆盖基线是两次研究之间可比的历史并集。[历史覆盖表](../../misc/planning/detector-gt-coverage-r235.json) · [Vader 重评](../142-receiver-taint-output-budget/finding-rescore-r236.json)

这次已知 A 和 GT 范围，允许换 B。对 166 个机制逐项关联冻结证据，在登记源码中按函数名、源码位置和共享实现标识补查参照。自动导航给每个 A 定位最多列 8 个近邻，可用其他生产代码手工补查。三名 GPT-6.2 Sol 分片复核中，首批 44 项完成独立裁决，另两批由主审结合冻结审阅和新检索收尾。当前结论由两份初审逐项记录叠加范围更正得到。未找到参照的项仍可能有其他 B。[首批初审](early.json) · [其余 122 项初审](remaining.json) · [更正裁决](scope-correction.json) · [源码导航记录](lookups.json)

给定 Centrifuge 的 A 后，按实现标识相似度，`withdraw` 在 `deposit` 和 `mint` 的近邻中均为第 8。这是已知入口的审阅导航结果。每合约 1–2 对下的召回率、Precision 和误报数量均未测量。

在仓库根目录运行 `uv run --offline python -B experiments/153-pair-level3-census/verify.py --recheck-lookups`，可只读核验两版清单、全部源码哈希、186 条 finding 到 166 个机制的映射、裁决锚点、索引重算及覆盖统计。检查不验证人工对权限语义的判断。
