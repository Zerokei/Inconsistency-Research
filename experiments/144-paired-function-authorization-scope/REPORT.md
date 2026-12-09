# 相近业务函数的授权差异能为多少 GT 提供直接修复依据？

在 registry 235 的 117 个纳入目录、185 条 finding、165 个去重机制中，22 项能由同项目原版源码中的相近函数给出直接修复依据。现有 Detector 已覆盖其中 12 项，尚未覆盖 10 项。10 项中有 8 项涉及不应放行的操作，另 2 项的登记问题是合法操作被拒绝。此处的“直接”是依据源码做出的局部修复判断。没有实施逐案补丁、回归测试或 Detector 推理。

## 计数

| 源码及登记材料支持的判断 | 全部 GT | 已有 Detector 确认覆盖 | 仍无确认覆盖 | 旧研发池 |
|---|---:|---:|---:|---:|
| 可直接迁移授权规则 | 22 | 12 | 10 | 10 |
| 有具体参照，充分性或适用条件待核 | 29 | 15 | 14 | 14 |
| 本轮未找到满足定义的参照 | 114 | 77 | 37 | 36 |
| 合计 | 165 | 104 | 61 | 60 |

“仍无确认覆盖”采用八个 Detector 的实际并集。“旧研发池”把当时两条在研线的目标预先占位，两种口径下可直接修复的十项相同。22/165（13.3%）表示在本登记集内找到这类修复依据的比例；10/61（16.4%）表示它在当前余集中的选题空间。研发后实际能找回几项、产生多少误报，均待测。[已有覆盖](../../misc/planning/detector-gt-coverage-r235.json) · [研发池](../../misc/planning/detector-selection-pool-r235.json)

## 判据

每个候选都应能交付一个三元组：目标函数、参照函数、可迁移的授权条件。两个函数在业务上分别有意义，可以是普通与 payable 变体、同一对象的创建后管理动作、同一种资产的出入，或同一协议在两个组件中执行的同类授权。对两个函数分别标明操作人、被操作的账户或资产、角色与生命周期。先解释它们为什么共享这项具体规则，再比较代码。

令 `f` 是目标，`g` 是参照，`Q_g` 是参照中实际生效的一项授权条件，`M` 把参照角色及业务对象映射到目标中的角色及对象。接受一对函数要同时满足三件事。

1. 项目中有独立依据表明，映射后的条件 `M(Q_g)` 适用于 `f` 的这项操作。例如订单创建时记下所属仓位，目标与参照操作的正是该订单。将扣款来源固定为调用者、从可信登记中选择唯一凭证，也可以落实授权。
2. 在 `f` 中局部补入、替换为或对齐到 `M(Q_g)`，足以消除这条 GT 的完整授权根因。单个 GT 有多个入口时都应说明。目标需要新增授权数据、拼合两种原本分立的资格、改动消息编码或新建流程时，已有参照只能提供部分设计依据。
3. 迁移之后，源码支持的本人操作、合法委托、正常部署、公开代办或结算仍能完成。只阻断所有调用并不能证明修复充分。对于权限过严的 GT，则要恢复被误拒的合法主体，并保留独立的拒绝条件。

源码只出现一个可疑入口、两个变体共用同一错误、同一入口的两个分支、普通父流程与它暴露的同一个子步骤，都不足以建立本研究要求的函数对。纯资产类型或数值检查也单列，例如 Vader 的基础资产枚举。没有给“函数名近似”或“modifier 不同”单独计分。

## 十个仍未覆盖的直接候选

| GT | 目标与参照 | 具体可迁移的规则 |
|---|---|---|
| #20 AISPACE | `setSwapPairs` ← `setMarketAddress` | 两者为同一买卖税流程配置可信市场地址。目标还留有被注释的 `onlyOwner`。使用同一实际治理门禁，保留管理员标记交易对。[目标](../../datasets/test_cases/dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/buggy/MainContractFlattened.sol#L943) · [参照](../../datasets/test_cases/dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/buggy/MainContractFlattened.sol#L994) |
| #21 AurumNodePool | `changeNodePrice`、`changeRewardPerNode` ← `setMaxNodes`、`setTeamFees` | 同一节点系统的全局经营参数受 owner 管理。两个遗漏入口均适用，普通创建节点和领收益仍可调用。[目标](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/buggy/MainContractFlattened.sol#L573) · [参照](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/buggy/MainContractFlattened.sol#L593) |
| #82 Ethena | 份额赎回 ← 份额转移 | 赎回查 caller 和 receiver，转移还按份额来源检查持有人的受限角色。沿用对真实持有人的限制，并保留授权代理与专用管理路径。[目标](../../datasets/test_cases/ethena-m1/buggy/StakedUSDe.sol#L3472) · [参照](../../datasets/test_cases/ethena-m1/buggy/StakedUSDe.sol#L3492) |
| #85 Gondi | `mergeTranches` ← `refinancePartial` | 再融资要求执行者就是该项融资的 lender。合并接口又明示合并方须持有所选分段，应把执行者与这些分段的共同 lender 对齐。[目标](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L389) · [参照](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L235) · [接口](../../datasets/test_cases/gondi-m10/buggy/Pool.sol#L3762) |
| #89 INIT Capital | `updateOrder` ← `cancelOrder` | 调用者的仓位必须是所选订单记录的仓位。同一归属检查可直接加入更新路径，公开成交入口保留。[目标](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3394) · [参照](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3251) |
| #92 Lens M-03 | `unfollow` ← `processBlock` | 在 FollowNFT 层，由已认证的 Hub 解除既有关注关系。目标多加的通用 NFT 授权会误拒已有专项关注许可的 Profile，Hub 已在外层认证 Profile 操作者。属于合法操作受阻。[目标](../../datasets/test_cases/lens-m3/buggy/FollowNFT.sol#L4027) · [参照](../../datasets/test_cases/lens-m3/buggy/FollowNFT.sol#L4120) · [接口](../../datasets/test_cases/lens-m3/buggy/FollowNFT.sol#L1485) |
| #94 Lens M-08 | `approve` ← `transferFrom` 的转移钩子 | Token Guardian 对真实持有人生效。授权入口应按 tokenId 解析这一主体，保留调用者的标准 ERC721 代理资格及撤销授权路径。[目标](../../datasets/test_cases/lens-m8/buggy/LensHandles.sol#L3087) · [参照](../../datasets/test_cases/lens-m8/buggy/LensHandles.sol#L3208) |
| #97 Maia H-01 | `manage` ← `replenishReserves` | 策略对该 token 的登记和 token 当前是否获准是两个条件。参照实际执行两者，取用储备也应补入后者，策略身份和额度检查继续保留。[目标](../../datasets/test_cases/maia-2023-05-h1/buggy/BranchPort.sol#L1248) · [参照](../../datasets/test_cases/maia-2023-05-h1/buggy/BranchPort.sol#L1262) |
| #129 TraitForge M17 | `nuke` ← `listNFTForSale` | 两者检查业务合约是否获准处置该 NFT。全局批准应以真实 NFT owner 为授权人，发起人自己的操作资格另行保留。属于合法操作受阻；登记叙述中的单 token 已批准情形会通过原析取，不能用作这处拒绝的例证。[目标](../../datasets/test_cases/traitforge-m17/buggy/NukeFund.sol#L4032) · [参照](../../datasets/test_cases/traitforge-m17/buggy/NukeFund.sol#L3467) |
| #171 yAxis | `addStrategy`、`removeStrategy` ← `reorderStrategies` | 三者都有 strategist 门禁，参照还要求治理当前认可目标 vault。只迁移 `manager.allowedVaults(_vault)`，不需要迁移排序特有的两项策略参数检查。[新增](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L101) · [移除](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L172) · [排序](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L224) |

其余 12 项直接候选已被既有 Detector 覆盖：#8、#38、#48、#54、#61、#66、#73、#79、#101、#111、#112、#140。其中 Maia #101 的 `VirtualAccount.call` 与 `payableCall` 很适合作实现对照：两者都从同一虚拟账户批量调用，前者执行的 `requiresApprovedCaller` 认可本人或获准 router。目标自身的 ETH 总额检查也必须保留。多个旧式 owner 重设案例结构接近，评估时应按共源实现分组。[普通入口](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1792) · [带款入口](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1811) · [角色规则](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1886)

## 参照存在但仍不足的情形

- **正常权限本来就不同。** Spartan #123 的单项领取绑定调用者，批量领取指定成员且仍付款给该成员。认定成员独占结算时机，需要额外政策。Munchables #110 与 Spartan #124 明确支持代存，直接搬用本人操作的主体绑定会取消代存。Centrifuge #7 的领取、可改收款人的赎回也有这个区别。[七项源码复核](../../misc/planning/detector-families.md#七项候选的源码复核registry_version-235)
- **参照只修本地。** P404Token #44 的 `transferFrom` 能给出 NFT 同意检查，目标还须绑定真实 owner。登记实现仅有外部 NFT 的 `burn` 接口，可确认本地规则缺口，无法据此确认完整外部效果。[参照检查](../../datasets/test_cases/dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report/buggy/MainContractFlattened.sol#L910) · [外部边界](../../datasets/test_cases/dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report/buggy/MainContractFlattened.sol#L1070)
- **需要组合条件或改流程。** TraitForge #128 有真实的 `onlyAllowedCaller` 参照，但只替换原门禁会阻断构造期调用，须额外组合 owner 与 allowedCaller。GYM #13 的父流程能说明 Bank 的职责，原版同级本金确认入口没有实际执行 `onlyBank`。两例均不计直接。[TraitForge 构造](../../datasets/test_cases/traitforge-h6/buggy/NukeFund.sol#L3633) · [GYM 已有参照审查](../../misc/planning/f1-review-after-fixed-patterns.md)

上一轮讨论的七项中，直接项为 Gondi #85、INIT #89。Centrifuge #7、P404Token #44、Munchables #110 和 Spartan #123、#124 各自有可比入口，但仍带条件。

## 归组与下一步实验

既有 F1 对照强调两条业务路径能对同一状态键做同类变更。这里改为检查同一权限能否在**独立函数之间迁移**：取消订单和修改订单写不同字段，仍能共用订单归属；父入口和裸露子步骤可以写同一状态，却不提供同级业务参照。适合暂归函数关系审计，与②的调用边并列。旧数据的 F1 候选有 55 项，和本次的版本、分母及定义均不同，不能直接拿来计数。[旧 F1 定义和范围](../../misc/planning/gt-detection-paths.md#f1-definition)

建议先实现“缺少限制或查错主体”一支，将 8 个未覆盖 GT 作为开发线索。首轮用未标注的生产源码产生函数对，记录每项目产生几对、提交几条去重报警、报警是否给对参照及具体规则。保留公开代办、构造首设与运行期改配、合法代理作为对照；GT 和修复版只在冻结输出后用于裁决。报告报警 Precision、直接可配对 GT 的 Recall、对既有 Detector 并集的实际新增，以及能够保留合法用法的修复比例。已审视的 GT 均属开发资料，未知项目泛化需要另设按协议与共源实现隔离的评估集。

## 复核材料

这是 GT 知情的回顾性研究。两名独立上下文的 GPT-6.2 Sol 子代理逐案审查中间两片，第三名 Sol 审阅实验设计。主审完成首尾两片：前 44 项从既有逐案文档与登记证据重投影，并补核相近函数和重要边界。各片为 44、43、42、36 项。七项跨组分歧保留初判和主审裁决，最终计数以主审裁决覆盖分片初判。个别案例在另一个 Decent 目录找到的代码只作旁证；#79 的直接参照可在自身目录内找到，#81 的上下游组合未计入。没有按逐案独立双盲、已验证修复或阴性测试结果计分。[1–44](batch-1.json) · [45–87](batch-2.json) · [88–129](batch-3.json) · [其余编号与字符串身份](batch-4.json) · [主审裁决](adjudications.json) · [冻结清单](manifest.json)

只读核验在仓库根目录运行 `uv run --offline python experiments/144-paired-function-authorization-scope/verify.py`。它核对冻结输入和纳入源码的 SHA-256、165 个机制的唯一归属、源码锚点范围与交叉计数；人工语义判断和补丁有效性不属于该脚本的验证范围。
