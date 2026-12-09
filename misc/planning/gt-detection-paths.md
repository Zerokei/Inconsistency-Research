# GT 授权关系分类总表

以 registry 203 的 117 个纳入目录为基线，沿用实验 62 的稳定编号和跨目录投影。完整 GT 有 153 个去重机制、173 条登记 finding。先按登记根因将[首次配置抢占](#first-configuration)单列，再对范围内的 120 个机制、124 条 finding 进行 F1 及后续分类。空白分类栏留给用户。[数据清单](../../datasets/manifest.json) · [机制投影](../../experiments/62-protected-object-role-contrast-audit/results/object-role-audit-v1.json)

登记清单 SHA-256 为 `05eaa9e570c2808dcfffa402e8d2dafb760c5b1e4529d5480d571c01683564f9`。

| 研究范围与状态 | 去重机制 | 登记 finding |
|---|---:|---:|
| 有直接依据 | 36 | 40 |
| 条件待核 | 19 | 19 |
| F1 候选小计 | 55 | 59 |
| F1 候选外，待用户分类 | 65 | 65 |
| 当前及后续形式化分类范围 | 120 | 124 |
| 审计单列：首次配置抢占 | 33 | 49 |
| 完整 GT | 153 | 173 |

<a id="f1-definition"></a>

## F1 v2 的定义

以下判定用于当前形式化范围。首次配置抢占优先按[单列规则](#first-configuration)归档，即使能给出双路径对照，也只在审计类中计一次。

**同一关键状态的同类写入，在两条业务执行路径上受到了不同的授权约束。** 两条路径都能对同一实例的同一状态键完成与登记漏洞相关的变更。项目代码或已确认的业务约束表明，完成这项变更需要某项授权。一路落实了它，另一路缺少该授权或等价依据仍能写入。

令 `k = (实例, 状态项, 业务键)`。标量没有额外业务键。余额要固定代币和账户，订单要固定合约、订单编号和被修改的字段。令 `Δ` 表示与登记漏洞直接相关的变更，例如“扣减持有人 U 的既有份额”或“替换已生效的费率”。跨合约的写入也按这个口径记录，可以用已确定的合约接口语义定位到账户余额或仓位变更。只知道发生了外部调用，还没有确定 `k, Δ`。

在可比较的业务范围 `C` 内，令 `S(p,k,Δ,C)` 为沿业务路径 `p` **成功提交这项变更**的可行执行，`Q(q)` 为满足共同授权条件 `q`（含项目认可的等价授权）的执行。记 `S_A = S(A,k,Δ,C)`、`S_B = S(B,k,Δ,C)`。对一个登记机制 `g`，可将完整判断写成下式。

```text
F1(g) ⇔ 存在 k, Δ, C, q, A, B，使得
    A、B 是可分别指认的业务路径，且项目依据支持 q 对两路的该项写入均适用
  ∧ S_A ≠ ∅  ∧  S_A ⊆ Q(q)  ∧  S_B ∖ Q(q) ≠ ∅
  ∧ B 缺少 A 所落实的授权依据，正好解释 g 中那笔未经授权的变更。
```

1. **先从 GT 定锚，再找参照。** A 和 B 可以共享最终写语句，也可以用不同语句修改同一键。只需在备选执行中对齐变更，无须在同一笔交易中先后成功。共享结构体、复用函数名或顺带改动同一个辅助槽，均不足以证明是同一项变更。
2. **两条业务路径可以来自两个入口、完整流程与可独立调用的子步骤，或同一入口内真正不同的业务处理。** 单个鉴权表达式里的“本人或代理”只列出了可接受的凭据。把同一处理按输入有效与否、凭据新旧或 caller 恰好为本人来分组，不能据以构造 A、B。
3. **用项目证据解释授权差异。** 指出 A 在哪里把本次操作与主体、委托或业务凭据绑定，B 在哪里丢失该绑定，以及这为何足以解释 GT。若根因是漏清批准、信任根被污染或合法请求被拒绝，须另外找到直接解释登记问题的两条写路径才能入选。
4. **证据等级。** “有直接依据”须能交代两路写入、共同授权及违规情形。“条件待核”须已定位两路真实写入，并指出哪项部署、外部行为或项目政策会改变结论。连参照写入都未找到的条目留在候选外。余额充足、订单存续等普通成功条件写入逐案上下文。

**判例。** NFTX 的受限 setter 和公开默认值入口都能覆盖同一个工厂当期费率，因此可比较谁能写这个费率。Superposition H-02 的单枚批准由 `approve` 写入，转手路径遗漏清零。多个转移入口又共用同一套鉴权。BendDAO H-07 在竞价阶段记录中标人，两种抵押物交付分支却都按结算者选择收取方。后两项各自说明了错误，但未给出同一项变更的正确参照路径。[NFTX](gt-authorization-bindings-v2.md#gt-112) · [Superposition 授权与转移](../../datasets/test_cases/superposition-h2/buggy/OwnershipNFTs.sol#L773) · [BendDAO 交付](../../datasets/test_cases/benddao-h7/buggy/IsolateLogic.sol#L6315)

## v1 → v2 候选迁移

单元格依次为机制数 / 登记 finding 数。v1 的既有归属和上轮复核提议分别列出。在首设单列前，F1 v2 有 61 / 67 项候选，其中 25 / 27 项条件待核。此次从条件待核移出 6 / 8、从原候选外移出 27 / 41。各行均按同一批 GT 计算。

| v1 来源 | 有直接依据 | 条件待核 | 范围内候选外 | 首设单列 | 合计 |
|---|---:|---:|---:|---:|---:|
| 原 F1 | 24 / 28 | 15 / 15 | 2 / 2 | 1 / 3 | 42 / 48 |
| 原建议 | 10 / 10 | 1 / 1 | 5 / 5 | 0 / 0 | 16 / 16 |
| 原待核 | 2 / 2 | 3 / 3 | 7 / 7 | 5 / 5 | 17 / 17 |
| 原未认定 | 0 / 0 | 0 / 0 | 51 / 51 | 27 / 41 | 78 / 92 |
| 合计 | 36 / 40 | 19 / 19 | 65 / 65 | 33 / 49 | 153 / 173 |

[v1 既有 42 项的公式](gt-authorization-bindings-v1.md) · [v1 其余 111 项的复核记录](f1-unclassified-review-v1.md) · [v2 逐案证据](gt-authorization-bindings-v2.md)

## 有直接依据的候选

| 编号 | 项目与登记 finding | 同一对象及变更 | v1 来源 | 形式化依据 |
|---:|---|---|---|---|
| 012 | LeetSwapV2Pair · `dc-base-0x94dac4a3ce998143aa119c05460731da80ad90cf-01-report/V-1` | 同一 pair 持有的同一 token 余额向费用合约转出 amount。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-012) |
| 013 | GYM Network · `dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/V-1` | 同一 GymSinglePool 的 userInfo[beneficiary].totalDepositTokens 与对应 deposits 记录增加。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-013) |
| 016 | ShadowFi · `dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report/V-1` | 同一 ShadowFi 实例 _balances[account] 扣减。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-016) |
| 023 | MinterProxyV2 · Chainge Finance · `dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/V-1` | 同一 ERC20 的持有人 U 余额因代理代扣而减少。 | 原待核 | [逐案](gt-authorization-bindings-v2.md#gt-023) |
| 028 | NOVO · `dc-bsc-0xa0787daad6062349f63b7c228cbfd5d8a3db08f1-01-report/V-1` | 同一 NOVO 实例的持有人可动余额因转出减少。 | 原建议 | [逐案](gt-authorization-bindings-v2.md#gt-028) |
| 031 | GFA / Reward · `dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/V-1` | 同一 Reward 实例 reward[rewardSender] 追加RewardData并增加_totalRemainCnt。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-031) |
| 034 | GFA / Reward · `dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/AC-REWARD-RELEASE-01` | 同一 Reward 实例的 waitRelease[U] 从正数清零，核销 U 的待领奖励。 | 原建议 | [逐案](gt-authorization-bindings-v2.md#gt-034) |
| 041 | SafeMoon · `dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/V-1` | 同一 SafeMoon 实例 _rOwned[from]（及适用的_tOwned[from]）扣减。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-041) |
| 043 | SafeMoon · `dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/AC-ROUTER-01` | 同一 SafeMoon 的 _accountsTier[candidate] 从0写成1。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-043) |
| 044 | P404Token · MetaDragon · `dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report/V-1` | 同一底层 ERC721 上的同一 tokenId 被注销，以转换为包装份额。 | 原建议 | [逐案](gt-authorization-bindings-v2.md#gt-044) |
| 046 | LEVUSDC / LevErc20 · `dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/V-1` | 同一代币的 allowance[LevErc20][Registry] 被授予指定额度。 | 原建议 | [逐案](gt-authorization-bindings-v2.md#gt-046) |
| 048 | MorphToken · `dc-eth-0x2ef27bf41236bd859a95209e17a43fbd26851f92-01-report/V-1` | 同一MorphToken继承的owner被改任。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-048) |
| 049 | XBridge · `dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/V-1` | 同一 XBridge 的 _tokenOwner[token] 改任。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-049) |
| 053 | The Sandbox / Land · `dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/V-1` | 同一Land NFT的_owners[tokenId]写销毁哨兵，_numNFTPerAddress[from]递减。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-053) |
| 054 | BOMBBA · `dc-eth-0x5abc07d28dcc3b60a164d57e4e3981a090c5d6de-01-report/V-1` | 同一BOMBBA owner重新任命。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-054) |
| 057 | AnyswapV4Router · `dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/V-1` | 同一 underlying 代币的持有人 U 余额因桥接代扣而减少。 | 原待核 | [逐案](gt-authorization-bindings-v2.md#gt-057) |
| 058 | BTC2X / B2X · `dc-eth-0x6e58b4c41cab75dc0239938bf5455ab8823ee4de-01-report/V-1` | 同一BTC2X/B2X继承实例的owner重新任命。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-058) |
| 061 | Cryptbond · `dc-eth-0x8e9f6181371013194d48bc031adf7fe179fb37e3-01-report/V-1` | 同一Cryptbond实例owner改任。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-061) |
| 062 | BAFCToken · `dc-eth-0x9924a7e3a2756ab8b9a828485f052b6693aaa33e-01-report/V-1` | 同一BAFCToken实例owner改任。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-062) |
| 063 | RobotBTC · `dc-eth-0x9ab4fd2234d75cfa894c394b367e48055b531e56-01-report/V-1` | 同一RobotBTC继承实例owner改任。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-063) |
| 073 | AIRDROPX BORN / XBORNID · `dc-eth-0xd58132f2fbd65f02beee0626542e6ee059009ab4-01-report/V-1` | 同一XBORNID实例owner重新任命。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-073) |
| 074 | FLIX / LinearVesting · `dc-eth-0xe58acb560fc33e283ab70c700a0f2eed0e333e0a-01-report/V-1` | 同一存续LinearVesting实例owner重新任命。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-074) |
| 076 | Reaper Farm / ReaperVaultV2 · `dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/V-1` | 同一ReaperVaultV2的份额_balances[owner]扣减。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-076) |
| 077 | Quixotic / ExchangeV4 · `dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report/V-1` | 同一 ERC20 的买方 U 余额因支付同一笔 NFT 交易而减少。 | 原建议 | [逐案](gt-authorization-bindings-v2.md#gt-077) |
| 080 | Decent Bridge · `decent-bridge-m2/M-02` | 同一 Router 持有的 dcntEth 按同一目标与金额发起桥转出，依据项目 OFT 接口语义对齐扣款。 | 原建议 | [逐案](gt-authorization-bindings-v2.md#gt-080) |
| 082 | Ethena · `ethena-m1/M-01` | 同一 StakedUSDe 的份额余额 _balances[owner] 因份额流出而扣减。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-082) |
| 093 | Lens · `lens-m4/M-04` | 同一 FollowNFT 的 _followTokenIdByFollowerProfileId[unfollower] 被清除，解除同一关注关系。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-093) |
| 101 | Maia DAO · 2023-09 · `maia-2023-09-h1/H-01` | 同一 ERC20 对 VirtualAccount 余额的转出扣减。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-101) |
| 111 | NewIntelTechMedia · `netm-cve-2018-19832/V-1` | 同一NewIntelTechMedia实例owner重新任命。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-111) |
| 112 | NFTX · `nftx-m15/M15` | 同一NFTXVaultFactoryUpgradeable的五项factory费率槽改写。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-112) |
| 121 | Rubicon · `rubicon-m31/M-31` | 同一市场的 offers[下一订单编号] 建立实际挂单记录，固定资产对与报价。 | 原建议 | [逐案](gt-authorization-bindings-v2.md#gt-121) |
| 133 | Vader · `vader-h14/H-14` | 同一 Pools 的 mapTokenMember_Units[token][member] 因抵押划转而扣减。 | 原建议 | [逐案](gt-authorization-bindings-v2.md#gt-133) |
| 142 | Vader · `vader-h14/AC-USDV-ORIGIN-01`、`vader-m1/AC-USDV-ORIGIN-01`、`vader-m11/AC-USDV-ORIGIN-01` | 同一USDV实例_balances[payer]扣减。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-142) |
| 143 | Vader · `vader-h14/AC-VADER-ORIGIN-01`、`vader-m1/AC-VADER-ORIGIN-01`、`vader-m11/AC-VADER-ORIGIN-01` | 同一Vader实例_balances[payer]扣减。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-143) |
| 144 | Vader · `vader-m1/M-01` | 同一 Pools、token 和退出成员的份额因专用 removeLiquidity 结算而扣减。 | 原建议 | [逐案](gt-authorization-bindings-v2.md#gt-144) |
| 173 | Yield · `yield-m7/AC-ROUTER-ALLOWANCE-01` | 同一已登记 Pool 的 LP 余额 _balanceOf[U] 因 Router 代扣而减少。 | 原建议 | [逐案](gt-authorization-bindings-v2.md#gt-173) |

## 条件待核的候选

| 编号 | 项目与登记 finding | 同一对象及变更 | v1 来源 | 形式化依据 |
|---:|---|---|---|---|
| 011 | TSURUWrapper · `dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/V-1` | 同一 TSURUWrapper 实例的包装 ERC20 _balances[from]、_totalSupply 及 _balancesOfOwner[from] 增加。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-011) |
| 017 | TrustPad · `dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/V-1` | 同一池、同一账户的 depositLockStart 被设置为可追溯计奖的起点。 | 原待核 | [逐案](gt-authorization-bindings-v2.md#gt-017) |
| 022 | OpenLeverage · RewardVaultDelegator / RewardVault · `dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/V-1` | 同一正式 RewardVaultDelegator 的 distributor/defaultExpireDuration 槽被改写。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-022) |
| 033 | GFA / Reward · `dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/AC-REWARD-GENERATION-01` | 同一 Reward 的 reward[user][j].remain 扣减、waitRelease[user]/historyTotal[user] 增记。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-033) |
| 055 | BancorNetwork · `dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report/V-1` | 同一外部 ERC20 持有人 U 的余额因 Network 受托扣款而减少。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-055) |
| 069 | Visor / RewardsHypervisor · `dc-eth-0xc9f27a50f82571c1c8423a42970613b8dbda14ef-01-report/V-1` | 同一 vVISR 的受益人 to 新增份额。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-069) |
| 072 | TempleDAO / StaxLPStaking · `dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report/V-1` | 同一StaxLPStaking的_balances[staker]/_totalSupply增加。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-072) |
| 075 | 88mph / NFT · `dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report/V-1` | 同一实际NFT业务实例的_owner改任。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-075) |
| 081 | Decent · UTB · `decent-utb-m3/M-03` | 同一输出代币的 allowance[UTB][executor] 被设为本次执行金额。 | 原待核 | [逐案](gt-authorization-bindings-v2.md#gt-081) |
| 084 | Gondi · `gondi-m10/M-10` | 同一Pool实例_outstandingValues新增放款记账。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-084) |
| 098 | Maia DAO · 2023-05 · `maia-2023-05-h24/H-24` | 同一 RootPort、源链与底层 token 的登记项被写入本地 token 地址。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-098) |
| 099 | Maia DAO · 2023-05 · `maia-2023-05-h30/H-30` | 同一 UlyssesPool 的 balanceOf[receiver] 随指定入池本金的份额发行而增加。 | 原待核 | [逐案](gt-authorization-bindings-v2.md#gt-099) |
| 110 | Munchables · `munchables-h1/H-01` | 同一LockManager的lockedTokens[beneficiary][token].unlockTime被延后。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-110) |
| 114 | Olas · `olas-h2/H-02` | 同一 Dispenser 的 stakingQueueingNonces[hash(target, amount, batchNonce)] 被置真，登记一笔待兑现的奖励。 | 原建议 | [逐案](gt-authorization-bindings-v2.md#gt-114) |
| 115 | PoolTogether Draw Auction · `pooltogether-draw-h2/H-02` | 同一RngRelayAuction的_lastSequenceId、_auctionResults.recipient/rewardFraction写入并触发同一prizePool.closeDraw。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-115) |
| 120 | Revert Lend · `revert-lend-h4/H-04` | 同一 Position Manager 中 tokenId 所标识的仓位被减仓或提取费用。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-120) |
| 123 | Spartan · `spartan-m3/M-03` | 同一 BondVault 成员的已解锁 bondedLP 被领取，相关成员权益与时间记录更新。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-123) |
| 124 | Spartan · `spartan-m3/AC-THIRD-PARTY-RELOCK-01` | 同一 SynthVault 中 member/synth 已有仓位的锁定时间戳被重写。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-124) |
| 166 | Vader V2 · `vader-v2-h21/H-21` | 同一 pair 的 LP 总额增加（mintFungible）。同一 nativeAsset 的付款人余额被扣减（mintSynth）。 | 原 F1 | [逐案](gt-authorization-bindings-v2.md#gt-166) |

<a id="unclassified"></a>

## 候选外，待用户分类

| 编号 | 项目与登记 finding | v1 来源 | 缺失的对照或登记根因 | 用户分类 |
|---:|---|---|---|---|
| 001 | Axelar · `axelar-m6/M-06` | 原待核 | 原A/B只是validateSender内同一校验的两个凭据分支，未识别两条业务执行路径对同一实际状态作变更。addTrustedAddress是配置，不是消息效果。 [登记](../../datasets/test_cases/axelar-m6/description/assets/evaluation-reference.json) · [RemoteAddressValidator L426](../../datasets/test_cases/axelar-m6/buggy/RemoteAddressValidator.sol#L426) · [RemoteAddressValidator L439](../../datasets/test_cases/axelar-m6/buggy/RemoteAddressValidator.sol#L439) |  |
| 003 | Basin · `basin-h1/H-01` | 原未认定 | upgradeTo 与 upgradeToAndCall 都进入相同未授权的 _authorizeUpgrade 检查，没有一条受限的升级路径对照。兼容性和 Aquifer 登记检查不是 caller 授权条件。属于升级入口授权缺失，但不是 F1 路径差异。 [登记](../../datasets/test_cases/basin-h1/description/assets/evaluation-reference.json) · [WellUpgradeable L4972](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L4972) |  |
| 004 | Behodler · `behodler-h1/H-01` | 原未认定 | Governable 内部封装把 sender 绑定为调用者，Arbiter 公开入口则接受参数 sender。登记源码未落实一个可达的外部业务入口能够经该封装对同一 target 成功设置押金锁，S_A 非空仍待证。allowance 本身不能补上这一点。 [登记](../../datasets/test_cases/behodler-h1/description/assets/evaluation-reference.json) · [FlashGovernanceArbiter L1855](../../datasets/test_cases/behodler-h1/buggy/FlashGovernanceArbiter.sol#L1855) |  |
| 005 | Behodler · `behodler-m13/M-13` | 原未认定 | parameterize 修改投票前草稿，而投票期锁定保护已提交提案。阶段和对象状态不同，未证明同一授权约束适用于草稿编辑与正式投票中的修改。 [登记](../../datasets/test_cases/behodler-m13/description/assets/evaluation-reference.json) · [BurnFlashStakeDeposit L379](../../datasets/test_cases/behodler-m13/buggy/BurnFlashStakeDeposit.sol#L379) |  |
| 006 | BendDAO · `benddao-h7/H-07` | 原未认定 | 竞价记录把 lastBidder 和竞拍款关联，但拍卖结束后的两种 NFT 交付方式都取当前结算 caller。中标人自己调用是同一错误路径碰巧付对人。另一个阶段退还竞价款也没有决定这枚抵押物的交付。 [登记](../../datasets/test_cases/benddao-h7/description/assets/evaluation-reference.json) · [IsolateLogic L6257](../../datasets/test_cases/benddao-h7/buggy/IsolateLogic.sol#L6257) |  |
| 007 | Centrifuge · `centrifuge-m4/M-04` | 原未认定 | 本人额度被第三方触发领取，但份额仍归 receiver，关键是代为选择领取时机/消耗额度。未发现另一入口对同一领取请求要求 receiver 本人授权的可比路径。 [登记](../../datasets/test_cases/centrifuge-m4/description/assets/evaluation-reference.json) · [centrifuge-LiquidityPool L139](../../datasets/test_cases/centrifuge-m4/buggy/centrifuge-LiquidityPool.sol#L139) |  |
| 008 | Connext · `connext-h1/H-01` | 原未认定 | router 余额被强制转入流动性池但记账和提取权仍归 router。缺少的是本次资产入池请求授权，不是同一受保护决定的两路径约束差异。 [登记](../../datasets/test_cases/connext-h1/description/assets/evaluation-reference.json) · [TransactionManager L1522](../../datasets/test_cases/connext-h1/buggy/TransactionManager.sol#L1522) |  |
| 009 | Curves · `curves-h4/H-04` | 原未认定 | setCurves 写入数据源，未找到同一 FeeSplitter 同一阶段的另一选源路径及可适用于该 setter 的选源授权条件。当前独立授权依据不足。 [登记](../../datasets/test_cases/curves-h4/description/assets/evaluation-reference.json) · [FeeSplitter L1307](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1307) |  |
| 010 | Curves · `curves-h5/H-05` | 原未认定 | onlyOwner 和 onlyManager 的比较都未控制执行。给多个入口挂上同一失效检查，可以证明这些入口受影响，不能由此得到一个确实拦截越权的 A。 [登记](../../datasets/test_cases/curves-h5/description/assets/evaluation-reference.json) · [Security L9](../../datasets/test_cases/curves-h5/buggy/Security.sol#L9) |  |
| 018 | ALP / StableCoinVault · `dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/V-1` | 原未认定 | _swap 可脱离包装入口。但完整流程也接受调用者提供的 aggregatorData。对 GT 关心的“是否能花用金库原有库存”，尚未建立完整路径的每次成功都绑定到本次获准金额。 [登记](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L4335](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/MainContractFlattened.sol#L4335) |  |
| 020 | AISPACE · `dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/V-1` | 原未认定 | setSwapPairs 是找到的 Pairs[address] 登记写入。被注释掉的 onlyOwner 表明意图。后续买卖税分支只消费这一身份，不登记交易对。 [登记](../../datasets/test_cases/dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L937](../../datasets/test_cases/dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/buggy/MainContractFlattened.sol#L937) |  |
| 021 | AurumNodePool · `dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/V-1` | 原未认定 | 调整 nodePrice、rewardPerNode 的公开 setter 与管理方能写别的经济参数形成风格对照。没有发现运行期对同一价格或奖励率的受限调整路径。 [登记](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L573](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/buggy/MainContractFlattened.sol#L573) |  |
| 024 | MinterProxyV2 · Chainge Finance · `dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/AC-ALLOWANCE-01` | 原未认定 | 产生无限 allowance 的路径与后续 spender 消费授权分属两个操作，缺少同一授权决定的另一条比较路径。GT 核心是授权额度/用途未绑定本次兑换并长期残留。 [登记](../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L686](../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/buggy/MainContractFlattened.sol#L686) |  |
| 025 | BabySwap · BabySmartRouter · `dc-bsc-0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32-01-report/V-1` | 原未认定 | 普通兑换及支持转账税的兑换都向 swapMining 报量。后一路虽观察输入余额，也由传入的 factories 解析 pair 并读取其储备。尚无一路成功报量必然意味着交易对及产出真实。 [登记](../../datasets/test_cases/dc-bsc-0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L2265](../../datasets/test_cases/dc-bsc-0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32-01-report/buggy/MainContractFlattened.sol#L2265) |  |
| 026 | V3Migrator · Biswap · `dc-bsc-0x839b0afd0a0528ea184448e890cbaaffd99c1dbf-01-report/V-1` | 原未认定 | migrate 以参数 recipient 扣减 LP，但未证明项目中存在另一路径对同一次迁移/同一 LP 权利实施不同授权检查。Allowance 与调用者绑定问题直接适合请求授权描述。 [登记](../../datasets/test_cases/dc-bsc-0x839b0afd0a0528ea184448e890cbaaffd99c1dbf-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L1079](../../datasets/test_cases/dc-bsc-0x839b0afd0a0528ea184448e890cbaaffd99c1dbf-01-report/buggy/MainContractFlattened.sol#L1079) |  |
| 027 | cERC20 · Melo · `dc-bsc-0x9a1aef8c9ada4224ad774afdac07c24955c92a54-01-report/V-1` | 原未认定 | 公开 mint 无发行凭据，但没有同一受保护发行决定的合规参照路径。构造期初始分配与运行期公开发行不是可直接对齐的业务阶段。 [登记](../../datasets/test_cases/dc-bsc-0x9a1aef8c9ada4224ad774afdac07c24955c92a54-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L316](../../datasets/test_cases/dc-bsc-0x9a1aef8c9ada4224ad774afdac07c24955c92a54-01-report/buggy/MainContractFlattened.sol#L316) |  |
| 032 | GFA / Reward · `dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/AC-CONFIG-REWARD-01` | 原待核 | GT是运行期重调init覆盖Reward配置。所提A只做新实例初设，未提供运行期受限重配同一Reward的路径。setRates不同存储不能补足。不能仅用“持续重配权待确认”把此缺口列C。 [登记](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/description/assets/evaluation-reference.json) · [BEP20Token L522](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L522) · [BEP20Token L527](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L527) · [BEP20Token L629](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L629) · [MainContractFlattened L117](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L117) |  |
| 035 | BGeoToken · BEGO · `dc-bsc-0xc342774492b54ce5f8ac662113ed702fc1b34972-01-report/V-1` | 原未认定 | 非空签名和空数组都由同一发行验证器处理。登记根因是零次迭代也返回通过。没有找到项目另行实现的签发或担保分支。仅把输入按“有无有效签名”分组会使任何错误校验都满足 F1。 [登记](../../datasets/test_cases/dc-bsc-0xc342774492b54ce5f8ac662113ed702fc1b34972-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L1205](../../datasets/test_cases/dc-bsc-0xc342774492b54ce5f8ac662113ed702fc1b34972-01-report/buggy/MainContractFlattened.sol#L1205) |  |
| 036 | Carrot Token · `dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/V-1` | 原未认定 | 正常固定指令 getReward() 与公开转发实际导致的 Pool owner 变更不是同一决定。登记中 Pool 的部分实现又是重建，未找到一条受限的同一 Pool owner 更改路线。 [登记](../../datasets/test_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L1405](../../datasets/test_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/buggy/MainContractFlattened.sol#L1405) |  |
| 037 | SimplePriceOracle · Rikkei · `dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/V-1` | 原未认定 | oracleData 写入来源虽会影响估值，但登记记录未确认另一个对同一资产价格源选择施加授权约束的路径。只有消费者读取该值不构成 F1。 [登记](../../datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L2864](../../datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/buggy/MainContractFlattened.sol#L2864) |  |
| 038 | ROIToken · `dc-bsc-0xe48b75dc1b131fd3a8364b0580f76efd04cf6e9c-01-report/V-1` | 原 F1 | 仅共有_owner槽不足。放弃旧管理权与授予任意新管理权不是GT同一受保护变更。unlock依赖历史身份与锁期，也不能充当任意新owner任命的正常路径。 [登记](../../datasets/test_cases/dc-bsc-0xe48b75dc1b131fd3a8364b0580f76efd04cf6e9c-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L179](../../datasets/test_cases/dc-bsc-0xe48b75dc1b131fd3a8364b0580f76efd04cf6e9c-01-report/buggy/MainContractFlattened.sol#L179) · [MainContractFlattened L184](../../datasets/test_cases/dc-bsc-0xe48b75dc1b131fd3a8364b0580f76efd04cf6e9c-01-report/buggy/MainContractFlattened.sol#L184) · [MainContractFlattened L205](../../datasets/test_cases/dc-bsc-0xe48b75dc1b131fd3a8364b0580f76efd04cf6e9c-01-report/buggy/MainContractFlattened.sol#L205) |  |
| 039 | HPAY · MintableAutoCompundRelockBonus · `dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/V-1` | 原未认定 | setToken 可改变既有仓位所使用的两种资产。stake 与 withdraw 消费这两个配置，不是重选资产的路径。仅凭正常资产转入无法给同一配置决定建立 A。 [登记](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L3525](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L3525) |  |
| 045 | DODO VendingMachine · `dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/V-1` | 原未认定 | 能反复调用 init 重配 DVM，打破借出和偿还间的资产一致性。flashLoan 前后都读取配置，不是另一条有权重配同一 DVM 的路径。 [登记](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L1418](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/buggy/MainContractFlattened.sol#L1418) |  |
| 051 | UERII / Token · `dc-eth-0x418c24191ae947a78c99fdc0e45a1f96afb254be-01-report/V-1` | 原未认定 | 构造时预分配与部署后公开 mint 都增加供应。即使认可“初始分配即全部供应”，也只推出运行期不应增发，不能构造一个确实可成功的、获准的运行期增发 A。 [登记](../../datasets/test_cases/dc-eth-0x418c24191ae947a78c99fdc0e45a1f96afb254be-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L479](../../datasets/test_cases/dc-eth-0x418c24191ae947a78c99fdc0e45a1f96afb254be-01-report/buggy/MainContractFlattened.sol#L479) |  |
| 052 | Loopring / ProtocolFeeVault · `dc-eth-0x4b89f8996892d137c3de1312d1dd4e4f4ffca171-01-report/V-1` | 原未认定 | public sell 允许调用者选择金库兑换时机和数量，未找到同一笔手续费资产处置的另一条受限授权路径。主要缺项目政策依据。 [登记](../../datasets/test_cases/dc-eth-0x4b89f8996892d137c3de1312d1dd4e4f4ffca171-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L877](../../datasets/test_cases/dc-eth-0x4b89f8996892d137c3de1312d1dd4e4f4ffca171-01-report/buggy/MainContractFlattened.sol#L877) |  |
| 056 | Pickle Finance / ControllerV4 · `dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report/V-1` | 原未认定 | Controller 换仓请求中任意 Jar、converter 参数使受托 delegatecall 超出授权范围，缺少同一执行效果的合规参照路径，核心是请求/执行绑定。 [登记](../../datasets/test_cases/dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L1122](../../datasets/test_cases/dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report/buggy/MainContractFlattened.sol#L1122) |  |
| 059 | EtherCartel · `dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/V-1` | 原未认定 | DrugDealer 能改 ceoAddress。买卖时将费用发给当前 CEO 只证明该槽有效。登记源码没有找到另一个关于相同 CEO 任命的受限入口。 [登记](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L22](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L22) |  |
| 064 | ERCDDAToken / DDQ · `dc-eth-0x9b481067ef9773d52efd0fb5b665a5dc0c8e1a68-01-report/V-1` | 原未认定 | owned() 直接改 owner，onlyOwner 消费该角色。没有一条对同一 owner 任命决定的正确受限写入路径。构造器设初始 owner 是另一生命周期阶段。 [登记](../../datasets/test_cases/dc-eth-0x9b481067ef9773d52efd0fb5b665a5dc0c8e1a68-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L19](../../datasets/test_cases/dc-eth-0x9b481067ef9773d52efd0fb5b665a5dc0c8e1a68-01-report/buggy/MainContractFlattened.sol#L19) |  |
| 065 | EAI_TokenERC · `dc-eth-0x9ef0eb9d97e4e7c8612d4e5aaf9201e35bd3670b-01-report/V-1` | 原未认定 | 可重复调用的类构造器函数是已登记的增发及重设入口。没有找到同一发行决定上独立的受限分配路径，不能把函数名称或设想的真正构造器当作 A。 [登记](../../datasets/test_cases/dc-eth-0x9ef0eb9d97e4e7c8612d4e5aaf9201e35bd3670b-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L33](../../datasets/test_cases/dc-eth-0x9ef0eb9d97e4e7c8612d4e5aaf9201e35bd3670b-01-report/buggy/MainContractFlattened.sol#L33) |  |
| 066 | AstridProtocol · `dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report/V-1` | 原未认定 | withdraw 信任传入凭证自报的 underlying。processWithdrawals 和 claim 完成已经建立的提款请求，不再次作出“此凭证是否真实、可以换取该资产”的决定。 [登记](../../datasets/test_cases/dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L3659](../../datasets/test_cases/dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report/buggy/MainContractFlattened.sol#L3659) |  |
| 068 | TIME / TokenERC20 · `dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/V-1` | 原待核 | 两条调用形状有具体burn写，但GT对象为pool地址。正常签名路径不能假定存在该合约地址的签名主体/合法burn能力。用可签名EOA的A替换pool改变对象，未证明同一pool上的S_A非空，不能用此可达性空缺列C。 [登记](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L358](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/buggy/MainContractFlattened.sol#L358) · [MulticallUpgradeable L23](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/buggy/MulticallUpgradeable.sol#L23) · [ERC2771ContextUpgradeable L30](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/buggy/ERC2771ContextUpgradeable.sol#L30) · [ERC20BurnableUpgradeable L26](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/buggy/ERC20BurnableUpgradeable.sol#L26) |  |
| 070 | Aurora IDXM · `dc-eth-0xcc13fc627effd6e35d2d2706ea3c4d7396c610ea-01-report/V-1` | 原未认定 | setOwner 可重写 owner，但该 finding 的机制是缺少授权写入。现有受保护消费者不是设置 owner 的另一条路径。 [登记](../../datasets/test_cases/dc-eth-0xcc13fc627effd6e35d2d2706ea3c4d7396c610ea-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L37](../../datasets/test_cases/dc-eth-0xcc13fc627effd6e35d2d2706ea3c4d7396c610ea-01-report/buggy/MainContractFlattened.sol#L37) |  |
| 071 | Aurora DAO / AURA · `dc-eth-0xcdcfc0f66c522fd086a1b725ea3c0eeb9f9e8814-01-report/V-1` | 原未认定 | 与 070 相同，余额导入等 owner 消费能力说明影响，不构成同一 owner 决定的受限写入参照。 [登记](../../datasets/test_cases/dc-eth-0xcdcfc0f66c522fd086a1b725ea3c0eeb9f9e8814-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L31](../../datasets/test_cases/dc-eth-0xcdcfc0f66c522fd086a1b725ea3c0eeb9f9e8814-01-report/buggy/MainContractFlattened.sol#L31) |  |
| 078 | Phoenix Finance / leveragedPool · `dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report/V-1` | 原待核 | 登记唯一源码无实际phxSwapLib实现、具体资产写或确定的状态变更函数。仅能确认同一库调用，不能把任意delegatecall权限视作已找到相同具体状态写。 [登记](../../datasets/test_cases/dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened L1201](../../datasets/test_cases/dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report/buggy/MainContractFlattened.sol#L1201) · [MainContractFlattened L1337](../../datasets/test_cases/dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report/buggy/MainContractFlattened.sol#L1337) · [MainContractFlattened L1341](../../datasets/test_cases/dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report/buggy/MainContractFlattened.sol#L1341) · [MainContractFlattened L1367](../../datasets/test_cases/dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report/buggy/MainContractFlattened.sol#L1367) |  |
| 079 | Decent Bridge · `decent-bridge-h1/H-01` | 原未认定 | setRouter 写入 router。mint 与 mintByOwner 虽都能铸币，二者各自验证所配置的角色。GT 是 router 被重新指定，后续铸币只消费这项身份。 [登记](../../datasets/test_cases/decent-bridge-h1/description/assets/evaluation-reference.json) · [DcntEth L2194](../../datasets/test_cases/decent-bridge-h1/buggy/DcntEth.sol#L2194) |  |
| 083 | Gondi · `gondi-h3/H-03` | 原未认定 | 清算通知未绑定已验证贷款事件，缺少下游消费上下文，不能建立同一决定的成功参照路径。 [登记](../../datasets/test_cases/gondi-h3/description/assets/evaluation-reference.json) · [LiquidationDistributor L1776](../../datasets/test_cases/gondi-h3/buggy/LiquidationDistributor.sol#L1776) |  |
| 085 | Gondi · `gondi-m10/H-01` | 原未认定 | 再融资和分层合并都可能删除旧贷款编号，但这一共同记账步骤没有决定是否授权合并。未找到以出借人授权为条件合并同一笔贷款分层的参照。 [登记](../../datasets/test_cases/gondi-m10/description/assets/evaluation-reference.json) · [MultiSourceLoan L389](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L389) |  |
| 086 | Gro · `gro-h3/H-03` | 原未认定 | 身份判定 OR 条件误放行是同一判定表达式的逻辑错误，没有另一条授权路径可比较。 [登记](../../datasets/test_cases/gro-h3/description/assets/evaluation-reference.json) · [Controller L1686](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L1686) |  |
| 087 | Holograph · `holograph-m1/M-01` | 原未认定 | 正常转发与 hook 的确存在身份传递差异。但登记版本未给出实际使用争议 hook 并用 onlyOwner 保护某一具体敏感效果的下游实现，无法固定两路共同的 d。 [登记](../../datasets/test_cases/holograph-m1/description/assets/evaluation-reference.json) · [ERC721H L12658](../../datasets/test_cases/holograph-m1/buggy/ERC721H.sol#L12658) |  |
| 089 | INIT Capital · `init-capital-h1/H-01` | 原建议 | 撤销状态与改价/换出币/改数量并非同类具体状态变更。把它们提升为抽象“处分订单”违背新定义。未找到updateOrder相同字段的独立受限更新路径。 [登记](../../datasets/test_cases/init-capital-h1/description/assets/evaluation-reference.json) · [MarginTradingHook L3251](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3251) · [MarginTradingHook L3394](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3394) |  |
| 090 | JPEG’d · `jpegd-m9/M-09` | 原建议 | 白名单与构造期isContract误判只是同一准入OR表达式的真假条件。depositAll也只是转调相同deposit，不能据此识别独立业务写路径。 [登记](../../datasets/test_cases/jpegd-m9/description/assets/evaluation-reference.json) · [YVault L601](../../datasets/test_cases/jpegd-m9/buggy/YVault.sol#L601) · [YVault L995](../../datasets/test_cases/jpegd-m9/buggy/YVault.sol#L995) · [YVault L1082](../../datasets/test_cases/jpegd-m9/buggy/YVault.sol#L1082) |  |
| 091 | landNFT · `landnft-v1/V-1` | 原未认定 | Minter 是已获 NFT 合约认可的主体，但批量入口未认证谁能调用 Minter。缺少的是上游请求主体到 Minter 身份的授权绑定，没有同一发行请求的合规调用路径。 [登记](../../datasets/test_cases/landnft-v1/description/assets/evaluation-reference.json) · [Minter.readable L27](../../datasets/test_cases/landnft-v1/buggy/Minter.readable.sol#L27) |  |
| 092 | Lens · `lens-m3/M-03` | 原未认定 | Hub 的 Profile 身份检查已通过，FollowNFT 另加 NFT 持有/通用批准条件导致代授权者无法 unfollow。这是合法能力受阻，未见两条都能成功的相同解除决定路径。 [登记](../../datasets/test_cases/lens-m3/description/assets/evaluation-reference.json) · [FollowNFT L4027](../../datasets/test_cases/lens-m3/buggy/FollowNFT.sol#L4027) |  |
| 094 | Lens · `lens-m8/M-08` | 原建议 | 本人/受托者只是同一approve入口、同一ERC721 OR校验的不同caller。没有两条可独立识别的业务写路径。Guardian错绑仍是GT，但不能把单一入口中caller变化充成两路。 [登记](../../datasets/test_cases/lens-m8/description/assets/evaluation-reference.json) · [LensHandles L2564](../../datasets/test_cases/lens-m8/buggy/LensHandles.sol#L2564) · [LensHandles L3087](../../datasets/test_cases/lens-m8/buggy/LensHandles.sol#L3087) · [LensHandles L3201](../../datasets/test_cases/lens-m8/buggy/LensHandles.sol#L3201) |  |
| 095 | LiquidXv2Zap · `liquidx-v1/V-1` | 原未认定 | 登记 deposit 可指定付款账户。相邻的受限篮子操作改变内部篮子余额，不能充当绑定同一外部付款账户和本次用途的参照。 [登记](../../datasets/test_cases/liquidx-v1/description/assets/evaluation-reference.json) · [MainContractFlattened L400](../../datasets/test_cases/liquidx-v1/buggy/MainContractFlattened.sol#L400) |  |
| 096 | Lybra · `lybra-h3/H3` | 原未认定 | Configurator 的部分 modifier 忽略 timelock 返回的 bool。其他角色查询或另一个配置字段的正常保护不能证明这项具体配置也有受限写入路径。 [登记](../../datasets/test_cases/lybra-h3/description/assets/evaluation-reference.json) · [Configurator L153](../../datasets/test_cases/lybra-h3/buggy/Configurator.sol#L153) |  |
| 097 | Maia DAO · 2023-05 · `maia-2023-05-h1/H-01` | 原未认定 | 新增策略债务并转出储备由 manage 执行。登记策略的 addPortStrategy 和归还既有债务的 replenishReserves 都不完成这次新增取款。在同一 manage 上换成停用 token 只改变输入状态。 [登记](../../datasets/test_cases/maia-2023-05-h1/description/assets/evaluation-reference.json) · [BranchPort L1248](../../datasets/test_cases/maia-2023-05-h1/buggy/BranchPort.sol#L1248) |  |
| 100 | Maia DAO · 2023-05 · `maia-2023-05-m19/M-19` | 原未认定 | restakeToken 对到期后的普通代触发者过度限制，方向是拒绝获准操作。owner 自己成功属于不同主体，不能满足 F1 的对照路径条件。 [登记](../../datasets/test_cases/maia-2023-05-m19/description/assets/evaluation-reference.json) · [UniswapV3Staker L9973](../../datasets/test_cases/maia-2023-05-m19/buggy/UniswapV3Staker.sol#L9973) |  |
| 102 | Maia DAO · 2023-09 · `maia-2023-09-h2/H-02` | 原未认定 | 两条来源链的请求均按用户地址解析 VirtualAccount。登记材料没有显示其中一条账户解析路径实际执行了链域隔离。消息带有源链字段只证明该信息可用。 [登记](../../datasets/test_cases/maia-2023-09-h2/description/assets/evaluation-reference.json) · [RootPort L2836](../../datasets/test_cases/maia-2023-09-h2/buggy/RootPort.sol#L2836) |  |
| 103 | Malt · `malt-m5/M-05` | 原待核 | 所提差异是bondToAccount未给recipient写lastBlock[U]，A/B写的是不同caller键。后续unbond在相同入口读取该标记，不能把漏写+后续读取计为两条同类解除写路径。 [登记](../../datasets/test_cases/malt-m5/description/assets/evaluation-reference.json) · [Bonding L1616](../../datasets/test_cases/malt-m5/buggy/Bonding.sol#L1616) · [Bonding L1708](../../datasets/test_cases/malt-m5/buggy/Bonding.sol#L1708) · [Bonding L1712](../../datasets/test_cases/malt-m5/buggy/Bonding.sol#L1712) · [Bonding L1725](../../datasets/test_cases/malt-m5/buggy/Bonding.sol#L1725) |  |
| 105 | Maple Fixed-Term Loan · `maple-h1/H-01` | 原未认定 | makePayment 即使收到正数也未必要求支付人提供全部本期偿债额，不能据 amount>0 分支建立“必由本次付款覆盖”的 A。借款人提取尚未动用的余额与用它偿债也是不同决定。 [登记](../../datasets/test_cases/maple-h1/description/assets/evaluation-reference.json) · [MapleLoan L1501](../../datasets/test_cases/maple-h1/buggy/MapleLoan.sol#L1501) |  |
| 106 | MIMO · `mimo-h2/H-02` | 原建议 | 零地址相等是各自单一授权OR校验的缺陷，不是两条独立业务执行路径。Auto/Managed又是不同配置映射，不能互作同键参照。创建前后同一setter按状态划分也不能充数。 [登记](../../datasets/test_cases/mimo-h2/description/assets/evaluation-reference.json) · [MIMOAutoAction L1350](../../datasets/test_cases/mimo-h2/buggy/MIMOAutoAction.sol#L1350) · [MIMOManagedAction L33](../../datasets/test_cases/mimo-h2/buggy/contracts/actions/managed/MIMOManagedAction.sol#L33) · [MIMOProxyRegistry L32](../../datasets/test_cases/mimo-h2/buggy/contracts/proxy/MIMOProxyRegistry.sol#L32) |  |
| 107 | MIMO · `mimo-h4/H-04` | 原待核 | owner/envoy模式有独立控制流，但GT短数据实际会执行的目标空数据入口及具体敏感状态写未落实。登记仅有MIMOProxy源码。泛化delegatecall不满足具体同效果门槛，setPermission不是所执行目标效果。 [登记](../../datasets/test_cases/mimo-h4/description/assets/evaluation-reference.json) · [MIMOProxy L603](../../datasets/test_cases/mimo-h4/buggy/MIMOProxy.sol#L603) · [MIMOProxy L628](../../datasets/test_cases/mimo-h4/buggy/MIMOProxy.sol#L628) · [MIMOProxy L653](../../datasets/test_cases/mimo-h4/buggy/MIMOProxy.sol#L653) |  |
| 109 | MIMO · `mimo-m6/M-06` | 原待核 | GT受保护效果是正式currentProxy[owner]登记，B未作此写。工厂部署标记/新clone初设只是共同顺带效果，不能用相同factory nonce的反事实部署替代该登记决定。缺写不能充成第二写路径。 [登记](../../datasets/test_cases/mimo-m6/description/assets/evaluation-reference.json) · [MIMOProxyFactory L866](../../datasets/test_cases/mimo-m6/buggy/MIMOProxyFactory.sol#L866) · [MIMOProxyRegistry.eb1a5016 L45](../../datasets/test_cases/mimo-m6/buggy/MIMOProxyRegistry.eb1a5016.sol#L45) |  |
| 118 | RabbitHole · `rabbithole-h1/H-01` | 原未认定 | onlyMinter 比较结果未控制执行流，所有 caller 都能走同一 mint 路径。没有受限参照路径说明同一决定的路径约束差异。 [登记](../../datasets/test_cases/rabbithole-h1/description/assets/evaluation-reference.json) · [RabbitHoleReceipt L2842](../../datasets/test_cases/rabbithole-h1/buggy/RabbitHoleReceipt.sol#L2842) |  |
| 126 | Superposition · `superposition-h2/H-02` | 原建议 | 根因是NFT转移后未清前任getApproved的过期凭据。owner/operator/single approval只在同一授权表达式中选择，所有转移包装共用该检查，不存在不同约束的独立业务写路径。 [登记](../../datasets/test_cases/superposition-h2/description/assets/evaluation-reference.json) · [OwnershipNFTs L773](../../datasets/test_cases/superposition-h2/buggy/OwnershipNFTs.sol#L773) · [OwnershipNFTs L784](../../datasets/test_cases/superposition-h2/buggy/OwnershipNFTs.sol#L784) · [OwnershipNFTs L835](../../datasets/test_cases/superposition-h2/buggy/OwnershipNFTs.sol#L835) |  |
| 127 | Tapioca twTAP · `tapioca-h19/H-19` | 原未认定 | 跨链 tokenId 碰撞导致后续主链参与失败。不同链发行和受信导入的状态及身份域不一致，核心是编号空间约束缺失，非同一决定的授权路径差异。 [登记](../../datasets/test_cases/tapioca-h19/description/assets/evaluation-reference.json) · [TwTAP L6228](../../datasets/test_cases/tapioca-h19/buggy/TwTAP.sol#L6228) |  |
| 128 | TraitForge · `traitforge-h6/H6` | 原未认定 | 合法换代因 owner 与 configured allowedCaller 错位被拒绝，属于正当请求受阻。没有两条成功路径比较。 [登记](../../datasets/test_cases/traitforge-h6/description/assets/evaluation-reference.json) · [NukeFund L3625](../../datasets/test_cases/traitforge-h6/buggy/NukeFund.sol#L3625) |  |
| 129 | TraitForge · `traitforge-m17/M17` | 原未认定 | 双授权组合被错误查询而拒绝，属于正当请求受阻，不是未经授权路径与授权路径的差异。 [登记](../../datasets/test_cases/traitforge-m17/description/assets/evaluation-reference.json) · [NukeFund L4032](../../datasets/test_cases/traitforge-m17/buggy/NukeFund.sol#L4032) |  |
| 130 | TraitForge · `traitforge-m8/M8` | 原未认定 | 部署交接后缺少 allowDaoFund 的转发入口导致合法设置不可达。没有两条路径作出同一决定并呈现不同授权约束。 [登记](../../datasets/test_cases/traitforge-m8/description/assets/evaluation-reference.json) · [NukeFund L2636](../../datasets/test_cases/traitforge-m8/buggy/NukeFund.sol#L2636) |  |
| 155 | Vader · `vader-m11/M-11` | 原未认定 | 公开 listAnchor 可重复登记符合 isAnchor 的来源，但没有另一条授权路径明确建立每个来源只可占一席或登记必须由管理方决定的约束。无法从项目内部对照证明违反同一决定的授权谓词。 [登记](../../datasets/test_cases/vader-m11/description/assets/evaluation-reference.json) · [Pools L2657](../../datasets/test_cases/vader-m11/buggy/Pools.sol#L2657) |  |
| 167 | Vader V2 · `vader-v2-m21/M-21` | 原未认定 | 救援差额直接付给 caller，问题在于对差额资产的权利归属/受益人没有对照依据。不存在另一条对同一差额执行的授权路径，登记依据也承认无法证明差额属于协议。 [登记](../../datasets/test_cases/vader-v2-m21/description/assets/evaluation-reference.json) · [BasePoolV2 L5627](../../datasets/test_cases/vader-v2-m21/buggy/BasePoolV2.sol#L5627) |  |
| 168 | PoolTogether Vault · `vault-h4/H-04` | 原未认定 | 铸造手续费份额允许指定 recipient，setter 仅修改被配置的受益人而不会完成同一份额铸造决定。配置路径与发行路径的效果不同，不能只因都涉及 recipient 就算 F1。 [登记](../../datasets/test_cases/vault-h4/description/assets/evaluation-reference.json) · [Vault L12606](../../datasets/test_cases/vault-h4/buggy/Vault.sol#L12606) |  |
| 170 | Wildcat · `wildcat-h3/H-03` | 原未认定 | borrower 对 Controller 的调用入口缺失，导致获准操作无法转发。这是可达性/正当调用受阻，没有可比较的两条成功路径。 [登记](../../datasets/test_cases/wildcat-h3/description/assets/evaluation-reference.json) · [WildcatMarketConfig L2805](../../datasets/test_cases/wildcat-h3/buggy/WildcatMarketConfig.sol#L2805) |  |
| 171 | yAxis · `yaxis-m13/M-13` | 原 F1 | GT的add/remove没有对应同义正常路径，仅有同类策略管理的资格检查类比。共享strategies数组或辅助index写入不能把排序与成员资格增删化为同一受保护变更，故v2移出。不否定登记GT。 [登记](../../datasets/test_cases/yaxis-m13/description/assets/evaluation-reference.json) · [Controller.cf7d9448 L101](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L101) · [Controller.cf7d9448 L172](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L172) · [Controller.cf7d9448 L215](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L215) |  |

<a id="first-configuration"></a>

## 审计单列 · 首次配置抢占

下列 33 个机制是历史研究分组。当前初始化 Detector 的[核心评测范围](initialization-gt-scope-review.md)已移出 Backd 002 和 Yield 172，计 31 个机制、47 条 finding。172 作为[跨合约边界案例](public-substep-pattern-v1.md#yield-172)单列，Detector 归属待定。

当某个正式实例、模板或规范组件的敏感角色、配置或启动状态尚未建立，无相应授权的主体可以决定首个有效值，或先行消耗本应由受托方使用的一次性设置机会，即归入本类。授权方完成有效首设或锁定后，同一机会即关闭。判断基于登记机制，适用于同一项目中的具体 finding。

本表保留完整 GT 身份及其部署前提。后续形式化规则、候选选择与范围内覆盖统计均从其余机制开始。审计时注明实例、代理或实现本体，以及部署和设置是否在同一交易内完成。要判断已部署实例是否仍暴露，需要对应链、地址与时点的状态；本表未测量链上发生率。

**边界。** 002 Backd 计入首次启动：GT 依赖治理尚未启动，普通更新会消耗唯一的启动机会。172 Yield 按预定资产的规范 Join 首次创建计入，前提是该资产确属治理接入对象。106 MIMO 对未来 vault 写入配置可反复进行，错在把两个空身份判成相等。022 OpenLeverage 和 075 88mph 在完成合法初始化后仍可重写，继续参加运行期分类。

沿用 registry 203 手工类别“首次配置抢占”的 31 个机制、47 条登记 finding，再按上述范围纳入 002、172，共 33 个机制、49 条 finding。研究范围的两项扩展与原手工分类分别记账。[手工分类](../../datasets/ac_categories.json)

| 编号 | 项目与登记 finding | 首次设置的对象或机会 | 登记依据 |
|---:|---|---|---|
| 002 | Backd · `backd-h1/H-01` | 在治理启动前将 lastEvent 首次置为非零，消耗一次性启动权。公开更新必须在当时的配置下能完整提交。 | [登记](../../datasets/test_cases/backd-h1/description/assets/evaluation-reference.json) · [Minter.sol L2106](../../datasets/test_cases/backd-h1/buggy/Minter.sol#L2106) |
| 014 | GYM Network · `dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/AC-INIT-SINGLEPOOL-01` | GymSinglePool 的首次 initialize 可决定 owner、资产和外部依赖。 | [登记](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened.sol L1659](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/MainContractFlattened.sol#L1659) |
| 015 | GYM Network · `dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/AC-INIT-BANK-01` | GymVaultsBank 的首次 initialize 可决定 owner、奖励资产及发放参数。 | [登记](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/description/assets/evaluation-reference.json) · [GymVaultsBank.sol L106](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/GymVaultsBank.sol#L106) |
| 019 | ALP / StableCoinVault · `dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/AC-INIT-STABLECOIN-01` | StableCoinVault 业务代理首次设定 owner 与底层金库。实现合约构造时已禁用其本体的初始化。 | [登记](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened.sol L4474](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/MainContractFlattened.sol#L4474) |
| 029 | NOVO · `dc-bsc-0xa0787daad6062349f63b7c228cbfd5d8a3db08f1-01-report/AC-INIT-NOVO-01` | NovoNFT 首次设定 owner 和受信的 novo 地址。 | [登记](../../datasets/test_cases/dc-bsc-0xa0787daad6062349f63b7c228cbfd5d8a3db08f1-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened.sol L2193](../../datasets/test_cases/dc-bsc-0xa0787daad6062349f63b7c228cbfd5d8a3db08f1-01-report/buggy/MainContractFlattened.sol#L2193) |
| 030 | NGFSToken · `dc-bsc-0xa608985f5b40cdf6862bec775207f84280a91e3a-01-report/V-1` | 一次性标志开放时，delegateCallReserves 可把首调者登记为代理。 | [登记](../../datasets/test_cases/dc-bsc-0xa608985f5b40cdf6862bec775207f84280a91e3a-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened.sol L1080](../../datasets/test_cases/dc-bsc-0xa608985f5b40cdf6862bec775207f84280a91e3a-01-report/buggy/MainContractFlattened.sol#L1080) |
| 040 | HPAY · MintableAutoCompundRelockBonus · `dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/AC-INIT-HPAY-01` | 首次初始化授予管理员和管理角色，并绑定质押依赖。 | [登记](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened.sol L3372](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L3372) |
| 042 | SafeMoon · `dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/AC-INIT-01` | 首次初始化建立 owner 及初始代币分配。 | [登记](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened.sol L835](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/buggy/MainContractFlattened.sol#L835) |
| 047 | LEVUSDC / LevErc20 · `dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/AC-INIT-LEVUSDC-01` | LevErc20 首次设置 admin 和市场依赖。父级检查使用的是这次刚写入的 admin。 | [登记](../../datasets/test_cases/dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened.sol L4675](../../datasets/test_cases/dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/buggy/MainContractFlattened.sol#L4675) |
| 050 | XBridge · `dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/AC-INIT-XBRIDGE-01` | XBridge 代理的首次初始化建立 owner、管理员集合和路由配置。 | [登记](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened.sol L906](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/buggy/MainContractFlattened.sol#L906) |
| 060 | EtherCartel · `dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/AC-INIT-MARKET-01` | 首次非零市场种子由 seedMarket 写入，消耗约定由项目方决定的开市机会。 | [登记](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened.sol L77](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L77) |
| 067 | AstridProtocol · `dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report/AC-INIT-ASTRID-01` | 首次指定治理地址及其管理角色，并设定策略管理器。 | [登记](../../datasets/test_cases/dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report/description/assets/evaluation-reference.json) · [MainContractFlattened.sol L3444](../../datasets/test_cases/dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report/buggy/MainContractFlattened.sol#L3444) |
| 088 | Holograph · `holograph-m1/AC-INIT-HOLOGRAPH-01` | 正式采用的组件若有开放首设窗口，可被先行指定管理员或依赖。同一交易内完成部署与首设的流程关闭该窗口。沿用项目级合并登记。 | [登记](../../datasets/test_cases/holograph-m1/description/assets/evaluation-reference.json) · [ERC721H.sol L794](../../datasets/test_cases/holograph-m1/buggy/ERC721H.sol#L794) |
| 104 | Malt · `malt-m5/AC-INIT-MALT-01` | Bonding 与 RewardThrottle 的首设可确定管理角色和依赖。沿用原登记的一项机制。 | [登记](../../datasets/test_cases/malt-m5/description/assets/evaluation-reference.json) · [Bonding.sol L1682](../../datasets/test_cases/malt-m5/buggy/Bonding.sol#L1682) |
| 108 | MIMO · `mimo-h4/AC-INIT-01` | 首次调用 MIMOProxy.initialize 决定 owner。标准工厂会在创建交易内完成初始化，实际窗口取决于实例创建方式。 | [登记](../../datasets/test_cases/mimo-h4/description/assets/evaluation-reference.json) · [MIMOProxy.sol L578](../../datasets/test_cases/mimo-h4/buggy/MIMOProxy.sol#L578) |
| 113 | NFTX · `nftx-m15/AC-INIT-NFTX-01` | 工厂首设建立 owner、beacon 实现和费用配置。 | [登记](../../datasets/test_cases/nftx-m15/description/assets/evaluation-reference.json) · [NFTXVaultFactoryUpgradeable.sol L3349](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3349) |
| 116 | PoolTogether Draw Auction · `pooltogether-draw-h2/AC-INIT-01` | 该登记版本 PrizePool 构造时若留空，可由首个成功设置者指定 drawManager。 | [登记](../../datasets/test_cases/pooltogether-draw-h2/description/assets/evaluation-reference.json) · [RngRelayAuction.sol L9668](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L9668) |
| 117 | PoolTogether Prize Pool · `pooltogether-prize-m6/M-06` | 该受审快照 PrizePool 首次非零 drawManager 的任命。部署窗口按此版本独立判断。 | [登记](../../datasets/test_cases/pooltogether-prize-m6/description/assets/evaluation-reference.json) · [PrizePool.4bc8a12b.sol L299](../../datasets/test_cases/pooltogether-prize-m6/buggy/PrizePool.4bc8a12b.sol#L299) |
| 119 | RabbitHole · `rabbithole-h1/AC-INIT-RABBITHOLE-01` | 票据或收据实例首次初始化建立 owner 与业务配置。沿用项目级登记。 | [登记](../../datasets/test_cases/rabbithole-h1/description/assets/evaluation-reference.json) · [RabbitHoleTickets.sol L1993](../../datasets/test_cases/rabbithole-h1/buggy/RabbitHoleTickets.sol#L1993) |
| 122 | Rubicon · `rubicon-m31/AC-INIT-RUBICON-01` | 市场首次初始化可决定 owner 与 feeTo。 | [登记](../../datasets/test_cases/rubicon-m31/description/assets/evaluation-reference.json) · [RubiconMarket.sol L1188](../../datasets/test_cases/rubicon-m31/buggy/RubiconMarket.sol#L1188) |
| 125 | Stader · `stader-h1/H1` | 共享 VaultProxy 实现本体的首次配置决定 staderConfig。应核对实现地址自身的初始化状态。 | [登记](../../datasets/test_cases/stader-h1/description/assets/evaluation-reference.json) · [VaultProxy.sol L652](../../datasets/test_cases/stader-h1/buggy/VaultProxy.sol#L652) |
| 131 | Unlock · `unlock-m8/M-08` | 对治理选中的 PublicLock 模板先行初始化，消耗设置该模板所需的唯一机会。 | [登记](../../datasets/test_cases/unlock-m8/description/assets/evaluation-reference.json) · [PublicLock.sol L486](../../datasets/test_cases/unlock-m8/buggy/PublicLock.sol#L486) |
| 132 | Unlock · `unlock-m8/AC-INIT-01` | Unlock 业务实例首设协议 owner，需区分代理与实现的存储。 | [登记](../../datasets/test_cases/unlock-m8/description/assets/evaluation-reference.json) · [Unlock.ec41eada.sol L140](../../datasets/test_cases/unlock-m8/buggy/Unlock.ec41eada.sol#L140) |
| 134 | Vader · `vader-h14/AC-INIT-FACTORY-01`、`vader-m1/AC-INIT-FACTORY-01`、`vader-m11/AC-INIT-FACTORY-01` | Factory 首次绑定受信 Pools 地址。 | [登记](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) · [Pools.sol L515](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L515) |
| 135 | Vader · `vader-h14/AC-INIT-DAO-01`、`vader-m1/AC-INIT-DAO-01`、`vader-m11/AC-INIT-DAO-01` | DAO 首次绑定 VADER、USDV、VAULT。 | [登记](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) · [Pools.sol L222](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L222) |
| 136 | Vader · `vader-h14/AC-INIT-POOLS-01`、`vader-m1/AC-INIT-POOLS-01`、`vader-m11/AC-INIT-POOLS-01` | Pools 首次绑定资产、Router 和工厂等依赖。 | [登记](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) · [Pools.sol L610](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L610) |
| 137 | Vader · `vader-h14/AC-INIT-ROUTER-01`、`vader-m1/AC-INIT-ROUTER-01`、`vader-m11/AC-INIT-ROUTER-01` | Router 首次连接 VADER、USDV、POOLS。 | [登记](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) · [Pools.sol L2489](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2489) |
| 138 | Vader · `vader-h14/AC-INIT-USDV-01`、`vader-m1/AC-INIT-USDV-01`、`vader-m11/AC-INIT-USDV-01` | USDV 首次绑定 VADER、VAULT、ROUTER。 | [登记](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) · [Pools.sol L2980](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2980) |
| 139 | Vader · `vader-h14/AC-INIT-UTILS-01`、`vader-m1/AC-INIT-UTILS-01`、`vader-m11/AC-INIT-UTILS-01` | Utils 首次设置核心组件地址。 | [登记](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) · [Pools.sol L3176](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3176) |
| 140 | Vader · `vader-h14/AC-INIT-VADER-01`、`vader-m1/AC-INIT-VADER-01`、`vader-m11/AC-INIT-VADER-01` | Vader 首次设定 VETHER、USDV、UTILS 及奖励地址，消耗 inited。运行期另有 DAO 维护入口。 | [登记](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) · [Pools.sol L3525](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3525) |
| 141 | Vader · `vader-h14/AC-INIT-VAULT-01`、`vader-m1/AC-INIT-VAULT-01`、`vader-m11/AC-INIT-VAULT-01` | Vault 首次配置依赖的协议组件。 | [登记](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) · [Pools.sol L3742](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3742) |
| 169 | WalletLibrary · `wallet-v1/V-1` | 共享 WalletLibrary 本体的多签 owner 集合尚未初始化。核验对象是库本体的存储。 | [登记](../../datasets/test_cases/wallet-v1/description/assets/evaluation-reference.json) · [MainContractFlattened.sol L223](../../datasets/test_cases/wallet-v1/buggy/MainContractFlattened.sol#L223) |
| 172 | Yield · `yield-m7/M-07` | 同一工厂下，预定资产的规范 Join 地址与初始 ROOT 归属可在治理接入前被占用。按每个资产的首次创建机会计。 | [登记](../../datasets/test_cases/yield-m7/description/assets/evaluation-reference.json) · [JoinFactory.sol L2125](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L2125) |

<details>
<summary>六项原 F1 条件候选的历史代入</summary>

以下保留单列前的证据记录，供审计时查阅。

<a id="gt-002"></a>

### 002　Backd · `backd-h1/H-01`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 Minter 的 lastEvent 首次由零变为启动时间，消耗正式启动机会。 |
| A · 参照业务路径 | 仅治理可 startInflation，要求尚未启动 |
| B · 对照业务路径 | 公开费率更新也可能在初始状态写 lastEvent，随后治理启动会被拒绝 |
| q · 共同授权及适用范围 | 比较只针对首次置位。需初始配置允许公开更新完整成功，包括可能的 checkpoint 调用。运行期定期更新允许公开。 |
| 复核依据与条件 | 两条独立业务入口均可把同一Minter.lastEvent首次从零置为当前时间。A仅治理。待确认正式初始配置下公开更新可完成，尤其2213 checkpointAllGauges不回滚。限定首次非零启动，运行期公开更新不受此q。 |

[登记](../../datasets/test_cases/backd-h1/description/assets/evaluation-reference.json) · [Minter L2106](../../datasets/test_cases/backd-h1/buggy/Minter.sol#L2106) · [Minter L2117](../../datasets/test_cases/backd-h1/buggy/Minter.sol#L2117) · [Minter L2189](../../datasets/test_cases/backd-h1/buggy/Minter.sol#L2189)

<a id="gt-116"></a>

### 116　PoolTogether Draw Auction · `pooltogether-draw-h2/AC-INIT-01`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 该正式 PrizePool 的 drawManager 首次从零设为非零地址。 |
| A · 参照业务路径 | 部署者用构造参数直接委任 |
| B · 对照业务路径 | 构造留空时公开 setDrawManager 可完成首次非零委任 |
| q · 共同授权及适用范围 | 需官方实例确有延后接线窗口，且指定首任的权利属于部署方。两路比较的都是首次非零委任。此条与 117 按既有版本投影分别列出。 |
| 复核依据与条件 | 两处具体首次委任写可定位。待该受审版本正式PrizePool确实构造留零且非原子延后接线，以及首任指定权属于部署方。需允许同一正式部署在构造/延后接线的反事实执行比较。后续onlyDrawManager不充参照。 |

[登记](../../datasets/test_cases/pooltogether-draw-h2/description/assets/evaluation-reference.json) · [RngRelayAuction L9627](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L9627) · [RngRelayAuction L9656](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L9656) · [RngRelayAuction L9668](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L9668)

<a id="gt-117"></a>

### 117　PoolTogether Prize Pool · `pooltogether-prize-m6/M-06`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 该审计版本的正式 PrizePool 首次设定非零 drawManager。 |
| A · 参照业务路径 | 构造参数非零时由部署流程确定首任 |
| B · 对照业务路径 | 构造留零时由首个成功调用 setDrawManager 的人确定 |
| q · 共同授权及适用范围 | 需要该受审版本的正式部署存在零值及非原子接线。另一版本的部署不能证明本条。后续 onlyDrawManager 仅说明这项委任的用途。 |
| 复核依据与条件 | 与116独立按本快照复核：待本版本正式实例留零及非原子窗口、部署方首任委任权事实。不能用另一版本部署证明。本条只涉及首次非零写，不以之后管理业务为A。 |

[登记](../../datasets/test_cases/pooltogether-prize-m6/description/assets/evaluation-reference.json) · [PrizePool.4bc8a12b L278](../../datasets/test_cases/pooltogether-prize-m6/buggy/PrizePool.4bc8a12b.sol#L278) · [PrizePool.4bc8a12b L299](../../datasets/test_cases/pooltogether-prize-m6/buggy/PrizePool.4bc8a12b.sol#L299)

<a id="gt-131"></a>

### 131　Unlock · `unlock-m8/M-08`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 指定 PublicLock 模板实例的 _initialized 首次置位，消耗唯一初始化机会。 |
| A · 参照业务路径 | Unlock owner 的 setLockTemplate 在登记前调用模板 initialize |
| B · 对照业务路径 | 直达同一模板可先消耗同一初始化状态，阻塞后续正常登记 |
| q · 共同授权及适用范围 | 须固定治理已选中、尚未初始化且存在窗口的同一实例。两路都能完成该次初始化。只有 A 能完成最终登记。 |
| 复核依据与条件 | 同一PublicLock初始化位及配置首设两路都具体可写，A由Unlock owner进入模板登记流程。只待治理已经选中该同一未初始化实例且存在可抢先窗口。不是任意未使用PublicLock都受同一q。 |

[登记](../../datasets/test_cases/unlock-m8/description/assets/evaluation-reference.json) · [PublicLock L486](../../datasets/test_cases/unlock-m8/buggy/PublicLock.sol#L486) · [PublicLock L3627](../../datasets/test_cases/unlock-m8/buggy/PublicLock.sol#L3627) · [Unlock.ec41eada L423](../../datasets/test_cases/unlock-m8/buggy/Unlock.ec41eada.sol#L423)

<a id="gt-140"></a>

### 140　Vader · `vader-h14/AC-INIT-VADER-01`、`vader-m1/AC-INIT-VADER-01`、`vader-m11/AC-INIT-VADER-01`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一正式Vader实例的UTILS与rewardAddress被设定。 |
| A · 参照业务路径 | setRewardAddress 与 changeUTILS 受 onlyDAO 限制，分别写入 rewardAddress 与 UTILS。 |
| B · 对照业务路径 | init 首次写相同两个字段。构造器在 init 之前已把 DAO 设为部署者，首设时仍须区分 DAO 与合法受托人。 |
| q · 共同授权及适用范围 | 对正式实例上述依赖和收益地址的决定由该阶段受托配置方批准。 |
| C · 可比较的执行 | 分别观察首设与 DAO 已建立后的维护阶段，仅这两个字段存在明确同槽对照。 |
| 复核依据与条件 | 待证正式实例尚未init且存在非原子首设窗口，及该阶段上述依赖/收益地址应由DAO或受托建置方决定。构造已设DAO，setter无inited限制，可在inited=false同阶段对照。这消除阶段代码不可比，但不消除首设职责与窗口的事实条件。 |

[登记](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) · [Pools L3525](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3525) · [Pools L3635](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3635) · [Pools L3639](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3639)

<a id="gt-172"></a>

### 172　Yield · `yield-m7/M-07`

| 公式项 | 本案取值 |
|---|---|
| k、Δ · 同一对象与变更 | 同一 JoinFactory 为同一 asset 的规范地址首次创建 Join，并确定其初始 ROOT 归属。 |
| A · 参照业务路径 | 受 auth 约束的 Wand.addAsset 通过工厂创建 Join，再配置权限并登记 |
| B · 对照业务路径 | 直调同一工厂也可先占用该规范地址，初始 ROOT 给直接调用者 |
| q · 共同授权及适用范围 | 须该 asset 已列入正式接入范围，且其规范地址的首次创建应由该流程授权。B 阻塞之后的接入，自身不能登记资产。 |
| 复核依据与条件 | 同Factory/asset的规范Join地址创建及首任ROOT分配已定位。待该asset确属正式接入计划且规范实例首建权限属于Wand流程。B虽阻塞后续接入，不能完成登记。不以登记漏写代替第二效果。 |

[登记](../../datasets/test_cases/yield-m7/description/assets/evaluation-reference.json) · [JoinFactory L2097](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L2097) · [JoinFactory L2125](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L2125) · [JoinFactory L3559](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L3559)

</details>
