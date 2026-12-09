# 需单列讨论的案例

窗内候选已在 registry 403 全部裁决。下表保留影响准入判断的事实、已核验的结果及缺证条目的重开条件。匿名告警缺源码、日期或项目名冲突等材料问题见各批的 `insufficient_evidence` 记录。[最终来源台账](review-ledger.json)

| 案例 | 授权边界 | 定案结果或重开条件 |
|---|---|---|
| [xLOOTStaking](dossiers/xloot-staking/V-1.json) | NFT 持有人只能支取已经累积、尚未兑现的奖励。 | 项目文档确认持有与分配规则；原调查点名的实现与历史编译原件精确匹配。registry 402 已收录。 |
| [Reserve M-05](reviews/c4-001.json) | 切换 era 时免于承担损失，可能是违反了已确定的损失归属，也可能是协议对不同时间持仓的定价方式。 | 确定损失在哪一刻归属给哪一份额，以及有无独立主体越过这项约束。 |
| [Karak M-04](reviews/c4-001.json) | 惩罚请求排队后新存入的资产是否受已有请求约束，将决定是超出罚没范围，还是存入时已接受这一风险。 | 报告中有项目方异议，需核对当期明确的覆盖规则。已入库的 H-04 单独处理。 |
| [Phi M-06](reviews/c4-002.json) | 旧接收地址在协议费用目的地址变更后继续收款，可能是有效历史安排，也可能是前任保留收益权。 | 明确地址变更对既有作品、已产生费用和未来费用的生效范围。 |
| [Phi H-04](reviews/phi-archive-r304.json) | 项目方认为更新后可重开铸造，裁判认可对既有持有人的影响。H-07 有证据支持的转让性和默认图像问题已单独入库。 | 仍缺限制重开铸造这一操作的同期规则。 |
| [Notional V1、ether.fi / Veda、DeltaPrime](reviews/dhl-historical-release-followup-r304.json) | Notional 同名文件在三个版本均有差异。ether.fi 的旧 Ethereum 队列与原审计 Git 文件也不同，已取得被项目点名的精确编译档案。DeltaPrime 的事发版本已由独立复盘及编译档案确认。 | Notional 缺事发构建归属，列为证据不足。后两案已入库。[ether.fi](dossiers/etherfi-atomicqueue/V-1.json) · [DeltaPrime](dossiers/delta/V-1.json) |
| [Superposition M-01](reviews/c4-003.json) | 接收确认被错误处理。需要区分托管方的防误收保护和对资产归属的独立决定权。 | 查明是否存在受限制的接收操作、该限制造成的业务效果以及受益的未授权主体。 |
| [Kakarot M-02](reviews/c4-005.json) | 消息携带错误的发送者身份。下游可能用它鉴权，但哪个主体能因此行使哪项受保护操作尚不明确。 | 对应版本中依赖该身份的受保护业务操作及其预期授权关系。 |
| [Blackhole M-02](dossiers/blackhole/M-02.json) | 角色列表写错，已查到的业务鉴权读取另一份权限标记。 | 找到使用错误列表并据此放行的生产操作。原审标题和已修复状态不足以证明该额外权限可行使。 |
| [Blackhole M-07](dossiers/blackhole/M-07.json) | 同一 finding 记载了路由器阶段判断错误，也记载了底层入口可直接绕过父合约。报告整体经复审。 | 目前登记路由器根因。底层路径的逐入口历史证据、修复范围和独立根因身份单列，避免既遗漏又重复计数。 |
| [UNCX Smart Token Vesting V2](dossiers/uncx-vesting-v2/V-1.json) | 共享池份额核算导致一个仓位取得其他仓位已获分配的代币。 | 项目官方复盘明确资产的原定归属，registry 401 按一个独立越权根因收录。现有家族尚无直接映射。 |
| [UniLend](dossiers/unilend-pool-v2/V-1.json) | 仓位有未偿债务时，其可赎回抵押受限。 | SlowMist 独立指认了事发池实现，其编译输入和项目固定版池文件吻合。registry 398 已收录。 |
| [Ethena Labs M-02](https://code4rena.com/reports/2024-11-ethena-labs#m-02-non-whitelisted-users-can-burn-ustb-and-redeem-collateral-during-whitelist_enabled-state) | 审计 README 概括为白名单限制赎回。项目方明确把单笔赎回的决定交给有专门角色的 Redeemer。与已登记的 M-01 相比，普通账户无法独自处理这笔赎回。 | 裁判按审计文档保留 Medium。论文裁决为证据不足，重开须核实特殊赎回权限是否受同一名单约束。 |
| [Unruggable M-02](https://code4rena.com/reports/2024-12-unruggable-invitational#m-02-opfaultverifier-ingests-games-that-resolve-incorrectly) | Optimism 拒绝依赖被列入黑名单的争议实例提款。项目方对该名单是否也控制通用状态读取提出明确异议。事后补丁增加了终局性检查。 | 需有一般读取受相同政策约束的证据，或一项实际依赖该认证的受保护操作。 |
| [Liquid Ron M-01](dossiers/liquid-ron/M-01.json) | 底层验证者按每日最低质押余额计奖，金库份额分享其全部资产的净值。新增份额在奖励确认前后获得价差。项目方确认缺陷，修复采用随预期奖励调整的存款费。 | 核对金库份额持有人是否被独立规定须参与同一计提期，或是否仅需按正确净值或费率支付对价。 |
| [SIR Trading](dossiers/sir-vault/V-1.json) | 历史金库的付款受结算对手方身份约束。 | 项目引用的固定提交、独立调查和事前编译档案共同确认旧金库版本。registry 403 已收录，映射 C2。[登记回执](../../misc/dataset-workbench/case-imports/exp280-sir-vault-2025-03/applied.json) |
| [CoW / GlueX](https://forum.cow.fi/t/cip-55-slashing-of-the-gluex-solver/2649) | DAO 记录了协议费用损失和撤销旧处理组件额度的处置。能取得 CoW 结算合约资料，并不能证明取得了事件中负责处理费用的 GlueX 实现。 | 仍缺旧处理组件的确切生产实现和版本依据。 |
| [NOYA M-24](reviews/noya-policy-and-version-r291.json) | 原审将累计存款上限理解为限制金库风险的硬约束；项目方明确表示接受更高存入，并将检查解释为防止操作失误。 | 需有能约束另一方决策的同期政策，才可将超额存入计为越权。 [项目方意见](https://github.com/code-423n4/2024-04-noya-findings/issues/1288#issuecomment-2126620659) |
| [Panoptic M-07](dossiers/panoptic/M-07.json) | 项目复审确认已经修正奖金中的佣金口径。M-02、M-09 允许清算原本健康的账户，M-07 则发生在符合清算资格的仓位。 | 是否另有独立于奖金计算的资产处分额度仍缺证。 |
| [NMT 与 SquidRouterModule](reviews/dhl-root-relations-r289.json) | 调查和后续审计确认是五月同一事故的同一委托认证缺陷。六月审计列有旧模块的文件指纹，也记载了修复中移除模块。 | 缺把五月事发版本与六月审计文件绑定的可复核材料。 [Consensys Diligence 审计](https://diligence.security/audits/2026/06/new-market-trading-contracts/) |
| [1inch Fusion V1](dossiers/fusion/V-1.json) | 项目方确认共享结算组件出现非预期执行。调查者给出了每笔订单的受托资格以及对应的历史源码。 | 结算文件已与历史编译档案核实，登记 1 个根因。受影响 resolver 的库存用于说明损失，独立归因仍缺证据。 |
| [Aztec Connect](reviews/dhl-three-version-publications-r397.json) | 项目复盘明确涉及 Solidity 结算层。 | 两个公开标签与退役前档案仍缺事发版本指认。若项目发布生产构建归属，重开。 |
| [Venus THE](reviews/dhl-three-fixed-publications-r397.json) | 治理确认供应硬上限，补丁有独立审查。 | 修补范围已经明确，事前的市场构建仍缺固定版本归属。 |
| [NOYA M-50](reviews/noya-policy-and-version-r291.json) | 原审和历史码均表明，默认账户提款可能形成债务。普通提款和开立借款由同一管理角色办理，底层明确支持有负余额的账户。 | 需核实普通提款有无独立的用途限制，以及该笔债务是否越过金库有效的借款阈值。 |
| [Resupply](dossiers/resupply/V-1.json) | 事前三份资料曾给出不同的文件指纹。项目所引历史提交中的两份文件与被指认市场的编译来源对应，已按 E3 入库。 | 登记范围限于已对齐的市场实例与核心文件。[三版对照](reviews/resupply-revision-comparison-r304.json) |
| [Ramses M-02](reviews/c4-eight-early-archives-r331.json) | 原审确认闪贷回款后自动分账比例有误。 | 固定源码与原始披露均支持协议少收费用，未发现某个主体实际扩大了支取权限。按已披露影响归为范围外。 |
| [Ekubo M-03](adjudications.json) | 正式报告同时描述了超退和少退。 | 仍缺特定订单实际取得额外退款的证据。 |
| [Virtuals M-17、M-20](reviews/virtuals-olas-archives-r331.json) | 终审分别记载提案可多执行一次、撤出后可继续行使奖励权。 | 在审计版本中，已执行状态会阻止普通执行，奖励结算还读取同期质押余额。两条均列缺证，重开需有能解释上述约束及额外授权效果的同版证据。 |
| [BendDAO H-02](reviews/c4-eight-other-archives-r331.json) | 独立复审确认已修正超额退款。 | 原审提交下的生产文件尚不可得。取得与原审文件身份一致的完整历史原件后可重开准入。 |
| [Rubicon H-11](reviews/rubicon-archive-r331.json) | 报告中的最低数量检查发生在扣费之前。 | 尚需同期资料确认该限额约束净到账额，并确定实际结算如何使用返回值。 |

Hegic 旧池涉及第三方用户资产的证据仍不足。MBU 已验证的是代币，原始研究用还原结果分析其业务模块，该模块的历史 Solidity 原件尚缺。三条匿名事件亦记录了逐项重开条件。[Hegic 与 MBU](reviews/dhl-historical-confirmations-r388.json) · [三条匿名事件](reviews/dhl-anonymous-provenance-r395.json)

## 旧窗补录

Union Finance M-03 的固定原审版本确认直接转账与代理转账对扣账账户的白名单资格执行不一致。registry 404 已单独登记为一个独立根因，映射 A3，尚未运行 Detector。[案卷](dossiers/old-window-union/M-03.json) · [旧窗复核与身份核对](reviews/union-old-window-review.json) · [登记回执](../../misc/dataset-workbench/case-imports/exp280-union-finance-2021-10-m03/applied.json)
