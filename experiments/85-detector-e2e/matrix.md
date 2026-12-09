# 五个冻结项目的逐任务裁决

| 项目 | 家族 | 入口 | 模型结论 | 报警复核 |
|---|---|---|---|---|
| Behodler | identity | setDAO L242 | [unresolved](receipts/479c9d6cd64927d23ec8.json) | — |
| Behodler | identity | burnFlashGovernanceAsset L1919 | [unresolved](receipts/5d9bdb3a6111895ea5bc.json) | — |
| Behodler | order | assertGovernanceApproved(address,address,bool) L1855 | [confirmed](receipts/a35314ad7468f9b3b599.json) | 004。区别代币给业务合约的额度和付款人针对目标、应急标志及本笔押金的授权。 |
| Behodler | role | setDAO L242 | [unresolved](receipts/483f7d61ec357875aea5.json) | — |
| Maia DAO · 2023-09 | debit | burn(address,uint256,uint256) L1886 | [refuted](receipts/4f5ac056f4ffe45d977a.json) | — |
| Maia DAO · 2023-09 | forward | call(Call [ ] calldata) L1975 | [refuted](receipts/aa8dac3b66d027ff280e.json) | — |
| Maia DAO · 2023-09 | forward | payableCall(PayableCall [ ] calldata) L1994 | [confirmed](receipts/d9eb5f986244cd8830ce.json) | 101。模型指出 VirtualAccount 作为下游调用者，msg.value 的匹配仅限制原生币，无法保护账户持有的代币或已有授权。源码副本为冻结路径的同一入口实现。 |
| MorphToken | role | owned L16 | [confirmed](receipts/58c651c48429355c9c83.json) | 048。代码包包含 pragma 0.4.18 和声明名 Owned，排除小写 owned 为同名构造函数，回复定位到可重复取得鉴权地址。 |
| Reaper Farm / ReaperVaultV2 | debit | withdraw(uint256,address,address) L2353 | [confirmed](receipts/c469704f99529d821fb2.json) | 076。withdraw 可指定持有人和接收人，回复核实下游销毁和赎回缺持有人授权。 |
| Reaper Farm / ReaperVaultV2 | debit | redeem(uint256,address,address) L2458 | [confirmed](receipts/7e5e53874bc4f44e7b07.json) | 076。同一机制的 redeem 分支，同样对上持有人、扣减及授权缺口。 |
| Reaper Farm / ReaperVaultV2 | identity | addStrategy L2469 | [refuted](receipts/5f2603cd66053d35bf0a.json) | — |
| Reaper Farm / ReaperVaultV2 | identity | inCaseTokensGetStuck L2743 | [refuted](receipts/7067efd0688567650ff5.json) | — |
| Reaper Farm / ReaperVaultV2 | substep | deposit L2265 | [refuted](receipts/93f469e3afaa5f618b82.json) | — |
| Reaper Farm / ReaperVaultV2 | substep | redeem L2458 | [confirmed](receipts/0ada638f3dd1036dd75b.json) | 076。明确对比 redeemAll 固定本人和 redeem 开放 owner；定位至下游股份销毁和资产支付。 |
| Reaper Farm / ReaperVaultV2 | substep | updateTvlCap L2702 | [refuted](receipts/2876d42a162dd83eb67e.json) | — |
| SafeMoon | debit | transferFrom(address,address,uint256) L922 | [refuted](receipts/8b3123756a33d5ebce9d.json) | — |
| SafeMoon | debit | includeInReward(address) L999 | [refuted](receipts/c38f37393a1bffbdfe3a.json) | — |
| SafeMoon | debit | migrate(address,uint256) L1649 | [refuted](receipts/8df187f2d57af2954072.json) | — |
| SafeMoon | debit | mint(address,uint256) L1732 | [unresolved](receipts/1a1d9724cddf24785248.json) | — |
| SafeMoon | debit | burn(address,uint256) L1736 | [confirmed](receipts/0773bd5ff8ec1f8aea8c.json) | 041。被扣款人和金额由外部传入，转出至固定地址仍扣减该人的余额，结论不依赖收款地址可控。 |
| SafeMoon | identity | transfer L908 | [confirmed](receipts/7b21b1097c198075d248.json) | 043。回复定位到 factory 调用成功即赋予费率层级，传入接口没有独立的可信身份检查。 |
| SafeMoon | identity | transferFrom L922 | [confirmed](receipts/1cd2aeb350966cedd7e4.json) | 043。transferFrom 同样触发该费率资格判定。与 transfer 共用根因。 |
| SafeMoon | role | initialize L835 | [confirmed](receipts/0e240007c0699328280f.json) | 042。只确认尚未初始化的实例可被先行设置，且指出实际部署前提。运行期修改既有角色的目标不成立。 |
| SafeMoon | substep | excludeFromReward L985 | [refuted](receipts/64f224c66a726de6ba43.json) | — |
