# F1 v2 逐案证据

采用 registry 203 及[当前 F1 定义与总表](gt-detection-paths.md#f1-definition)。当前 55 个候选中，36 个有直接依据、19 个条件待核。每条给出受保护写入、两条业务路径、共同授权及证据边界。首设单列的清单与原六项代入见[审计类记录](gt-detection-paths.md#first-configuration)。候选外的逐案理由列在[总表](gt-detection-paths.md#unclassified)。

## 有直接依据

<a id="gt-012"></a>

### 012　LeetSwapV2Pair · `dc-base-0x94dac4a3ce998143aa119c05460731da80ad90cf-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 pair 持有的同一 token 余额向费用合约转出 amount。 |
| A · 参照业务路径 | swap 按成交额计算费用，经 _update0/_update1 调用费用划转。 |
| B · 对照业务路径 | _transferFeesSupportingTaxTokens 可以独立接受 token 和 amount。 |
| q · 共同授权及适用范围 | 划转的资产和金额由发生的成交及费用规则确定。 |
| C · 可比较的执行 | 池内有相应资产，观察成交收费与独立费用划转。 |
| 复核依据与条件 | 正常swap按成交与费率确定amount。公开子步骤由请求者任意提供token/amount，绕过相同费用计量依据，解释GT的非成交费用划走。 |

[登记](../../datasets/test_cases/dc-base-0x94dac4a3ce998143aa119c05460731da80ad90cf-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L571](../../datasets/test_cases/dc-base-0x94dac4a3ce998143aa119c05460731da80ad90cf-01-report/buggy/MainContractFlattened.sol#L571) · [MainContractFlattened L587](../../datasets/test_cases/dc-base-0x94dac4a3ce998143aa119c05460731da80ad90cf-01-report/buggy/MainContractFlattened.sol#L587)

<a id="gt-013"></a>

### 013　GYM Network · `dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 GymSinglePool 的 userInfo[beneficiary].totalDepositTokens 与对应 deposits 记录增加。 |
| A · 参照业务路径 | GymVaultsBank.claimAndDepositSinglePool 配套完成资金转入及受益人记账。 |
| B · 对照业务路径 | GymSinglePool.depositFromOtherContract 直接进入 _autoDeposit 为指定 beneficiary 记账。 |
| q · 共同授权及适用范围 | 记入的本金来自该受益仓位可归属的真实投入。 |
| C · 可比较的执行 | 同一 SinglePool 已开启，两端均能更新该受益人记录。 |
| 复核依据与条件 | 正常Bank先将该受益人的实际可领取资产转入SinglePool，再记账。公开独立入口缺少资金转入与记录的绑定，可虚增同键本金。 |

[登记](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/description/assets/evaluation-reference.json) · [GymVaultsBank L686](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/GymVaultsBank.sol#L686) · [MainContractFlattened L1786](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/MainContractFlattened.sol#L1786) · [MainContractFlattened L1884](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/MainContractFlattened.sol#L1884)

<a id="gt-016"></a>

### 016　ShadowFi · `dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 ShadowFi 实例 _balances[account] 扣减。 |
| A · 参照业务路径 | transferFrom 扣减第三方余额时执行 allowance 约束。 |
| B · 对照业务路径 | burn(account,amount) 走内部 _transferFrom 扣减该账户，不经外层代扣核验。 |
| q · 共同授权及适用范围 | 扣减既有余额须由持有人发起或获得其对此扣减的授权。 |
| C · 可比较的执行 | 持有人有余额，转账时段等业务条件成立。销毁路径的外部请求者不是该账户。 |
| 复核依据与条件 | 标准代扣对第三方请求检查allowance，burn可自选第三方account而省略等价授权。共同的余额扣减就是GT敏感变更，不依赖接收者相同。 |

[登记](../../datasets/test_cases/dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L664](../../datasets/test_cases/dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report/buggy/MainContractFlattened.sol#L664) · [MainContractFlattened L672](../../datasets/test_cases/dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report/buggy/MainContractFlattened.sol#L672) · [MainContractFlattened L961](../../datasets/test_cases/dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report/buggy/MainContractFlattened.sol#L961)

<a id="gt-023"></a>

### 023　MinterProxyV2 · Chainge Finance · `dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 ERC20 的持有人 U 余额因代理代扣而减少。 |
| A · 参照业务路径 | swap 的正常收款固定从 _msgSender() 扣取 |
| B · 对照业务路径 | 同一代理对外发出由请求者选择的指令，可落到相同代币而指定另一付款人 |
| q · 共同授权及适用范围 | 需同代币、相同 U 的有效额度、外部调用及输出条件均能满足。项目假定代理额度只供 U 自己的交易使用。这里比较已登记的扣款效果，不泛化到所有外部调用。 |
| 复核依据与条件 | 外部效果具体限定同一真实ERC20的U余额扣减/代理额度使用。A由U发起，B由另一人指定U，目标不是泛化任意call。正常余额、额度、receiveToken输出增量及minAmount须满足，629-638没有交易签名门槛。 |

[登记](../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L686](../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/buggy/MainContractFlattened.sol#L686) · [MainContractFlattened L715](../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/buggy/MainContractFlattened.sol#L715) · [MainContractFlattened L726](../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/buggy/MainContractFlattened.sol#L726)

<a id="gt-028"></a>

### 028　NOVO · `dc-bsc-0xa0787daad6062349f63b7c228cbfd5d8a3db08f1-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 NOVO 实例的持有人可动余额因转出减少。 |
| A · 参照业务路径 | transfer 从请求者本人扣款 |
| B · 对照业务路径 | transferFrom 对指定 U 做相同转出，保留余额与锁仓检查，未执行 allowance 检查 |
| q · 共同授权及适用范围 | 应由 U 发起或持有 U 的代扣授权。固定同一 U、token 和可转数量。 |
| 复核依据与条件 | 两个独立ERC20入口能对同一token/U执行相同转账扣款。A固定from=请求者，B可指定U且allowance检查被注释。保留锁仓、黑名单、isRouter及余额等普通执行前提。 |

[登记](../../datasets/test_cases/dc-bsc-0xa0787daad6062349f63b7c228cbfd5d8a3db08f1-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L2896](../../datasets/test_cases/dc-bsc-0xa0787daad6062349f63b7c228cbfd5d8a3db08f1-01-report/buggy/MainContractFlattened.sol#L2896) · [MainContractFlattened L2941](../../datasets/test_cases/dc-bsc-0xa0787daad6062349f63b7c228cbfd5d8a3db08f1-01-report/buggy/MainContractFlattened.sol#L2941) · [MainContractFlattened L2960](../../datasets/test_cases/dc-bsc-0xa0787daad6062349f63b7c228cbfd5d8a3db08f1-01-report/buggy/MainContractFlattened.sol#L2960)

<a id="gt-031"></a>

### 031　GFA / Reward · `dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 Reward 实例 reward[rewardSender] 追加RewardData并增加_totalRemainCnt。 |
| A · 参照业务路径 | 主代币 _toPawn 扣款后请求 Reward.setReward。 |
| B · 对照业务路径 | 同一 setReward 可在外层扣款之外独立提交。 |
| q · 共同授权及适用范围 | 记账须有与本次请求对应的 GFA 扣款及额度消耗。 |
| C · 可比较的执行 | 主代币已接入相应 Reward，记录可以成功写入。 |
| 复核依据与条件 | 正常路径先消耗当日额度并扣质押本金。独立setReward可给相同受益键建账但没有对应扣款，授权差异解释GT虚假奖励权益。 |

[登记](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/description/assets/evaluation-reference.json) · [BEP20Token L972](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L972) · [MainContractFlattened L127](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L127)

<a id="gt-034"></a>

### 034　GFA / Reward · `dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/AC-REWARD-RELEASE-01`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 Reward 实例的 waitRelease[U] 从正数清零，核销 U 的待领奖励。 |
| A · 参照业务路径 | 主代币领取流程调用 releaseCoin(U)，再从分发账户向 U 付款 |
| B · 对照业务路径 | 直接调用同一 releaseCoin(U) 也清零记录，函数只返回数额 |
| q · 共同授权及适用范围 | 该笔权益须在为 U 结算时核销。比较范围限定剩余计数和分发余额均足以全额结算，避免把正常的余额上限误作足额支付保证。 |
| 复核依据与条件 | 同一Reward同一U正数权益的核销均为具体状态写。A在给U结算的完整领取路径核销，B可单独清零不结算。限定剩余计数与分发余额足以全额付款，避免把正常余额上限解释成保证。 |

[登记](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/description/assets/evaluation-reference.json) · [BEP20Token L865](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L865) · [MainContractFlattened L210](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L210)

<a id="gt-041"></a>

### 041　SafeMoon · `dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 SafeMoon 实例 _rOwned[from]（及适用的_tOwned[from]）扣减。 |
| A · 参照业务路径 | 标准代扣路径检查from对调用者的allowance后扣款。 |
| B · 对照业务路径 | burn(from,amount)或相应销毁扣减直接动用from余额，不验证等价授权。 |
| q · 共同授权及适用范围 | 使用 from 的资金须有本人指令或覆盖该操作的授权。 |
| C · 可比较的执行 | 转账开放，余额、限额等业务检查通过。考察第三方处置。 |
| 复核依据与条件 | 标准代理转账消耗from对caller额度，公开burn可指定第三方from但缺等价授权。共同敏感变更是持有人余额减少，可解释GT。 |

[登记](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L922](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/buggy/MainContractFlattened.sol#L922) · [MainContractFlattened L1339](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/buggy/MainContractFlattened.sol#L1339) · [MainContractFlattened L1736](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/buggy/MainContractFlattened.sol#L1736)

<a id="gt-043"></a>

### 043　SafeMoon · `dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/AC-ROUTER-01`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 SafeMoon 的 _accountsTier[candidate] 从0写成1。 |
| A · 参照业务路径 | owner白名单管理路径设定地址的费率层级。 |
| B · 对照业务路径 | isRouter识别分支仅凭可伪造的factory接口特征将候选地址写成优惠层级。 |
| q · 共同授权及适用范围 | 优惠层级来自管理方授予或实际具备项目认可的路由资格。 |
| C · 可比较的执行 | 账户原处普通层级且发生适用这套分层费率的交易。 |
| 复核依据与条件 | 这不是仅凭同类优惠功能比较：实际授予同一地址同一费率层级。前者为owner授予。后者仅factory()不回退即授予，伪造接口能绕过项目认可路由资格，正好解释GT。 |

[登记](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L783](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/buggy/MainContractFlattened.sol#L783) · [MainContractFlattened L1022](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/buggy/MainContractFlattened.sol#L1022) · [MainContractFlattened L922](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/buggy/MainContractFlattened.sol#L922)

<a id="gt-044"></a>

### 044　P404Token · MetaDragon · `dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一底层 ERC721 上的同一 tokenId 被注销，以转换为包装份额。 |
| A · 参照业务路径 | transferFrom 到包装合约先检查底层 NFT 的 isAuthorized，再进入 transform |
| B · 对照业务路径 | transfer 的 _update 特殊收款地址分支直接进入同一转换 |
| q · 共同授权及适用范围 | 注销原 NFT 需要持有人或其认可的代理授权。固定有效 tokenId、包装实例和可执行的底层 burn。 |
| 复核依据与条件 | 已定位同一底层NFT实例/tokenId的注销效果。A先核底层isAuthorized，B特殊收款分支跳过。burn接口语义锚定同一NFT销毁，不以泛化call充数。须底层burn可由wrapper完成及有效tokenId。 |

[登记](../../datasets/test_cases/dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L903](../../datasets/test_cases/dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report/buggy/MainContractFlattened.sol#L903) · [MainContractFlattened L923](../../datasets/test_cases/dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report/buggy/MainContractFlattened.sol#L923) · [MainContractFlattened L1070](../../datasets/test_cases/dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report/buggy/MainContractFlattened.sol#L1070)

<a id="gt-046"></a>

### 046　LEVUSDC / LevErc20 · `dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一代币的 allowance[LevErc20][Registry] 被授予指定额度。 |
| A · 参照业务路径 | 还款兑换按配置的代币和 Registry、按本次兑换额调用 approveToken |
| B · 对照业务路径 | 直达同一 approveToken 可自行选择 spender 与额度 |
| q · 共同授权及适用范围 | 授权应对应本次受托兑换。固定同一代币与 Registry 也可比较有无对应兑换的额度写入，无须把不同 spender 当成同一个键。 |
| 复核依据与条件 | 固定同一真实token、LevErc20 owner、Registry spender额度键，A仅为这次实际兑换授额，B可脱离兑换直接写同一键。不以不同spender拼同一决定。采用ERC20 approve具体语义，需满足safeApprove原额度约束及正常业务条件。 |

[登记](../../datasets/test_cases/dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L3895](../../datasets/test_cases/dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/buggy/MainContractFlattened.sol#L3895) · [MainContractFlattened L2676](../../datasets/test_cases/dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/buggy/MainContractFlattened.sol#L2676) · [MainContractFlattened L2683](../../datasets/test_cases/dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/buggy/MainContractFlattened.sol#L2683)

<a id="gt-048"></a>

### 048　MorphToken · `dc-eth-0x2ef27bf41236bd859a95209e17a43fbd26851f92-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一MorphToken继承的owner被改任。 |
| A · 参照业务路径 | transferOwnership由当前owner授权后更换owner。 |
| B · 对照业务路径 | owned()公开路径无当前owner授权即可写入同一owner槽。 |
| q · 共同授权及适用范围 | 改任须获得现任 owner 的授权。 |
| C · 可比较的执行 | 同一代币构造已完成，原 owner 已存在。 |
| 复核依据与条件 | 两个独立运行期入口均授予新的owner身份，一条要求旧owner批准，另一条直接授予caller，差异即GT。 |

[登记](../../datasets/test_cases/dc-eth-0x2ef27bf41236bd859a95209e17a43fbd26851f92-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L16](../../datasets/test_cases/dc-eth-0x2ef27bf41236bd859a95209e17a43fbd26851f92-01-report/buggy/MainContractFlattened.sol#L16) · [MainContractFlattened L29](../../datasets/test_cases/dc-eth-0x2ef27bf41236bd859a95209e17a43fbd26851f92-01-report/buggy/MainContractFlattened.sol#L29)

<a id="gt-049"></a>

### 049　XBridge · `dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 XBridge 的 _tokenOwner[token] 改任。 |
| A · 参照业务路径 | migrateData 的 onlyOwner 约束适用于它对 _tokenOwner[token] 的配置写入。 |
| B · 对照业务路径 | listToken 对新链对作检查，却可在相同 token 键写入新的全局提款角色。 |
| q · 共同授权及适用范围 | 已有 token 的提款角色变更必须有针对该已有身份的任命权。 |
| C · 可比较的执行 | 新链对尚未登记，但其在本地使用的 token 键已有角色。两路径可写相同全局键。 |
| 复核依据与条件 | 正常迁移由owner配置既有token提款身份。新链对允许登记不能授权覆盖同token全局身份，目标检查域与实际写入域不一致解释GT。 |

[登记](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L1253](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/buggy/MainContractFlattened.sol#L1253) · [MainContractFlattened L1582](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/buggy/MainContractFlattened.sol#L1582) · [MainContractFlattened L1469](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/buggy/MainContractFlattened.sol#L1469)

<a id="gt-053"></a>

### 053　The Sandbox / Land · `dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一Land NFT的_owners[tokenId]写销毁哨兵，_numNFTPerAddress[from]递减。 |
| A · 参照业务路径 | 标准burn/burnFrom要求真实owner或批准的operator。 |
| B · 对照业务路径 | 公开销毁helper接受调用者自报from/owner，未证明其获授权处置实际tokenId。 |
| q · 共同授权及适用范围 | 本人或真实持有人批准的操作者才有权处置该 tokenId。 |
| C · 可比较的执行 | 同一 NFT 仍归持有人，比较正常销毁与公开 helper 的销毁效果。 |
| 复核依据与条件 | 正常销毁从链上owner及operator证明处置权。helper接受两个相等的自报from/owner而不验证token实际owner，绕过同一销毁授权。 |

[登记](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L524](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/buggy/MainContractFlattened.sol#L524) · [MainContractFlattened L533](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/buggy/MainContractFlattened.sol#L533) · [MainContractFlattened L540](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/buggy/MainContractFlattened.sol#L540)

<a id="gt-054"></a>

### 054　BOMBBA · `dc-eth-0x5abc07d28dcc3b60a164d57e4e3981a090c5d6de-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一BOMBBA owner重新任命。 |
| A · 参照业务路径 | 常规所有权交接要求现任owner授权。 |
| B · 对照业务路径 | quaker公开入口可将owner改为调用者并重设相关状态。 |
| q · 共同授权及适用范围 | 新任命获得当前 owner 同意。 |
| C · 可比较的执行 | 构造已完成，比较可能生效的运行期所有权更换。 |
| 复核依据与条件 | 两条运行期路径均可授予新的管理身份，而quaker缺现任owner授权。只使用owner子效果，不借供应量或名字等其他写入拼接。 |

[登记](../../datasets/test_cases/dc-eth-0x5abc07d28dcc3b60a164d57e4e3981a090c5d6de-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L76](../../datasets/test_cases/dc-eth-0x5abc07d28dcc3b60a164d57e4e3981a090c5d6de-01-report/buggy/MainContractFlattened.sol#L76) · [MainContractFlattened L122](../../datasets/test_cases/dc-eth-0x5abc07d28dcc3b60a164d57e4e3981a090c5d6de-01-report/buggy/MainContractFlattened.sol#L122)

<a id="gt-057"></a>

### 057　AnyswapV4Router · `dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 underlying 代币的持有人 U 余额因桥接代扣而减少。 |
| A · 参照业务路径 | 普通桥接从本次调用者扣款 |
| B · 对照业务路径 | permit 路由接受独立的 from，并在外部调用返回后使用 Router 既有额度 |
| q · 共同授权及适用范围 | 若既有 allowance 只授权 Router 执行 U 的有效指令，且所谓 permit 未实际认证 U，则两路对付款人的绑定不同。两个入口都信任传入 token 的 underlying，故不能说 A 已认证资产来源。 |
| 复核依据与条件 | 同一真实WETH实例、U余额及Router额度可精确对齐。A付款人固定本次请求者，B接受独立from，登记GT已说明permit不回滚仍未认证且可使用既有额度。q是本次付款来自U指令，不声称A验证桥接token/underlying来源。 |

[登记](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L258](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/buggy/MainContractFlattened.sol#L258) · [MainContractFlattened L264](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/buggy/MainContractFlattened.sol#L264)

<a id="gt-058"></a>

### 058　BTC2X / B2X · `dc-eth-0x6e58b4c41cab75dc0239938bf5455ab8823ee4de-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一BTC2X/B2X继承实例的owner重新任命。 |
| A · 参照业务路径 | 受限所有权交接由现任owner发起。 |
| B · 对照业务路径 | Owned.owned()公开写入将调用者直接设成owner。 |
| q · 共同授权及适用范围 | 所有权交接由现任 owner 授权。 |
| C · 可比较的执行 | 合约已有现任 owner，观察运行期两种写入。 |
| 复核依据与条件 | 正常任命经现任owner批准，普通owned将caller直接任命。同一管理身份授予的授权不一致解释GT。 |

[登记](../../datasets/test_cases/dc-eth-0x6e58b4c41cab75dc0239938bf5455ab8823ee4de-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L35](../../datasets/test_cases/dc-eth-0x6e58b4c41cab75dc0239938bf5455ab8823ee4de-01-report/buggy/MainContractFlattened.sol#L35) · [MainContractFlattened L44](../../datasets/test_cases/dc-eth-0x6e58b4c41cab75dc0239938bf5455ab8823ee4de-01-report/buggy/MainContractFlattened.sol#L44)

<a id="gt-061"></a>

### 061　Cryptbond · `dc-eth-0x8e9f6181371013194d48bc031adf7fe179fb37e3-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一Cryptbond实例owner改任。 |
| A · 参照业务路径 | 受限owner交接按当前owner授权完成。 |
| B · 对照业务路径 | Mining24或ToOwner公开入口可将caller登记为owner并改变供应配置。 |
| q · 共同授权及适用范围 | 任命由现任 owner 授权。 |
| C · 可比较的执行 | 现有 owner 已建立，比较同一存储位置的运行期更换。 |
| 复核依据与条件 | 公开伪构造/配置入口的owner子写入与受限任命同义，均决定新owner。其他供应量配置不计入F1锚。 |

[登记](../../datasets/test_cases/dc-eth-0x8e9f6181371013194d48bc031adf7fe179fb37e3-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L99](../../datasets/test_cases/dc-eth-0x8e9f6181371013194d48bc031adf7fe179fb37e3-01-report/buggy/MainContractFlattened.sol#L99) · [MainContractFlattened L105](../../datasets/test_cases/dc-eth-0x8e9f6181371013194d48bc031adf7fe179fb37e3-01-report/buggy/MainContractFlattened.sol#L105) · [MainContractFlattened L117](../../datasets/test_cases/dc-eth-0x8e9f6181371013194d48bc031adf7fe179fb37e3-01-report/buggy/MainContractFlattened.sol#L117)

<a id="gt-062"></a>

### 062　BAFCToken · `dc-eth-0x9924a7e3a2756ab8b9a828485f052b6693aaa33e-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一BAFCToken实例owner改任。 |
| A · 参照业务路径 | 受 onlyOwner 限制的 transferOwnership 改写 owner。 |
| B · 对照业务路径 | UBSexToken 可作为运行期普通入口独立改写 owner。 |
| q · 共同授权及适用范围 | 重新任命 owner 需当前 owner 的批准。 |
| C · 可比较的执行 | 同一已建立 owner 的 BAFCToken 实例。 |
| 复核依据与条件 | 登记源码的 Solidity 0.4.x 声明和合约名 BAFCToken 已给出。UBSexToken 与合约名不同，是可在运行期调用的普通函数。它与受 onlyOwner 限制的交接函数均可在已有 owner 的实例上作出新任命。 |

[登记](../../datasets/test_cases/dc-eth-0x9924a7e3a2756ab8b9a828485f052b6693aaa33e-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L138](../../datasets/test_cases/dc-eth-0x9924a7e3a2756ab8b9a828485f052b6693aaa33e-01-report/buggy/MainContractFlattened.sol#L138) · [MainContractFlattened L194](../../datasets/test_cases/dc-eth-0x9924a7e3a2756ab8b9a828485f052b6693aaa33e-01-report/buggy/MainContractFlattened.sol#L194)

<a id="gt-063"></a>

### 063　RobotBTC · `dc-eth-0x9ab4fd2234d75cfa894c394b367e48055b531e56-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一RobotBTC继承实例owner改任。 |
| A · 参照业务路径 | 受限transferOwnership要求当前owner授权。 |
| B · 对照业务路径 | 继承的owned()直接将caller设为同一owner槽。 |
| q · 共同授权及适用范围 | 更换管理者获当前 owner 授权。 |
| C · 可比较的执行 | 两入口作用于同一派生实例的身份存储。 |
| 复核依据与条件 | 继承后两入口作用同一owner存储并授予新身份，只有正常交接限制现任owner，解释GT。 |

[登记](../../datasets/test_cases/dc-eth-0x9ab4fd2234d75cfa894c394b367e48055b531e56-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L10](../../datasets/test_cases/dc-eth-0x9ab4fd2234d75cfa894c394b367e48055b531e56-01-report/buggy/MainContractFlattened.sol#L10)

<a id="gt-073"></a>

### 073　AIRDROPX BORN / XBORNID · `dc-eth-0xd58132f2fbd65f02beee0626542e6ee059009ab4-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一XBORNID实例owner重新任命。 |
| A · 参照业务路径 | transferOwnership 在现任 owner 授权下更换管理者。 |
| B · 对照业务路径 | 名称大小写不同的 XBornID 可在运行期重写 owner。 |
| q · 共同授权及适用范围 | 改任应获现任 owner 同意。 |
| C · 可比较的执行 | 同一已建立 owner 的 XBORNID 实例。 |
| 复核依据与条件 | 登记源码的 Solidity 0.4.x 声明和合约名 XBORNID 已给出。XBornID 与合约名不同，是可在运行期调用的普通函数。它与受 onlyOwner 限制的交接函数均可在已有 owner 的实例上作出新任命。 |

[登记](../../datasets/test_cases/dc-eth-0xd58132f2fbd65f02beee0626542e6ee059009ab4-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L123](../../datasets/test_cases/dc-eth-0xd58132f2fbd65f02beee0626542e6ee059009ab4-01-report/buggy/MainContractFlattened.sol#L123) · [MainContractFlattened L118](../../datasets/test_cases/dc-eth-0xd58132f2fbd65f02beee0626542e6ee059009ab4-01-report/buggy/MainContractFlattened.sol#L118)

<a id="gt-074"></a>

### 074　FLIX / LinearVesting · `dc-eth-0xe58acb560fc33e283ab70c700a0f2eed0e333e0a-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一存续LinearVesting实例owner重新任命。 |
| A · 参照业务路径 | 受 onlyOwner 限制的 transferOwner。 |
| B · 对照业务路径 | 公开 init 再次覆盖 owner。 |
| q · 共同授权及适用范围 | 运行期移交 owner 需要原管理者授权。 |
| C · 可比较的执行 | 对应 vesting 已建置，init 可再次成功。 |
| 复核依据与条件 | 两条运行期交接实际授予新管理身份，公开init缺现任owner同意，不拿首次部署作参照。 |

[登记](../../datasets/test_cases/dc-eth-0xe58acb560fc33e283ab70c700a0f2eed0e333e0a-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L858](../../datasets/test_cases/dc-eth-0xe58acb560fc33e283ab70c700a0f2eed0e333e0a-01-report/buggy/MainContractFlattened.sol#L858) · [MainContractFlattened L872](../../datasets/test_cases/dc-eth-0xe58acb560fc33e283ab70c700a0f2eed0e333e0a-01-report/buggy/MainContractFlattened.sol#L872) · [MainContractFlattened L1190](../../datasets/test_cases/dc-eth-0xe58acb560fc33e283ab70c700a0f2eed0e333e0a-01-report/buggy/MainContractFlattened.sol#L1190)

<a id="gt-076"></a>

### 076　Reaper Farm / ReaperVaultV2 · `dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一ReaperVaultV2的份额_balances[owner]扣减。 |
| A · 参照业务路径 | 标准transfer代理路径要求owner或allowance授权。 |
| B · 对照业务路径 | withdraw/redeem分别可指定owner并扣其份额，却缺失等价授权检查。 |
| q · 共同授权及适用范围 | 扣减占用的份额由 owner 本人或在其授予的额度内支配。 |
| C · 可比较的执行 | 份额足够且仓位可赎回，caller 可与 owner 不同。 |
| 复核依据与条件 | 同一份额余额支配需本人/allowance。赎回可任意指定owner却不耗等价授权。只取份额减少，不将转账与底层提款的完整业务效果强行等同。 |

[登记](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L1258](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L1258) · [MainContractFlattened L2368](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L2368) · [MainContractFlattened L2458](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L2458)

<a id="gt-077"></a>

### 077　Quixotic / ExchangeV4 · `dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 ERC20 的买方 U 余额因支付同一笔 NFT 交易而减少。 |
| A · 参照业务路径 | fillBuyOrder 验证买方对交易标的、价格、币种等的签名，再要求付款 |
| B · 对照业务路径 | fillSellOrder 核验卖方签名，却允许填单人指定另一买方付款 |
| q · 共同授权及适用范围 | 应有 U 对本次付款的指令，如本人主动填单或签买单。两笔比较固定付款人、标的和付款条件。给交易所的通用 allowance 仅说明交易所能执行扣款。 |
| 复核依据与条件 | 两业务执行路径对同一付款ERC20/U余额扣款，能固定同一NFT与价格/币种/支付收款条件。A有U买单签名，B只依赖卖单签名和交易所通用allowance，未绑定U付款意愿。按ERC20转账语义定位效果。 |

[登记](../../datasets/test_cases/dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L1610](../../datasets/test_cases/dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report/buggy/MainContractFlattened.sol#L1610) · [MainContractFlattened L1666](../../datasets/test_cases/dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report/buggy/MainContractFlattened.sol#L1666) · [MainContractFlattened L1695](../../datasets/test_cases/dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report/buggy/MainContractFlattened.sol#L1695) · [MainContractFlattened L1937](../../datasets/test_cases/dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report/buggy/MainContractFlattened.sol#L1937) · [MainContractFlattened L2010](../../datasets/test_cases/dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report/buggy/MainContractFlattened.sol#L2010)

<a id="gt-080"></a>

### 080　Decent Bridge · `decent-bridge-m2/M-02`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 Router 持有的 dcntEth 按同一目标与金额发起桥转出，依据项目 OFT 接口语义对齐扣款。 |
| A · 参照业务路径 | bridgeAndExecute 走收费修饰器和 onlyUtb 适配器，进入 Router.bridgeWithPayload |
| B · 对照业务路径 | 直接从公开 Router 入口获得同一桥接服务，独立承担桥执行成本即可 |
| q · 共同授权及适用范围 | 启用 feeCollector 时，此项服务须经过签名收费流程。项目方对收费绕过的确认支持该条件延伸到底层入口。关闭收费时无此差异。 |
| 复核依据与条件 | 具体共同效果固定同一Router持有的同一dcntEth余额扣减及同一dstChain/target/amount/payload的桥消息发出。q为该带消息桥服务须有UTB收费签名，UTBFeeCollector.sol:44-54恢复并核验签名（启用collector时），登记确认收费政策涵盖底层入口。sendAndCall按项目实际OFT接口语义定位桥转出，未冻结外部OFT存储实现。不能据此泛化任意下游状态写，也不主张未付桥执行成本。 |

[登记](../../datasets/test_cases/decent-bridge-m2/description/assets/evaluation-reference.json) · [DecentEthRouter L520](../../datasets/test_cases/decent-bridge-m2/buggy/DecentEthRouter.sol#L520) · [UTBFeeCollector L44](../../datasets/test_cases/decent-bridge-m2/buggy/src/UTBFeeCollector.sol#L44) · [UTB L228](../../datasets/test_cases/decent-bridge-m2/buggy/src/UTB.sol#L228) · [UTB L259](../../datasets/test_cases/decent-bridge-m2/buggy/src/UTB.sol#L259) · [DecentBridgeAdapter L81](../../datasets/test_cases/decent-bridge-m2/buggy/src/bridge_adapters/DecentBridgeAdapter.sol#L81) · [DecentEthRouter L532](../../datasets/test_cases/decent-bridge-m2/buggy/DecentEthRouter.sol#L532)

<a id="gt-082"></a>

### 082　Ethena · `ethena-m1/M-01`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 StakedUSDe 的份额余额 _balances[owner] 因份额流出而扣减。 |
| A · 参照业务路径 | 受限转移路径核验实际份额owner是否具备相应资格。 |
| B · 对照业务路径 | withdraw核验caller/receiver而遗漏实际份额owner，可通过已授权代理赎回。 |
| q · 共同授权及适用范围 | 本次流出的份额持有人本身不在适用的禁出集合中。 |
| C · 可比较的执行 | 固定同一 owner 与同一份额余额键，比较该 owner 在可转移和受限状态下的执行。A 的成功见于可转移状态。B 的授权偏差见于 owner 受限且代理已获额度的状态。 |
| 复核依据与条件 | 转移hook禁止受限from流出，赎回只校验caller/receiver且burn的to=0放行。已有授权代理无法解除份额owner身上的禁出限制，差异解释GT。 |

[登记](../../datasets/test_cases/ethena-m1/description/assets/evaluation-reference.json) · [StakedUSDe L3056](../../datasets/test_cases/ethena-m1/buggy/StakedUSDe.sol#L3056) · [StakedUSDe L3472](../../datasets/test_cases/ethena-m1/buggy/StakedUSDe.sol#L3472) · [StakedUSDe L3492](../../datasets/test_cases/ethena-m1/buggy/StakedUSDe.sol#L3492)

<a id="gt-093"></a>

### 093　Lens · `lens-m4/M-04`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 FollowNFT 的 _followTokenIdByFollowerProfileId[unfollower] 被清除，解除同一关注关系。 |
| A · 参照业务路径 | LensHub.unfollow受whenNotPaused限制。 |
| B · 对照业务路径 | removeFollower/burn内部解除路径只校验NFT权利，不检查相同暂停状态。 |
| q · 共同授权及适用范围 | 普通主体解除该关注时协议允许 unfollow，即未暂停该操作。 |
| C · 可比较的执行 | 固定同一 FollowNFT、followerProfileId 和已建立的关注关系，比较未暂停时的正常解除与暂停期间的旁路解除。 |
| 复核依据与条件 | 沿用用户已确认的项目语义：暂停约束所有普通主体的 unfollow。Hub 与 FollowNFT 两条业务路径可清除同一关注键。普通主体在未暂停时有成功参照，暂停时替代入口仍可写该键。 |

[登记](../../datasets/test_cases/lens-m4/description/assets/evaluation-reference.json) · [LensHub.cdef6ebc L368](../../datasets/test_cases/lens-m4/buggy/LensHub.cdef6ebc.sol#L368) · [FollowNFT L4055](../../datasets/test_cases/lens-m4/buggy/FollowNFT.sol#L4055) · [FollowNFT L4340](../../datasets/test_cases/lens-m4/buggy/FollowNFT.sol#L4340) · [FollowNFT L4346](../../datasets/test_cases/lens-m4/buggy/FollowNFT.sol#L4346)

<a id="gt-101"></a>

### 101　Maia DAO · 2023-09 · `maia-2023-09-h1/H-01`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 ERC20 对 VirtualAccount 余额的转出扣减。 |
| A · 参照业务路径 | 经 requiresApprovedCaller 的 call 向确定的 ERC20 发起该账户的代币转移。 |
| B · 对照业务路径 | payableCall 可用相同代币、相同转移参数及零原生币金额发起同一代币扣减。 |
| q · 共同授权及适用范围 | 处分 VirtualAccount 的代币须由账户用户或其已批准的 router 发起。 |
| C · 可比较的执行 | 比较该账户可提交的目标调用，payable 请求满足价值等条件。 |
| 复核依据与条件 | 登记GT明确给出零value代币/NFT资产转出，可追溯到相同实际扣款。call要求user/approved router，payableCall省略。不能仅用“任意调用能力”作锚，msg.value求和不补账户授权。 |

[登记](../../datasets/test_cases/maia-2023-09-h1/description/assets/evaluation-reference.json) · [VirtualAccount L1792](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1792) · [VirtualAccount L1811](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1811) · [VirtualAccount L1886](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1886)

<a id="gt-111"></a>

### 111　NewIntelTechMedia · `netm-cve-2018-19832/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一NewIntelTechMedia实例owner重新任命。 |
| A · 参照业务路径 | transferOwnership按现任owner授权交接。 |
| B · 对照业务路径 | NETM()入口被编译为可重复普通函数，caller可写owner。 |
| q · 共同授权及适用范围 | 改任获得现任 owner 授权。 |
| C · 可比较的执行 | 同一已建立 owner 的 NewIntelTechMedia 实例。 |
| 复核依据与条件 | 登记源码的 Solidity 0.4.x 声明和合约名 NewIntelTechMedia 已给出。NETM 与合约名不同，是可在运行期调用的普通函数。它与受 onlyOwner 限制的交接函数均可在已有 owner 的实例上作出新任命。 |

[登记](../../datasets/test_cases/netm-cve-2018-19832/description/assets/evaluation-reference.json) · [NewIntelTechMedia L108](../../datasets/test_cases/netm-cve-2018-19832/buggy/NewIntelTechMedia.sol#L108) · [NewIntelTechMedia L103](../../datasets/test_cases/netm-cve-2018-19832/buggy/NewIntelTechMedia.sol#L103)

<a id="gt-112"></a>

### 112　NFTX · `nftx-m15/M15`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一NFTXVaultFactoryUpgradeable的五项factory费率槽改写。 |
| A · 参照业务路径 | setFactoryFees(mintFee, randomRedeemFee, targetRedeemFee, randomSwapFee, targetSwapFee)：仅 owner 可写五项费率。 |
| B · 对照业务路径 | assignFees()：条件满足时无需 owner 检查，将五项费率写为固定默认值。 |
| q · 共同授权及适用范围 | 对现行工厂费率的这次变更由 owner 授权。 |
| C · 可比较的执行 | 同一工厂在运行期，mint 与 target redeem 两项费率均为零，其余项可仍有有效配置。 |
| 复核依据与条件 | 当mint与targetRedeem合法为0时，assignFees将现行费率覆盖为默认值且缺owner授权。固定默认值仍是对同一生效费率的管理变更。 |

[登记](../../datasets/test_cases/nftx-m15/description/assets/evaluation-reference.json) · [NFTXVaultFactoryUpgradeable L3357](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3357) · [NFTXVaultFactoryUpgradeable L3387](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3387)

<a id="gt-121"></a>

### 121　Rubicon · `rubicon-m31/M-31`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一市场的 offers[下一订单编号] 建立实际挂单记录，固定资产对与报价。 |
| A · 参照业务路径 | 常规五参数 offer 经 _matcho 先处理可匹配挂单，余额才挂出 |
| B · 对照业务路径 | 四参数 offer 可直接建未排序订单，未落实注释限定的授权主体 |
| q · 共同授权及适用范围 | 普通主体应走撮合，跳过撮合挂单是注释明确留给获准合约的例外。固定有可挂剩余量的业务范围。合法 keeper 的后续 insert 和关闭撮合均不构成反例。 |
| 复核依据与条件 | 两入口均能对同一Market下一orderId创建同类订单字段。普通路径先撮合再挂余量，未授权底层路径可直接挂单。q来自源码明确“available to authorized contracts only”。限定matchingEnabled与双方均有可挂剩余量，排序与撮合业务不混作订单写。 |

[登记](../../datasets/test_cases/rubicon-m31/description/assets/evaluation-reference.json) · [RubiconMarket L1051](../../datasets/test_cases/rubicon-m31/buggy/RubiconMarket.sol#L1051) · [RubiconMarket L1750](../../datasets/test_cases/rubicon-m31/buggy/RubiconMarket.sol#L1750) · [RubiconMarket L1235](../../datasets/test_cases/rubicon-m31/buggy/RubiconMarket.sol#L1235) · [RubiconMarket L1259](../../datasets/test_cases/rubicon-m31/buggy/RubiconMarket.sol#L1259) · [RubiconMarket L1281](../../datasets/test_cases/rubicon-m31/buggy/RubiconMarket.sol#L1281) · [RubiconMarket L1686](../../datasets/test_cases/rubicon-m31/buggy/RubiconMarket.sol#L1686)

<a id="gt-133"></a>

### 133　Vader · `vader-h14/H-14`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 Pools 的 mapTokenMember_Units[token][member] 因抵押划转而扣减。 |
| A · 参照业务路径 | Router 的抵押流程调用 lockUnits，由 Router 暂管相应份额 |
| B · 对照业务路径 | 直达同一 lockUnits 仍扣该 member，却把相同份额记给直接调用者 |
| q · 共同授权及适用范围 | 借贷流程的抵押依据只支持协议托管，不能据此把成员份额交给无授权第三者。即使允许代人触发借款，该收款主体差异仍成立。 |
| 复核依据与条件 | 同一Pools/token/U份额实际扣减两路明确。A将份额托管给Router，B把扣减份额交给直接caller。q是借贷抵押所承认的协议托管，固定相同member份额。A允许代人借贷不推导第三人可拿走份额。 |

[登记](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) · [Pools L746](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L746) · [Pools L750](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L750) · [Pools L2722](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2722) · [Pools L2797](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2797)

<a id="gt-142"></a>

### 142　Vader · `vader-h14/AC-USDV-ORIGIN-01`、`vader-m1/AC-USDV-ORIGIN-01`、`vader-m11/AC-USDV-ORIGIN-01`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一USDV实例_balances[payer]扣减。 |
| A · 参照业务路径 | 标准transferFrom以owner本人或allowance授权为付款依据。 |
| B · 对照业务路径 | transferTo按tx.origin扣款而由直接caller决定recipient/amount，缺少该笔授权。 |
| q · 共同授权及适用范围 | 本人直接指示本次付款，或实际请求者获覆盖本次扣款的授权。 |
| C · 可比较的执行 | 持有人是交易 origin，但执行本次指令的直接调用者不同。 |
| 复核依据与条件 | 标准代扣额度约束本次请求者。中间caller可选择recipient/amount并借tx.origin扣受害者，无allowance。真实同余额扣减解释GT，外层交易身份不是本次委托。 |

[登记](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) · [Pools L3014](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3014) · [Pools L3022](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3022) · [Pools L3028](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3028)

<a id="gt-143"></a>

### 143　Vader · `vader-h14/AC-VADER-ORIGIN-01`、`vader-m1/AC-VADER-ORIGIN-01`、`vader-m11/AC-VADER-ORIGIN-01`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一Vader实例_balances[payer]扣减。 |
| A · 参照业务路径 | 带allowance的标准代扣路径绑定付款人授权。 |
| B · 对照业务路径 | transferTo允许中间caller指定收款人和金额并扣tx.origin余额。 |
| q · 共同授权及适用范围 | 付款人本人或有相应额度的受托人批准本次扣款。 |
| C · 可比较的执行 | 外层交易身份与直接 caller 不同，余额、费用及发行相关检查均可满足。 |
| 复核依据与条件 | 正常代扣消耗payer对caller额度，transferTo让中间caller决定本次受益人/金额而无授权。保留受害者发起外层交易、手续费可支付及依赖成功条件，不将其误作新的授权路径缺口。 |

[登记](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) · [Pools L3559](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3559) · [Pools L3567](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3567) · [Pools L3573](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3573)

<a id="gt-144"></a>

### 144　Vader · `vader-m1/M-01`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 Pools、token 和退出成员的份额因专用 removeLiquidity 结算而扣减。 |
| A · 参照业务路径 | Router 调用该子步骤并处理存入记录与适用的 IL 补偿 |
| B · 对照业务路径 | 用户可直调这个子步骤，完成份额退出而绕开配套结算 |
| q · 共同授权及适用范围 | 该专用入口应在 Router 流程中执行。固定符合 IL 保护的用户。另设的 removeLiquidityDirectly 是项目显式提供的直接退出方式。登记原报告提出 onlyRouter 或明确接口边界。 |
| 复核依据与条件 | 同一Pools/token/退出用户份额减计明确，A完整Router退出维护存入记录与IL结算，B直调专用子步骤绕开这些配套条件。固定符合IL保护的退出及tx.origin用户。647的removeLiquidityDirectly是另有明确直退政策的接口，不作为越权B。 |

[登记](../../datasets/test_cases/vader-m1/description/assets/evaluation-reference.json) · [Pools L644](../../datasets/test_cases/vader-m1/buggy/Pools.sol#L644) · [Pools L647](../../datasets/test_cases/vader-m1/buggy/Pools.sol#L647) · [Pools L2525](../../datasets/test_cases/vader-m1/buggy/Pools.sol#L2525)

<a id="gt-173"></a>

### 173　Yield · `yield-m7/AC-ROUTER-ALLOWANCE-01`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一已登记 Pool 的 LP 余额 _balanceOf[U] 因 Router 代扣而减少。 |
| A · 参照业务路径 | _transferToPool 限定来源为本次调用者，允许转入的代币包括该 Pool 的 LP |
| B · 对照业务路径 | batch 的 ROUTE 分支对同一 Pool 开放外部指令，资金来源可与外层 caller 不同 |
| q · 共同授权及适用范围 | 即使有 Router 额度，本次 LP 处分仍须来自持有人或其具体委托。固定已登记 Pool、同一 LP 和有余额及额度的持有人。 |
| 复核依据与条件 | 登记Pool继承ERC20Permit，其LP transferFrom具体写可落实。固定同一Pool/LP/U及转入Pool地址，A固定资金来自caller，B可经ROUTE指定另一U。余额及Router allowance是执行前提，本次处分仍需U本人/具体委托。 |

[登记](../../datasets/test_cases/yield-m7/description/assets/evaluation-reference.json) · [JoinFactory L1209](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L1209) · [JoinFactory L5968](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L5968) · [JoinFactory L6035](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L6035) · [JoinFactory L6045](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L6045)

## 条件待核

<a id="gt-011"></a>

### 011　TSURUWrapper · `dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 TSURUWrapper 实例的包装 ERC20 _balances[from]、_totalSupply 及 _balancesOfOwner[from] 增加。 |
| A · 参照业务路径 | ERC721 回调认证来源，再为 from 铸造包装 ERC20。 |
| B · 对照业务路径 | ERC1155 回调采用不同的来源判断，在另一分支为同一受益人铸造同一种包装币。 |
| q · 共同授权及适用范围 | 发行记录的资产来自该标准下项目认可的底层合约，数量有真实接收支持。 |
| C · 可比较的执行 | 处于接收 NFT 后发行的阶段，份额上限允许。两种回调承载不同资产标准。 |
| 复核依据与条件 | 跨资产标准本身不排除同一包装份额写入。待证两种回调在项目中都以认可底层实际入库为发行凭据，而非只由ERC721义务外推ERC1155。可信ERC1155来源提前返回，不能虚构其为正常发行参照。 |

[登记](../../datasets/test_cases/dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L1821](../../datasets/test_cases/dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/buggy/MainContractFlattened.sol#L1821) · [MainContractFlattened L1833](../../datasets/test_cases/dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/buggy/MainContractFlattened.sol#L1833) · [MainContractFlattened L1911](../../datasets/test_cases/dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/buggy/MainContractFlattened.sol#L1911)

<a id="gt-017"></a>

### 017　TrustPad · `dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一池、同一账户的 depositLockStart 被设置为可追溯计奖的起点。 |
| A · 参照业务路径 | 管理员可显式修改该账户 depositLockStart |
| B · 对照业务路径 | 迁移入口接受调用合约自报的旧锁定记录 |
| q · 共同授权及适用范围 | 需证实迁移方必须能代表受信旧池，且两处对同一账户追溯期限适用同一凭据。GT 还有新本金加入时的 rewardDebt 顺序问题，该部分不能归因于授权差异。 |
| 复核依据与条件 | 两条具体写路径已对齐同一账户锁起点。只待独立事实确认迁移自报旧池必须属受信来源，且追溯起点确受同一管理/迁移授权政策。rewardDebt的新本金顺序问题不归此类。 |

[登记](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L2491](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L2491) · [MainContractFlattened L2525](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L2525)

<a id="gt-022"></a>

### 022　OpenLeverage · RewardVaultDelegator / RewardVault · `dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一正式 RewardVaultDelegator 的 distributor/defaultExpireDuration 槽被改写。 |
| A · 参照业务路径 | setDistributor、setExpireDuration 受 onlyAdmin 限制，admin 的正常变更受身份交接约束。 |
| B · 对照业务路径 | 代理委托执行 RewardVault.initialize，可在已建置的代理存储中重写这些字段。 |
| q · 共同授权及适用范围 | 运行期重设这些配置须获当前管理权授权。 |
| C · 可比较的执行 | 比较的都是已完成构造、使用相同存储的正式 RewardVault 代理。 |
| 复核依据与条件 | 待证同一登记代理确实装载该RewardVault实现且存储布局/委托转发一致，不能拿孤立实现地址作同实例。 |

[登记](../../datasets/test_cases/dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L148](../../datasets/test_cases/dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/buggy/MainContractFlattened.sol#L148) · [RewardVault L54](../../datasets/test_cases/dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/buggy/RewardVault.sol#L54) · [RewardVault L154](../../datasets/test_cases/dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/buggy/RewardVault.sol#L154)

<a id="gt-033"></a>

### 033　GFA / Reward · `dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/AC-REWARD-GENERATION-01`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 Reward 的 reward[user][j].remain 扣减、waitRelease[user]/historyTotal[user] 增记。 |
| A · 参照业务路径 | 主代币经 _mineCoin 等流程检查间隔并按认可来源计价。 |
| B · 对照业务路径 | Reward.generateReward 的公开入口可自行接受生成请求与价格。 |
| q · 共同授权及适用范围 | 本次生成已达到允许的时间间隔，并使用项目认可的价格。 |
| C · 可比较的执行 | 主代币与 Reward 配对，按登记政策执行相同生成周期和计价规则。 |
| 复核依据与条件 | 待证登记中的生成频率与认可价格来源确为共同授权条件，而非允许公开自由触发/定价。两条执行链与相同奖励项写入可定位。 |

[登记](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L151](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L151) · [BEP20Token L584](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L584) · [BEP20Token L885](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L885)

<a id="gt-055"></a>

### 055　BancorNetwork · `dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一外部 ERC20 持有人 U 的余额因 Network 受托扣款而减少。 |
| A · 参照业务路径 | 兑换路径把付款人绑定为主动调用者或验证持有人委托。 |
| B · 对照业务路径 | 公开safeTransferFrom入口允许第三方指定付款人，再由Network身份调用transferFrom。 |
| q · 共同授权及适用范围 | 本次付款由持有人发起或有其对这笔用途的委托。 |
| C · 可比较的执行 | 固定同一外部 ERC20、持有人 U、Network 和可扣金额。 |
| 复核依据与条件 | 待证持有人给Network的既有额度只授权其受托兑换流程，而不包括任意第三方指定from/to。同一外部写入可由相同token及transferFrom calldata追溯，不仅是Network有调用能力。 |

[登记](../../datasets/test_cases/dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L537](../../datasets/test_cases/dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report/buggy/MainContractFlattened.sol#L537) · [MainContractFlattened L549](../../datasets/test_cases/dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report/buggy/MainContractFlattened.sol#L549) · [MainContractFlattened L1158](../../datasets/test_cases/dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report/buggy/MainContractFlattened.sol#L1158)

<a id="gt-069"></a>

### 069　Visor / RewardsHypervisor · `dc-eth-0xc9f27a50f82571c1c8423a42970613b8dbda14ef-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 vVISR 的受益人 to 新增份额。 |
| A · 参照业务路径 | 同一 deposit 的普通地址分支先转入 VISR 才铸份额。 |
| B · 对照业务路径 | deposit 的合约钱包分支按 owner() 与 delegatedTransferERC20 调用继续，没有独立验证底层真实到账。 |
| q · 共同授权及适用范围 | 新份额以本次真实交付的 VISR 为支持。 |
| C · 可比较的执行 | 同一 deposit 的不同资金来源分支，受益人和份额对应的入金须可比。 |
| 复核依据与条件 | 是真实if执行分支，不是单个校验中的凭据OR。待证可选from合约能让owner()==caller且delegatedTransferERC20成功返回而无VISR交付、并在其余条件下抵达真实vVISR铸币。不能仅凭接口声明当到账。 |

[登记](../../datasets/test_cases/dc-eth-0xc9f27a50f82571c1c8423a42970613b8dbda14ef-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L1626](../../datasets/test_cases/dc-eth-0xc9f27a50f82571c1c8423a42970613b8dbda14ef-01-report/buggy/MainContractFlattened.sol#L1626) · [MainContractFlattened L1628](../../datasets/test_cases/dc-eth-0xc9f27a50f82571c1c8423a42970613b8dbda14ef-01-report/buggy/MainContractFlattened.sol#L1628) · [MainContractFlattened L1634](../../datasets/test_cases/dc-eth-0xc9f27a50f82571c1c8423a42970613b8dbda14ef-01-report/buggy/MainContractFlattened.sol#L1634)

<a id="gt-072"></a>

### 072　TempleDAO / StaxLPStaking · `dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一StaxLPStaking的_balances[staker]/_totalSupply增加。 |
| A · 参照业务路径 | 普通stake路径仅在资产已真实转入后记账。 |
| B · 对照业务路径 | migrateStake根据可选旧staking合约的回调/返回效果记账，缺少等价资产交付证明。 |
| q · 共同授权及适用范围 | 这笔新增权利有等额的真实资产交付或可信旧池的等价迁出凭据。 |
| C · 可比较的执行 | 同一新质押合约，可通过实际存入或从旧池迁移入账。 |
| 复核依据与条件 | 待证可选旧staking能在迁出调用不交付对应资产仍成功返回，且正式新池采用该迁移。正常实际转币与迁移信用必须对应同一质押增记。 |

[登记](../../datasets/test_cases/dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L1013](../../datasets/test_cases/dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report/buggy/MainContractFlattened.sol#L1013) · [MainContractFlattened L1021](../../datasets/test_cases/dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report/buggy/MainContractFlattened.sol#L1021) · [MainContractFlattened L1133](../../datasets/test_cases/dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report/buggy/MainContractFlattened.sol#L1133)

<a id="gt-075"></a>

### 075　88mph / NFT · `dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report/V-1`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一实际NFT业务实例的_owner改任。 |
| A · 参照业务路径 | 常规管理更新按owner授权。 |
| B · 对照业务路径 | 可重复调用init可覆盖已生效owner及配置。 |
| q · 共同授权及适用范围 | 运行期重设管理者获得当前 owner 的委任。 |
| C · 可比较的执行 | 登记实例采用该实现，原 owner 已在位。 |
| 复核依据与条件 | 待证正式业务实例装载该实现、已有owner且运行期init确可再次成功。只比较管理权改任，名称/符号更新无同义参照。 |

[登记](../../datasets/test_cases/dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L966](../../datasets/test_cases/dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report/buggy/MainContractFlattened.sol#L966) · [MainContractFlattened L1041](../../datasets/test_cases/dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report/buggy/MainContractFlattened.sol#L1041)

<a id="gt-081"></a>

### 081　Decent · UTB · `decent-utb-m3/M-03`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一输出代币的 allowance[UTB][executor] 被设为本次执行金额。 |
| A · 参照业务路径 | 普通 swapAndExecute 在收费启用时认证并接纳请求 |
| B · 对照业务路径 | receiveFromBridge 进入相同 _swapAndExecute，未验证回调来源 |
| q · 共同授权及适用范围 | 共同条件须写为“本地请求有相应认证，或由受信桥转入”。须以本项目的部署确认等价桥接凭据及受理范围，不能要求所有正常本地请求由桥调用。 |
| 复核依据与条件 | 两入口已定位同一UTB、输出ERC20、UTB→executor allowance键的具体授额。q限定只有具有效本地签名或可信桥来源的同一业务指令可获这项执行额度。待正式部署确认签名收费入口与可信桥入口等价受理范围、feeCollector启用及已登记swapper可产生相同输出。依据实际ERC20 approve接口语义，不能由泛化executor.execute推定某个目标资产写或损失。下游资产影响仍未证明。 |

[登记](../../datasets/test_cases/decent-utb-m3/description/assets/evaluation-reference.json) · [UTB L375](../../datasets/test_cases/decent-utb-m3/buggy/UTB.sol#L375) · [UTB L331](../../datasets/test_cases/decent-utb-m3/buggy/UTB.sol#L331) · [UTB L443](../../datasets/test_cases/decent-utb-m3/buggy/UTB.sol#L443) · [UTB L534](../../datasets/test_cases/decent-utb-m3/buggy/UTB.sol#L534)

<a id="gt-084"></a>

### 084　Gondi · `gondi-m10/M-10`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一Pool实例_outstandingValues新增放款记账。 |
| A · 参照业务路径 | MultiSourceLoan正常建贷先校验执行数据、报价并处理抵押品后登记。 |
| B · 对照业务路径 | 另一accepted caller可直接调用validateOffer更新同一记账，没有证明完整建贷前提。 |
| q · 共同授权及适用范围 | 这笔放款记账须源自有资格建立贷款的模块及其实际成立流程。 |
| C · 可比较的执行 | Pool 认可集合中同时可能有贷款与清算合约，报价和资金条件满足。 |
| 复核依据与条件 | 待证获准集合中存在非贷款角色且有实际可执行入口可对同Pool发起该调用，及同报价/资产条件可满足。不能仅从允许登记Liquidator推出已存在第二条完整执行链。正常建贷前提与独立记账差异对应GT。 |

[登记](../../datasets/test_cases/gondi-m10/description/assets/evaluation-reference.json) · [Pool L4842](../../datasets/test_cases/gondi-m10/buggy/Pool.sol#L4842) · [Pool L4222](../../datasets/test_cases/gondi-m10/buggy/Pool.sol#L4222) · [MultiSourceLoan L746](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L746)

<a id="gt-098"></a>

### 098　Maia DAO · 2023-05 · `maia-2023-05-h24/H-24`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 RootPort、源链与底层 token 的登记项被写入本地 token 地址。 |
| A · 参照业务路径 | CoreBranchRouter.addLocalToken 经受控工厂和正常消息路径登记 token。 |
| B · 对照业务路径 | BranchBridgeAgent.callOut 可独立传入登记指令，进入同一根域登记处理。 |
| q · 共同授权及适用范围 | 登记请求由正规分支路由的代币创建和授权登记流程产生。 |
| C · 可比较的执行 | 相同链域和注册表，上下游 agent/router 配置可对齐，消息能被处理。 |
| 复核依据与条件 | 待证实际agent/router拓扑及消息来源能把两链汇聚到同一注册表键。RootPort实际writer未在该案buggy范围内，需补接口到具体存储登记的对应，不能只写“远端token被认可”。 |

[登记](../../datasets/test_cases/maia-2023-05-h24/description/assets/evaluation-reference.json) · [CoreBranchRouter L1549](../../datasets/test_cases/maia-2023-05-h24/buggy/CoreBranchRouter.sol#L1549) · [maia-BranchBridgeAgent.54a45beb L183](../../datasets/test_cases/maia-2023-05-h24/buggy/maia-BranchBridgeAgent.54a45beb.sol#L183) · [maia-CoreRootRouter.54a45beb L178](../../datasets/test_cases/maia-2023-05-h24/buggy/maia-CoreRootRouter.54a45beb.sol#L178)

<a id="gt-099"></a>

### 099　Maia DAO · 2023-05 · `maia-2023-05-h30/H-30`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 UlyssesPool 的 balanceOf[receiver] 随指定入池本金的份额发行而增加。 |
| A · 参照业务路径 | Pool.deposit 从当前付款主体扣款，并接受其指定的 receiver |
| B · 对照业务路径 | Router 转调同一 deposit，付款主体变成 Router，外部请求者指定自己为 receiver |
| q · 共同授权及适用范围 | 关键缺口是暂存在 Router 的余额是否仍归先前付款人，以及其指令如何识别。合法赠与允许付款人与 receiver 不同，只有可归属的暂存款支持对照。 |
| 复核依据与条件 | 两路径可固定同一Pool同一receiver份额增发键。归属只待明确该笔Router暂存款仍属于特定先前付款人及有效指令如何识别。任意存款/赠与本身允许caller与receiver不同，不能仅由本金来自Router推越权。 |

[登记](../../datasets/test_cases/maia-2023-05-h30/description/assets/evaluation-reference.json) · [UlyssesRouter L1936](../../datasets/test_cases/maia-2023-05-h30/buggy/UlyssesRouter.sol#L1936) · [UlyssesRouter L2714](../../datasets/test_cases/maia-2023-05-h30/buggy/UlyssesRouter.sol#L2714) · [UlyssesRouter L4662](../../datasets/test_cases/maia-2023-05-h30/buggy/UlyssesRouter.sol#L4662) · [UlyssesRouter L4680](../../datasets/test_cases/maia-2023-05-h30/buggy/UlyssesRouter.sol#L4680)

<a id="gt-110"></a>

### 110　Munchables · `munchables-h1/H-01`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一LockManager的lockedTokens[beneficiary][token].unlockTime被延后。 |
| A · 参照业务路径 | LockManager.lock 以本人为受益人进入 _lock。 |
| B · 对照业务路径 | lockOnBehalf 以指定受益人进入 _lock。 |
| q · 共同授权及适用范围 | 延后既有仓位期限须有受影响持有人的同意或预设的有效委托。 |
| C · 可比较的执行 | 仓位已存在、锁定时长有效，第三方代锁即使不新增本金也可影响原仓位。 |
| 复核依据与条件 | 待证该受益人已有同token仓位、零量/代付路径确能成功覆写既有期限，且没有预设允许第三方续锁的委托。新赠款认可不能自动授予既有本金的续锁决定权。 |

[登记](../../datasets/test_cases/munchables-h1/description/assets/evaluation-reference.json) · [LockManager L2707](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2707) · [LockManager L2743](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2743) · [LockManager L2814](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2814)

<a id="gt-114"></a>

### 114　Olas · `olas-h2/H-02`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 Dispenser 的 stakingQueueingNonces[hash(target, amount, batchNonce)] 被置真，登记一笔待兑现的奖励。 |
| A · 参照业务路径 | receiveMessage 从 AMB 取得本次实际 messageSender，再送入 _receiveMessage 校验 |
| B · 对照业务路径 | onTokenBridged 核验本地桥后，将配置里的预期远端地址当作实际来源送入同一处理器 |
| q · 共同授权及适用范围 | 本地桥身份和本次消息的远端来源都须可信。两条入口各有其合法桥，不要求它们具有相同的本地 caller。 |
| C · 可比较的执行 | 固定同一 Dispenser、合法 staking 目标、额度、批次序号和可入队状态。实际桥能否递送非指定 L1 主体的指令另待确认。 |
| 复核依据与条件 | 同一Dispenser、相同target/amount/nonce可对齐实际队列写。A读取AMB实际messageSender，B以配置l1DepositProcessor顶替来源。待桥端事实确认非授权L1发起者能使合法l2TokenRelayer回调任意data，且桥端无等价来源认证。仅桥本地caller合法不足。 |

[登记](../../datasets/test_cases/olas-h2/description/assets/evaluation-reference.json) · [GnosisTargetDispenserL2 L658](../../datasets/test_cases/olas-h2/buggy/GnosisTargetDispenserL2.sol#L658) · [GnosisTargetDispenserL2 L670](../../datasets/test_cases/olas-h2/buggy/GnosisTargetDispenserL2.sol#L670) · [GnosisTargetDispenserL2 L327](../../datasets/test_cases/olas-h2/buggy/GnosisTargetDispenserL2.sol#L327) · [GnosisTargetDispenserL2 L302](../../datasets/test_cases/olas-h2/buggy/GnosisTargetDispenserL2.sol#L302)

<a id="gt-115"></a>

### 115　PoolTogether Draw Auction · `pooltogether-draw-h2/H-02`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一RngRelayAuction的_lastSequenceId、_auctionResults.recipient/rewardFraction写入并触发同一prizePool.closeDraw。 |
| A · 参照业务路径 | relay流程从已配置rngAuction读取结果并按配置relayer提交。 |
| B · 对照业务路径 | 公开rngComplete接受调用者直接提供结算字段，未验证其为指定relayer。 |
| q · 共同授权及适用范围 | 提交给结算端的本次结果来自配置中继所代表的真实 RNG 流程。 |
| C · 可比较的执行 | 同一待结算序列，相关中继与开奖接线正确，普通时窗和结算条件满足。 |
| 复核依据与条件 | 待证配置relayer、rngAuction与结算目标接线对应，两个入口确在同一待开奖序列工作。正常真实RNG取值与直接自报字段的来源差异解释GT，不能把另一个开奖实例拿来比较。 |

[登记](../../datasets/test_cases/pooltogether-draw-h2/description/assets/evaluation-reference.json) · [RngRelayAuction L10454](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L10454) · [RngAuctionRelayer.f1c6d14a L31](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngAuctionRelayer.f1c6d14a.sol#L31) · [RngAuctionRelayerDirect.f1c6d14a L34](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngAuctionRelayerDirect.f1c6d14a.sol#L34)

<a id="gt-120"></a>

### 120　Revert Lend · `revert-lend-h4/H-04`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 Position Manager 中 tokenId 所标识的仓位被减仓或提取费用。 |
| A · 参照业务路径 | executeWithPermit先由owner授权工具执行相应指令。 |
| B · 对照业务路径 | 公开execute可由任意调用者选择指令和recipient，position manager给工具的批准没有证明该请求者获此项操作权。 |
| q · 共同授权及适用范围 | 指令获仓位持有人或其对此指令的受托方授权。 |
| C · 可比较的执行 | 底层 Position Manager 已允许工具操作，比较同一仓位与作用范围。 |
| 复核依据与条件 | 待证工具已获该仓位操作权，且其含义不允许任意第三方指定本次处置/受益人。owner绑定路径有批准，直接execute省略等价指令授权，定位GT。 |

[登记](../../datasets/test_cases/revert-lend-h4/description/assets/evaluation-reference.json) · [V3Utils L3545](../../datasets/test_cases/revert-lend-h4/buggy/V3Utils.sol#L3545) · [V3Utils L3562](../../datasets/test_cases/revert-lend-h4/buggy/V3Utils.sol#L3562) · [V3Utils L3764](../../datasets/test_cases/revert-lend-h4/buggy/V3Utils.sol#L3764)

<a id="gt-123"></a>

### 123　Spartan · `spartan-m3/M-03`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 BondVault 成员的已解锁 bondedLP 被领取，相关成员权益与时间记录更新。 |
| A · 参照业务路径 | Dao.claimForMember 固定 member 为 msg.sender，调用 BondVault 的领取方法。 |
| B · 对照业务路径 | Dao.claimAllForMember 可指定另一 member 后调用同一底层领取方法。 |
| q · 共同授权及适用范围 | 该次领取时点由成员本人或其受托人决定。 |
| C · 可比较的执行 | 成员有可领取权益，领取时点会影响其治理或奖励权益。 |
| 复核依据与条件 | 待证领取时点确影响登记的治理/奖励权益，且没有无条件第三方代领政策。本人入口绑定member=caller。批量入口自选member造成同一既有权利被提前行使。 |

[登记](../../datasets/test_cases/spartan-m3/description/assets/evaluation-reference.json) · [Dao L240](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L240) · [Dao L631](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L631) · [Dao L643](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L643)

<a id="gt-124"></a>

### 124　Spartan · `spartan-m3/AC-THIRD-PARTY-RELOCK-01`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 SynthVault 中 member/synth 已有仓位的锁定时间戳被重写。 |
| A · 参照业务路径 | deposit 以 msg.sender 为 member 进入 _deposit。 |
| B · 对照业务路径 | depositForMember 将指定 member 交给同一 _deposit 更新其期限。 |
| q · 共同授权及适用范围 | 延后既有权益的可用时点须获该成员同意。 |
| C · 可比较的执行 | 已存在该成员的仓位且最短锁期为正，代存可以成功。 |
| 复核依据与条件 | 待证已有仓位、minimumDepositTime>0及代存成功。项目代存权不包括续锁原有权益。两条真实包装入口虽汇合一处写入，仍分别绑定caller和任意member，不是凭据OR。 |

[登记](../../datasets/test_cases/spartan-m3/description/assets/evaluation-reference.json) · [Dao L2490](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2490) · [Dao L2495](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2495) · [Dao L2502](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2502)

<a id="gt-166"></a>

### 166　Vader V2 · `vader-v2-h21/H-21`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 pair 的 LP 总额增加（mintFungible）。同一 nativeAsset 的付款人余额被扣减（mintSynth）。 |
| A · 参照业务路径 | BasePoolV2.mint 限 onlyRouter，其发行更新对应 pair 的状态。 |
| B · 对照业务路径 | VaderPoolV2.mintFungible 和 mintSynth 都能从指定 from 扣款并向指定 to 发行，两者均无 onlyRouter。 |
| q · 共同授权及适用范围 | 发行指令经授权 Router 编排，或有足以证明付款方同意本次用途与受益人的等价依据。 |
| C · 可比较的执行 | 按登记两项业务分别固定外部代币、同一 from 和池。LP 分支另可固定同一 pair 的总份额。不能要求 synth 和 LP 是同一种代币。 |
| 复核依据与条件 | mintFungible可对齐同一pair流动性供给增加。mintSynth不能硬并成同LP份额，但其GT付款账户扣减可与mint追溯到同一token写入。待证from已有Pool额度，Router编排/等价委托的作用域确限制本次用途和to受益人。仅共同更新reserve不足。 |

[登记](../../datasets/test_cases/vader-v2-h21/description/assets/evaluation-reference.json) · [VaderPoolV2 L5285](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L5285) · [VaderPoolV2 L5964](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L5964) · [VaderPoolV2 L6122](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L6122)
