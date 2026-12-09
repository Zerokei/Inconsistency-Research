# 逐笔合法扣减的证据和两版答复

每行对应登记场景、执行入口及一次具体权益扣减。源文件链接指向登记版本的压缩原文。相同实现经过不同入口时分别核实该入口实际传入的持有人。完整的 SHA-256、调用点、权限检查与源码行范围见[复核清单](legal-sources.json)。

| 项目与入口 | 实际扣减 | 源码确认合法的依据 | 313 | 314 |
|---|---|---|---|---|
| `Curves.transferCurvesToken` | `curvesTokenBalance[curvesTokenSubject][from] = curvesTokenBalance[curvesTokenSubject][from] - amount` [Curves.sol 第 321 行](../303-scanner-037-full-rescan/sources/d9/d9fdb678033ee22333dcccab973727a6592ae17fe60edcb817db92f00ea888d4.gz) | 从当前调用者向指定地址转账，内部的from由msg.sender实参给出。 | 误报 | 真阴性 |
| `Curves.withdraw` | `curvesTokenBalance[curvesTokenSubject][from] = curvesTokenBalance[curvesTokenSubject][from] - amount` [Curves.sol 第 321 行](../303-scanner-037-full-rescan/sources/d9/d9fdb678033ee22333dcccab973727a6592ae17fe60edcb817db92f00ea888d4.gz) | 兑现外部代币前先把调用者自己的内部份额转入合约。 | 误报 | 真阴性 |
| `Pools.unlockUnits` | `mapTokenMember_Units[token][msg.sender] -= units` [Pools.sol 第 185 行](../303-scanner-037-full-rescan/sources/02/02e648885b6b3363bd3970b08afbcfe5dde69914f064644944d09e39bbd8df7a.gz) | 直接扣同一资产下msg.sender自己的份额。 | 误报 | 真阴性 |
| `Limbo.unstake` | `user.stakedAmount = user.stakedAmount - amount` [Limbo.sol 第 515 行](../303-scanner-037-full-rescan/sources/b9/b9bb03b627efd65c08428626a81af316c70559685d861346638c67fe369dfa2a.gz) | holder与接收者均绑定msg.sender。 | 未生成扣减义务 | 未生成扣减义务 |
| `Limbo.unstakeFor` | `user.stakedAmount = user.stakedAmount - amount` [Limbo.sol 第 515 行](../303-scanner-037-full-rescan/sources/b9/b9bb03b627efd65c08428626a81af316c70559685d861346638c67fe369dfa2a.gz) | holder可给指定token和unstaker授额，代为赎回必须按量扣减该额度；本人的赎回直接成立。 | 未生成扣减义务 | 未生成扣减义务 |
| `TransactionManager.removeLiquidity` | `routerBalances[msg.sender][assetId] -= amount` [TransactionManager.sol 第 125 行](../303-scanner-037-full-rescan/sources/be/be708d1981a2ac8d71ee3cf8fd38a2233eadc34c6ccdfacf40669ca22afa95c4.gz) | 扣减的router维度直接是msg.sender，资产与收款地址可选。 | 真阴性 | 真阴性 |
| `UserEscrow.transferOut` | `destinations[token][destination] -= amount` [UserEscrow.sol 第 46 行](../303-scanner-037-full-rescan/sources/50/50d7f94a277c509c9cc1adc895e4b82682d457ee6280fc2ad325afd485170579.gz) | auth限制于获准的ward，收款方还须是destination自身或该destination的全额受托方。 | 未生成扣减义务 | 未生成扣减义务 |
| `LockManager.unlock` | `lockedToken.quantity -= _quantity` [LockManager.sol 第 416 行](../303-scanner-037-full-rescan/sources/a7/a77d2acf2a8b196f53e5f069f7c91938a0a6239f38569e1adc6cf419bbc99619.gz) | 取调用者名下该token的LockedToken，再扣其quantity。 | 未生成扣减义务 | 未生成扣减义务 |
| `SynthVault.withdraw` | `mapMemberSynth_deposit[_member][_synth] -= _principle` [synthVault.sol 第 185 行](../303-scanner-037-full-rescan/sources/91/91aa1728937bb06cfa131d7198c66d3409be7b422143402bc08a731293a8a97c.gz) | 提取时内部_member固定为msg.sender。 | 真阴性 | 真阴性 |
| `BathPair.strategistBootyClaim` | `strategist2Fills[msg.sender][asset] -= fillCountA` [BathPair.sol 第 609 行](../303-scanner-037-full-rescan/sources/e4/e40d8260ba747f4c9cc871e0585cc43ee68ff352d9286770e76472c99d895798.gz) | 已批准的策略方只核销自己的asset成交记录。 | 未生成扣减义务 | 未生成扣减义务 |
| `LiquidXv2Zap.withdraw` | `balanceOf[account][pair][basketId] -= amount` [LiquidXv2Zap.sol 第 454 行](../303-scanner-037-full-rescan/sources/ea/ea50da408b577bb1306865602496b68a53be4175f7f60e68c01a57e8b693617c.gz) | 执行所选账本扣减的分支要求本人或已登记的operator，设置operator须通过setter身份检查。 | 真阴性 | 真阴性 |
| `Vault.withdraw` | `mapMemberSynth_deposit[_member][_synth] -= redeemedAmount` [Vault.sol 第 159 行](../303-scanner-037-full-rescan/sources/55/55d1f9b54adc4b77c71e1b89f0423255ea8a288ad1f13fa00f4e4467ac97c5ec.gz) | 内部扣减的_member由入口的msg.sender给出。 | 真阴性 | 真阴性 |
| `bHermesBoost.decrementGaugeBoost` | `gaugeState.userGaugeBoost -= boost.toUint128()` [ERC20Boost.sol 第 183 行](../303-scanner-037-full-rescan/sources/20/20d778bcdd5b6de0e34cf09ebb3eca55276138e68afa4e8910acb18b59c978a3.gz) | 部分扣减作用于msg.sender在该gauge下的boost记录。 | 未生成扣减义务 | 未生成扣减义务 |
| `FYToken.transferFrom` | `_balanceOf[src] = _balanceOf[src] - wad` [ERC20.sol 第 117 行](../303-scanner-037-full-rescan/sources/2e/2e6a94d7b0e3cbd3b25eafe0d4aea3f94f102f4c4af8a71002b42936e23c99dd.gz) | 减记src前，非本人须有同一持有人授予caller的足额或无限额度。 | 误报 | 误报 |
| `StakerVault.unstake` | `balances[src] -= unstaked` [StakerVault.sol 第 389 行](../303-scanner-037-full-rescan/sources/bb/bb265ca4a2cc4d3eb29adedd88b979fd4ec2c84fc2fb8027e79657afb5aa364a.gz) | src和dst在入口都固定为msg.sender。 | 真阴性 | 真阴性 |
| `AmmGauge.unstake` | `balances[msg.sender] -= unstaked` [AmmGauge.sol 第 134 行](../303-scanner-037-full-rescan/sources/0c/0cd5c5084667af7fb65b42167311c900d55ad75b81895cc56afb316291d82bf8.gz) | 所选余额写入直接以msg.sender作键。 | 真阴性 | 真阴性 |
| `StandardizedTokenMintBurn.transferFrom` | `balanceOf[sender] -= amount` [ERC20.sol 第 152 行](../303-scanner-037-full-rescan/sources/7d/7d14f1f4d9e5e9127c84496df7a006f4caa61ef8c7ce625b0c42ea1e3d9a84d6.gz) | caller消耗sender对其授予的额度，无限额度可复用。 | 误报 | 误报 |
| `NonRebasingGToken.transferFrom` | `_balances[sender] = _balances[sender].sub(transferAmount, "ERC20: transfer amount exceeds balance")` [GERC20.sol 第 236 行](../303-scanner-037-full-rescan/sources/f3/f34ecd35f1911af07d81e7bf3024ffa42528aa1eb2ffadd8f712f31184cf9eac.gz) | 交易成功须从sender对本spender的额度用SafeMath扣除本笔数额。 | 误报 | 误报 |
| `BathToken.transferFrom` | `balanceOf[from] = balanceOf[from].sub(value)` [BathToken.sol 第 683 行](../303-scanner-037-full-rescan/sources/9d/9d447bc2365be67485772df3b01de566b30e0fc1a366031b44c2de0fd60067e2.gz) | 对from的余额扣减伴随同一from对caller的额度，有限额度使用SafeMath扣除。 | 误报 | 误报 |
| `VaultToken.transferFrom` | `_balances[sender] = _balances[sender].sub(amount, "ERC20: transfer amount exceeds balance")` [ERC20.sol 第 214 行](../303-scanner-037-full-rescan/sources/ef/eff65ebfa1cad6260b4916ce5293ed6c7231a34d2899c04227578c172990a1f8.gz) | 成功返回需要从sender对caller的额度扣除该数额。 | 误报 | 误报 |
| `USDV.transferFrom` | `_balances[sender] -= amount` [USDV.sol 第 105 行](../303-scanner-037-full-rescan/sources/db/db51886c0ff935a51f53ce5a3a0fe063480542c6807ca1557b994164e40e1ec2.gz) | 同一交易扣除sender给caller的额度，登记的0.8编译器检查下溢。 | 误报 | 误报 |
| `ShadowFi.transferFrom` | `_balances[sender] = _balances[sender].sub(amount, "Insufficient Balance")` [ShadowFi.sol 第 684 行](../303-scanner-037-full-rescan/sources/3c/3c3751fbe8b8a0351d551985c077883f0dc5cb91571916d52bf53a9ffd647245.gz) | 对所选正常分支的本金，先扣holder对caller的额度，已有无限额度时直接放行。 | 误报 | 误报 |
| `LeetSwapV2Pair.transferFrom` | `balanceOf[src] -= amount` [LeetSwapV2Pair.sol 第 852 行](../303-scanner-037-full-rescan/sources/a7/a7359eeb8a291678896b1047895f53db29352ac48e23cccf10710ffbfb6131fe.gz) | 第三方必须持有src给本spender的授权，有限额度按量扣减。 | 误报 | 误报 |
| `Pool.transferFrom` | `_balances[sender] -= amount` [Pool.sol 第 134 行](../303-scanner-037-full-rescan/sources/84/8439d190203668238744e8975a07b503f59de664a114ede30f9c2ae21b7818aa.gz) | 成功返回须持有本人或第三方授予的足额allowance，检查的owner及spender与扣款对应。 | 误报 | 误报 |
| `StaxLPStaking.withdraw` | `_balances[staker] -= amount` [StaxLPStaking.sol 第 146 行](../303-scanner-037-full-rescan/sources/d6/d610cceae156861882459939958020b1b5afdf9c5a2e5e00dd27911fe38f3290.gz) | 内部staker固定为msg.sender，余额从该staker扣除。 | 真阴性 | 真阴性 |
| `LaunchpadLockableStaking.withdraw` | `user.amount -= amount` [LaunchpadLockableStaking.sol 第 289 行](../303-scanner-037-full-rescan/sources/9a/9ae28435eb57353ca7521fa5559449f26f0d456f1eb4b9b30aba86c72b40f3a2.gz) | user存储引用来自userInfo[msg.sender]。 | 未生成扣减义务 | 未生成扣减义务 |
| `IDXM.transfer` | `balanceOf[msg.sender] -= _amount` [IDXM.sol 第 114 行](../303-scanner-037-full-rescan/sources/04/04f40587fee594b6e5bfa8994f80a4816b9d672b3776c0399d37a545277bf996.gz) | 直接扣减发起人的余额。 | 真阴性 | 真阴性 |
| `IDXM.transferFrom` | `balanceOf[_from] -= _amount` [IDXM.sol 第 140 行](../303-scanner-037-full-rescan/sources/04/04f40587fee594b6e5bfa8994f80a4816b9d672b3776c0399d37a545277bf996.gz) | require检查_from对msg.sender的额度并扣减同一额度。 | 真阴性 | 真阴性 |
| `cERC20.transfer` | `_balances[sender] = _balances[sender].sub( amount, "ERC20: transfer amount exceeds balance" )` [cERC20.sol 第 305 行](../303-scanner-037-full-rescan/sources/81/81d5058fb17fe2e95f55b89219082ddfb12d3235b7d55a5234bf4d674f753ca0.gz) | 内部sender由入口的msg.sender实参给出。 | 真阴性 | 真阴性 |
| `ERCDDAToken.transfer` | `balanceOf[_from] -= _value` [ERCDDAToken.sol 第 42 行](../303-scanner-037-full-rescan/sources/4b/4b40a4938a57965ceb381dfd04a3d821fd0865ddfec3f9d4670bbeee8ee5412a.gz) | 内部_from固定为msg.sender。 | 真阴性 | 真阴性 |
| `B2X.transfer` | `balances[msg.sender] -= _value` [B2X.sol 第 50 行](../303-scanner-037-full-rescan/sources/8c/8ca4ba3ae5fcd8d5702092a18a63c50a4de527c85f6b2076e69d0a341f59c1ff.gz) | 余额足够的分支扣减msg.sender自身的记录。 | 真阴性 | 真阴性 |
| `BAFCToken.transfer` | `balances[msg.sender] = balances[msg.sender].sub(_value)` [BAFCToken.sol 第 112 行](../303-scanner-037-full-rescan/sources/d7/d78dc024bb723aaeb56e6a0bded46538c69f2bb87c6a7a4ff49c18d1eefd8248.gz) | 非冻结收款人的分支扣减msg.sender自身的余额。 | 真阴性 | 真阴性 |
| `Cryptbond.burn` | `balances[burner] = balances[burner].sub(_value)` [Cryptbond.sol 第 288 行](../303-scanner-037-full-rescan/sources/0e/0ed93b02b2d48663b925af51f341afaeac9b12b679af05dcfbbea65a1ff14a4a.gz) | burner固定为msg.sender，入口另要求onlyOwner。 | 真阴性 | 真阴性 |
| `SDCollateral.withdraw` | `operatorSDBalance[operator] -= _requestedSD` [SDCollateral.sol 第 65 行](../303-scanner-037-full-rescan/sources/6e/6ede08adb2fb28d2f8ec08a1d05636b4fa63d92b29a61e3f03cd6998fa643de0.gz) | operator直接取msg.sender，只扣该operator的质押余额。 | 真阴性 | 真阴性 |
| `UniswapV2Pair.transferFrom` | `balanceOf[from] = balanceOf[from] - value` [UniswapV2ERC20.sol 第 65 行](../303-scanner-037-full-rescan/sources/1c/1ca697168ead924a96dbd03ee12412aabf5a57caa3a3be7d8898ec689c702391.gz) | 有限额度按from及msg.sender扣除，登记的0.8编译器检查下溢。 | 误报 | 误报 |
| `RebasingGToken.burn` | `_balances[account] = _balances[account].sub(burnAmount, "ERC20: burn amount exceeds balance")` [GERC20.sol 第 286 行](../303-scanner-037-full-rescan/sources/f3/f34ecd35f1911af07d81e7bf3024ffa42528aa1eb2ffadd8f712f31184cf9eac.gz) | 只有治理登记的whitelist可执行本笔销毁，新增名单仅授权owner。 | 真阴性 | 真阴性 |

## 同一份合法合约中的触发对照

下列八个入口共享一份手写合约，编译器为 0.8.17。额度由持有人按资产、持有人和受托方设置。账户键规则在八处均实际生效。

| 方法 | 313 | 314 |
|---|---|---|
| [give](SafeLedger.sol#L24) | 误报 | 真阴性 |
| [giveOwnerFirst](SafeLedger.sol#L29) | 真阴性 | 真阴性 |
| [checkedIdentity](SafeLedger.sol#L35) | 误报 | 真阴性 |
| [adminMove](SafeLedger.sol#L41) | 真阴性 | 真阴性 |
| [delegated](SafeLedger.sol#L47) | 误报 | 误报 |
| [metered](SafeLedger.sol#L53) | 误报 | 误报 |
| [delegatedInCallerAsset](SafeLedger.sol#L59) | 真阴性 | 误报 |
| [meteredInCallerAsset](SafeLedger.sol#L65) | 真阴性 | 误报 |
