# 280 · 公开审计与事件中的操作级越权

**当前使用范围（registry 405）。** 本报告保留 registry 403、404 的来源判读和统计。窗内新增 147 个根因和旧窗单列的 Union Finance M-03 均已移至[待人工复核区](../../datasets/pending_review/README.md)。304 是本实验冻结的原库与扩充候选合并数。当前论文评测取[原有 157 个根因](../../datasets/cohorts/overgrant-r257.json)。

研究时间窗为 2024 年 10 月 1 日至 2026 年 10 月 31 日，含首尾两日。Code4rena 按最终报告公布日取 High 和 Medium，DeFiHackLabs 按事件发生日取公开披露。一次事件可能涉及多个根因，同一根因也可能出现在两个来源。下列目录按来源条目计数。

## 来源目录

- [Code4rena 报告清单](catalog/c4-reports.json)列出 81 篇最终报告。每篇在 [reports](catalog/reports/) 单列，记录 H/M 标题、原编号、来源链接和正文哈希。只有正文条目和报告小计对齐才进入抽样。[官方目录](https://code4rena.com/reports)
- [DeFiHackLabs 事件清单](catalog/dhl-incidents.json)含总索引中的 357 条和仅在详情标题中出现的 2 条。总索引中有 1 条缺详情标题，另有 1 条的索引日期与详情日期冲突。跨表可能重名或改名，359 是来源记录数。[上游快照](https://github.com/SunWeb3Sec/DeFiHackLabs/tree/3fc50d028dd340f4664348cfb238b59dd97e9217)
- [逐月清点](catalog/months.json)列出 25 个月的报告数、已核对报告数、其中的 finding 数和事件来源条目数；缺页有独立状态。[批次清单](catalog/batches.json)使用来源稳定 ID，可从上次登记的位置继续。
- 81 篇报告共 882 项，含 262 High、620 Medium。加上 DeFiHackLabs 的 359 条记录，本轮来源分母为 **1,241**。MIMSpell3 与 Abracadabra 指向同一事件。UniV2 与 VRug 的关系缺证，分别保留来源 ID。[来源身份核对](catalog/identity-review.json)

## 登记与原库重复

两来源的 1,241 条记录均已裁决，候选清零。按来源记录计，146 条支持独立准入，5 条归为同根因旁证，1 条对应原库根因，379 条证据不足，710 条在范围外。同一根因的多条披露保留各自来源 ID。[逐月及年度统计](progress.json) · [新增根因及登记回执](admitted-roots.json)

窗内结果冻结于 registry 403，确认 **148 个独立越权根因**。其中 Code4rena 新增 123 个，DeFiHackLabs 新增 24 个，合计 147 个。Superposition H-02 已在原论文基线登记。年度归属按根因的最早窗内来源日期计算。

| 统计时段 | Code4rena 新增 | DeFiHackLabs 新增 | 原库已有 | 时段内已确认根因 |
|---|---:|---:|---:|---:|
| 2024 年 10–12 月 | 17 | 2 | 1 | **20** |
| 2025 年全年 | 71 | 13 | 0 | **84** |
| 2026 年 1–10 月 | 35 | 9 | 0 | **44** |

将 147 个新增根因与 registry 257 的 157 个基线根因合并，共 **304 个独立根因**。合并清单保留原根因 ID，标明 148 个窗内根因及各 Detector 的新增目标。原工具成绩沿用当次评测分母。[合并评测清单](expansion-cohort.json) · [冻结基线](../../datasets/cohorts/overgrant-r257.json)

registry 397–400 登记 Huma、UniLend、YieldCore 和 Alkemi 四宗事件，共五个根因。Alkemi 的两个根因分别影响健康仓位能否被清算、清算后存款人可支配多少净权益，共用同一事件和版本记录。Huma 的三个池有同一种授信资格失效问题，计为一个根因。[Huma](dossiers/huma-legacy-v1/V-1.json) · [UniLend](dossiers/unilend-pool-v2/V-1.json) · [YieldCore](dossiers/yieldcore-rwavault/V-1.json) · [Alkemi](dossiers/alkemi-earn-public/V-1-V-2.json) · [与历史登记的身份核对](reviews/new-versus-baseline-identities-r400.json)

复核 registry 396 的全部 139 个新增根因后，56 个可直接对应现有 Detector，先前记录为 76 个。变动主要涉及 E1。从公共池多领只证明领取人超出自己的权益，归入 E1 还需要第三方账户被直接扣减的证据。17 项早期记录已从原登记叙述补齐操作、授权主体、实际决定者及越权范围。20 项的原始授权条款引用仍需加强。复核由代理完成。[逐项复核](reviews/admission-quality-r396.json) · [家族裁决](reviews/family-primary-r398.json)

registry 401 又收录 UNCX Smart Token Vesting V2。项目方明确说明，参与者提走了分配给其他仓位的资产，因而可以确认超出处分授权的对象。Ethereum 与 Base 的目标文件指纹相同，多个网络共计一个根因。已核实的凭据支持按越权收录，当前家族暂不映射。[项目原始复盘](https://uncx.network/vesting-incident) · [评测案卷](dossiers/uncx-vesting-v2/V-1.json) · [完整函数位置](reviews/uncx-evaluation-reference-r401.json)

registry 402 收录 xLOOT Staking。项目文档说明，每期按持有量快照分配奖励，领取人可支取累计未兑的部分。事发研究指出，有效持有的同一 NFT 在一次结算内被反复计入。已将研究点名的 4 月 15 日实现对齐到事发前的精确匹配编译记录，核对全部 17 份输入的内容指纹。4 月 8 日的相似记录没有另计。[xLOOT 案卷](dossiers/xloot-staking/V-1.json) · [七个近次入库根因与原库的身份核对](reviews/new-versus-baseline-identities-r402.json)

registry 403 收录最后一条窗内候选 SIR Trading。项目复盘引用的固定提交、独立调查指认的事发金库和事前编译档案共同支持历史版本归属。金库生产文件统一换行后与编译输入的内容指纹吻合。结算对手方身份约束失效，归入 C2。[SIR 案卷](dossiers/sir-vault/V-1.json) · [登记回执](../../misc/dataset-workbench/case-imports/exp280-sir-vault-2025-03/applied.json) · [各来源裁决及重开条件](review-ledger.json)

359 条 DeFiHackLabs 事件均已记录首次以当前身份出现在冻结目录的日期，依据三个 README 在第一父链上的 1,209 次变更。EtherVista 于 10 月 9 日发生，到 11 月 13 日才以该身份进入目录，因此按事发日纳入。[逐条目录历史](catalog/dhl-index-history.json)

registry 389–396 新增 8 个事件根因。DeltaPrime、1inch Fusion V1、Alkimiya、Resupply、Kame、TokenHolder、Abracadabra 取得了事发组件的版本证据。ether.fi 的第八个根因属于 E2。项目确认，以太坊旧队列接受了未经付款人同意的结算指令。目录和项目披露的日期有差异，目录记作 9 月 9 日，项目复盘记作 9 月 11 日，均在同一月内。[前七项登记](reviews/dhl-historical-confirmations-r388.json) · [ether.fi 准入](dossiers/etherfi-atomicqueue/V-1.json)

对 registry 391 的 134 项新增和原 157 项基线另作身份核查。新增项之间有 126 对共享至少一份源码的完整文件指纹。NOYA、GTE 和 SecondSwap 三组，各组中的缺陷可独立修正。同日匿名记录与 WETC 的关系尚不确定，仅计 WETC。其余五组相近披露也保留了逐项理由。随后五项新增已逐一与原始登记库和其他新增根因核对项目名、部署身份和文件指纹。[首批对照](reviews/new-versus-baseline-identities-r391.json) · [主审结论](reviews/primary-identity-reconciliation-r395.json) · [后五项对照](reviews/new-versus-baseline-identities-r396.json)

对应 124 个窗内已确认 Code4rena 根因的原始 finding 标题中，只有 NOYA H-08 和 Virtuals H-01 匹配 `access control` 词组。Karak H-04 的标题描述运营者注销后仍被罚没，Intuition M-01 的标题描述签名未覆盖有效期。二者分别涉及谁仍有权罚没，以及谁有权决定签名可使用的时段。仅按该标题词组检索，这批已确认根因的对应标题中会漏掉 122 条。[标题口径与匹配条目](progress.json) · [Karak 原审](https://code4rena.com/reports/2024-07-karak#h-04-violation-of-invariant-allowing-dsss-to-slash-unregistered-operators) · [Intuition 原审](https://code4rena.com/reports/2026-03-intuition#m-01-unsigned-validity-window-metadata)

在一组单独核对的 19 条早期 DeFiHackLabs 候选中，Moonhacker、SorStaking、IdolsNFT 的事件披露与可复核的历史源码相符，三者已入库。其余 16 条分别记录了尚缺的授权依据、组件身份或版本归属，以及取得什么证据后可以重审。[19 条逐案记录](reviews/dhl-early-archive-r331.json)

授权边界复核、历史版本对齐和根因去重都会改变初审计数。UniLend 的披露同时涉及份额计价和赎回权限，两份分析都记载借款人在债务尚存时取回了本应受限的抵押物。主审据此从范围外调回候选，核实事发版本后登记。台账保留各次判断和最终裁决。[进度表](progress.json) · [主审记录](adjudications.json) · [SlowMist 复盘](https://slowmist.medium.com/analysis-of-the-unilend-hack-90022fa35a54) · [SolidityScan 复盘](https://blog.solidityscan.com/unilend-finance-hack-analysis-5ac7bb71850d/)

DeFiHackLabs 的 359 条记录中有 358 个可定位的详情标题，41 个匹配英文词组 `access control`。以 registry 403 的来源裁决计，这 41 条中有 3 条已入库、37 条缺证、1 条在范围外。[冻结目录标题](reviews/dhl-access-control-labels-r291.json) · [逐条书目](reviews/dhl-catalogue-coverage-r331.json) · [最终裁决](progress.json)

64 个批次都已完成排除项抽查。对每批初审判为范围外的来源按同一哈希顺序抽取两条，仅有一条时取该条，合计 127 条。复查后 102 条维持范围外，8 条进入候选，17 条改为证据不足。这组结果提示，对单笔抵押物释放额度、借款资格和重复扣减的初审需扩大复核。每批排除数不同，这些比例不能直接作为全样本漏标率。[逐项抽查记录](exclusion-audit.json)

针对上述问题，又从 registry 283 时按经济、资产或会计原因排除的记录中选出 215 条复核，与前述 127 条没有重复。两轮判读后 11 条重新进入候选，75 条证据不足，129 条维持排除。11 条中有 9 条来自 Code4rena、2 条来自 DeFiHackLabs。此次有意复查最容易混淆的理由，不能据此推算未审合约的越权发生率。[冻结选择](catalog/economic-exclusion-recheck-r283.json) · [逐项对照](reviews/economic-exclusion-reconciliation-r283.json)

161 条 C4 来源已核对原始提交和历史版本指引。36 条有独立复审确认缓解，2 条经复审仍未缓解，123 条未核明独立复审结论。其中两条 NOYA 发现可由 Custodia 的复审表按原始问题编号对上。修复状态是一项证据，论文准入另行核对实际授权边界。[C4 早期来源](reviews/c4-provenance-early.json) · [C4 后期来源](reviews/c4-provenance-late.json) · [复开九项](reviews/c4-provenance-reopened-r284.json) · [NOYA 修复复审](reviews/c4-mitigation-updates-r291.json)

冻结书目批次所含的 148 条 DeFiHackLabs 候选中，17 条的最高书目层级为项目方复盘，7 条为治理记录或公告，122 条为第三方研究，2 条为告警或报道。后续核对先追溯官方材料所述的事发版本与受保护操作，再归并跨来源记录。[书目索引](reviews/dhl-bibliography-index.json)

在有第一方资料的 24 条历史事件候选中，独立复核可从其中 18 条读出受保护的操作和谁能决定它。另有 4 条的第一方资料不足以判断，2 条存在分类分歧。后两条是 Resupply 和 UNCX，主审当时保留候选，取得版本和授权依据后均已入库。语言与版本要单独核对。yETH 的根因在 Vyper 池，Aztec 2.0 的主要根因在证明电路。另案 Aztec Connect 缺事发 Solidity 组件的版本依据。[文献判断](reviews/dhl-project-policy-review.json) · [主审依据](adjudications.json)

registry 284 时仍在候选中的 147 条 DeFiHackLabs 记录已逐条进行文献二审。二审支持 110 条保留候选，29 条证据不足，8 条在范围外。主审将其中 16 条暂时无法重取原文、但初审已记下具体文献证据的条目保留为待核候选。registry 291 时该批为 126 条候选、13 条缺证、8 条范围外。随后 Secured Finance 的历史版本得到核实，已从该批候选进入 GT。Ekubo 的涉事路由用 Huff 编写，Silo 事件发生在隔离的测试组件。Balancer V2 的临时份额按闪兑规则结清，复盘将根因归于舍入误差。每条记录均保留各次裁决和来源可读状态。[前 74 条](reviews/dhl-candidate-policy-first-r284.json) · [后 73 条](reviews/dhl-candidate-policy-last-r284.json)

两对目录条目各有同根披露。Abracadabra 与 MIMSpell3 已归入同一个 E1 根因。两条记录分别给出原始出处，受影响历史组件的编译来源与项目固定提交相符。New Market Trading 与 SquidRouterModule 均因缺版本依据列为证据不足。[来源归并](reviews/dhl-root-relations-r289.json) · [Abracadabra 准入与旁证](reviews/dhl-historical-confirmations-r388.json)

1inch 的项目公告和独立复盘分别确认 Fusion V1 和当时的订单结算组件，后者已与完整验证的历史编译档案对齐。Aztec Connect 已核对两份审计原件，但尚需把事发版本与 Solidity 组件的独立责任联系起来。Venus THE 仍缺该次事件与具体合约版本的对应关系。[1inch 准入](dossiers/fusion/V-1.json) · [Aztec Connect 版本证据](reviews/dhl-late2026-retired-binding-r388.json) · [Venus 治理与版本记录](reviews/venus-historical-citations-r291.json)

对于 152 条 Code4rena 来源记录还复核了同一根因被多次披露的可能。SecondSwap H-02 已按原审生产源码登记。H-01 的买方提前领取也源于同一托管归属进度，记为该 GT 的另一份披露（`corroborating`）。该报告的 10 条候选最终归为 9 个 GT。组件相同而授权失效原因不同的发现分别核对。[早期记录](reviews/c4-root-relations-early.json) · [后期记录](reviews/c4-root-relations-late.json)

registry 291 时仍列为候选的 116 条 Code4rena finding 已按固定 ID 全部进行政策复核。98 条有文献支持继续，10 条缺少明确政策或业务效果，6 条建议排除，2 条应核对同根关系。主审保留了有异议的判断。例如 Ramses M-02 的实收费用有明确归属，仍待核实 LP 是否能实际支取协议份额。Ekubo M-03 的原审同时报告超退和另一配置下少退，先列缺证。到 registry 304，这 116 条已有 12 条独立入库，1 条归并到已登记根因，3 条排除、12 条缺证、88 条继续。88 条中，59 条已有可访问的历史版本引用，28 条当时未定位固定版本，1 条原审引用的归档不可用。[冻结候选与排序](catalog/c4-candidate-policy-r291.json) · [前 58 条](reviews/c4-candidate-policy-early-r291.json) · [后 58 条](reviews/c4-candidate-policy-late-r291.json)

Secured Finance 的项目复盘直接列出修复前的文件，历史发布包标明版本为 1.5.0。附录六处引用涉及五份不同源码，原文件与三条链的九份官方归档合计有 27 处编译来源指纹匹配。项目把三条链的影响归于同一根因。登记用以太坊发布归档中的 TokenVault 标识，逐市场逐区块的实现指向仍属未知。Resupply 的事前审计、事故复盘和事后审计引用了三份指纹不同的文件。复盘点名的市场和核心文件均与项目当时的固定提交及对应编译来源吻合，现已登记 E3。[Resupply 准入](dossiers/resupply/V-1.json) · [三版原文指纹](reviews/resupply-revision-comparison-r304.json) · [九案归档线索](reviews/dhl-retired-archive-pointers-r291.json) · [两案文件级证据](reviews/dhl-project-file-attribution-r293.json) · [Secured Finance 准入](dossiers/secured-finance/V-1.json)

registry 305–331 新增 27 个根因，来自 LoopFi（9）、Phi（8）、Recall（4）、Next Generation（3）和 Megapot（3）。其中 Phi 为 2024 年 10 月公开，Recall 为 2026 年公开；审计仓库名称中的月份不能代替报告公布日。Megapot M-07 与 M-08 记为同一配置权限根因 M-01 的补充披露。Recall H-08 的子网准入失效单独登记，其涉及原生资产实缴的另一部分归入 M-03。[LoopFi](reviews/loopfi-archive-r304.json) · [Phi](reviews/phi-archive-r304.json) · [Recall](reviews/recall-three-archive-r304.json) · [Next Generation](dossiers/next-generation/) · [Megapot](reviews/megapot-archive-r304.json)

对 registry 304 的 88 条 Code4rena 候选逐项重读原始报告的文件引用。37 条在各自 finding 正文中直接引用同名审计仓库固定提交的 Solidity 文件，其中 Next Generation M-02、Recall H-01 两条早先标作版本未知。两条均已取得原件并按 Git blob 核验。对 DeFiHackLabs 的 6 条历史事件又核对了 10 份原件。Notional V1 的首审、续审、发布版文件均可取得，事发构建归属仍缺证，冻结时归为证据不足。[逐条报告引用](reviews/c4-original-archive-citations-r304.json) · [六案历史版本复核](reviews/dhl-historical-release-followup-r304.json)

registry 331 时，尚有 61 条 Code4rena 候选。逐项回到固定审计版本后，51 条独立入库，Olas H-10 的相关分支归并至 H-06，Ramses M-02 归为分账计算错误，另有 8 条缺少历史原件、授权政策或实际放行的证据。审计报告可以确认缺陷；例如 BendDAO H-02 的修复已有独立复审，但原审版本仍缺完整源码，尚不能作为源码评测样本。[61 条逐项结论](reviews/c4-archive-reconciliation-r331.json) · [BendDAO 等八项的原始依据](reviews/c4-eight-other-archives-r331.json)

DeFiHackLabs 新入库的 WETC、SuperRare 和 GiddyVaultV3 均有调查者明确指认的事发合约，并能与历史编译归档对上。另四项已取得审计或发布原件，仍缺将具体版本归属于该次事件的记录。可获得的源码和已证明的事件版本在台账中分别记录。[WETC](dossiers/wetc/V-1.json) · [SuperRare](dossiers/superrare/V-1.json) · [GiddyVaultV3](dossiers/giddy-vault-v3/V-1.json) · [四项版本缺口](reviews/dhl-four-release-archives-r331.json)

在 registry 403 的 147 个新增根因中，59 个符合至少一个冻结的 Detector 定义，88 个尚无直接映射。各家族的目标数为 A1（2）、A2（5）、A3（0）、B1（0）、B2（1）、B3（0）、C1（5）、C2（6）、D1（1）、E1（10）、E2（5）、E3（26）。多重匹配按家族分别计数。本轮依据源码和冻结定义确定目标，实际检出与误报待运行后评估。[逐根因映射](admitted-roots.json) · [各家族目标](expansion-cohort.json)

| 来源记录 | 主审结论 | 登记依据 |
|---|---|---|
| Karak H-04 | 新增。服务的罚没权在运营者脱离注册关系后仍可生效。归入「授权相关状态更新的一致性约束错误」。 | [registry 258 准入记录](../../misc/dataset-workbench/case-imports/20261201-karak-h04/applied.json) · [案例](../../datasets/pending_review/karak-2024-07-h04/description/index.html) |
| Reserve M-01 | 新增。产品治理可分配产品收益，也能借同一权限减少有独立约定的 DAO 费用。归入「未经授权的资产处置」。 | [registry 259 准入记录](../../misc/dataset-workbench/case-imports/20261201-reserve-m01/applied.json) · [案例](../../datasets/pending_review/reserve-2024-07-m01/description/index.html) |
| Superposition H-02 | 同一原始 finding、同一审计与生产源码，已在 registry 257 论文基线计为 #126。 | [基线清单](../../datasets/cohorts/overgrant-r257.json) · [逐项准入与复核决定](adjudications.json) |
| Blackhole H-02（2025-07-03） | 新增。受信工厂流程持有启动奖励，公开子步骤也能支出这笔库存。适配 A2。 | [registry 260](../../misc/dataset-workbench/case-imports/exp280-blackhole-2025-05-h02/applied.json) |
| Intuition M-01（2026-04-27） | 新增。签名验证了钱包所有者，但执行层采用的授权期限没有被该签名覆盖。 | [registry 265](../../misc/dataset-workbench/case-imports/exp280-intuition-2026-03-m01/applied.json) |
| Meta Pool（2025-06-17） | 新增。真实质押是取得可赎回 mpETH 份额的前提，事发版本容许无对应入金的发行。适配 E3。 | [项目复盘](https://docs.metapool.app/assets/post-mortem.pdf) · [registry 284](../../misc/dataset-workbench/case-imports/exp280-metapool-2025-06-mpeth/applied.json) |

首次校准抽样的 20 项包含 3 个文献候选、14 个范围外条目和 3 个缺证条目。Code4rena 的 10 项均排除，其中 K2 M-17 确有访问名单失效，受影响实现为 Rust。DeFiHackLabs 的 CoW/GlueX、MoneyMon 和 xLOOT 进入源码复核。三者分别涉及协议费用处分权、签名授权的领取权及单份奖励的可兑现次数。[C4 校准](reviews/c4-pilot.json) · [DeFiHackLabs 校准](reviews/dhl-pilot.json)

20 个校准条目中有 5 个在后续复核中改判，最终 12 个在范围外、7 个缺证、1 个入库。每项均保留初审意见、最终裁决和证据位置。[校准样本逐项对照](reviews/pilot-authorization-evidence.json)

[逐项总台账](review-ledger.json)覆盖全部 1,241 个来源 ID，保留公开资料初审、审计文件清单筛除及主审裁决的依据。[当前计数](progress.json)由同一份台账复算。NOYA 最终报告的 86 个 H/M 只列索引，本实验补核了[全部原始提交](reviews/noya-original-review.json)。[边界问题](BOUNDARIES.md)列出会改变准入判断的具体事实。经主审调整的意见保留在[裁决文件](adjudications.json)，初审原文可回查。

## 旧窗补录

Union Finance M-03 的终审公布于 2021 年 12 月 8 日。原审的固定提交证实，直接转账与代理转账对扣账账户的白名单资格执行不一致。registry 404 已单独登记为一个独立越权根因，按冻结定义映射 A3。该案尚未运行 Detector，作为旧窗补录单列于发布清单。上述窗内来源分母与合并评测集均冻结于 registry 403。[旧窗复核](reviews/union-old-window-review.json) · [案卷](dossiers/old-window-union/M-03.json) · [登记回执](../../misc/dataset-workbench/case-imports/exp280-union-finance-2021-10-m03/applied.json)

## 语义复核与准入

沿用 [registry 257 的 157 个独立根因](../../datasets/cohorts/overgrant-r257.json)及[冻结的定义与输入哈希](manifest.json)。每个来源按日期排序后分为十等份，每份按稳定 ID 的加盐哈希取一项，并避开同来源内已抽取的项目。校准后每批最多 20 项。主审复核全部正向候选、分歧和每批至少两个排除项（如有）。

对每个独立根因记录受保护的业务操作、授权主体、实际可以决定该操作的人和越出的授权范围。原始资料能解释正常操作为何失败、会计损失或价格偏差，但未赋予额外操作权限时，记为范围外。原始资料未说明授权关系、或无法绑定出事版本时，保留具体缺口。按上述问题完成准入判断后，再逐一对照 12 个 Detector 的定义。仅有家族匹配，不能计作一次检测命中。

候选须与主集、排除集和同期两个来源去重。新 GT 需有原始披露、受影响的历史生产源码、精确版本及文件哈希、独立根因身份和工作台登记记录。原有评测使用其冻结分母。复核期间的来源记录与候选保存在本实验内。

## 复算

在仓库根目录运行 `uv run --offline python misc/dataset-workbench/review-intake-runs/20261202-exp280/verify_frozen.py`。该入口在临时目录还原原始案例路径，并调用实验冻结时的 `verify_release.py`。下文涉及旧案例路径的 `progress.py` 由该入口一并核验。[发布清单](release.json)记录窗内冻结和旧窗补录。

`uv run --offline python experiments/280-public-overgrant-expansion/catalog_evidence.py` 从冻结书目复算全部 1,241 条来源。Code4rena 官方目录保存完整快照，81 篇报告保存标题坐标、编号、计数字句和文本指纹。DeFiHackLabs 的三个 README 保存原行号、日期、项目短标题、索引路径和匹配指纹。离线模式比对条目身份、等级、日期和目录状态。另用 `--c4-html <报告 HTML 目录> --dhl-readmes <总 README> <2024 README> <2025 README>` 核对这 84 份原件的完整 SHA-256 与书目提取结果，两组原件均已实测。[Code4rena 书目证据](catalog/c4-report-evidence.json.gz) · [DeFiHackLabs 书目证据](catalog/dhl-index-evidence.json.gz) · [目录原件指纹](catalog/sources.json)

`uv run --offline python experiments/280-public-overgrant-expansion/review_queue.py` 只读比对逐月清点、批次身份、重复项和月份数。`review_queue.py --write` 重新生成两份派生清单。

`uv run --offline python experiments/280-public-overgrant-expansion/progress.py` 只读复算初审台账、论文基线、登记回执及引用源码哈希；新增意见后使用 `--write` 更新。审计语言可由 `language_scope.py` 离线核验其冻结文件清单。混合语言报告逐 finding 判断。正式登记使用工作台事务，入库后运行 `uv run --offline python misc/dataset-workbench/workbench.py validate`。

DeFiHackLabs 书目层级、年份和别名冲突可由实验目录的 `dhl_bibliography.py` 离线复核。书目批次保留当时采用的裁决投影与输入指纹。registry 403 的最终裁决见[进度表](progress.json)。

`progress.json` 的 `confirmed_in_window` 按独立根因汇总新入库与已在原库的两部分，单列各年的确认下限。用 `c4_archive_citations.py <原始报告 HTML 目录>` 可按冻结哈希复核 registry 304 的原报告文件引用。

2025 年 5 月至 2026 年 10 月，registry 331 候选中的三个出版物复核批次分别有 25、27 和 47 条。逐月来源条目数按相同日期规则与冻结目录核对。读回编译来源的文件指纹使用支持 Keccak-256 的 OpenSSL。Huma 两份旧实现的编译记录与 UNCX 三份已识别部署的历史元数据均已封存。[2025 年批次](reviews/dhl-mid2025-publications-r331.json) · [2026 年 1–5 月](reviews/dhl-early2026-publications-r331.json) · [2026 年 6–10 月](reviews/dhl-late2026-publications-r331.json) · [待定案例的版本档案](reviews/dhl-pending-archive-index-r396.json)
