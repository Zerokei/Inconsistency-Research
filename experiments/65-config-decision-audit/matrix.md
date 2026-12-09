# 业务配置决定权：逐案源码与合法近邻

每项链接均指向登记的 buggy Solidity。数字为相应文件的行号。合法性仅对所列局部写入及其前提成立。

## Basin · H-01（直接）

登记投影：basin-h1/H-01。

**调用者能决定什么。** 公开升级入口让调用者选择新的 implementation。选择限于 Aquifer 已登记且 UUID 匹配的实现，并要求当前代理上下文有效。 [WellUpgradeable.sol L5000](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L5000) · [WellUpgradeable.sol L4972](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L4972) · [WellUpgradeable.sol L3502](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L3502) · [WellUpgradeable.sol L4995](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L4995)

**谁应决定。** UUPS 基类对这个特定钩子明确要求未获升级授权的 msg.sender 应回滚；Well.init 还初始化了 owner。源码直接支持“获授权的升级者”，owner 是有据的候选，不能唯一推出某个治理地址。可达性取决于有效代理和可选实现。 [WellUpgradeable.sol L3715](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L3715) · [WellUpgradeable.sol L4940](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L4940)

**合法近邻。** 同一继承体系的 transferOwnership 也允许选择一个全新的地址，但先以 onlyOwner 验证当前权利人；候选值由人选不等于越权。 [WellUpgradeable.sol L2719](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L2719) · [WellUpgradeable.sol L2753](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L2753)

## Behodler · M-13（待政策）

登记投影：behodler-m13/M-13。

**调用者能决定什么。** 在提案未成为当前投票提案时，任何人可重写共享 params 的用户、资产、数量、执行合约与目标；通过投票后执行读取这些字段。 [BurnFlashStakeDeposit.sol L379](../../datasets/test_cases/behodler-m13/buggy/BurnFlashStakeDeposit.sol#L379) · [BurnFlashStakeDeposit.sol L459](../../datasets/test_cases/behodler-m13/buggy/BurnFlashStakeDeposit.sol#L459) · [BurnFlashStakeDeposit.sol L473](../../datasets/test_cases/behodler-m13/buggy/BurnFlashStakeDeposit.sol#L473)

**谁应决定。** Factory 将 lodgeProposal 的实际提交者交给 DAO，白名单限制提案合约，notCurrent 锁定投票期参数。它们支持保护提交内容的意图，但没有把投票前的草稿或版本绑定给某个提案发起人。若允许多人编辑，缺口可能是提交时没有承诺参数版本，而非 setter 只应由 DAO 调用。 [BurnFlashStakeDeposit.sol L420](../../datasets/test_cases/behodler-m13/buggy/BurnFlashStakeDeposit.sol#L420) · [BurnFlashStakeDeposit.sol L427](../../datasets/test_cases/behodler-m13/buggy/BurnFlashStakeDeposit.sol#L427) · [BurnFlashStakeDeposit.sol L386](../../datasets/test_cases/behodler-m13/buggy/BurnFlashStakeDeposit.sol#L386)

**合法近邻。** 公开 lodgeProposal 允许用户选白名单提案并以本人身份发起投票，这是明确的用户入口；同项目 changeSoulUpdateProposal 对管理地址的改写另有 onlyOwner。两种职权不能互推。 [BurnFlashStakeDeposit.sol L425](../../datasets/test_cases/behodler-m13/buggy/BurnFlashStakeDeposit.sol#L425) · [BurnFlashStakeDeposit.sol L416](../../datasets/test_cases/behodler-m13/buggy/BurnFlashStakeDeposit.sol#L416)

## Curves · H-04（待政策）

登记投影：curves-h4/H-04。

**调用者能决定什么。** setCurves 可用参数替换 FeeSplitter 面向所有持有人的持仓和供应量查询源，影响后续费用计算。 [FeeSplitter.sol L1307](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1307) · [FeeSplitter.sol L1311](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1311) · [FeeSplitter.sol L1345](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1345)

**谁应决定。** 相邻 Curves 合约在构造时接线，反向连接 setFeeRedistributor 标了 onlyOwner；FeeSplitter 自身也有 owner/manager 角色。这提示协议维护者应选源，但反向设置的是另一个字段，且 Security 的两个 modifier 只做比较、不拒绝。无法据此确认谁对本方向接线具有排他决定权。 [FeeSplitter.sol L19](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L19) · [FeeSplitter.sol L1490](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1490) · [FeeSplitter.sol L9](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L9) · [FeeSplitter.sol L14](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L14)

**合法近邻。** 同项目 setNameAndSymbol 也可传入名字和符号；onlyTokenSubject 会实际回滚非该 subject 的调用，状态键绑定 subject。这里用户拥有自己对象的选择权。 [FeeSplitter.sol L1485](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1485) · [FeeSplitter.sol L1810](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1810)

## AISPACE · V-1（旁证）

登记投影：dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/V-1。

**调用者能决定什么。** setSwapPairs 允许调用者选择地址并将 Pairs[address] 置真，不能用该入口清除。这个键决定该地址参与转账时的税费及记账分支。 [MainContractFlattened.sol L943](../../datasets/test_cases/dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/buggy/MainContractFlattened.sol#L943) · [MainContractFlattened.sol L967](../../datasets/test_cases/dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/buggy/MainContractFlattened.sol#L967) · [MainContractFlattened.sol L997](../../datasets/test_cases/dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/buggy/MainContractFlattened.sol#L997)

**谁应决定。** 目标函数签名旁保留被注释的 onlyOwner，同一合约的 setMarketAddress 对市场配置实际执行 onlyOwner。两处共同支持由项目 owner 标记交易对；注释自身不构成校验或不可争议的规范。 [MainContractFlattened.sol L928](../../datasets/test_cases/dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/buggy/MainContractFlattened.sol#L928) · [MainContractFlattened.sol L943](../../datasets/test_cases/dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/buggy/MainContractFlattened.sol#L943) · [MainContractFlattened.sol L994](../../datasets/test_cases/dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/buggy/MainContractFlattened.sol#L994)

**合法近邻。** setMarketAddress 也写入调用者指定的地址，但调用者须是 owner；普通 transferFrom 可更新多个非 caller 的账户，先消耗相应 allowance。 [MainContractFlattened.sol L994](../../datasets/test_cases/dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/buggy/MainContractFlattened.sol#L994) · [MainContractFlattened.sol L1006](../../datasets/test_cases/dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/buggy/MainContractFlattened.sol#L1006)

## AurumNodePool · V-1（旁证）

登记投影：dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/V-1。

**调用者能决定什么。** changeNodePrice 和 changeRewardPerNode 分别覆盖全局节点价格和奖励速率，后续创建成本、按时间累计的奖励均使用它们。 [MainContractFlattened.sol L573](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/buggy/MainContractFlattened.sol#L573) · [MainContractFlattened.sol L577](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/buggy/MainContractFlattened.sol#L577) · [MainContractFlattened.sol L447](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/buggy/MainContractFlattened.sol#L447) · [MainContractFlattened.sol L504](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/buggy/MainContractFlattened.sol#L504)

**谁应决定。** 构造器设置这两个值；同一节点经济模型的 teamFee、maxNodes 后续变更要求 owner。该组合支持部署方首次配置、owner 维护的解释，两个目标 setter 的独占角色仍是类比推断。 [MainContractFlattened.sol L439](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/buggy/MainContractFlattened.sol#L439) · [MainContractFlattened.sol L593](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/buggy/MainContractFlattened.sol#L593) · [MainContractFlattened.sol L597](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/buggy/MainContractFlattened.sol#L597)

**合法近邻。** createNode 允许用户选 count 并推动共享 totalNodesCreated 增长，但有上限、支付、按已创建的节点逐个加一。调用者不能顺带指定节点单价或计数器终值。 [MainContractFlattened.sol L447](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/buggy/MainContractFlattened.sol#L447) · [MainContractFlattened.sol L458](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/buggy/MainContractFlattened.sol#L458)

## GFA / Reward · AC-CONFIG-REWARD-01（旁证）

登记投影：dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/AC-CONFIG-REWARD-01。

**调用者能决定什么。** Reward.init 可重复设置本模块的释放比例、价格为零时用的精度和本地 _mainPair。登记 GT 的主要效果由前两项解释；主代币自己的报价交易对存储在另一实例。 [MainContractFlattened.sol L117](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L117) · [MainContractFlattened.sol L151](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L151) · [MainContractFlattened.sol L160](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L160)

**谁应决定。** 主代币构造函数 new Reward 并在同一交易以自己的参数 init。主代币的 mineDaliyRatio 由 onlyOwner 的 setRates 维护；它没有同时更新 Reward 的同名字段。源码支持初值来自主代币配置流程，且无独立证据授权普通地址重配该子模块；后续应不可变还是可由主代币更新，仍有多种实现。 [BEP20Token.sol L526](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L526) · [BEP20Token.sol L629](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L629) · [BEP20Token.sol L112](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L112)

**合法近邻。** 同一个公开 init 在上层构造期间由刚创建它的主代币调用，是直接可见的合法初始化。风险落在构造完成后的独立重复写入。 [BEP20Token.sol L522](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L522) · [BEP20Token.sol L527](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L527)

## SimplePriceOracle · Rikkei · V-1（待政策）

登记投影：dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/V-1。

**调用者能决定什么。** setOracleData 接受资产键与 oracle 地址，替换该资产之后的报价接口；getUnderlyingPrice 直接依赖它返回的精度和价格。 [MainContractFlattened.sol L2864](../../datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/buggy/MainContractFlattened.sol#L2864) · [MainContractFlattened.sol L2872](../../datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/buggy/MainContractFlattened.sol#L2872)

**谁应决定。** 可证明这是所有该资产用户共享的价格源。SimplePriceOracle 构造器为空，本合约未标明某个 feed registry、治理地址或预定来源。其他市场合约的 admin 只证明市场初始化权，不能直接认定它也是预言机管理员。需要市场关于选源的政策。 [MainContractFlattened.sol L2859](../../datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/buggy/MainContractFlattened.sol#L2859) · [MainContractFlattened.sol L2866](../../datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/buggy/MainContractFlattened.sol#L2866) · [MainContractFlattened.sol L1222](../../datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/buggy/MainContractFlattened.sol#L1222)

**合法近邻。** 同文件市场的公开 accrueInterest 也改写全局 borrowIndex 和区块检查点；在利率模型和余额可信的条件下，数值由账本和区块演算，调用者只推动结算。 [MainContractFlattened.sol L1575](../../datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/buggy/MainContractFlattened.sol#L1575) · [MainContractFlattened.sol L1591](../../datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/buggy/MainContractFlattened.sol#L1591) · [MainContractFlattened.sol L1643](../../datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/buggy/MainContractFlattened.sol#L1643)

## HPAY · MintableAutoCompundRelockBonus · V-1（旁证）

登记投影：dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/V-1。

**调用者能决定什么。** setToken 把 stakingToken 和 rewardsToken 同时改成一个输入地址，账本仍按账户记录；既有仓位所对应的付款资产可由此改变。 [MainContractFlattened.sol L3525](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L3525) · [MainContractFlattened.sol L3192](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L3192) · [MainContractFlattened.sol L2863](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L2863) · [MainContractFlattened.sol L3437](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L3437)

**谁应决定。** 资产对来自初始化的 configuration，同一配置域的起始时间、费用相关地址等要求 DEFAULT_ADMIN_ROLE；现有余额没有迁移或按 token 分账。源码支持由受权配置流程建立资产基准，且不应由普通第三方重新指定。无法仅凭这些代码认定即使管理员也能在有未清仓位时无条件切换。 [MainContractFlattened.sol L2779](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L2779) · [MainContractFlattened.sol L2972](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L2972) · [MainContractFlattened.sol L3372](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L3372) · [MainContractFlattened.sol L3509](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L3509)

**合法近邻。** setStartTime 允许管理员选择任意启用时间；stake 对共享总额及本人仓位的更新依当前资产和仓位流程。前者有管理依据，后者不授予选择全池计价资产的权利。 [MainContractFlattened.sol L3509](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L3509) · [MainContractFlattened.sol L3192](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L3192)

## DODO VendingMachine · V-1（仅生命周期）

登记投影：dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/V-1。

**调用者能决定什么。** init 可在池运行后重复替换 base/quote、费率等参数；借还流程可以先按一种资产转出，再按当前配置取余额验证。参数取值限制没有固定同一笔结算的资产身份。 [MainContractFlattened.sol L1418](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/buggy/MainContractFlattened.sol#L1418) · [MainContractFlattened.sol L1428](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/buggy/MainContractFlattened.sol#L1428) · [MainContractFlattened.sol L1225](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/buggy/MainContractFlattened.sol#L1225) · [MainContractFlattened.sol L1232](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/buggy/MainContractFlattened.sol#L1232)

**谁应决定。** 针对这笔已发生的借贷，放款时的资产必须约束其偿还验证，结算中的普通调用者不应重选衡量单位。这支持一个具体的时机/对象不变量。登记 DVM 没给出含授权绑定的建池调用链，不能据此指名管理员、工厂或推定允许某角色事后重配。 [MainContractFlattened.sol L1415](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/buggy/MainContractFlattened.sol#L1415) · [MainContractFlattened.sol L1232](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/buggy/MainContractFlattened.sol#L1232) · [MainContractFlattened.sol L1245](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/buggy/MainContractFlattened.sol#L1245)

**合法近邻。** 同池 sync 也公开写两项共享储备。固定资产配置与真实余额时，它只能将储备同步为实际余额；入口没有自选新 token 或新储备值的参数。 [MainContractFlattened.sol L955](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/buggy/MainContractFlattened.sol#L955) · [MainContractFlattened.sol L969](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/buggy/MainContractFlattened.sol#L969)

## EtherCartel · V-1（待政策）

登记投影：dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/V-1。

**调用者能决定什么。** DrugDealer 只允许把 ceoAddress 写成 msg.sender，但可重复调用。它使调用者成为全协议后续开发费用收款人，并非可以直接指定任意第三方地址。 [MainContractFlattened.sol L22](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L22) · [MainContractFlattened.sol L46](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L46) · [MainContractFlattened.sol L50](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L50) · [MainContractFlattened.sol L57](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L57) · [MainContractFlattened.sol L74](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L74)

**谁应决定。** devFee 函数及两处付款能说明钱被当作开发费，提示受益人应由项目指定。源码缺少开发者身份的独立绑定或交接路径，无法识别有权指定收款人的具体主体。 [MainContractFlattened.sol L16](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L16) · [MainContractFlattened.sol L22](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L22) · [MainContractFlattened.sol L74](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L74)

**合法近邻。** 同合约用户也可选自己的 ref 并写 referrals[msg.sender]，写入归属个人且受已有记录约束。两者都出现 msg.sender，区别是一个决定全协议的收款配置，另一个决定本人的引荐关系。 [MainContractFlattened.sol L25](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L25) · [MainContractFlattened.sol L27](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L27)

## Vader · AC-INIT-POOLS-01（待部署政策）

登记投影：vader-h14/AC-INIT-POOLS-01、vader-m1/AC-INIT-POOLS-01、vader-m11/AC-INIT-POOLS-01。

**调用者能决定什么。** Pools 首次 init 可绑定 VADER、USDV、ROUTER、FACTORY。已设后同一入口不能覆盖；部分依赖随后选择计算模块和合成资产工厂。 [Pools.sol L607](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L607) · [Pools.sol L610](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L610) · [Pools.sol L704](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L704) · [Pools.sol L812](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L812)

**谁应决定。** 实例内只有 inited，未记录独立配置者。若这是协议采用的实例，并预定由指定部署流程接线，首次调用者才可能越权。需要部署方、预期依赖和非原子窗口，无法从“只能一次”推出上述事实。 [Pools.sol L607](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L607) · [Pools.sol L611](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L611)

**合法近邻。** 比较同一 init 的两个上下文：可信部署流程若原子创建并初始化则这次写入合法且不能插队，这是条件对照、未证实实际部署。源码内可见的对照是协议认可的 DAO 有权在 Vader.changeUTILS 选系统计算模块。 [Pools.sol L610](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L610) · [Pools.sol L3494](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3494) · [Pools.sol L3639](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3639)

## Vader · AC-INIT-UTILS-01（待部署政策）

登记投影：vader-h14/AC-INIT-UTILS-01、vader-m1/AC-INIT-UTILS-01、vader-m11/AC-INIT-UTILS-01。

**调用者能决定什么。** Utils 实例首次写入五个依赖地址；这些地址决定 isBase、assetChecks、池来源和价格计算。不能由此改变不读这些地址的纯函数。 [Pools.sol L3174](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3174) · [Pools.sol L3176](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3176) · [Pools.sol L3187](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3187) · [Pools.sol L3191](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3191) · [Pools.sol L3203](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3203) · [Pools.sol L3216](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3216)

**谁应决定。** 可确认这个实例的接线由首个成功者决定；要说明他无权，需要确认谁应建立它、协议实际选择哪个实例、是否在选用前已原子初始化。初始化自建、从未获选的计算合约仍是合法解释。 [Pools.sol L3174](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3174) · [Pools.sol L3177](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3177) · [Pools.sol L3639](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3639)

**合法近邻。** Vader.changeUTILS 允许 DAO 选择协议使用的计算实例。一个用户为自己的 Utils 实例选择依赖，并不能凭此使协议采用它；这里后半项是条件近邻。 [Pools.sol L3494](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3494) · [Pools.sol L3639](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3639) · [Pools.sol L3661](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3661)

## Vader · AC-INIT-VADER-01（直接）

登记投影：vader-h14/AC-INIT-VADER-01、vader-m1/AC-INIT-VADER-01、vader-m11/AC-INIT-VADER-01。

**调用者能决定什么。** Vader 首次 init 写 VETHER、USDV、UTILS，把 rewardAddress 设为所传 USDV。后续兑换、激励收款与费用计算分别读取相关字段。 [Pools.sol L3525](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3525) · [Pools.sol L3577](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3577) · [Pools.sol L3655](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3655) · [Pools.sol L3679](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3679)

**谁应决定。** 构造器已设 DAO；onlyDAO 比较 msg.sender，运行期的 setRewardAddress 和 changeUTILS 确实写入 init 所写的同一 rewardAddress 和 UTILS。足以支持至少这两个关键选择有治理依据。源码未要求初始化者必与 DAO 同址，受托部署者也可合法；成立依赖正式实例的未初始化窗口。 [Pools.sol L3521](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3521) · [Pools.sol L3494](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3494) · [Pools.sol L3635](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3635) · [Pools.sol L3639](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3639)

**合法近邻。** DAO 经这两个 setter 选择新值就是同对象合法写入。这也是冻结 R1 数据中遗漏的强对照。结论只需这两个字段，不将其他初值一律标为治理专属。 [Pools.sol L3635](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3635) · [Pools.sol L3639](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3639)

## Vader · M-11（待政策）

登记投影：vader-m11/M-11。

**调用者能决定什么。** 列表有空间时可选择已通过 isAnchor 的 token 并追加席位，同一来源可重复。入列的价格由池数据计算；可影响的是来源选择与重复权重，不能直接填写价格。 [Pools.sol L2657](../../datasets/test_cases/vader-m11/buggy/Pools.sol#L2657) · [Pools.sol L2682](../../datasets/test_cases/vader-m11/buggy/Pools.sol#L2682) · [Pools.sol L2697](../../datasets/test_cases/vader-m11/buggy/Pools.sol#L2697)

**谁应决定。** onlyDAO 的 setAnchorParams 控制上限和价格边界；listAnchor、replaceAnchor 各有业务条件，后者也向公众开放。治理设置规则不等于治理独占每次入列。要把它计为角色越权，需证实选源应由治理或其他指定主体完成；公开登记但每个来源只能占一席，是同样合理的解释。 [Pools.sol L2480](../../datasets/test_cases/vader-m11/buggy/Pools.sol#L2480) · [Pools.sol L2510](../../datasets/test_cases/vader-m11/buggy/Pools.sol#L2510) · [Pools.sol L2666](../../datasets/test_cases/vader-m11/buggy/Pools.sol#L2666)

**合法近邻。** updateAnchorPrice 明注任何人可调用；仅匹配已有 anchor 并根据协议计算刷新价格，不新增席位。公开刷新与公开决定样本权重应分开评估。 [Pools.sol L2681](../../datasets/test_cases/vader-m11/buggy/Pools.sol#L2681) · [Pools.sol L2683](../../datasets/test_cases/vader-m11/buggy/Pools.sol#L2683)
