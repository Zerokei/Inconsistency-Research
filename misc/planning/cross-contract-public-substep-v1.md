# 跨合约公开子步骤绕过上游流程 · 定义 v1

归入 Detector ②「函数调用关系检查」。审计单位是一条生产调用边。审计问题是：**上游为某项敏感效果落实的约束，在同一下游入口被独立调用时是否仍然成立？**

## 形式化判据

固定协议版本、一条实际跨合约调用边 `e = A.f → B.g` 和一类敏感效果 `E`。其中 `B.g` 同时标识接收实例和函数选择器。调用边可以来自构造函数、经内部函数发出或通过可解析的低层调用发出。上游业务流程可以跨越多个调用帧。用 `τ` 表示一笔成功提交的交易，用 `o` 表示该交易中产生效果的具体操作（主体、资源、金额或业务对象）。

- `Required(E, Φ)` 表示协议要求每次产生这项效果都满足业务约束 `Φ(τ,o)`。依据可以是权限分工、资产与记账的对应关系、数据的指定来源、实例生命周期或同笔交易应完成的业务动作。需要给出一项独立依据，例如某笔存款记录代表已交付的本金。仅观察到 A 调用过 B，无法据此推出所有调用都必须来自 A。
- `N(e,E)` 收集经所考察的上游生产流程、沿 e 调用并提交 E 的交易与操作对 `(τ,o)`。`D(e,E)` 收集独立进入同一 B.g、脱离该上游流程而提交同类 E 的交易与操作对。两边使用同一协议配置，比较同一实例和对应的业务资源。入参、调用主体和实例所处的生命周期阶段可以不同。直接调用者也可以是协议内已有其他权限的角色。

当且仅当存在一条这样的边、一个效果和一项约束，使下式成立，就确认一个跨合约公开子步骤绕过：

```text
Required(E, Φ)
∧ N(e,E) ≠ ∅
∧ ∀ (τ,o) ∈ N(e,E) : Φ(τ,o)
∧ ∃ (τ,o) ∈ D(e,E) : ¬Φ(τ,o)
```

`Φ` 在整笔交易提交时判定，可以依赖 B.g 返回后由 A 完成的付款或登记。B 自行验证角色、签名、实际到账或其他等效凭据，同样可以使 `Φ` 成立。公开可达、缺少 modifier 或 B 中存有 A 的地址都只能作为查找线索。确认时需要指出跳过哪项约束使哪项已提交效果违反了业务要求。

## 冻结的开发目标

采用 registry 235、实验 115 中裁决为 `confirmed` 的全部 20 个去重机制。下表每行给出正常流程、约束 Φ 和直调造成的效果，编号对应逐项裁决中的 `mechanism_id`。共涉及 15 个案例目录和 24 条登记 finding。Vader 的两种代币扣款各在三个目录中登记。[裁决与逐项源码依据](../../experiments/115-cross-contract-public-substep-scope/review.json) · [范围与证据边界](../../experiments/115-cross-contract-public-substep-scope/REPORT.md)

| 机制 ID | 项目 | 正常流程 → 同一下游入口 | 业务约束 Φ | 直接进入时违反约束的效果 E |
|---|---|---|---|---|
| 4 | Behodler | Governable 闪电治理 → Arbiter.assertGovernanceApproved | 扣款锁定对应实际请求者与当前治理目标 | 按未经绑定的身份建立锁定 |
| 13 | GYM | GymVaultsBank 复投 → GymSinglePool.depositFromOtherContract | 入账本金与本次实际转入的本金对应 | 记入未经交付的本金 |
| 31 | GFA | 主币 _toPawn → Reward.setReward | 新奖励对应已扣额度及已转出本金 | 建立缺少对应投入的奖励记录 |
| 32 | GFA | 主币构造 → Reward.init | 释放参数由主币在创建该 Reward 时确定 | 已有奖励记录适用的释放参数被重写 |
| 33 | GFA | 主币生成奖励 → Reward.generateReward | 本轮满足生成间隔和库存要求，价格取自指定交易对 | 按未核实的时点或价格改变待释放记账 |
| 34 | GFA | 主币领取奖励 → Reward.releaseCoin | 清除某受益人的待领余额与向其付款同笔完成 | 余额已清除，受益人未获对应付款 |
| 45 | DODO | DVMFactory 创建克隆 → DVM.init | 新池在创建期按工厂配置初始化 | 已登记池的资产和配置可被重新指定 |
| 75 | 88mph | NFTFactory.createClone → NFT.init | 新克隆的初始 owner 绑定到该次创建者 | 已投入业务的克隆可被重新指定 owner |
| 80 | Decent Bridge | UTB.bridgeAndExecute 经 Adapter.bridge → Router.bridgeWithPayload | 启用收费的配置下，桥接须结清该笔协议费 | 桥接可以在协议费未结清时执行 |
| 81 | Decent UTB | Adapter.receiveFromBridge → UTB.receiveFromBridge | 桥后指令须来自经认证的桥执行流程 | UTB 接受未经该流程认证的执行指令 |
| 83 | Gondi | AuctionLoanLiquidator.settleAuction → LiquidationDistributor.distribute | 清算通知与真实拍卖及结算数据对应 | 缺少真实拍卖绑定的通知可影响贷款核算 |
| 84 | Gondi | MultiSourceLoan.emitLoan → Pool.validateOffer | 未偿额须对应获准贷款路径完成的验证、抵押品收取和贷款登记 | 有调用能力的已登记清算角色可脱离发贷流程写入未偿额 |
| 86 | Gro | VaultAdaptor.strategyHarvest → Controller.distributeStrategyGainLoss | 收益或亏损取自获准收割前后的真实资产差 | 缺少该资产差依据的金额进入盈亏核算 |
| 115 | PoolTogether Draw | RngAuctionRelayerDirect.relay → RngRelayAuction.rngComplete | 开奖与结算参数来自实际 RNG 拍卖 | 未经该来源确认的数据可用于开奖和奖励结算 |
| 133 | Vader | Router 借贷 → Pools.lockUnits | 成员份额的处置与对应借款、抵押账和 Router 托管绑定 | 成员份额可脱离该借贷流程记给调用者 |
| 142 | Vader / USDV | Router.addLiquidity → USDV.transferTo | 扣款须对应付款人发起的业务和该业务指定的收款方 | USDV 账本可按交易发起者身份进行未经本次业务授权的扣款 |
| 143 | Vader / VADER | Router.addLiquidity → Vader.transferTo | VADER 扣款同样受付款人发起的业务和收款方约束 | VADER 账本可发生未经本次业务授权的扣款 |
| vader-h14/H-11 | Vader | Router 交易 → Pools.swap | 计入基础储备的输入必须具备协议基币资格 | 普通资产增量被计为基础储备 |
| vader-h14/H-13 | Vader | Router 交易或 Vault.harvest → Pools.mintSynth | 用于铸造 Synth 的基础投入须为相应协议基币 | 普通资产被作为基础投入参与储备记账与铸造 |
| 172 | Yield | Wand.addAsset → JoinFactory.createJoin | 消耗该资产的确定部署地址须对应一次获准且完成配套登记的接入 | 创建地址可被单独占用，使后续正式登记受阻 |

## 如何验收

对每个目标机制，Detector 必须从协议源码与中性上下文指出生产边、同一 B.g、业务约束和使该约束失效的敏感效果，由评估端按上述机制身份匹配。目标为 20/20；同一机制在多个副本上命中只计一次。GT 表、历史裁决和案例标识只用于研发与评估。已探明的源码条件随结论保留，例如 Gondi M-10 需有调用能力的已登记清算角色，88mph 的结论基于登记版本的克隆源码。

七个既有家族已确认命中目标集中的 8 项。如本方向实测命中全部 20 项，同一基线可净增 12 项。当前 20/20 表示定义逐项可解释；Detector 的实际召回率、精确率和留出项目表现待测。
