# 实验 114 · 跨合约调用的对端实例配对

registry 235 共 117 个纳入案例、185 条登记 finding，沿用既有跨目录身份投影后为 165 个机制。**3 个机制可以由这个 pattern 直接解释**，其中 2 个在当次请求中选对端（TempleDAO、Astrid），1 个先在运行期改写对端地址（Curves）。**另有 1 个复合机制 TrustPad，配对缺口能解释其中的身份分支。** 这 4 个机制分属 4 个案例。与七个 Detector 的全量冻结结果交叉，3 个已有⑦命中，Curves H-04 是唯一尚无确认命中的一项。[逐项裁决与既有命中来源](review.json)

## 哪些调用边成立

固定从 A 发起、由 B 接收的普通外部调用，包括只读调用。要确认一项，须能回答谁可以让 A 选到这个 B、合法 B 如何记录 A，以及 A 所产生的权益效果为何依赖该配对。存储形式可以是地址、经授权维护的集合或角色成员表；仅依赖 B 自报身份，无法判定它是该协议的合格组件。

| GT | A 怎样选到 B | 合法 B 上的反向证据，以及依赖这层关系的效果 | 既有覆盖 |
|---|---|---|---|
| 072 TempleDAO V-1 | 新质押池 A 按迁移请求的 `oldStaking` 调旧池 B | B 的 owner 设置 `migrator`，迁出入口核验调用者等于这个新池。A 据 B 的迁出回调登记仓位。 [任命](../../datasets/test_cases/dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report/buggy/MainContractFlattened.sol#L1119) · [迁入与迁出](../../datasets/test_cases/dc-eth-0xd2869042e12a3506100af1d192b5b04d65137941-01-report/buggy/MainContractFlattened.sol#L1133) | ⑦ |
| 066 Astrid V-1 | 用户在提款时选择凭证 B，A 将同一地址写入请求，处理时调它的 `burn` | A 为底层资产登记合法凭证；正常存入和处理要求 B 授予 A `MINTER_ROLE`。角色成员集合体现配对，具体权限要求由同版本代码推出，历史成员槽值未单独读取。 [提款选址](../../datasets/test_cases/dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report/buggy/MainContractFlattened.sol#L3659) · [处理同一凭证](../../datasets/test_cases/dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report/buggy/MainContractFlattened.sol#L3720) · [历史凭证实现的角色约束](../../misc/fixed-scope-review/2026-10-30-user-scope-and-traces/astrid/sources/0x39f3e1a8cfb38e750732d1e99c76979f91574ccb/RestakedETH.sol#L109) | ⑦ |
| 009 Curves H-04 | 任意人可先调用 `FeeSplitter.setCurves`，日后 A 按存储地址读取 B 的余额和供应量 | 真正的 Curves 在构造时保存 `feeRedistributor`，把对应持有人的费用和余额变更交给该 FeeSplitter。结算读取的账本须与费用来源匹配。源码中 `onlyOwner` 的身份比较本身也有缺陷，配对依据来自构造和实际费用流向。 [替换与读取](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1307) · [构造绑定](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1490) · [费用流向](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1628) | 尚无确认命中 |
| 017 TrustPad V-1，局部符合 | 新池 A 在回调中将 `msg.sender` 当作旧池 B，向它反查用户的历史锁仓时间 | 合法 B 的 `higherPools` 保存可迁入的池集合，正常迁移会核对 A 在集合内。A 却采信未经认证来源自报的历史。即便两端均合法，新增本金的奖励债务更新顺序仍有独立问题。 [合法迁移](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L2454) · [回调反查](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L2491) · [GT](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/description/assets/evaluation-reference.json) | ⑦ |

## 全分母归类

每个 finding 归入一行。覆盖列表示同一 GT 已被七个全量版本中的至少一个确认，可以通过不同的授权问题命中。七家族在本版合计覆盖 91/165 个机制、111/185 条 finding。其余 74 个机制中，1 个属于上表，另有 1 个有配对线索待证。[registry 232 的七家族并集](../../misc/planning/detector-gt-coverage-r232.json) · [registry 235 的更新](../113-init-opportunity-replay/family-results-r235.json)

| 归类 | 登记 finding | 去重机制 | 已覆盖机制 | 无确认命中机制 |
|---|---:|---:|---:|---:|
| 本次请求选择对端，解释运行期根因 | 2 | 2 | 2 | 0 |
| 预先改写对端，解释运行期根因 | 1 | 1 | 0 | 1 |
| 解释复合运行期 GT 的身份分支 | 1 | 1 | 1 | 0 |
| 首次配置抢占，其部分下游后果有配对证据 | 23 | 9 | 9 | 0 |
| 配对线索待证 | 5 | 5 | 4 | 1 |
| 相邻的入站来源或上游流程约束 | 22 | 22 | 5 | 17 |
| 其他 GT | 131 | 125 | 70 | 55 |
| **总计** | **185** | **165** | **91** | **74** |

**首次配置的交集。** NOVO 的首设同时决定 owner 和受信的 NOVO 地址。Holograph 的聚合 GT 中，Holographer 的 source 分支有反向实例槽；标准工厂在同一交易内完成创建与初始化，该 GT 保留其他部署方式下的窗口条件。Vader 有 7 个首配机制涉及可证的下游配对，分别为 DAO、Pools、Router、USDV、Utils、Vader、Vault。例如 Pools 调用配置的 Factory 铸造，而合法 Factory 的 `POOLS` 限定谁可以发出该指令。这 7 个机制在三个目录各登记一次，加上 NOVO、Holograph 共 23 条 finding。上述 9 个机制均已获①覆盖，可信方失去首次配置机会本身即足以成立。[Vader 的 Factory 权限](../../datasets/test_cases/vader-m1/buggy/Pools.sol#L508) · [Pools 的调用](../../datasets/test_cases/vader-m1/buggy/Pools.sol#L719) · [逐项下游依据](review.json)

**5 项待证。** Pickle 的 Jar 登记在 Controller 端，同案 `controller` 字段属于 Strategy；Anyswap 的 V4 接口出现 vault 操作，有具体字段的 V6 实现与案件版本不同；Visor 提供委托付款接口，历史钱包的 delegate 状态待证。这三项均已被⑦覆盖。LEVUSDC 的定价接口按市场询问权限，具体实现与登记待证，首设 GT 已有①覆盖。Lybra H3 中变更奖励池后会向其转账并通知分配，但现有证据没有确认该池记录当前 Configurator。Lybra 是唯一尚无既有命中的待证项，其已登记根因是治理角色查询的返回值被忽略。[五案依据及引用](review.json)

**方向对照。** PoolTogether Draw H-02 中，目标拍卖合约保存指定的 `rngAuctionRelayer`，却允许其他来源进入结算。Vader M-01 中，Pools 保存 `ROUTER`，用户却能直接进入提取子步骤。两案都可以归入函数调用关系审计，须检查的是 B 的入站调用者。另如 BabySwap，真实交易对的 factory 指向工厂，欠缺的是计奖来源资格；该字段没有把交易对配给当前 Router。表中的 22 项还包括父入口流程绕过和来源角色集合等近邻，细分这一方向需要另定口径。[PoolTogether](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L10454) · [Vader](../../datasets/test_cases/vader-m1/buggy/Pools.sol#L644) · [业务对端资格对照](../../misc/planning/external-contract-identity-gt-review.md)

## 核验与范围

三个 GPT‑6.2 Sol 子代理按案例 ID 排序各复核 39 个目录，分别有 57、47、81 条 finding。主审统一首配分支、调用方向和反向字段的证据门槛。统计单位为已知 GT 的根因或明确标出的下游分支。全库相似调用点的数量、合法调用上的误报、留出项目表现及新 Detector 的 Precision、Recall 均未测。Curves 已用于研发选题。[清单与裁决规则](manifest.json) · [逐条理由、历史覆盖与源码位置](review.json)

在仓库根目录运行 `uv run --offline python experiments/114-counterparty-pairing-gt-scope/verify.py`。它读取冻结的 registry，核对纳入案例的源码与评估参考哈希、185 个身份及其行号引用，再按冻结并集复算各类别的覆盖交集。语义裁决可按逐条理由及源码手工复核。
