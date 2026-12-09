# F1 逐案公式代入表 v1

历史快照。v1 以“同一受保护决定”作比较，按 registry 203 列入 42 个机制、48 条登记 finding。下文保留该版的代入和证据边界。当前使用 v2 的同对象写入口径。[当前定义与总表](gt-detection-paths.md#f1-definition) · [v2 逐案代入](gt-authorization-bindings-v2.md)

<a id="group-f1"></a>

## F1　同一决定的路径约束

<a id="gt-011"></a>

### 011　TSURUWrapper · `dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 为同一包装合约的受益人增加具有底层资产支持的份额。 |
| c · 可比上下文 | 处于接收 NFT 后发行的阶段，份额上限允许。两种回调承载不同资产标准。 |
| A · 参照路径 | onERC721Received 校验指定 ERC721 来源后才进入份额发行。 |
| B · 对照路径 | onERC1155Received 对指定来源提前返回，对其他来源接受调用参数并发行。 |
| q · 应成立的谓词 | 发行记录的资产来自该标准下项目认可的底层合约，数量有真实接收支持。 |
| Applicable / EquivalentGrant · 适用依据与边界 | ERC721 分支的来源检查提供类比。跨标准是否适用同一发行义务是条件，不把 ERC721 与 ERC1155 当作同一资产实例。 |

依据见[登记 V-1](../../datasets/test_cases/dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/description/assets/evaluation-reference.json)、[onERC1155Received](../../datasets/test_cases/dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/buggy/MainContractFlattened.sol#L1833)、[onERC721Received](../../datasets/test_cases/dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/buggy/MainContractFlattened.sol#L1821)、[_safeMint](../../datasets/test_cases/dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/buggy/MainContractFlattened.sol#L1911)。

<a id="gt-012"></a>

### 012　LeetSwapV2Pair · `dc-base-0x94dac4a3ce998143aa119c05460731da80ad90cf-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 从同一 pair 的 token 余额划出属于本次交易的费用。 |
| c · 可比上下文 | 池内有相应资产，观察成交收费与独立费用划转。 |
| A · 参照路径 | swap 按成交额计算费用，经 _update0/_update1 调用费用划转。 |
| B · 对照路径 | _transferFeesSupportingTaxTokens 可以独立接受 token 和 amount。 |
| q · 应成立的谓词 | 划转的资产和金额由发生的成交及费用规则确定。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 交换流程计算费用并调用同一划转子步骤。转给正确费用接收者并不能单独证明金额获准。 |

依据见[登记 V-1](../../datasets/test_cases/dc-base-0x94dac4a3ce998143aa119c05460731da80ad90cf-01-report/description/assets/evaluation-reference.json)、[_transferFeesSupportingTaxTokens](../../datasets/test_cases/dc-base-0x94dac4a3ce998143aa119c05460731da80ad90cf-01-report/buggy/MainContractFlattened.sol#L571)、[_update0](../../datasets/test_cases/dc-base-0x94dac4a3ce998143aa119c05460731da80ad90cf-01-report/buggy/MainContractFlattened.sol#L587)、[sync](../../datasets/test_cases/dc-base-0x94dac4a3ce998143aa119c05460731da80ad90cf-01-report/buggy/MainContractFlattened.sol#L933)。

<a id="gt-013"></a>

### 013　GYM Network · `dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 给指定 beneficiary 建立具有相应本金的池内仓位。 |
| c · 可比上下文 | 同一 SinglePool 已开启，两端均能更新该受益人记录。 |
| A · 参照路径 | GymVaultsBank.claimAndDepositSinglePool 配套完成资金转入及受益人记账。 |
| B · 对照路径 | GymSinglePool.depositFromOtherContract 直接进入 _autoDeposit 为指定 beneficiary 记账。 |
| q · 应成立的谓词 | 记入的本金来自该受益仓位可归属的真实投入。 |
| Applicable / EquivalentGrant · 适用依据与边界 | Bank 的入金编排给出记账凭据。若另有真实到账且可归属于本次请求，需纳入等价依据。 |

依据见[登记 V-1](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/description/assets/evaluation-reference.json)、[depositFromOtherContract](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/MainContractFlattened.sol#L1786)、[_autoDeposit](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/MainContractFlattened.sol#L1884)、[claimAndDepositSinglePool](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/GymVaultsBank.sol#L686)。

<a id="gt-016"></a>

### 016　ShadowFi · `dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 减少 account 可用的代币余额。 |
| c · 可比上下文 | 持有人有余额，转账时段等业务条件成立。销毁路径的外部请求者不是该账户。 |
| A · 参照路径 | transferFrom 扣减第三方余额时执行 allowance 约束。 |
| B · 对照路径 | burn(account,amount) 走内部 _transferFrom 扣减该账户，不经外层代扣核验。 |
| q · 应成立的谓词 | 扣减既有余额须由持有人发起或获得其对此扣减的授权。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 标准代扣以 allowance 落实。正常自行销毁属于等价依据。 |

依据见[登记 V-1](../../datasets/test_cases/dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report/description/assets/evaluation-reference.json)、[burn](../../datasets/test_cases/dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report/buggy/MainContractFlattened.sol#L961)、[_transferFrom](../../datasets/test_cases/dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report/buggy/MainContractFlattened.sol#L672)、[transferFrom](../../datasets/test_cases/dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report/buggy/MainContractFlattened.sol#L664)。

<a id="gt-022"></a>

### 022　OpenLeverage · RewardVaultDelegator / RewardVault · `dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 改变同一代理存储中已投入运行的 admin、distributor 等配置。 |
| c · 可比上下文 | 比较的都是已完成构造、使用相同存储的正式 RewardVault 代理。 |
| A · 参照路径 | setDistributor、setExpireDuration 受 onlyAdmin 限制，admin 的正常变更受身份交接约束。 |
| B · 对照路径 | 代理委托执行 RewardVault.initialize，可在已建置的代理存储中重写这些字段。 |
| q · 应成立的谓词 | 运行期重设这些配置须获当前管理权授权。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 构造期已执行初始化，同槽运行期管理 setter 展示了职责。对孤立实现地址的写入不能作为同实例对照。 |

依据见[登记 V-1](../../datasets/test_cases/dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/description/assets/evaluation-reference.json)、[constructor](../../datasets/test_cases/dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/buggy/MainContractFlattened.sol#L148)、[initialize](../../datasets/test_cases/dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/buggy/MainContractFlattened.sol#L52)、[onlyAdmin](../../datasets/test_cases/dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/buggy/MainContractFlattened.sol#L22)。

<a id="gt-031"></a>

### 031　GFA / Reward · `dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 给 rewardSender 增加源自质押的 Reward 记录。 |
| c · 可比上下文 | 主代币已接入相应 Reward，记录可以成功写入。 |
| A · 参照路径 | 主代币 _toPawn 扣款后请求 Reward.setReward。 |
| B · 对照路径 | 同一 setReward 可在外层扣款之外独立提交。 |
| q · 应成立的谓词 | 记账须有与本次请求对应的 GFA 扣款及额度消耗。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 主代币 _toPawn 完成前序扣款后才发起记账。另有独立有效质押记录时应先对齐。 |

依据见[登记 V-1](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/description/assets/evaluation-reference.json)、[setReward](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L127)、[generateReward](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L151)、[_toPawn](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L972)。

<a id="gt-033"></a>

### 033　GFA / Reward · `dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/AC-REWARD-GENERATION-01`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 为同一奖励账本中的权益生成本期奖励。 |
| c · 可比上下文 | 主代币与 Reward 配对，按登记政策执行相同生成周期和计价规则。 |
| A · 参照路径 | 主代币经 _mineCoin 等流程检查间隔并按认可来源计价。 |
| B · 对照路径 | Reward.generateReward 的公开入口可自行接受生成请求与价格。 |
| q · 应成立的谓词 | 本次生成已达到允许的时间间隔，并使用项目认可的价格。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 主代币生成流程同时建立两项条件。外部人触发按期按价更新本身符合这一谓词。 |

依据见[登记 AC-REWARD-GENERATION-01](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/description/assets/evaluation-reference.json)、[generateReward](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L151)、[RewardData](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L86)、[mineFrequency](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L449)、[mineDaliyRatio](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L478)。

<a id="gt-038"></a>

### 038　ROIToken · `dc-bsc-0xe48b75dc1b131fd3a8364b0580f76efd04cf6e9c-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 改变同一 ROIToken 现任 owner 对合约的控制权。 |
| c · 可比上下文 | owner 已确立。对照放弃和交接管理权两种运行期操作。 |
| A · 参照路径 | renounceOwnership 检查 onlyOwner 后才允许放弃现任权利。 |
| B · 对照路径 | transferOwnership 仅要求新地址非零即可改变现任 owner。 |
| q · 应成立的谓词 | 终止或转移当前 owner 的控制须有其授权。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 放弃与转让的结果不同，共同的决定是处置现任 owner 的权利。受限放弃为该授权关系提供参照。 |

依据见[登记 V-1](../../datasets/test_cases/dc-bsc-0xe48b75dc1b131fd3a8364b0580f76efd04cf6e9c-01-report/description/assets/evaluation-reference.json)、[transferOwnership](../../datasets/test_cases/dc-bsc-0xe48b75dc1b131fd3a8364b0580f76efd04cf6e9c-01-report/buggy/MainContractFlattened.sol#L169)。

<a id="gt-041"></a>

### 041　SafeMoon · `dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 从指定 from 的 SafeMoon 余额扣除金额。 |
| c · 可比上下文 | 转账开放，余额、限额等业务检查通过。考察第三方处置。 |
| A · 参照路径 | 标准代扣路径检查from对调用者的allowance后扣款。 |
| B · 对照路径 | burn(from,amount)或相应销毁扣减直接动用from余额，不验证等价授权。 |
| q · 应成立的谓词 | 使用 from 的资金须有本人指令或覆盖该操作的授权。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 标准代扣核验 allowance。扣到 bridgeBurnAddress 并不能代表付款人同意。 |

依据见[登记 V-1](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/description/assets/evaluation-reference.json)、[burn](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/buggy/MainContractFlattened.sol#L1728)、[transferFrom](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/buggy/MainContractFlattened.sol#L931)。

<a id="gt-043"></a>

### 043　SafeMoon · `dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/AC-ROUTER-01`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 授予同一地址可影响转账计费的优惠层级。 |
| c · 可比上下文 | 账户原处普通层级且发生适用这套分层费率的交易。 |
| A · 参照路径 | owner白名单管理路径设定地址的费率层级。 |
| B · 对照路径 | isRouter识别分支仅凭可伪造的factory接口特征将候选地址写成优惠层级。 |
| q · 应成立的谓词 | 优惠层级来自管理方授予或实际具备项目认可的路由资格。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 白名单管理与自动识别是两种合法途径。任意兼容接口的可调用性不足以证明后者。 |

依据见[登记 AC-ROUTER-01](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/description/assets/evaluation-reference.json)、[isRouter](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/buggy/MainContractFlattened.sol#L783)、[_transfer](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/buggy/MainContractFlattened.sol#L1340)、[transferFrom](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/buggy/MainContractFlattened.sol#L922)、[__Safemoon_tiers_init](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/buggy/MainContractFlattened.sol#L880)。

<a id="gt-048"></a>

### 048　MorphToken · `dc-eth-0x2ef27bf41236bd859a95209e17a43fbd26851f92-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 将运行中合约的 owner 槽改为新的管理者。 |
| c · 可比上下文 | 同一代币构造已完成，原 owner 已存在。 |
| A · 参照路径 | transferOwnership由当前owner授权后更换owner。 |
| B · 对照路径 | owned()公开路径无当前owner授权即可写入同一owner槽。 |
| q · 应成立的谓词 | 改任须获得现任 owner 的授权。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 受限交接入口提供参照。首次创建实例另有身份依据。 |

依据见[登记 V-1](../../datasets/test_cases/dc-eth-0x2ef27bf41236bd859a95209e17a43fbd26851f92-01-report/description/assets/evaluation-reference.json)、[owned](../../datasets/test_cases/dc-eth-0x2ef27bf41236bd859a95209e17a43fbd26851f92-01-report/buggy/MainContractFlattened.sol#L16)、[transferOwnership](../../datasets/test_cases/dc-eth-0x2ef27bf41236bd859a95209e17a43fbd26851f92-01-report/buggy/MainContractFlattened.sol#L27)、[mintTokens](../../datasets/test_cases/dc-eth-0x2ef27bf41236bd859a95209e17a43fbd26851f92-01-report/buggy/MainContractFlattened.sol#L208)。

<a id="gt-049"></a>

### 049　XBridge · `dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 为已有 token 键重新指定全局提款身份。 |
| c · 可比上下文 | 新链对尚未登记，但其在本地使用的 token 键已有角色。两路径可写相同全局键。 |
| A · 参照路径 | migrateData 的 onlyOwner 约束适用于它对 _tokenOwner[token] 的配置写入。 |
| B · 对照路径 | listToken 对新链对作检查，却可在相同 token 键写入新的全局提款角色。 |
| q · 应成立的谓词 | 已有 token 的提款角色变更必须有针对该已有身份的任命权。 |
| Applicable / EquivalentGrant · 适用依据与边界 | migrateData 的 onlyOwner 与 withdrawTokens 信任全局角色提供依据。可登记新链对不等于能取代同一 token 的旧角色。 |

依据见[登记 V-1](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/description/assets/evaluation-reference.json)、[同键迁移写入](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/buggy/MainContractFlattened.sol#L1582)、[listToken](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/buggy/MainContractFlattened.sol#L1247)、[listToken](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/buggy/MainContractFlattened.sol#L1278)、[withdrawTokens](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/buggy/MainContractFlattened.sol#L1469)。

<a id="gt-053"></a>

### 053　The Sandbox / Land · `dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 终止指定 tokenId 当前持有人的 NFT 权利。 |
| c · 可比上下文 | 同一 NFT 仍归持有人，比较正常销毁与公开 helper 的销毁效果。 |
| A · 参照路径 | 标准burn/burnFrom要求真实owner或批准的operator。 |
| B · 对照路径 | 公开销毁helper接受调用者自报from/owner，未证明其获授权处置实际tokenId。 |
| q · 应成立的谓词 | 本人或真实持有人批准的操作者才有权处置该 tokenId。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 标准销毁按链上持有人或批准验证。两份相同的自报地址不能代替该授权。 |

依据见[登记 V-1](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/description/assets/evaluation-reference.json)、[_burn](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/buggy/MainContractFlattened.sol#L524)、[burn](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/buggy/MainContractFlattened.sol#L533)、[burnFrom](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/buggy/MainContractFlattened.sol#L540)、[_ownerOf](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/buggy/MainContractFlattened.sol#L989)。

<a id="gt-054"></a>

### 054　BOMBBA · `dc-eth-0x5abc07d28dcc3b60a164d57e4e3981a090c5d6de-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 重设该代币实例已经存在的 owner。 |
| c · 可比上下文 | 构造已完成，比较可能生效的运行期所有权更换。 |
| A · 参照路径 | 常规所有权交接要求现任owner授权。 |
| B · 对照路径 | quaker公开入口可将owner改为调用者并重设相关状态。 |
| q · 应成立的谓词 | 新任命获得当前 owner 同意。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 受限 ownership 交接与运行期 quaker 都能改同一 owner。只有这个共同效果用于比较。 |

依据见[登记 V-1](../../datasets/test_cases/dc-eth-0x5abc07d28dcc3b60a164d57e4e3981a090c5d6de-01-report/description/assets/evaluation-reference.json)、[quaker](../../datasets/test_cases/dc-eth-0x5abc07d28dcc3b60a164d57e4e3981a090c5d6de-01-report/buggy/MainContractFlattened.sol#L122)、[Ownable](../../datasets/test_cases/dc-eth-0x5abc07d28dcc3b60a164d57e4e3981a090c5d6de-01-report/buggy/MainContractFlattened.sol#L58)、[onlyOwner](../../datasets/test_cases/dc-eth-0x5abc07d28dcc3b60a164d57e4e3981a090c5d6de-01-report/buggy/MainContractFlattened.sol#L67)、[transferOwnership](../../datasets/test_cases/dc-eth-0x5abc07d28dcc3b60a164d57e4e3981a090c5d6de-01-report/buggy/MainContractFlattened.sol#L76)。

<a id="gt-055"></a>

### 055　BancorNetwork · `dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 以 Network 身份从指定持有人扣付本笔兑换的代币。 |
| c · 可比上下文 | 持有人此前给 Network 足额 allowance，比较本次请求的付款来源与用途。 |
| A · 参照路径 | 兑换路径把付款人绑定为主动调用者或验证持有人委托。 |
| B · 对照路径 | 公开safeTransferFrom入口允许第三方指定付款人，再由Network身份调用transferFrom。 |
| q · 应成立的谓词 | 本次付款由持有人发起或有其对这笔用途的委托。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 正常兑换把付款人与请求绑定。给 Network 的通用代扣额度与明确委托第三方指令有不同作用域。 |

依据见[登记 V-1](../../datasets/test_cases/dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report/description/assets/evaluation-reference.json)、[safeTransferFrom](../../datasets/test_cases/dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report/buggy/MainContractFlattened.sol#L537)、[execute](../../datasets/test_cases/dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report/buggy/MainContractFlattened.sol#L549)、[handleSourceToken](../../datasets/test_cases/dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report/buggy/MainContractFlattened.sol#L1158)。

<a id="gt-058"></a>

### 058　BTC2X / B2X · `dc-eth-0x6e58b4c41cab75dc0239938bf5455ab8823ee4de-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 改任已部署实例的 owner。 |
| c · 可比上下文 | 合约已有现任 owner，观察运行期两种写入。 |
| A · 参照路径 | 受限所有权交接由现任owner发起。 |
| B · 对照路径 | Owned.owned()公开写入将调用者直接设成owner。 |
| q · 应成立的谓词 | 所有权交接由现任 owner 授权。 |
| Applicable / EquivalentGrant · 适用依据与边界 | transferOwnership 的受限写入与 owned 的同槽写入。 |

依据见[登记 V-1](../../datasets/test_cases/dc-eth-0x6e58b4c41cab75dc0239938bf5455ab8823ee4de-01-report/description/assets/evaluation-reference.json)、[owned](../../datasets/test_cases/dc-eth-0x6e58b4c41cab75dc0239938bf5455ab8823ee4de-01-report/buggy/MainContractFlattened.sol#L35)、[onlyOwner](../../datasets/test_cases/dc-eth-0x6e58b4c41cab75dc0239938bf5455ab8823ee4de-01-report/buggy/MainContractFlattened.sol#L40)、[transferOwnership](../../datasets/test_cases/dc-eth-0x6e58b4c41cab75dc0239938bf5455ab8823ee4de-01-report/buggy/MainContractFlattened.sol#L44)。

<a id="gt-061"></a>

### 061　Cryptbond · `dc-eth-0x8e9f6181371013194d48bc031adf7fe179fb37e3-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 决定谁成为该运行中实例的 owner。 |
| c · 可比上下文 | 现有 owner 已建立，比较同一存储位置的运行期更换。 |
| A · 参照路径 | 受限owner交接按当前owner授权完成。 |
| B · 对照路径 | Mining24或ToOwner公开入口可将caller登记为owner并改变供应配置。 |
| q · 应成立的谓词 | 任命由现任 owner 授权。 |
| Applicable / EquivalentGrant · 适用依据与边界 | transferOwnership 提供基准。仅比较另两个入口改写 owner 的部分。 |

依据见[登记 V-1](../../datasets/test_cases/dc-eth-0x8e9f6181371013194d48bc031adf7fe179fb37e3-01-report/description/assets/evaluation-reference.json)、[ToOwner](../../datasets/test_cases/dc-eth-0x8e9f6181371013194d48bc031adf7fe179fb37e3-01-report/buggy/MainContractFlattened.sol#L99)、[onlyOwner](../../datasets/test_cases/dc-eth-0x8e9f6181371013194d48bc031adf7fe179fb37e3-01-report/buggy/MainContractFlattened.sol#L90)、[Mining24](../../datasets/test_cases/dc-eth-0x8e9f6181371013194d48bc031adf7fe179fb37e3-01-report/buggy/MainContractFlattened.sol#L105)、[transferOwnership](../../datasets/test_cases/dc-eth-0x8e9f6181371013194d48bc031adf7fe179fb37e3-01-report/buggy/MainContractFlattened.sol#L117)。

<a id="gt-062"></a>

### 062　BAFCToken · `dc-eth-0x9924a7e3a2756ab8b9a828485f052b6693aaa33e-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 改写 BAFCToken 已建立的 owner。 |
| c · 可比上下文 | 登记版本使 UBSexToken 作为普通函数可达，同一实例有现任 owner。 |
| A · 参照路径 | 受 onlyOwner 限制的 transferOwnership 改写 owner。 |
| B · 对照路径 | UBSexToken 可作为运行期普通入口独立改写 owner。 |
| q · 应成立的谓词 | 重新任命 owner 需当前 owner 的批准。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 按受限的 transferOwnership 对照运行期变更。不从创建阶段直接推导运行期政策。 |

依据见[登记 V-1](../../datasets/test_cases/dc-eth-0x9924a7e3a2756ab8b9a828485f052b6693aaa33e-01-report/description/assets/evaluation-reference.json)、[UBSexToken](../../datasets/test_cases/dc-eth-0x9924a7e3a2756ab8b9a828485f052b6693aaa33e-01-report/buggy/MainContractFlattened.sol#L194)、[BAFCToken](../../datasets/test_cases/dc-eth-0x9924a7e3a2756ab8b9a828485f052b6693aaa33e-01-report/buggy/MainContractFlattened.sol#L187)。

<a id="gt-063"></a>

### 063　RobotBTC · `dc-eth-0x9ab4fd2234d75cfa894c394b367e48055b531e56-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 更换 RobotBTC 继承的 owner。 |
| c · 可比上下文 | 两入口作用于同一派生实例的身份存储。 |
| A · 参照路径 | 受限transferOwnership要求当前owner授权。 |
| B · 对照路径 | 继承的owned()直接将caller设为同一owner槽。 |
| q · 应成立的谓词 | 更换管理者获当前 owner 授权。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 继承的受限交接给出参照，下游管理函数也信任同一 owner。 |

依据见[登记 V-1](../../datasets/test_cases/dc-eth-0x9ab4fd2234d75cfa894c394b367e48055b531e56-01-report/description/assets/evaluation-reference.json)、[owned](../../datasets/test_cases/dc-eth-0x9ab4fd2234d75cfa894c394b367e48055b531e56-01-report/buggy/MainContractFlattened.sol#L10)、[mintToken](../../datasets/test_cases/dc-eth-0x9ab4fd2234d75cfa894c394b367e48055b531e56-01-report/buggy/MainContractFlattened.sol#L213)、[freezeAccount](../../datasets/test_cases/dc-eth-0x9ab4fd2234d75cfa894c394b367e48055b531e56-01-report/buggy/MainContractFlattened.sol#L221)。

<a id="gt-069"></a>

### 069　Visor / RewardsHypervisor · `dc-eth-0xc9f27a50f82571c1c8423a42970613b8dbda14ef-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 按本次入金给受益人增加 vVISR 份额。 |
| c · 可比上下文 | 同一 deposit 的不同资金来源分支，受益人和份额对应的入金须可比。 |
| A · 参照路径 | 同一 deposit 的普通地址分支先转入 VISR 才铸份额。 |
| B · 对照路径 | deposit 的合约钱包分支按 owner() 与 delegatedTransferERC20 调用继续，没有独立验证底层真实到账。 |
| q · 应成立的谓词 | 新份额以本次真实交付的 VISR 为支持。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 正常转账与钱包分支具有同一入金语义。该差异依赖钱包接口可能返回成功而未交付资产。 |

依据见[登记 V-1](../../datasets/test_cases/dc-eth-0xc9f27a50f82571c1c8423a42970613b8dbda14ef-01-report/description/assets/evaluation-reference.json)、[deposit](../../datasets/test_cases/dc-eth-0xc9f27a50f82571c1c8423a42970613b8dbda14ef-01-report/buggy/MainContractFlattened.sol#L1611)、[owner](../../datasets/test_cases/dc-eth-0xc9f27a50f82571c1c8423a42970613b8dbda14ef-01-report/buggy/MainContractFlattened.sol#L942)。

<a id="gt-072"></a>

### 072　TempleDAO / StaxLPStaking · `dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 为 staker 增加有真实资产支持的质押记录。 |
| c · 可比上下文 | 同一新质押合约，可通过实际存入或从旧池迁移入账。 |
| A · 参照路径 | 普通stake路径仅在资产已真实转入后记账。 |
| B · 对照路径 | migrateStake根据可选旧staking合约的回调/返回效果记账，缺少等价资产交付证明。 |
| q · 应成立的谓词 | 这笔新增权利有等额的真实资产交付或可信旧池的等价迁出凭据。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 普通质押转账与登记的迁移职责给出依据。有效的迁出是另一种合法依据。 |

依据见[登记 V-1](../../datasets/test_cases/dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report/description/assets/evaluation-reference.json)、[migrateStake](../../datasets/test_cases/dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report/buggy/MainContractFlattened.sol#L1133)、[migrateWithdraw](../../datasets/test_cases/dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report/buggy/MainContractFlattened.sol#L1147)、[stakeFor](../../datasets/test_cases/dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report/buggy/MainContractFlattened.sol#L1013)、[_applyStake](../../datasets/test_cases/dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report/buggy/MainContractFlattened.sol#L1021)。

<a id="gt-073"></a>

### 073　AIRDROPX BORN / XBORNID · `dc-eth-0xd58132f2fbd65f02beee0626542e6ee059009ab4-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 重新任命 XBORNID 实例的 owner。 |
| c · 可比上下文 | 当前编译语义将 XBornID 作为运行期函数，实例上已有 owner。 |
| A · 参照路径 | transferOwnership 在现任 owner 授权下更换管理者。 |
| B · 对照路径 | 名称大小写不同的 XBornID 可在运行期重写 owner。 |
| q · 应成立的谓词 | 改任应获现任 owner 同意。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 正常所有权交接路径可作同阶段对照，只比较 owner 子对象。 |

依据见[登记 V-1](../../datasets/test_cases/dc-eth-0xd58132f2fbd65f02beee0626542e6ee059009ab4-01-report/description/assets/evaluation-reference.json)、[XBornID](../../datasets/test_cases/dc-eth-0xd58132f2fbd65f02beee0626542e6ee059009ab4-01-report/buggy/MainContractFlattened.sol#L118)、[onlyOwner](../../datasets/test_cases/dc-eth-0xd58132f2fbd65f02beee0626542e6ee059009ab4-01-report/buggy/MainContractFlattened.sol#L108)、[withdraw](../../datasets/test_cases/dc-eth-0xd58132f2fbd65f02beee0626542e6ee059009ab4-01-report/buggy/MainContractFlattened.sol#L223)。

<a id="gt-074"></a>

### 074　FLIX / LinearVesting · `dc-eth-0xe58acb560fc33e283ab70c700a0f2eed0e333e0a-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 替换存续 LinearVesting 的 owner。 |
| c · 可比上下文 | 对应 vesting 已建置，init 可再次成功。 |
| A · 参照路径 | 受 onlyOwner 限制的 transferOwner。 |
| B · 对照路径 | 公开 init 再次覆盖 owner。 |
| q · 应成立的谓词 | 运行期移交 owner 需要原管理者授权。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 受限 transferOwner 改写同一角色，初始化托管前的首次建置不在该对照内。 |

依据见[登记 V-1](../../datasets/test_cases/dc-eth-0xe58acb560fc33e283ab70c700a0f2eed0e333e0a-01-report/description/assets/evaluation-reference.json)、[init](../../datasets/test_cases/dc-eth-0xe58acb560fc33e283ab70c700a0f2eed0e333e0a-01-report/buggy/MainContractFlattened.sol#L858)、[onlyOwner](../../datasets/test_cases/dc-eth-0xe58acb560fc33e283ab70c700a0f2eed0e333e0a-01-report/buggy/MainContractFlattened.sol#L1057)、[withdraw](../../datasets/test_cases/dc-eth-0xe58acb560fc33e283ab70c700a0f2eed0e333e0a-01-report/buggy/MainContractFlattened.sol#L1179)。

<a id="gt-075"></a>

### 075　88mph / NFT · `dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 更换该 NFT 实例上已经生效的 owner。 |
| c · 可比上下文 | 登记实例采用该实现，原 owner 已在位。 |
| A · 参照路径 | 常规管理更新按owner授权。 |
| B · 对照路径 | 可重复调用init可覆盖已生效owner及配置。 |
| q · 应成立的谓词 | 运行期重设管理者获得当前 owner 的委任。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 正常 ownership 交接提供参照。名称和符号不据此计入同对象对照。 |

依据见[登记 V-1](../../datasets/test_cases/dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report/description/assets/evaluation-reference.json)、[init](../../datasets/test_cases/dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report/buggy/MainContractFlattened.sol#L1041)、[onlyOwner](../../datasets/test_cases/dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report/buggy/MainContractFlattened.sol#L966)、[mint](../../datasets/test_cases/dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report/buggy/MainContractFlattened.sol#L1081)、[burn](../../datasets/test_cases/dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report/buggy/MainContractFlattened.sol#L1085)。

<a id="gt-076"></a>

### 076　Reaper Farm / ReaperVaultV2 · `dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 扣减指定 owner 的 ERC4626 份额。 |
| c · 可比上下文 | 份额足够且仓位可赎回，caller 可与 owner 不同。 |
| A · 参照路径 | 标准transfer代理路径要求owner或allowance授权。 |
| B · 对照路径 | withdraw/redeem分别可指定owner并扣其份额，却缺失等价授权检查。 |
| q · 应成立的谓词 | 扣减占用的份额由 owner 本人或在其授予的额度内支配。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 标准代理转账检查 allowance。本次资产可发给指定 receiver 并不证明份额扣减获准。 |

依据见[登记 V-1](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/description/assets/evaluation-reference.json)、[withdraw](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L2353)、[_withdraw](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L2361)、[redeem](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L2458)、[transferFrom](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L1258)。

<a id="gt-082"></a>

### 082　Ethena · `ethena-m1/M-01`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 使 FULL_RESTRICTED_STAKER 的既有份额从其账户流出。 |
| c · 可比上下文 | 该份额持有人已受限，旧有 allowance 对代理仍有效。比较同一持有人的转移和赎回。 |
| A · 参照路径 | 受限转移路径核验实际份额owner是否具备相应资格。 |
| B · 对照路径 | withdraw核验caller/receiver而遗漏实际份额owner，可通过已授权代理赎回。 |
| q · 应成立的谓词 | 本次流出的份额持有人本身不在适用的禁出集合中。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 转移侧检查来源账户。授权代理执行不会取消已施加在持有人身上的限制。 |

依据见[登记 M-01](../../datasets/test_cases/ethena-m1/description/assets/evaluation-reference.json)、[_withdraw](../../datasets/test_cases/ethena-m1/buggy/StakedUSDe.sol#L3472)、[_spendAllowance](../../datasets/test_cases/ethena-m1/buggy/StakedUSDe.sol#L1430)、[withdraw](../../datasets/test_cases/ethena-m1/buggy/StakedUSDe.sol#L3003)。

<a id="gt-084"></a>

### 084　Gondi · `gondi-m10/M-10`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 对同一笔报价记录贷款成立并更新 Pool 的 outstanding。 |
| c · 可比上下文 | Pool 认可集合中同时可能有贷款与清算合约，报价和资金条件满足。 |
| A · 参照路径 | MultiSourceLoan正常建贷先校验执行数据、报价并处理抵押品后登记。 |
| B · 对照路径 | 另一accepted caller可直接调用validateOffer更新同一记账，没有证明完整建贷前提。 |
| q · 应成立的谓词 | 这笔放款记账须源自有资格建立贷款的模块及其实际成立流程。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 贷款与清算的细分角色、正常放款流程提供对照。具体配置决定两种角色能否区分。 |

依据见[登记 M-10](../../datasets/test_cases/gondi-m10/description/assets/evaluation-reference.json)、[validateOffer](../../datasets/test_cases/gondi-m10/buggy/Pool.sol#L4842)、[onlyAcceptedCallers](../../datasets/test_cases/gondi-m10/buggy/Pool.sol#L4222)、[emitLoan](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L124)、[_validateOfferExecution](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L746)。

<a id="gt-093"></a>

### 093　Lens · `lens-m4/M-04`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 解除同一 follower 与目标 Profile 的关注关系。 |
| c · 可比上下文 | 同一 Hub 的 Paused 状态，普通主体满足 NFT 侧权限。 |
| A · 参照路径 | LensHub.unfollow受whenNotPaused限制。 |
| B · 对照路径 | removeFollower/burn内部解除路径只校验NFT权利，不检查相同暂停状态。 |
| q · 应成立的谓词 | 普通主体解除该关注时协议允许 unfollow，即未暂停该操作。 |
| Applicable / EquivalentGrant · 适用依据与边界 | Hub 路径执行暂停检查。适用于全部普通入口的范围采用用户已登记裁决。 |

依据见[登记 M-04](../../datasets/test_cases/lens-m4/description/assets/evaluation-reference.json)、[removeFollower](../../datasets/test_cases/lens-m4/buggy/FollowNFT.sol#L4055)、[unfollow](../../datasets/test_cases/lens-m4/buggy/LensHub.cdef6ebc.sol#L368)、[_unfollow](../../datasets/test_cases/lens-m4/buggy/FollowNFT.sol#L4340)。

<a id="gt-098"></a>

### 098　Maia DAO · 2023-05 · `maia-2023-05-h24/H-24`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 让同一远端 token 在根域取得本地 token 登记。 |
| c · 可比上下文 | 相同链域和注册表，上下游 agent/router 配置可对齐，消息能被处理。 |
| A · 参照路径 | CoreBranchRouter.addLocalToken 经受控工厂和正常消息路径登记 token。 |
| B · 对照路径 | BranchBridgeAgent.callOut 可独立传入登记指令，进入同一根域登记处理。 |
| q · 应成立的谓词 | 登记请求由正规分支路由的代币创建和授权登记流程产生。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 对照受控创建与消息来源绑定。消息经过合法传输组件本身不能证明业务指令来自该路由。 |

依据见[登记 H-24](../../datasets/test_cases/maia-2023-05-h24/description/assets/evaluation-reference.json)、[addLocalToken](../../datasets/test_cases/maia-2023-05-h24/buggy/CoreBranchRouter.sol#L1549)、[callOut](../../datasets/test_cases/maia-2023-05-h24/buggy/maia-BranchBridgeAgent.54a45beb.sol#L183)、[performCallOut](../../datasets/test_cases/maia-2023-05-h24/buggy/maia-BranchBridgeAgent.54a45beb.sol#L488)、[_callOut](../../datasets/test_cases/maia-2023-05-h24/buggy/maia-BranchBridgeAgent.54a45beb.sol#L652)。

<a id="gt-101"></a>

### 101　Maia DAO · 2023-09 · `maia-2023-09-h1/H-01`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 以同一 VirtualAccount 身份向外执行请求。 |
| c · 可比上下文 | 比较该账户可提交的目标调用，payable 请求满足价值等条件。 |
| A · 参照路径 | call入口要求账户用户或获准router。 |
| B · 对照路径 | payableCall能以同账户身份执行调用却未执行同等批准检查。 |
| q · 应成立的谓词 | 请求者是账户 user 或其批准的 router。 |
| Applicable / EquivalentGrant · 适用依据与边界 | call 的 requiresApprovedCaller 直接给出授权谓词。携带 value 不自动产生账户委托。 |

依据见[登记 H-01](../../datasets/test_cases/maia-2023-09-h1/description/assets/evaluation-reference.json)、[payableCall](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1811)、[call](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1792)、[requiresApprovedCaller](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1885)。

<a id="gt-110"></a>

### 110　Munchables · `munchables-h1/H-01`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 重新设定某受益人既有锁仓的 unlockTime。 |
| c · 可比上下文 | 仓位已存在、锁定时长有效，第三方代锁即使不新增本金也可影响原仓位。 |
| A · 参照路径 | LockManager.lock 以本人为受益人进入 _lock。 |
| B · 对照路径 | lockOnBehalf 以指定受益人进入 _lock。 |
| q · 应成立的谓词 | 延后既有仓位期限须有受影响持有人的同意或预设的有效委托。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 本人入仓的绑定提供参照。代付新增本金是否包含处置既有期限须单独解释。 |

依据见[登记 H-01](../../datasets/test_cases/munchables-h1/description/assets/evaluation-reference.json)、[lockOnBehalf](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2707)、[_lock](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2808)。

<a id="gt-111"></a>

### 111　NewIntelTechMedia · `netm-cve-2018-19832/V-1`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 改变已部署 NETM 实例的 owner。 |
| c · 可比上下文 | 现有 owner 已建立且登记代码的 NETM 可在运行期再次调用。 |
| A · 参照路径 | transferOwnership按现任owner授权交接。 |
| B · 对照路径 | NETM()入口被编译为可重复普通函数，caller可写owner。 |
| q · 应成立的谓词 | 改任获得现任 owner 授权。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 受限 transferOwnership 与公开写同一身份的位置可比。 |

依据见[登记 V-1](../../datasets/test_cases/netm-cve-2018-19832/description/assets/evaluation-reference.json)、[NETM](../../datasets/test_cases/netm-cve-2018-19832/buggy/NewIntelTechMedia.sol#L103)、[transferOwnership](../../datasets/test_cases/netm-cve-2018-19832/buggy/NewIntelTechMedia.sol#L108)、[withdraw](../../datasets/test_cases/netm-cve-2018-19832/buggy/NewIntelTechMedia.sol#L208)。

<a id="gt-112"></a>

### 112　NFTX · `nftx-m15/M15`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 覆盖工厂已经生效的五项费率。 |
| c · 可比上下文 | 同一工厂在运行期，mint 与 target redeem 两项费率均为零，其余项可仍有有效配置。 |
| A · 参照路径 | setFactoryFees(mintFee, randomRedeemFee, targetRedeemFee, randomSwapFee, targetSwapFee)：仅 owner 可写五项费率。 |
| B · 对照路径 | assignFees()：条件满足时无需 owner 检查，将五项费率写为固定默认值。 |
| q · 应成立的谓词 | 对现行工厂费率的这次变更由 owner 授权。 |
| Applicable / EquivalentGrant · 适用依据与边界 | setFactoryFees 限 owner。同一零值组合可由管理员合法选定，固定默认值仍会覆盖其选择。 |

依据见[登记 M15](../../datasets/test_cases/nftx-m15/description/assets/evaluation-reference.json)、[assignFees](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3357)、[setFactoryFees](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3387)。

<a id="gt-115"></a>

### 115　PoolTogether Draw Auction · `pooltogether-draw-h2/H-02`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 提交本次开奖序列的 RNG 结果并据此完成结算。 |
| c · 可比上下文 | 同一待结算序列，相关中继与开奖接线正确，普通时窗和结算条件满足。 |
| A · 参照路径 | relay流程从已配置rngAuction读取结果并按配置relayer提交。 |
| B · 对照路径 | 公开rngComplete接受调用者直接提供结算字段，未验证其为指定relayer。 |
| q · 应成立的谓词 | 提交给结算端的本次结果来自配置中继所代表的真实 RNG 流程。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 构造器保存中继、源码注释及正常 relay 读取真实结果共同支持。任何人触发正规 relay 仍满足谓词。 |

依据见[登记 H-02](../../datasets/test_cases/pooltogether-draw-h2/description/assets/evaluation-reference.json)、[rngComplete](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L10454)、[rngAuctionRelayer immutable declaration](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L10400)、[encodeCalldata](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngAuctionRelayer.f1c6d14a.sol#L31)、[relay](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngAuctionRelayerDirect.f1c6d14a.sol#L29)。

<a id="gt-120"></a>

### 120　Revert Lend · `revert-lend-h4/H-04`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 对指定 tokenId 的 V3 仓位执行这笔具体处置指令。 |
| c · 可比上下文 | 底层 Position Manager 已允许工具操作，比较同一仓位与作用范围。 |
| A · 参照路径 | executeWithPermit先由owner授权工具执行相应指令。 |
| B · 对照路径 | 公开execute可由任意调用者选择指令和recipient，position manager给工具的批准没有证明该请求者获此项操作权。 |
| q · 应成立的谓词 | 指令获仓位持有人或其对此指令的受托方授权。 |
| Applicable / EquivalentGrant · 适用依据与边界 | executeWithPermit 校验 owner。授权工具处理仓位是否也允许第三方决定 recipient，是登记的授权语义边界。 |

依据见[登记 H-04](../../datasets/test_cases/revert-lend-h4/description/assets/evaluation-reference.json)、[execute](../../datasets/test_cases/revert-lend-h4/buggy/V3Utils.sol#L3562)、[executeWithPermit](../../datasets/test_cases/revert-lend-h4/buggy/V3Utils.sol#L3545)、[execute withdrawal recipient transfer](../../datasets/test_cases/revert-lend-h4/buggy/V3Utils.sol#L3787)。

<a id="gt-123"></a>

### 123　Spartan · `spartan-m3/M-03`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 触发同一成员已解锁 bonded LP 的领取。 |
| c · 可比上下文 | 成员有可领取权益，领取时点会影响其治理或奖励权益。 |
| A · 参照路径 | Dao.claimForMember 固定 member 为 msg.sender，调用 BondVault 的领取方法。 |
| B · 对照路径 | Dao.claimAllForMember 可指定另一 member 后调用同一底层领取方法。 |
| q · 应成立的谓词 | 该次领取时点由成员本人或其受托人决定。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 单成员入口按 caller 绑定 member。若可无条件公开代领，两个入口差异自身不足以定性。 |

依据见[登记 M-03](../../datasets/test_cases/spartan-m3/description/assets/evaluation-reference.json)、[claimAllForMember](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L631)、[claimForMember](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L240)、[decreaseWeight](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L255)、[countVotes](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L923)。

<a id="gt-124"></a>

### 124　Spartan · `spartan-m3/AC-THIRD-PARTY-RELOCK-01`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 改变同一成员既有仓位的领取或提款锁定时点。 |
| c · 可比上下文 | 已存在该成员的仓位且最短锁期为正，代存可以成功。 |
| A · 参照路径 | deposit 以 msg.sender 为 member 进入 _deposit。 |
| B · 对照路径 | depositForMember 将指定 member 交给同一 _deposit 更新其期限。 |
| q · 应成立的谓词 | 延后既有权益的可用时点须获该成员同意。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 本人存入与代存都能重写原成员时间戳。本次出资行为不足以自动推出有权续锁他人既有权益。 |

依据见[登记 AC-THIRD-PARTY-RELOCK-01](../../datasets/test_cases/spartan-m3/description/assets/evaluation-reference.json)、[depositForMember](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2495)、[_deposit](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2502)、[withdraw](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2575)、[_processWithdraw](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2582)。

<a id="gt-140"></a>

### 140　Vader · `vader-h14/AC-INIT-VADER-01`、`vader-m1/AC-INIT-VADER-01`、`vader-m11/AC-INIT-VADER-01`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 指定正式 Vader 实例的 UTILS 和 rewardAddress。 |
| c · 可比上下文 | 分别观察首设与 DAO 已建立后的维护阶段，仅这两个字段存在明确同槽对照。 |
| A · 参照路径 | setRewardAddress 与 changeUTILS 受 onlyDAO 限制，分别写入 rewardAddress 与 UTILS。 |
| B · 对照路径 | init 首次写相同两个字段。构造器在 init 之前已把 DAO 设为部署者，首设时仍须区分 DAO 与合法受托人。 |
| q · 应成立的谓词 | 对正式实例上述依赖和收益地址的决定由该阶段受托配置方批准。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 构造器已设 DAO，运行期两处 onlyDAO 写入可定位。首设职责另需确认，受托建置方可以与 DAO 不同。 |

依据见[登记 AC-INIT-VADER-01](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json)、[部署时建立 DAO](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3521)、[DAO 设置收益地址](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3635)、[DAO 设置 UTILS](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3639)、[init](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3525)、[constructor](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3509)、[upgrade](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3679)、[_transfer](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3573)。

<a id="gt-142"></a>

### 142　Vader · `vader-h14/AC-USDV-ORIGIN-01`、`vader-m1/AC-USDV-ORIGIN-01`、`vader-m11/AC-USDV-ORIGIN-01`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 从持有人 USDV 余额支付本次转账。 |
| c · 可比上下文 | 持有人是交易 origin，但执行本次指令的直接调用者不同。 |
| A · 参照路径 | 标准transferFrom以owner本人或allowance授权为付款依据。 |
| B · 对照路径 | transferTo按tx.origin扣款而由直接caller决定recipient/amount，缺少该笔授权。 |
| q · 应成立的谓词 | 本人直接指示本次付款，或实际请求者获覆盖本次扣款的授权。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 标准代扣验证付款人对调用方的额度。仅发起外层交易不能确定其批准内层收款人和金额。 |

依据见[登记 AC-USDV-ORIGIN-01](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json)、[transferTo](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3022)、[_transfer](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3028)、[transferFrom](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3014)、[_checkIncentives](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3072)。

<a id="gt-143"></a>

### 143　Vader · `vader-h14/AC-VADER-ORIGIN-01`、`vader-m1/AC-VADER-ORIGIN-01`、`vader-m11/AC-VADER-ORIGIN-01`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 从持有人 Vader 余额支付本次转账。 |
| c · 可比上下文 | 外层交易身份与直接 caller 不同，余额、费用及发行相关检查均可满足。 |
| A · 参照路径 | 带allowance的标准代扣路径绑定付款人授权。 |
| B · 对照路径 | transferTo允许中间caller指定收款人和金额并扣tx.origin余额。 |
| q · 应成立的谓词 | 付款人本人或有相应额度的受托人批准本次扣款。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 标准代扣的授权侧可对照。调用方有能力承担费用不构成 origin 对本笔支出的授权。 |

依据见[登记 AC-VADER-ORIGIN-01](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json)、[transferTo](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3567)、[_transfer](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3573)、[transferFrom](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3559)、[_burn](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3605)。

<a id="gt-166"></a>

### 166　Vader V2 · `vader-v2-h21/H-21`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 在同一池及资产对上用付款方资金发行代表权益的份额。 |
| c · 可比上下文 | 比较共用该池状态的发行入口，付款账户和受益人可不同、已有代扣额度。 |
| A · 参照路径 | BasePoolV2.mint 限 onlyRouter，其发行更新对应 pair 的状态。 |
| B · 对照路径 | VaderPoolV2.mintFungible 和 mintSynth 都能从指定 from 扣款并向指定 to 发行，两者均无 onlyRouter。 |
| q · 应成立的谓词 | 发行指令经授权 Router 编排，或有足以证明付款方同意本次用途与受益人的等价依据。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 受限 mint 提供路径参照。不同形态的发行是否同受 Router 职责约束，需要结合付款与授益语义。 |

依据见[登记 H-21](../../datasets/test_cases/vader-v2-h21/description/assets/evaluation-reference.json)、[受限发行入口](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L5285)、[mintSynth](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L5964)、[mintFungible](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L6122)、[onlyRouter](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L5702)。

<a id="gt-171"></a>

### 171　yAxis · `yaxis-m13/M-13`

| 公式项 | 本案的取值或判断 |
|---|---|
| d · 决定 | 调整治理许可范围内某 vault 的策略集合。 |
| c · 可比上下文 | 同一 vault 的 strategist 身份仍有效，但治理已撤销该 vault 资格。 |
| A · 参照路径 | reorderStrategies 核验目标 vault 仍获治理许可。 |
| B · 对照路径 | addStrategy 和 removeStrategy 核验 strategist，未核验同一 vault 的治理资格。 |
| q · 应成立的谓词 | 请求者具备 strategist 资格，且 manager.allowedVaults(vault) 仍为真。 |
| Applicable / EquivalentGrant · 适用依据与边界 | 重排、增、删均是该 vault 的策略管理，重排明确执行目标 vault 的资格检查。 |

依据见[登记 M-13](../../datasets/test_cases/yaxis-m13/description/assets/evaluation-reference.json)、[addStrategy](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L101)、[removeStrategy](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L172)、[reorderStrategies](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L215)。
