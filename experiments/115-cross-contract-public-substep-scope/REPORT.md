# 实验 115 · 跨合约公开子步骤绕过上游流程

用户澄清的审计问题是：正常业务沿 `A.f → B.g` 运行，外部主体能否直接进入**同一实例的同一入口** `B.g`，跳过 A 落实的授权、付款或配套记账，并造成已登记的影响？实验 114 的四项统计问的是 A 是否选错了 B。两次范围复核中共同符合的一个机制是 TrustPad 的迁移来源分支。[实验 114](../114-counterparty-pairing-gt-scope/REPORT.md)

**20 个机制可直接解释运行期的权限或敏感状态问题，涉及 15 个案例。** 其中 12 个尚无七家族的确认命中。另有 2 个机制影响流程登记或调用者自身保障，1 个阻塞已存在模板的受控初始化，3 个复合 GT 有明确符合的分支。合计 **26 个机制有对应证据，涉及 20 个案例目录、30 条登记 finding；其中 16 个尚无七家族确认命中**。分母为 registry 235 的全部 117 个纳入目录、185 条登记 finding、165 个去重机制。[全量裁决与源码行号](review.json)

## 计数与证据

| 归类 | 登记 finding | 去重机制 | 既有七家族已覆盖 | 尚无确认命中 |
|---|---:|---:|---:|---:|
| 直接解释运行期权限或敏感状态根因 | 24 | 20 | 8 | 12 |
| 已证实绕过，登记影响限于流程或本人保障 | 2 | 2 | 0 | 2 |
| 直接初始化同一待登记模板可阻塞父流程 | 1 | 1 | 1 | 0 |
| 已证实绕过，仅解释复合 GT 的一个分支 | 3 | 3 | 1 | 2 |
| 待补同版本生产父边 | 2 | 2 | 1 | 1 |
| 其余登记根因 | 153 | 137 | 80 | 57 |
| **总计** | **185** | **165** | **91** | **74** |

`g` 可以带 modifier，也可以在函数体内验证 caller。要判断的是该检查是否足以排除能绕过父流程的主体。20 个直接机制中，19 个无需预先持有协议特权，另 1 个 Gondi M-10 限于已登记的清算角色越界；普通用户仍可能需要满足余额、交易状态或其他业务条件。允许直接调用本身是合法设计时，要核查直调者有没有落实同等授权。B 中保存 A 的地址是可选证据。逐项裁决保留 A 的生产边、B 的实际约束及 GT 的成立条件。[范围清单](manifest.json)

## 20 个直接机制

| 项目与 finding | 数量 | 正常流程约束了什么 | 已有七家族命中 |
|---|---:|---|---:|
| Behodler H-01 | 1 | Governable 把实际请求者和目标实例传给 Arbiter。直接进入 Arbiter 可自填这些身份。 | 1 |
| GYM Network V-1 | 1 | Bank 根据实际仓位计算本金并转入池，随后才让 SinglePool 登记。直接进入登记入口可以跳过本金交付。 | 0 |
| GFA 的 V-1、奖励生成、奖励领取、配置重写 | 4 | 主代币分别绑定本金与奖励记录、生成周期与价格、清账与付款，以及部署时的奖励参数。四个 GT 各有独立入口和效果。 | 1 |
| DODO VendingMachine V-1、88mph NFT V-1 | 2 | 两个工厂都对刚创建的指定实例设定业务参数或 owner。已登记实例仍可由第三方再次进入同一初始化入口。 | 2 |
| Decent Bridge M-02、Decent UTB M-03 | 2 | 正常桥接路径完成收费或认证消息来源，再进入路由器或 UTB 的后续步骤。 | 0 |
| Gondi H-03、M-10 | 2 | 清算路径核算回款后通知分配器；发贷路径验证贷款并处理抵押品后完成整笔登记。M-10 的 Pool 接受的已登记角色多于获准发起此操作的贷款合约。 | 0 |
| Gro H-03、PoolTogether Draw H-02 | 2 | Gro 由获准 Vault 按实际资产差报盈亏；PoolTogether 由中继按真实 RNG 拍卖状态准备开奖与结算参数。 | 0 |
| Vader H-11、H-13、H-14、USDV 与 VADER 的两条 `transferTo` | 5 | Router 或 Vault 限定基础币种、绑定成员账本或固定本次付款人与收款地址。不同合约副本按同一机制去重。 | 4 |
| Yield M-07 | 1 | 获准的 Wand 创建 Join 后完成授权与资产登记。直接在 Factory 创建会占用该资产的确定创建地址，后续接入受阻。 | 0 |

其中，GYM 可在同一业务路径看到真实付款和登记调用；Gro 可在收割前后的资产差与接收端的来源判定之间逐步核对；Yield 在②现有 v1 的说明中已被明确列为跨合约范围外。这三例均来自尚无七家族确认命中的机制。[GYM 父调用](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/GymVaultsBank.sol#L701) · [GYM 子入口](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/MainContractFlattened.sol#L1786) · [Gro 父路径](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L5663) · [Gro 子入口](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L1686) · [Yield 既有边界](../../misc/planning/public-substep-pattern-v1.md#yield-172)

## 六项相关机制与两项待证

- **流程或本人保障。** MIMO M-06 可直接创建脱离 Registry 当前代理登记的实例；Vader M-01 中，用户直接提取自己的流动性可跳过配套记录和应得补偿。两案均可证实同入口绕过，仅凭登记后果无法推出其窃取第三方资产。[MIMO 双路径](../../datasets/test_cases/mimo-m6/description/assets/evaluation-reference.json) · [Vader 双路径](../../datasets/test_cases/vader-m1/description/assets/evaluation-reference.json)
- **初始化。** Unlock M-08 的模板登记分支中，owner 的 `Unlock.setLockTemplate` 要初始化指定的既有 PublicLock 模板。外部主体可以先消耗该模板的同一次初始化机会，阻塞正常登记。这个分支可独立匹配 M-08。TIME、Holograph 和 MIMO 的规范创建路径则在同一交易内完成初始化，归档没有证实这些实例有可插入的调用窗口。[Unlock 上游](../../datasets/test_cases/unlock-m8/buggy/Unlock.ec41eada.sol#L423) · [Unlock GT](../../datasets/test_cases/unlock-m8/description/assets/evaluation-reference.json)
- **复合 GT。** Curves H-05 在交易后的费用记账回调上可见同一失效 modifier 的具体后果；TrustPad V-1 可伪造迁移来源，正常迁移也存在独立的奖励债务问题；RabbitHole H-01 的 Receipt 铸造可以跳过工厂的验签及重复领取检查。Tickets 分支的同版本上游铸造调用尚待证实。[Curves 的子入口](../../datasets/test_cases/curves-h5/buggy/Security.sol#L1368) · [TrustPad 的正常调用](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L2475) · [RabbitHole 受审版本的父入口](https://github.com/rabbitholegg/quest-protocol/blob/8c4c1f71221570b14a0479c216583342bd652d8d/contracts/QuestFactory.sol#L219-L228)
- **待证。** TSURU 的 ERC-1155 接口规定在真实转账后回调，Wrapper 的来源判断写反；现有登记材料尚缺该 Wrapper 实际绑定代币的生产实现。Vader V2 H-21 有预期 Router 调用的设计证据，但已查的 Router 调用的是 `mint`，缺少到 GT 所指 `mintFungible` 或 `mintSynth` 的实际父边。两例未进入 26 项。[逐项依据](review.json)

**同一入口的反例。** Maia H-24 的正常父入口调用受 `requiresRouter` 保护的 `performCallOut`，外部走另一个公开入口 `callOut`，二者在 B 内共享内部逻辑。这个 GT 适合研究跨入口的权限差异。另如 TempleDAO，合法旧池的 `migrateWithdraw` 已验证 caller 是获准的新池；其 GT 在于新池可选入未经认证的旧池。这解释了实验 114 与本轮结果的差别。[Maia 正常调用](../../datasets/test_cases/maia-2023-05-h24/buggy/CoreBranchRouter.sol#L1564) · [Maia 的两个入口](../../datasets/test_cases/maia-2023-05-h24/buggy/maia-BranchBridgeAgent.54a45beb.sol#L183) · [TempleDAO 的 caller 检查](../../datasets/test_cases/dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report/buggy/MainContractFlattened.sol#L1147)

## 核验

三名 GPT‑6.2 Sol 子代理各复核 39 个案例目录。三片为 57、47、81 条 finding，主审按相同口径统一裁决。去重身份、源码与标签冻结范围、既有七家族并集来自实验 114。Vader 的两个 `transferTo` 机制各有三份目录副本，因此 26 个机制对应 30 条登记。本次为 GT 知情的归因复核，尚未测量新 Detector 的 Precision、Recall、误报或实际净新增命中。[逐项理由和来源](review.json) · [冻结输入与评估协议](manifest.json)

在仓库根目录运行 `uv run --offline python experiments/114-counterparty-pairing-gt-scope/verify.py` 可核对冻结的数据集源码、GT 和历史覆盖。运行 `uv run --offline python experiments/115-cross-contract-public-substep-scope/verify.py` 可核对本次引用的文件哈希、行号和 185 条身份，复算各类的机制与重叠数。两项均为只读检查。
