# 176 条 finding 语义预分类一致性复核

> **2026-11-11 当前入口说明：** 本文正文继续冻结在 176 条历史输入，不机械改写旧 ordinal。当前 classified 清单已变为 117 案／173 条；旧 #20、#124、#128 对应 case 已排除，Malt M-05、MIMO M-06、Vader M-01 已按用户决定纳入 `relation_only / escape`。当前结果以 `semantic-preclassification.{json,md}` 和 `semantic-preclassification-qa.md` 为准；历史输入保存在 `archive/semantic-preclassification-2026-11-10-176-records/`。

本次只审阅三段研究草案及其本地 GT／源码证据，不修改 part JSON、datasets、正式分类、历史实验或网站。判断单位为稳定的 `(case_id, finding_id)`；相似校验机制不自动要求相同主类，需比较实际被行使的控制权。

> **后续主审结论：** 本文冻结了独立复核时的输入快照。合并阶段随后采纳“先看谁有权陈述外部业务事实，不按下游奖励倒推发行类”的优先规则，将 #26 从 `issuance_credential` 调整为 `trusted_source`，与 #17 保持一致；另将 #20、#110 调整为 `outside_authorization`。本文的冲突分析仍用于说明为什么需要该规则，但下述哈希与分布不是最终合并产物的计数，最终结果以 `semantic-preclassification.{json,md}` 为准。

## 输入与范围

已读取 A/B/C 全部 **176** 条（59 + 59 + 58），ordinal 连续为 1–176，并对重点比较项回看完整 evaluation-reference 的描述、限定、根因与路径证据；必要处读取原码。输入快照：

| 文件 | SHA-256 |
| --- | --- |
| part-a.json | `5748d935141b2de9aab170a1a2efc36e3bc354160191645763f574a931143a27` |
| part-b.json | `a65aff3d42e868e364f86374a1d3573a538df64d4f2d9f4a06c472c5709a82db` |
| part-c.json | `235a56a3b36b0fdb029395dfdc449e17d2b2c52b203c7b4688cd05f3ee893132` |

当前 primary 分布：governance_control 83、ownership_consent 41、issuance_credential 16、trusted_source 14、delegated_execution 10、relation_only 8、outside_authorization 4、uncertain 0。此处仅报告输入分布，不给出擅自改类后的新计数。

**需要优先人工裁定的是 #17 与 #26 的假历史／假成交量奖励边界；#91、#122 还暴露资格政策控制的定义边界。#18 与 #102 的主次类优先级需要明确规则，但在区分交易子步骤和完整账户执行权后，当前不同主类可以成立。治理配置与运行时来源两组没有发现必须直接翻转的同型冲突。**

## 1. governance_control 与 trusted_source

### 当前不同标签有依据的代表组

| 条目 | 当前判断 | 为何可以不同 |
| --- | --- | --- |
| #9 `curves-h4 / H-04`；#38 `dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report / V-1` | governance_control | 直接改协议已经采用哪个 curves／oracle 合约的配置。它们是来源配置者身份失守；后续假余额／假价格没有形成另一独立来源根因。 |
| #1 `axelar-m6 / M-06`；#115 `olas-h2 / H-02` | trusted_source | 已有可信名单／远端处理器配置未被攻击者修改；运行时验证却接受未登记同址远端或把配置的期望来源当成真实消息来源。被行使的是提供本次输入的来源资格。 |
| #158 `vader-m11 / M-11` | governance_control + trusted_source | 直接改 curated anchor 清单，且 reference 明确预期部署者负责来源选择，主类为治理；同一地址重复取得多个中位数席位是另一个去重／来源权重缺口，次类独立成立。 |
| #99 `maia-2023-05-h24 / H-24` | trusted_source | 正常 addLocalToken 本来允许用户发起登记，安全条件是 hToken 必须来自指定工厂，而非用户必须是治理者。公开消息通道可提交任意 localAddress，根链未证明其创建来源；持久写入 Registry 不自动把根因变成治理配置。 |
| #44 `dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report / AC-ROUTER-01` | trusted_source | tier 1 是自动识别真实 Router 后授予的资格，未要求全部真实 Router 由 owner 人工逐个批准；假 factory() 接口骗过的是运行时资格事实，不是公开 setter 直接任意覆盖费率。 |

证据锚点：[setCurves](/Users/chritch/CodeLibrary/Inconsistency-Research/datasets/test_cases/curves-h4/buggy/FeeSplitter.sol:1307)、[setOracleData](/Users/chritch/CodeLibrary/Inconsistency-Research/datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/buggy/MainContractFlattened.sol:2864)、[Maia _addLocalToken](/Users/chritch/CodeLibrary/Inconsistency-Research/datasets/test_cases/maia-2023-05-h24/buggy/maia-CoreRootRouter.54a45beb.sol:178)、[Vader listAnchor](/Users/chritch/CodeLibrary/Inconsistency-Research/datasets/test_cases/vader-m11/buggy/Pools.sol:2657)。

建议统一成可复用规则：**先问攻击者是否替换“谁被协议选为可信”的管理决定，还是在既有选择规则下提供了本不符合规则的来源事实。** 不用“有没有写 mapping”或“最后是否影响价格”代替这个判断。按此规则，上表可以全部保留。

#99 与 #158 看起来都在新增可信地址，但前者是许可式登记中缺工厂 provenance，后者是缺清单管理授权并另缺去重；现有 reference 给出了区分依据。#158 的“由部署者挑选来源”仍是冻结材料中的协议语义，不应推导任意公开池登记都必须治理授权。

## 2. trusted_source 与 issuance_credential

### 需人工选择：#17 与 #26 的“输入事实还是发行凭证”

| 条目 | 当前判断 | 实际共同点与差异 |
| --- | --- | --- |
| #17 `dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report / V-1` | trusted_source | 假旧池自报过去 lockStart，攻击者仍真实提供本金；历史与错误 debt 更新共同使新本金被追溯计奖。 |
| #26 `dc-bsc-0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32-01-report / V-1` | issuance_credential | 假工厂／假 pair 提供储备与假成交，Router 把预计成交量交给 swapMining，新增奖励依据失真。 |
| #34 `dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report / AC-REWARD-GENERATION-01` | issuance_credential + trusted_source | 对真实奖励记录绕过周期生成当期 waitRelease；自报 coinPrice 又是可分别约束的来源缺口。 |

**这里确有主判规则重叠，不能只用“奖励是下游结果”来区分。** #17 的历史是新计奖权益所需的事实依据，#26 的储备／成交量也是事实输入；#26 本身同样经过 Router → swapMining 的后续调用。如果“假凭证生成新增奖励权益”优先，#17 也自然落入发行类；如果“让任意外部合约自报奖励计算事实”优先，#26 也可能落入来源类。真实本金是否交付只排除了“本金仓位是伪造的”，不足以单独解决额外奖励的发行依据归属。

**建议：优先人工复核 #17 的 primary，倾向统一为 issuance_credential，与 #26 的虚假业绩／历史凭证计奖采用同一口径。** 历史认证与奖励凭证在本条是同一条因果链，不应为了保留两种说法自动加 trusted_source secondary。其独立存在于合法迁移的 debt 更新错误仍是业务记账问题，不另外算授权类。若决定保留 #17 trusted_source，应先给出一个不依赖函数分层、是否即时写入 pendingRewards 的语义分界，并同步检查 #26；本文件不代替该人工选择。

证据锚点：[#17 receiveUpPool](/Users/chritch/CodeLibrary/Inconsistency-Research/datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol:2491)、[#26 _swap](/Users/chritch/CodeLibrary/Inconsistency-Research/datasets/test_cases/dc-bsc-0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32-01-report/buggy/MainContractFlattened.sol:2240)、[#34 generateReward](/Users/chritch/CodeLibrary/Inconsistency-Research/datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol:151)。

### 当前一致、无需因“也会产生奖励”而改类的代表组

- #11 假 ERC1155 回调、#13 无真实本金登记、#32 假奖励记录、#67 假 restaked token 提款凭证、#70 假钱包入金、#73 假旧 staking 迁出证明，均直接制造无依据的新余额、份额、仓位或领取权；按 issuance_credential 一致。来源身份只为同一份发行凭证服务时不重复标次类。
- #87 `gro-h3 / H-03` 是未登记金库提供虚假 gain/loss，既能改变协议总体 PnL，也可报 loss；给固定 reward 铸造绩效奖励只是一个条件性分支。来源控制具有独立于新增奖励的协议核算效力，保留 trusted_source 有依据。
- #84 `gondi-h3 / H-03`、#85 `gondi-m10 / M-10` 接受的是清算／贷款成立事实并污染 outstanding 等经济记账，未在当前证据中凭空颁发独立的贷款持有凭证，保留 trusted_source。
- #116 `pooltogether-draw-h2 / H-02` 不仅给付奖励，还让假随机数、完成时间、序列与拍卖结果控制 draw 完结及已有储备分配。#115 处理远端奖励指令也首先涉及谁有权发出跨域业务指令。它们不能仅因存在 reward／支付便自动变成发行类。
- #34 的 remain 已是既有总权益、当期 waitRelease 尚未满足周期条件；#171 `vault-h4 / H-04` 则是已应计、已有配置受益人的无条件待领手续费被改向。两者可分别保留 issuance 与 ownership，但发行定义应明确是否包含“未来总权益提前变成即时领取权”，避免把所有 vesting／锁定状态变化都无差别当成新增发行。

### 另一项需人工确认的定义边界：#91 的“发行资格”

#91 `jpegd-m9 / M-09` 当前 issuance_credential；攻击者真实入金、获得正确数量自有份额，失守的是“EOA 或白名单合约才能参与”的资格。它与 #11／#70 的无真实背书发行不同，也与 #44 的伪 Router 身份取得费率资格相近。

建议明确：issuance_credential 是否覆盖**资产背书完整、仅发行参与者身份不合格**的情况。若覆盖，#91 现有类可保留，理由应写“发行资格”；不能因为检查使用 isContract 就改成 trusted_source。若发行类只覆盖发行者／凭证真实性，应将 #91 保留为人工待定，而不是凭 _mint 的出现强行归发行。这是类别定义选择，不是发现新漏洞或修改 GT。

## 3. ownership_consent 与 delegated_execution

### 主类优先级需明确：#18 与 #102

| 条目 | 当前判断 | 复核意见 |
| --- | --- | --- |
| #18 `dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report / V-1` | ownership_consent + delegated_execution | 公开兑换子步骤脱离入金／份额核销／领奖约束，按金库全部当前余额授权聚合器，再接受任意 aggregatorData。A 段把既有库存用途和协议指令范围视为两项控制。 |
| #102 `maia-2023-09-h1 / H-01` | delegated_execution | payableCall 是完整账户对任意 target 的通用执行 API；没有 requiresApprovedCaller，使 caller 取得账户执行身份，ERC20/NFT 转出被视为其后果。 |

两者均可用自选 calldata 让协议身份直接转出现有资产，**仅以“已直接能转出资产”不足以支持 #18 ownership 而 #102 delegated**；B notes 的“执行身份优先于下游损失”和 A notes 的“资产主类、执行次类”需要一项共同的优先规则。

建议明确采用：**完整账户／通用执行器的调用授权失守，主类 delegated_execution；面向特定存取／换仓业务、绕过具体资产来源或核销依据的子步骤，主类 ownership_consent，只有另外独立暴露指令／身份范围才加执行次类。** 按此规则可以保留 #102 delegated 和 #18 ownership + delegated，但 #18 的理由必须继续依赖金库全部库存授权、缺少本次资产凭据这一独立范围缺口，不能只说“它能转币”。若不认可该交易语义与通用账户的区分，就应人工选择二者共同优先级，而不是由不同段随意决定。

证据锚点：[#18 _swap](/Users/chritch/CodeLibrary/Inconsistency-Research/datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/MainContractFlattened.sol:4335)、[#102 payableCall](/Users/chritch/CodeLibrary/Inconsistency-Research/datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol:1811)。

### 当前一致、应保持区分的代表组

- **使用他人既有 allowance：** #4、#8、#27、#56、#78、#96、#121、#169、#176 都是资产持有人已信任工具／池，不代表任意外层 caller 取得该笔资产用途、参数或受益人的决定权，ownership 主类一致。#24 与 #176 还有可定位的任意协议 calldata 执行范围，给 delegated secondary；#121 的 Instructions 是特定仓位操作，没有凭同一 operator 授权链再增加第二类。
- **新建协议自身 allowance：** #25、#47 的直接敏感转换是代理把自己的 spender 能力授予任意 target／spender，故 delegated 主类一致。其后受控 spender 是否真正转走留存资产仍需余额与成功扣款，不因潜在财产后果自动加 ownership。
- **伪造受托执行身份：** #69 的 ERC2771 signer 后缀、#88 的 Holographer caller 后缀、#108 的获准 selector 与真实 calldata 不一致，直接失守的是身份／指令委托范围，delegated 主类一致。#69 销毁交易池余额的确定路径不等于存在第二项独立资产授权漏洞；与 #24 的“真实代理身份但未经 payer 同意消费既有 allowance”可以不同。
- **策略执行范围与管理配置范围：** #98 `maia-2023-05-h1 / H-01` 在 token 停用后继续借用策略的提款／增债能力，delegated；#174 `yaxis-m13 / M-13` 在 vault 许可撤销后继续增加／移除策略配置，governance。两者都缺目标范围检查，但被行使的是不同能力，不应按“都是白名单漏查”硬并一类。
- **先接管管理角色再获得执行能力：** #3 升级、#37 Carrot 任意下游转发、#127／#172 实现或库初始化不可互相按最终后果套类。#3 直接改实现选择是 governance；#37 直接借现有 Carrot 身份执行任意 Pool 指令是 delegated；#127／#172 先建立实现／库管理权，后续 delegatecall 或销毁不再单独变更 primary。

### 需人工确认：#122 是否真的属于“委托执行”

#122 `rubicon-m31 / M-31` 当前 delegated_execution。源码确有 authorized contracts 专用四参数 offer 的主体限制意图，普通 caller 可绕过；但 caller 使用自有资金、以自身身份建自己的订单，没有另一个账户／代理／协议身份被其借用，也没有 delegatecall 或 allowance 范围逸出。

它与 #25／#102／#108 具有的“受托身份或能力范围”不同，更接近**受限业务路径的参与资格／政策许可**。若 delegated_execution 被定义为所有“指定合约专用路径”的执行资格，那么 #122 可保留，但该定义须明确扩展；否则当前标签仅以“能执行特殊路径”作为理由，会使 delegated 类吸收大量一般访问控制。

建议把 #122 与 #91、#83 `ethena-m1 / M-01`、#94 `lens-m4 / M-04` 一起人工讨论资格／政策控制：#91 是发行参与者资格，#83 是已授权持有人的禁入政策，#94 是全局暂停效力。它们分别暂放 issuance、governance、governance，未必是误分，却证明“五类按受保护对象划分”尚需说明如何容纳执行时资格／暂停政策。若维持严格的五类原义，#122 宜暂留 uncertain 待定义决定；不建议因为最终订单簿报价可能受影响便改 trusted_source，也不宜把实际主体限制逸出说成只有合法路径受阻。

## 建议的人工决策顺序

1. 先决定 #17 与 #26：历史／业绩事实何时视为发行凭证，何时是独立可信来源控制；这是当前最直接的主判规则重叠。
2. 明确 #18／#102 的特定交易资产范围与通用账户执行权优先规则；当前标签可以保留，但必须共享同一判据。
3. 明确发行类是否包含 #91 这种参与者资格，以及执行类是否包含 #122 这种没有受托身份的特殊路径资格。#83／#94 同时作为政策效力的对照，避免仅按函数名选类别。
4. 其余代表组按上述区别保持；secondary 仍只记录同一 finding 的独立控制边界，不给每个假来源都加 trusted_source，也不给每项潜在转币后果都加 ownership。

这是一份一致性审阅及建议清单，不代表用户已经接受任何改类，也不回写正式 GT。

