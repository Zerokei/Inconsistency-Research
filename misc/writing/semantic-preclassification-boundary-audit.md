# Finding 级语义预分类的全量边界复核

> **2026-11-11 当前入口说明：** 本文是 120 案／176 条历史草案的冻结边界复核，正文中的 ordinal、哈希和 “outside” 建议不随当前清单重写。此后，旧 #20、#124、#128 对应 case 已转为 excluded；用户又决定将 Malt M-05、MIMO M-06、Vader M-01 纳入 `relation_only / escape`。当前 117 案／173 条结论以 `semantic-preclassification.{json,md}` 和 `semantic-preclassification-qa.md` 为准，历史输入保存在 `archive/semantic-preclassification-2026-11-10-176-records/`。

本轮独立扫描当前 176 条 finding 的描述，并对下列候选读取完整 evaluation-reference、限定条件和登记源码证据。判断单位是 `(case_id, finding_id)`，沿 manifest 的 classified cases 顺序和各 case 的 judge 顺序枚举。本文只给研究候选与定义建议，不修改 A/B/C JSON、正式 GT、用户分类库、datasets、实验历史或网站。

最值得处理的结论有三点：收费/服务准入、受限持有人资格、合约白名单准入和暂停期行为，确实暴露五类语义的覆盖压力；#20 按本质定义应归 outside_authorization，当前草案已采纳这一重审结论；没有发现可以高置信地把当前五类中的某条直接改成 relation_only 的条目，#134 与 #175 只能作为一次性治理状态定义的敏感性对照。不能用 relation_only 暂存已经确认实际发生的政策越界，也不能因为两个函数行为不同，就把普通会计差异当成授权关系问题。

## 输入与复核口径

- 120 个 classified cases，176 条 findings，ordinal 为 1–176；A/B/C 合并后的 ordinal 和稳定身份与原 judge 枚举完全一致。
- 合并主审完成后的三段 primary 合计：governance_control 83、ownership_consent 41、issuance_credential 15、trusted_source 14、delegated_execution 10、relation_only 7、outside_authorization 6；总计 176。复核启动时 #20 还是 trusted_source，随后改为 outside；主审又按本文揭示的边界把 #26 统一为 trusted_source、把 #110 改为 outside。具体改判理由以主报告为准。
- manifest SHA-256：`ad394b1e9648922487739209e1515fb9d4cd70cb65d74b08ba9296618e8275e7`。
- A JSON SHA-256：`113349fff243c697cec1d473c985ca8cb573bf3fd9dfd4afdbadc11c3a489ee8`。
- B JSON SHA-256：`2411f4f630fe286cdf38d5b075645ace3b4b8a3f19a06906328fd3280abb838a`。
- C JSON SHA-256：`235a56a3b36b0fdb029395dfdc449e17d2b2c52b203c7b4688cd05f3ee893132`。
- 复核特别检查了暂停、黑名单、白名单/合约资格、费率优惠与服务付费、时间间隔、同区块限制、公开子步骤和历史/经济计算。普通初始化项、明确的 owner/角色覆盖、任意铸造和他人资产处分没有因为“带有某种政策”而自动移入新类。
- 本文三张候选表共 16 个不同 ordinal：第一组 7 条新类候选；第二组 2 条低强度 relation_only 敏感性候选；第三组 7 条 outside 候选/维持项，其中 6 条在合并主审结束时已经在草案中归 outside。它们不是新的正式分母，也不表示全部 16 条都应改类。

## 一、实际控制权逸出，但五类主类不自然的候选

可考虑一个窄定义的 `eligibility_policy`（资格／政策约束控制）：协议已明确规定某主体、对象或服务操作，只有在身份资格、名单状态、暂停状态、付费记录或规定的执行窗口满足时才获准执行；主体没有满足该依据，却实际取得或使用了被禁止的业务能力。它保护的是既有政策对业务能力的准入效力，不是修改政策配置本身的管理权。

这个定义只能作为剩余语义使用：若已经直接侵害资产主人的同意、改写管理配置、无依据发行新权益、冒用可信结算来源或越出明确受托执行范围，仍优先使用相应五类。一般算术正确性、滑点是否足够、快照是否准确和所有防重入条件，不能仅因它们也是 guard 就全部变成“政策授权”。

| ordinal | case_id / finding_id | 当前 primary | 建议落点 | 具体根控制权与五类不足 |
| --- | --- | --- | --- | --- |
| 81 | `decent-bridge-m2 / M-02` | relation_only | eligibility_policy / escape；强候选 | 用户自行准备桥接资产并支付底层执行成本，却未经配置后的 UTB 协议费收取/签名路径，直接得到同一桥接服务。控制者是规定收费准入的服务协议方；用户没有拿别人本金、改治理配置、取得虚假资产凭证、伪造来源或借用他人的 allowance。既然收费绕过已由报告与 sponsor confirmed 支持，就不应因五类放不下而留在 relation_only。证据：Router.bridgeWithPayload 与 UTB.retrieveAndCollectFees、Adapter.onlyUtb 的完整调用链，reference revision 3。 |
| 83 | `ethena-m1 / M-01` | governance_control | eligibility_policy / escape；强候选 | 被 FULL_RESTRICTED_STAKER_ROLE 限制的是实际份额 owner；有合法 allowance 的未受限代理仍能让该 owner 赎回。owner 对代理同意完全有效，被越过的是协议针对 owner 的业务禁入资格。攻击者没有改写角色配置或行使设置黑名单的管理动作，所以把“治理设定政策失效”一律叫 governance_control 会把政策设定权与政策执行效力混为一类。证据：_withdraw 只查 caller/receiver，登记 ERC4626 _spendAllowance 路径仍有效。 |
| 91 | `jpegd-m9 / M-09` | issuance_credential | eligibility_policy / escape；强候选 | 未白名单合约在 constructor 中以 extcodesize==0 通过 noContract，并实际存款。它交付真实资产、得到正常计算的份额，没有伪造发行证明；同一个 noContract 也用于 withdraw，表明保护对象是合约参与业务的资格，而不专属于新份额发行。若仅因 deposit 后有 _mint 就归 issuance，将随入口选择改变本质相同的准入漏洞类别。证据：YVault.deposit、withdraw、noContract 的源码注释明确限制未白名单合约。 |
| 94 | `lens-m4 / M-04` | governance_control | eligibility_policy / escape；有明确暂停范围前提 | NFT owner/operator 在自身 NFT 操作授权全部成立时，经 removeFollower/burn 触发 _unfollow，越过 LensHub.unfollow 的 Paused 限制。控制者是设定业务冻结范围的协议方；用户没有改 Paused，也没有获得暂停管理角色。此项仅在“暂停必须冻结所有 unfollow 状态变化”的规范成立时属于实际政策越界；若规范未证实，应保留 uncertain/待澄清，而不是仅凭 guard 差异确认权限漏洞。reference qualifications 已承认暂停范围是策略推断。 |
| 34 | `dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report / AC-REWARD-GENERATION-01` | issuance_credential，secondary trusted_source | eligibility_policy / escape；可保留独立 trusted_source secondary；中强候选 | 真实奖励记录的 remain 总额度已存在且不会凭空增加，受益人也不变；外部调用者实际控制的是把既有分期权益提前转成 waitRelease 的节奏。即使传真实价格，也可不检查/更新 lastMineTime 而连续生成，说明 mineFrequency 是独立的执行时条件。若把任何“未到期→可领取”变化都叫新增发行，issuance 的范围会吞并既有权益的兑现政策。另一个独立缺口是 caller 可自报 coinPrice，仍可由 trusted_source 描述。证据：reference revision 4 的 E-operation、E-mine、E-generation；限定条件明确说危害为提前释放既有分期权益，而非任意增发。 |
| 44 | `dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report / AC-ROUTER-01` | trusted_source | eligibility_policy / escape；或保留 trusted_source 的“外部身份资格”解释；中等候选 | 普通辅助合约通过伪 factory() 接口，被自动提升为 tier 1，取得只应随真实 Router 资格授予的费率优惠；资产主体同意、allowance、黑名单与限额均正常。最直接的语义是错误取得收费待遇资格，而非向协议提交价格/历史/结算事实的来源。现有 trusted_source 明列“外部身份”，因此并非完全放不下；它是类别边界压力证据，不能单凭此项断言必须新增第六类。不要把本项当成所有非 Router 不得转账。 |
| 122 | `rubicon-m31 / M-31` | delegated_execution | eligibility_policy / escape；中等候选 | 源码明确规定 matchingEnabled 时四参数非撮合 offer 仅供 authorized contracts，但普通 caller 可用自己的资产执行该特殊建单模式并 insert。没有实际的 principal/agent 委托、allowance 或身份转发机制；如果 delegated_execution 被解释为所有“特定主体才可执行的函数”，它会退化为一般权限漏洞的同义词。用“特定合约参与者的业务模式资格”更直接。若维持较宽的协议执行能力定义，现有 delegated_execution 仍可保留，不应降为 relation_only。 |

#81、#83、#91 是最明确的剩余准入语义；#94 的类型很清楚，但成立范围需规范证据。#34、#44、#122 适合用来测试新类与原五类的分界，不能在没有优先规则时简单扩充一个包罗所有规则的“政策”大类。

## 二、五类可能被硬套、但更应 relation_only 的敏感性候选

本轮**没有发现高置信、可直接从现有五类下调到 relation_only 的条目**。五类里多数真实存在第三方已经行使的受限控制权；最终出现回滚、阻断或没有直接获利，不能抹去先前发生的控制权抢占。以下两条是唯一值得明确记录的理论敏感性候选，当前建议仍保留 governance_control，除非后续明确否定所述首次状态的保护归属。

| ordinal | case_id / finding_id | 当前 primary | 在何种解释下可落 relation_only | 本轮建议及必须澄清的问题 |
| --- | --- | --- | --- | --- |
| 134 | `unlock-m8 / M-08` | governance_control | relation_only / blocked：如果新 PublicLock 模板本体的初始化机会被认为不是预先归可信模板登记流程控制的状态，且攻击者设置的角色与任何业务权限无关，那么可确认的后果只是管理员 setLockTemplate 依赖一次已消费步骤而回滚。 | 目前保留 governance_control / escape。reference 明确将模板首次初始化纳入 onlyOwner 的完整登记流程；第三方不只是使调用失败，还实际消费了该流程应支配的一次性状态。需要判断的是该初始状态的授权归属，不是“最终是否改成功 publicLockAddress”。敏感性强度低。 |
| 175 | `yield-m7 / M-07` | governance_control | relation_only / blocked：如果 createJoin 的公开创建及 caller 获 ROOT 本来就是正常工厂使用、且同一 factory/asset 的规范地址没有为治理接入保留的控制语义，那么攻击者只创建了自己合法拥有但未登记的 Join；后续治理流程缺少复用/处置该已部署 Join 的路径。 | 目前保留 governance_control / escape，置信度中等。Wand.addAsset 的 auth、后续角色授予和唯一 CREATE2 地址可共同支持“首次部署状态属于完整治理接入流程”的解释；如接受该保护对象，抢占已经发生。不能称其接管现有 Join 或协议资产。敏感性强度低至中。 |

相反，#81 收费绕过、#83 黑名单资格绕过、#91 非白名单合约进入、#94 在应暂停时仍执行，均有实际行为被完成。只因它们在五类中不自然而改为 relation_only，会把“分类体系不足”误写成“没有控制权逸出”。

现有 #93、#101、#131、#132、#133、#173 的 relation_only / blocked 与这里不同：事实指向额外身份限制、错误授权主体或缺少可达的授权执行路径；尚未证明缺乏授权者反而执行成功。#132 还存在正式 reference 示例与源码 OR 条件的矛盾，应先澄清证据，见 C 段 notes；本轮未改写该 GT。

## 三、仍在 GT，但按本质定义更像 outside_authorization 的候选

这里要区分“来源身份不可信”与“真实价格源容易被操纵”，也要区分“授权路径缺失”与“普通工作流少更新一项数据”。资产损失、套利或交易回滚本身均不是权限越界的充分依据。

| ordinal | case_id / finding_id | 当前 primary | 建议落点 / 候选强度 | 为何不是或未证明是授权问题 |
| --- | --- | --- | --- | --- |
| 20 | `dc-bsc-0x274b3e185c9c8f4ddef79cb9a8dc0d94f73a7675-01-report / V-1` | outside_authorization（复核前 trusted_source） | 维持本轮已修正的 outside_authorization / none；强 | 源码 sell/getTokenPriceSellc 经固定 IRouters 及其 factory 查 pair/getAmountsOut；未见调用者伪造 factory 身份、替换可信 router、伪造 pair 回调，公开 addLiquidity 登记又被 reference 明确排除为未经授权根因。主要缺陷是把假设交换的输出当成库存兑付价格，却不执行交换或更新该池，从而重复消费经济状态。“价格可被交易者塑造”不足以证明来源身份影响权越界，否则一般现货 oracle/经济攻击都会被泛化为 trusted_source。只有补充一个独立、明确的来源身份/结算凭证授权约定，才有依据恢复原 trusted_source 归类。 |
| 53 | `dc-eth-0x4b89f8996892d137c3de1312d1dd4e4f4ffca171-01-report / V-1` | ownership_consent | 有条件的 outside_authorization / none；新增低强度复核项，暂不直接改类 | sellTokenForLRC 按固定 Seller/recipient 执行库存兑换，套利依赖同一真实 AMM 现价与无独立价格保护。reference 把“触发者应具备授权”列为推断，但现有源码证据并未区分受限操作者与原本 permissionless keeper。无需 caller 提供本金，不能单独证明其没有协议授予的公开执行权限。若规范确认任意人本来就可触发费用变现，问题是抗操纵/滑点经济设计，应 outside；若能证明金额/时机必须由资产管理者决定，当前 ownership 可保留。需先补授权意图证据，不能用获利反证其必然越权。 |
| 104 | `malt-m5 / M-05` | outside_authorization | 维持 outside_authorization / none；需在政策新类讨论中明确边界 | 操作者用自有 B 资金给自有 A 建仓，A 再处置自己的份额；同区块平均值异常来自快照在 diff==0 时不更新 lastTotalBonded。E-M-judge 将 notSameBlock 视为弱 nonReentrant 防护，现有证据不足以证明“同一受益仓位本区块无业务资格”是独立的主体授权规则。不能因存在一个时间 guard 就把历史会计错误升格为政策权限。只有规范明确把受益仓位/操作者的同区块行为资格作为保护对象，才考虑 eligibility_policy / escape；这应当是定义决定，不是看到时间限制就机械纳入。 |
| 110 | `mimo-m6 / M-06` | outside_authorization（复核前 relation_only） | 维持合并主审已采纳的 outside_authorization / none | Factory 按指定 owner 正常初始化并交出所有权，少的是 Registry.currentProxy 同步。现有 reference 自称这是业务可用性/登记流程不完整，且 qualifications 说明具体 action 路径未纳入；所给证据没有展示哪项本应允许的授权判定实际拒绝该 owner。若只有实例查找/登记不完整，应与 #147 一样按普通流程完整性判 outside，不能把一切“合法功能不好用”都当 missing authorized path。只有补出具体授权门禁如何因此阻断合法 owner 的源码链，才足以恢复 relation_only / blocked。 |
| 124 | `salty-h1 / H1` | outside_authorization | 维持 outside_authorization / none；已有项 | release 本来公开且 beneficiary 固定为 Upkeep；调用者没有改接收者、越过 vesting 或新增领取额度。step11 错把“本次尚未释放数量”当成应转出的全部到账余额，导致原已释放代币被遗漏。没有独立证据说明公开触发释放的时点本应由团队另行同意，属于跨路径会计缺陷。 |
| 128 | `stader-m11 / M11` | outside_authorization | 维持 outside_authorization / none；已有项 | 满足阈值的公开分红按固定比例/收款目标执行，settleFunds 仍只允许 nodeRegistry；历史分红是否纳入罚款覆盖属于财务结算口径。攻击者选择一次合法分红时点，并不等于其获得了受限罚款结算的执行权。 |
| 147 | `vader-m1 / M-01` | outside_authorization | 维持 outside_authorization / none；已有项 | 用户处理自己的份额，底层退出只是漏做 Router 的 IL 保护补偿和存入记录更新，没有授权主体、可达资格或控制范围差异。与 Salty/Stader 采用同一口径：一对函数的业务待遇不一致本身不足以进入 relation_only。独立 transferTo 钓鱼 finding 不合并进本条。 |

第三组并非建议撤销所有经济相关 GT。对于 #20，当前事实未显示认证来源被替换；对于下述 #17，恰有未认证历史主体实际被接受，两者必须分开。

## 四、已检查但不据此提出换类的对照

| ordinal / finding | 保留的语义与理由 |
| --- | --- |
| 17 `dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report / V-1` | 保留 trusted_source 的候选判断：receiveUpPool 直接把未认证 msg.sender 当成旧池，读取其自报 isLocked/depositLockStart。rewardDebt 顺序错误也能在合法迁移中出现，属于可拆出的会计因素；但这不消除伪旧池历史被接受这一独立来源根因。应避免将整个 finding 只按错误奖励后果纳入 outside，也不能把未执行且包装返回有缺陷的 PoC 当成功实证。 |
| 85 `gondi-m10 / M-10` | 保留 trusted_source：清算合约虽在 accepted 集合，却不是贷款已创建事实的授权来源，_isLoanContract 的角色分工明确且原报告支持。既有合法身份并不代表所有输入事实都由它认证；无需为了“有角色但功能不匹配”再造一项政策主类。 |
| 98 `maia-2023-05-h1 / H-01` | 保留 delegated_execution：真实 PortStrategy 借取协议资金的受托对象范围，在治理停用 token 后本应被收回。它是明确策略委托能力的撤销/范围问题，五类能够自然覆盖；若讨论政策类可作对照，但不构成缺类的必要证据。停用后回收路径受阻不是本 finding 实际取款逸出的替代解释。 |
| 111、125、126 的第三方重锁/代领 | 保留 ownership_consent：即使资产不付给攻击者，第三方仍替权利人决定既有仓位解锁、领取时点或权重状态。它们与 #34 的协议统一释放频率不同，受保护的是具体人的既有资产/领取状态。 |
| 130 `tapioca-h19 / H-19` | 保留 issuance_credential：非主链实际独立发行本应由主链分配编号的新仓位，执行链条件约束的是发行权本身。合法跨链端点认证不消除该越界；主链被阻断是后果，不能只落 relation_only。不是每个 chain/time guard 都需要新政策类。 |
| 174 `yaxis-m13 / M-13` | 保留 governance_control：strategist 对已被治理撤销许可的 vault 继续增删策略，实际执行的是管理配置动作，属于管理权限的对象范围，不是普通用户使用服务的资格。 |
| 12、18、35、79 的公开子步骤 | 继续依据具体资产/领取权/执行身份判断：分别实际处分池资产、以金库身份任意兑换、清除他人待领额度、在协议上下文执行调用。公开子步骤并不天然 outside，也不天然 relation_only；要看第三方究竟取得了何种根控制权。 |
| 条件性首次初始化与 owner/角色覆盖项 | 保留 governance_control：成功调用实际建立管理身份或关键可信配置；未核实真实部署窗口只限制利用前提，不自动变成没有权限问题。标准原子部署的反向证据、实现/代理存储区分及历史 EVM 限制继续保留。 |

## 建议的后续判断顺序

先核实“谁在什么对象/状态下被允许执行什么”，再判断实际执行者是否缺少这一依据；之后才给根控制权语义。对于“资格／政策约束控制”候选，先用 #81、#83、#91 和有规范支持的 #94 试定义，再检查是否把 #104 一类执行安全/会计问题错误吸入。

relation_only 应只覆盖授权条件、授权主体关系或合法授权执行路径本身的关系问题；若实际已经发生有规范依据的政策越界，应解决五类覆盖问题。若差异只有价格、账务、状态更新或步骤完整性，则 outside 或待补证据，不能凭旧标签、pair function 或经济损失反推权限。

本复核任务本身只编辑本文件，没有自行修改正式分类。合并主审随后已采纳 #20 与 #110 的 outside 重审，并将 #26 与 #17 统一为 trusted_source；#53 仍需补授权意图证据，#132 仍应先澄清已有 GT 表述矛盾。其余新类候选用于确定理论边界，不作为自动调整正式分类库的决定。

