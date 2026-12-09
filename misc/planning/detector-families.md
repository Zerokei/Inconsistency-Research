# Detector 归类与研发记录

T4 控制面写入的研究问题是协议当前的管理者或治理角色授权了谁选择下一项身份、依赖或多用户政策。角色表与 B2 重叠，受信目标与 B3 重叠，配置参数和阶段开关也需要声明用途证据。实验 371 完成了声明级在线分类；统一图的操作级验收、与旧家族的净新增覆盖及独立留出验证尚待完成。[语义规则](../../Scanner/AUTHORIZATION-RULES.md#控制面声明的局部语义) · [面板清单](../../experiments/371-control-plane-declarations/manifest.json)

这份台账记录各 Detector 回答的授权问题，以及新增或调整家族的理由。registry_version 235 的八个 Detector 按根因合计已覆盖 104/165 项（63.0%），尚余 61 项。原七家族确认 91 项，②的跨合约扩展（实验 142）净增 9 项，⑧ v2 净增 4 项。[当前逐根因明细与未覆盖清单](detector-gt-coverage-r235.json) · [registry 232 历史明细](detector-gt-coverage-r232.json)。当前分组允许交叉，可随证据修订。具体实验版本和运行状态见[根接续页](../../CONTINUE.md#detector-list)。

## 早期家族划分

| 审计问题 | Detector | 判定时要对齐的证据 |
|---|---|---|
| 谁能建立、改变或关闭关键配置？ | ① 首次配置抢占 · ⑥ 鉴权地址写入 | ① 核对同一实例的首设或关闭机会及所需授权；⑥ 从实际鉴权点回查同一地址槽的写入和任命权。 |
| 函数调用关系是否落实了产生该效果所需的授权？ | ② 公开子步骤（原版已实现，[跨合约扩展](#跨合约公开子步骤绕过上游流程)仍在研发） · [对端实例配对](#跨合约调用中的对端实例配对) | ② 比较经父入口和直接进入子步骤的路径。跨合约扩展已有端到端开发版，仍在验证 B 的哪些效果必须依赖获准上游。[实验 148](../../experiments/148-receiver-origin-authority/README.md) 对端实例配对另查 A 选用哪个 B。 |
| 谁能决定动用持有人的资产？ | ③ 第三方直接扣款 · ④ 代扣业务指令授权 | ③ 对齐本地账本上的持有人、操作人和扣减量；④ 核对谁有权指示已获额度的业务合约执行这笔扣款。 |
| 请求方有权决定跨合约交互中的什么？ | ⑤ 受托执行 · ⑦ 外部合约身份认证 | ⑤ 核对谁可以借受托方身份选择下游操作；⑦ 核对被选地址凭什么为某项权益作证或支配资源。 |
| 本应限权的检查能否拒绝不合资格的主体？ | ⑧ [鉴权恒放行（Detector A）](#身份比较结果未用于鉴权) · 已实现 v2 | 识别 modifier 中被丢弃的身份谓词，以及拒绝条件不可满足的显式检查。Taint 核对该检查的授权职责、其他有效门禁和受保护效果。[实现与验证](../../experiments/138-always-passing-auth-v2/REPORT.md) |

## 当前大类与子类

Scanner 0.3.8 移出 B1 首次配置权抢占。后续版本将另行设计针对性 Detector，具体判据和目标集待定。[选版与复算](../../experiments/306-scanner-retire-b1/REPORT.md)

[越权经济操作 V1](../../experiments/238-economic-taint-budget-replay/v1/RELEASE.md) 以发起人的决策权是否覆盖具体经济效果为共同问题。第三方直接扣款核对本地持有人的账本处分权；代扣指令授权核对业务合约替付款人付款的指令来源；权益增记核对谁能决定授予受益人及范围。三个子类分别计分，大类覆盖按根因去重。发布依据为 registry_version 247 的 234 主评和 238 截断补测，合计 19/19 个开发目标。

Registry 257 将 Bean V-1 归入 E1。Bean 合约持有库存，签名允许领取人支用一次；同一领取权兑现后，后续扣款超出授权。原 E1 开发集 6/6，追加已补测的 Bean 后为 7/7，8 条目标报警对应 7 个独立根因。[E1 目标清单与证据](../../experiments/278-e1-bean-target-set/REPORT.md)

2026-11-27 起，A–D 组按检测中核验的一致性关系组织。B 组应逐案核对源码能否确定任命权或阶段规则。C 组应逐案核对源码所示的资格、主体与操作范围。E 组展示共用授权命题、Task Builder 和 Taint 的经济操作框架，按三类经济效果分别计分。E 组中有明确参照的案例也可支持论文对授权范围一致性的讨论。组级覆盖汇总各 Detector 的冻结结果，具体参照证据见逐根因裁决。[Scanner 选版与分组](../dataset-workbench/coverage-versions.json) · [论文取证口径](../writing/paper-ideas.md#2026-11-26--沿实际取证流程扩展参照的范围)

| 大类 | 当前名称 | 上一版编号 | 早期名称 |
|---|---|---|---|
| A 跨路径授权一致性 | A1 同合约子步骤绕过 | A1 | ② 公开子步骤 |
| | A2 跨合约子步骤绕过 | A2 | ② 跨合约扩展 |
| | A3 独立入口授权对照 | X1 | 权限参照函数对 V2 |
| B 受信状态的建立与使用一致性 | B2 鉴权地址越权写入 | C2 | ⑥ 鉴权地址写入 |
| | B3 业务调用目标越权配置 | C3 | ⑥-B 业务配置地址写入 |
| C 授予权限与实际行使范围的一致性 | [C1 公开可控转发中的受托调用越权](#c1-public-forwarding) | B1 | ⑤ 受托执行 |
| | C2 外部合约身份校验不足 | B2 | ⑦ 外部合约身份认证 |
| D 鉴权表达与执行的一致性 | D1 无效鉴权检查 | A3 | ⑧ 鉴权恒放行 |
| E 经济操作授权 | E1 未授权直接扣款 | D1 | ③ 第三方直接扣款 |
| | E2 未授权代扣指令 | D2 | ④ 代扣指令授权 |
| | E3 未授权权益增记 | D3 | 权益增记 |

## 立项与验证

**E1 多索引账本的账户选择 · 2026-12-04。** 角色图原型在 Vader #133 对真实扣减生成了义务，但选择了资产地址作为被扣账户。实验 314 在同一调用帧内用同量借贷两侧和消息发送者定位账户键，复用已有 E1 的授权检查。开发样本是 Vader，比较基线是实验 313 的整项目求解。[实验清单](../../experiments/314-role-graph-local-account-index/manifest.json)

2026-12-04 验证。重新编译、求解 91 个登记场景，32 个既有严格命中全部重现，新增开发根因 #133。反向的本人扣减通过。Curves 也有两笔本人扣减排除原报警，所有操作级报警中新增 0 笔。旧有七个合法对照仍为五个无风险、两个误报，独立留出项目增益未测。保留为角色图 E1 的主体抽取修复。[实验 314](../../experiments/314-role-graph-local-account-index/REPORT.md)

扩大合法对照后，账号选择的剩余问题集中在代办授权。36 笔真实扣减上新增误报 0 笔，10 笔已有误报均为获准代扣。8 个专门触发规则的合法对照上新增 2 笔、消除 2 笔。新增两笔分别有按资产和持有人绑定的受托身份或已消费的额度。实际触发规则的生产合法样本仍来自 Vader 和 Curves。[实验 315](../../experiments/315-role-graph-regression/REPORT.md)

**选题池口径（2026-11-24）。** 从现有 GT 寻找下一个 Detector 时，先合并已确认覆盖与正在实现的 Detector 的明确开发目标，按同一机制身份去重，再从余集选样。registry 235 的七家族已确认 91/165，②跨合约 v2 的 11 个开发目标中 #32 已有命中，余下 10 项占用；鉴权恒放行的 4 个目标另计。因此本轮按 105 项已占用、60 项可选开展研发。实际检测成绩以各自冻结回测为准。每次目标范围或 GT 身份变化时重新投影。[本轮 60 个稳定身份及输入哈希](detector-selection-pool-r235.json)

从漏报立项时，在下方按研究方向建一条记录。先对照最近的已有 Detector，判断缺口位于候选筛选、证据组装、裁决，还是确实需要追问另一项授权。已有问题适用时可以改进原 Detector；新问题可以暂归现有组、跨组、新设一组或待归类。实验 manifest 或接续说明链接该记录。台账和关联 GT 仅供研发与评估使用。

验证后在同条记录追加日期、报告和决定，保留立项时的理由。按相同评估范围和单位比较新结果与旧 Detector 并集，记录重叠、净新增命中和新增误报，必要时注明回退及待核。触发立项的 GT 属于开发样本；留出项目的结果单列。尚未测量的项写“未测”，可以凭已有证据先记录阶段结论。

## 研发记录

新方向复制以下小节，将方括号内的提示替换为实际内容。

### [方向名]

- **立项 · [日期、实验链接]**　触发 GT 与 registry_version：[案例 / finding]。审计问题：[谁决定谁的什么权益，谁有权授权]。最近的 Detector 与缺口：[已有判据为何适用或不足、证据出处]。本轮选择与暂定归组：[改进原家族或开发新 Detector，理由]。
- **验证 · [日期、报告链接]**　合法对照及区分依据：[具体路径]。开发样本与留出项目：[分别填写]。与旧版并集对照：[范围、版本、评估单位、重叠 / 净新增 GT / 新增 FP]。决定与依据：[保留、并入、调整分组或待验证]。

**已有例证。** BabySwap 的漏报用于区分“新增授权问题”和“改进证据”。⑦ 已能提出外部对端资格问题。补入计奖端源码后，同一 v28 在该开发案例的九个入口上从 0/9 到 7/9，按根因只恢复一项 GT。这个结果支持改进⑦的证据组装；对其他项目的净增覆盖仍待测量。[实验 98 配对报告](../../experiments/98-babyswap-mining-evidence/REPORT.md)

<a id="c1-public-forwarding"></a>

### C1 公开可控转发中的受托调用越权

**研究定义 · 2026-11-27。** 普通调用者 A 能通过公开入口 F，自行选择由合约 B 执行的下游函数。在一条可完成的路径上，A 利用这项选择，使 B 的资产或权限产生超出 A 授权范围的效果 E。B 可以管理自己的资产，也可以受托处分他人的资产或对象。

**静态候选。** `Candidate(F, B)` 成立，当且仅当普通调用者 A 能进入 F，并能在从 F 到普通外部 `CALL` 的同一条路径上自行决定该调用的 selector，且下游看到的调用者是 B。目标地址可以固定。判断选择权时，固定有权主体已经给出的批准，问 A 能否自行换成另一个下游函数。如果换函数会使持有人签名失效，或使指令与已排队的治理交易不匹配，提交者就没有这项选择权。

**终审见证。** 对同一条可完成的路径和同一效果 E，Taint 应回答下列三个问题。

| 问题 | 确认报警所需的证据 |
|---|---|
| B 凭什么能做？ | 指明资产、账户或受控操作，以及下游认可 B 的依据，如持有人授给 B 的额度、B 管理的余额或下游授给 B 的角色。列出执行所需的余额、额度或配置条件。 |
| A 选择函数后决定了什么？ | 指明所选操作如何动用上述资产或权限，以及 A 因此能决定哪项效果。若对象、金额和受益人均已确定，且协议允许任何人触发这笔结算，公开提交本身符合授权。 |
| 谁的哪条授权边界被越过？ | 给出可独立核对的授权依据，说明谁有权决定本笔操作、批准覆盖什么，以及为什么 A 作出的决定超出了这个范围。例如，可对照同一账户对用户或获批路由授予的操作权。 |

这些情形共用一个静态 Detector。`transferFrom`、`permit`、`allowance` 均不作为准入条件。`spender`、余额和管理角色用于引导终审取证。已知执行前提应随见证列明。路径能否完成、权限归属或授权边界缺少依据时，保留为候选或条件项。

<a id="c1-allowance-evidence"></a>

**从正常收款判断谁可能授权过 B。** 在已入选的 C1 候选中，同一合约出现 `allowance`、`permit`、`transferFrom` 或对应的安全封装，值得先查一种业务情形：独立于本次提交者 A 的持有人 H，可能在自己的正常业务中授权过 B。前一次调用里的 `msg.sender` 可以是 H，本次则可以是 A。按下列依据限定结论。

| 看到了什么 | 终审能据此判断什么 |
|---|---|
| 扁平源码中有标准接口、库声明或函数名 | 提出“持有人可能授权 B”的假设，查找 B 的业务调用点。 |
| B 的正常业务从用户扣款，或处理一份以 B 为 spender 的有效 permit | 有源码依据把 B 识别为用户会授权的 spender。另一位用户仍有余额和剩余额度，可以作为明确的状态前提。收款地址可以与 spender 不同。若读取的是 `allowance(B, target)`，它只支持相反方向的额度关系。 |
| A 可选择的下游操作能以 B 的身份使用这项权限 | 再核对谁有权决定本笔付款、已有批准覆盖哪些字段，以及入口检查和收尾是否允许效果保留。三者有据可按列明的状态条件确认根因。若关键下游行为、权限关系或收尾可行性尚待补证，写明具体缺口。主张实际发生扣款时才需要相应的执行证据。 |

**目标 GT 的证据尺度（registry_version 217，仅用于评估）。** #23 Chainge 的正常入金明确由代理从当前用户收款，支持“其他用户也可能授过权”；同处的代理对目标的批准属于 #24。#23 的冻结参考以有效余额和额度为前提，注明完整结算所需的外部协同行为来自公开复现材料。262 回执已读到正常入金，但只讨论了本次提交者自付。#173 Yield 的补录 GT 有已绑定的 LP 实现和正常付款人对照，也接受余额、额度为条件；该 finding 独立于原审计 M-07。[Chainge 正常收款](../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/buggy/MainContractFlattened.sol#L715) · [Chainge 冻结参考](../dataset-workbench/evaluation-reference-revisions/20261121-chainge-swap-entry-r3/before/datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/description/assets/evaluation-reference.json) · [262 接口补证回执](../../experiments/262-forward-authority-direction/interface-evidence/receipts/d9951771a3564245d3efa23ea0ec5afdb9468d971a98ff2f809131c2b823a6c7-taint.json) · [Yield 补录依据](../../datasets/test_cases/yield-m7/description/assets/evaluation-reference.json)

#18 ALP 的授权边界取自正常入金、赎回等上层流程与金库既有资产的关系；#101 Maia 可直接对照同一账户对用户或获批路由的检查。#36 Carrot 的研究者执行观察支持下游在该次状态中接受 B 的管理操作。#81 Decent 的执行器部署配置决定下游是否认可 B，冻结裁决将这条 C1 路径保留为条件项。这里要补的是权限关系本身，区别于 #173 已知授权机制下某位持有人的剩余额度。[ALP 冻结参考](../dataset-workbench/evaluation-reference-extensions/20261123-alp-apollo-vault-initializer-v1/before/datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/description/assets/evaluation-reference.json) · [Maia 账户鉴权](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1885) · [Carrot 证据范围](../../datasets/test_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/assets/evaluation-reference.json) · [Decent 条件项裁决](../../experiments/108-forward-recall-retest/target-review.json)

**逐根因对照。** #23 Chainge 中，持有人给 Router 的额度允许 Router 代扣。A 通过函数选择决定本笔付款，需要持有人有有效额度和余额。#36 Carrot 中，下游认可 Carrot 的管理权限，A 通过函数选择决定 Pool 的新 owner。两者属于同一 C1 模式。实验 108（registry_version 217）命中 #36，其执行观察仅证实该次操作获接受。Chainge 的回执识别了 #24，即代理在转发前给外部目标的过宽额度。#24 是同入口的独立发现，#23 在该次根因评估中仍为漏报。[冻结根因裁决](../../experiments/108-forward-recall-retest/target-review.json) · [实验范围与证据条件](../../experiments/108-forward-recall-retest/REPORT.md)

**送审成本。** 按本次定义所引的人工复核，14 个入口增加整文件关键词门槛后剩 13 个，因此本定义保留全部 14 个。实验 108 的冻结矩阵共 30 个入口，未标注这 14 个的成员或逐项关键词结果。14 → 13 仅作该组的成本观察，新定义的全库送审量及根因 Precision、Recall 待测。[冻结入口矩阵](../../experiments/108-forward-recall-retest/matrix.md)

**开发验证 · 实验 259。** 在 108 的 30 个已见入口上，静态 r1 送审 25 个，修订回调门槛后 r2 送审 24 个。5 个直接目标及 108 的 10 个报警全部保留。新终审按指定根因仅命中 #36（1/5），旧回执按相同入口筛选仍命中 4/5。#23 再次报到 #24。r2 有 1 TP、2 Other_TP、2 FP、4 FN 和 1 个待裁根因。保留 108 为已选版本；新项目覆盖和全库成本未测。[配对结果与逐根因归因](../../experiments/259-public-forwarding-authority/REPORT.md)

**授权方向修复 · 实验 262。** 在编译器能确定前置授予、资产所属和获准目标时，以这些事实生成方向并保留原回执。8 个已见入口的分项复测将 Chainge 的出站额度独立归为 #24，按指定根因只命中 #18、#173（2/5）。对 #23 补入原源码中使用的资产接口声明后仍为待核。继续采用 108 作为已选终审。[复测与证据差分](../../experiments/262-forward-authority-direction/REPORT.md)

**持有人业务上下文 · 实验 267。** 对 262 的同一组 8 个入口，仅在终审补入正常收款与两次调用的主体区分。#23 的回执明确区分 H、A，仍只将额度关联到下游调用前的入金；#24 继续单列。#18 由确认转为待核，#173 输出截断。端到端目标命中 0/5，262 为 2/5；共同有完整答案的四个目标为 0/4 对 1/4。继续采用 108。[逐项对照](../../experiments/267-forward-holder-context/REPORT.md)

### 相近业务函数的授权差异

**选题与范围复核 · 2026-11-24。** 在同项目的相近业务函数中，先核实它们共同保护的主体、对象和操作，再问参照端实际执行的哪一条权限可以局部迁移到目标端。INIT 的订单取消与更新共享订单归属；yAxis 的增、删、排策略共享治理对目标 vault 的准入。两例涉及不同写入，均无需父子调用关系。暂归函数关系审计，与②的父子调用检查并列。单项与批量领取虽相似，若协议允许代办，绑定本人可能破坏正常业务。

**范围结果。** registry 235 的 165 个机制中，22 项有直接修复依据（既有并集内 12 项、余集内 10 项），29 项保留条件，其余 114 项未找到满足定义的参照。余集的十项中八项涉及越权，Lens M-03 与 TraitForge M17 涉及合法操作被阻断。现有 Detector 的实际覆盖仍为 104/165；新规则的自动报警、精确率、实际净增和留出项目效果未测。本次属 GT 知情的开发范围研究。[实验 144](../../experiments/144-paired-function-authorization-scope/REPORT.md)

**配对证据复核 · 2026-11-24。** 对上面 22 个已给定的函数对，16 项可以对齐同一实例的具体状态，3 项有重复实现或共同的资产登记关系。AISPACE #20、AurumNodePool #21 和 Decent #79 的证据不足以从源码优先选出原参照。Gondi #85 即使能按贷款记录配对，两个入口的 lender 仍来自不同对象。研发时先独立生成无方向候选，随后核对权限能否迁移。原余集十项中有七项具备同状态证据，这个数仅描述已知样本。[逐案源码证据与合法对照](paired-function-source-witnesses-r235.md)

**ChiralDetector 对照 · 2026-11-24。** 该工作从外部可达业务路径提取存储、调用、对象、角色与价值流等事实，以启发式加权排序，再独立判断路径关系、预期义务和证据。论文已讨论主体绑定和合法的角色差异。我们的候选设计可沿用路径摘要，在判定授权义务前先冻结无方向入口对，记录对象声明、业务键来源或共同效果所在的代码。授权复核再明确双方各自的操作者、所代表的主体，以及哪一项具体决定应由同一资格约束。可在相同候选预算下对比论文所述的通用排序思路与加入对象键、主体对齐的方案，分别报告正确参照进入前 K 对的比例和最终报警精确率。论文在 Phi 上的结果是单项目案例研究，本仓库尚未运行该对照。[论文 §4.3–4.8、§6.3](https://arxiv.org/html/2607.17987v1)

**等预算源码回测 · 2026-11-24。** 实验 144 的十项未覆盖开发案例，每臂每案取前 5 对。ChiralDetector 论文特征重建基线找回可直接落实原 GT 的参照 0/10，增加对象、主体对齐后为 1/10。INIT 的撤单参照由第 6 升至第 4，两种建单参照只能说明归属来源。yAxis 两臂首选增删策略，两入口都缺少目标 vault 准入，真正可比的排序入口仍在预算外。若只将已冻结榜单诊断截至前 10，两臂均有 2/10 个原参照。此次为开发样本检索对照，协议留出、完整 Detector 精确率和旧家族并集更新均未测。[实验 145](../../experiments/145-pair-retrieval/REPORT.md)

**路径与参照排序复核 · 2026-11-24。** 修正调用后继、有序存储键和资产流后，按整个入口打分，前五找回直接参照 1/10，前十为 3/10。取两个入口局部路径之间的最高分，前五为 0/10，前十为 1/10。INIT 的两个入口共用转账库，局部路径相似度很高，却不能支持订单归属检查。后续应分别评估入口检索和参照的权限适用性。本轮只核验语义请求的构造和分流。[实验 146](../../experiments/146-chiral-path-retrieval/REPORT.md)

**候选成本目标 · 2026-11-24。** 按合约统计送交后续审查的函数对，平均每份合约 1–2 对已属较高预算。候选须说明 B 实际检查的权限、A 应承担该权限的源码依据，以及 A 已经在哪里检查了主体或对象。此预算是研发目标，前两次实验报告的每案前五不能用来推断每合约产量。[十项 A/B 权限对照](paired-function-source-witnesses-r235.md#十个未覆盖候选的权限约束对照)

**十项的举证强度。** 以“能否从函数对解释同一项权限”重看十个开发 GT。INIT 最直接；Maia、yAxis 的目标准入有明确谓词，仍须区分不同操作阶段；Lens M-08、Ethena 需要对齐受保护主体或限定例外。其余五项分别依赖治理惯例、接口政策、外层授权或不同前置条件，不宜一并作为直接迁移的主证据。[逐项理由](paired-function-source-witnesses-r235.md#十项中哪些能由函数对本身举证)

**全部 22 个给定参照的分层。** 既有覆盖与余集合计，有具体配对证据 19 项，权限可对应 16 项，原显式检查可沿用 12 项，操作范围也获得直接支持 9 项。六项在位 owner 改写合为一组后为 4/17 个严格正例，未覆盖组为 1/10。数字描述人工复核的参照，候选成本仍待实测。[实验 151](../../experiments/151-pair-evidence-levels/REPORT.md)

**全库重找第③层参照。** 第③层要求独立业务函数 B 自己施加可迁移的权限约束，可以展开其 modifier 或同一调用上下文中的鉴权 helper。B 发起另一项业务操作后，接收合约对新调用者的授权属于该操作。按此口径，registry 236 的 166 项中有 16 项达到③或④，12 项已覆盖，余集中为 4/61。相比实验 151 仅新增 Centrifuge。TraitForge 的业务函数对保留在②。[更正后的全库裁决](../../experiments/153-pair-level3-census/REPORT.md)

**共同写入的首轮源码检索。** 16 份开发快照中有 31 个纳入合约，共 580 对。前一找回 3/16，前二为 7/16。已有家族未覆盖的 4 项中，仅 Maia BranchPort 进入前二。INIT 的正确参照在 2–4 位同分，yAxis 的三种操作仅凭共同写入尚难定向。这里只测候选检索，正式报警、精确率与留出项目仍待测。[实验 176](../../experiments/176-common-write-pairs/REPORT.md)

**写入对象上的权限谓词。** 在 registry 236 的四个历史未覆盖开发案例中，沿用原候选，按归属绑定或记录键的准入差异筛选。前二完整找回 2/4，比原基线新增 INIT 的参照，另有 yAxis 的一个入口。Centrifuge 卡在候选生成。未评留出项目或最终报警。[实验 196](../../experiments/196-guarded-write-pairs/REPORT.md)

**跨合约账本回测。** 相同四案与预算下，前二完整找回从 2/4 升到 3/4。新增 Centrifuge 的两个入口，依赖源码中唯一匹配的管理器实现。yAxis 的 strategy 准入仍挤占 vault 准入的一个名额。四案补齐谓词后的八个登记对均消失；归属函数关系审计，留出与正式报警未评。[实验 202](../../experiments/202-intercontract-guarded-writes/REPORT.md)

**全库成本。** 117 个测试案例的 113 份不同源码输入产生 17 对，每合约前二保留 12 对。四个开发案例以外只有 6 对，全部保留。旧语法兼容补跑两份均为零，未据候选更新 GT 覆盖。[实验 203](../../experiments/203-guarded-write-pair-volume/REPORT.md)

实验 207 的 17 对终审命中 INIT #89，另有一项 RootPort 误报。实验 210 固定相同方向和谓词，对照角色映射、状态来源及两者合并的作用。51 份终审均有效。仅状态组新增找回 Centrifuge、Maia，合计 3/4。另两组分别 1/4、2/4，三组开发案例外均无报警。[三组输入与核验](../../experiments/210-pair-task-builder/REPORT.md)

同一 Centrifuge 函数对各组重复八次后，状态组 2/8、合并组 4/8。终审对领取权限政策的认定会随重复发生变化。[单对重复评估](../../experiments/212-pair-verdict-repeats/REPORT.md)

实验 213 对同一 A/B 和指定权限分别记录实现差异、业务适用性，再合成报警。已完成 17 对的离线验证，尚无新终审回执。[双判据](../../experiments/213-pair-separate-criteria/REPORT.md)

双判据终审单轮为 2 TP、0 FP、2 FN，2 份截断。Centrifuge mint 与 yAxis 两个目标入口均取得“有差异、政策待证”的回执。开发集外无报警。[实验 214](../../experiments/214-pair-split-evaluation/REPORT.md)

只改后果推理提示词的对照获得 17/17 有效回执，同样命中 2/4，RootPort 新增 1 FP。Centrifuge 与 yAxis 的目标差异均能描述，政策仍待证。[实验 225](../../experiments/225-pair-consequence-prompt/REPORT.md)

同一资格断言在两份手工状态切片上有不同结果。Wildcat 的记录隐含受控市场资格，Maia 的策略登记与 token 准入可独立变化。资格可达性可作为实现差异的一项证据，整次调用成功及业务适用性仍需独立核对。[实验 226](../../experiments/226-pair-state-reachability/REPORT.md)

在相同的 17 对候选上拆开报告价值和影响等级后，新版命中 Centrifuge 的 mint 和 yAxis 的 addStrategy，根因 4/4、目标入口 4/6。按原裁决，yAxis 的 setCap、setConverter 为新增 FP，RootPort 的旧 FP 保留，对级 precision 4/7。开发集外六对仍无新增 GT，单次结果待复测。[实验 228](../../experiments/228-pair-reportability/REPORT.md)

全库 GT 复核确认八项具业务对象键的可迁移参照。四项由 228 命中，另两项已由其他线覆盖。尚无覆盖的 Ethena M-01、LensHandles M-08 仍是同一持久记录的权限差异，定位需要先追出被扣减或授权的实际持有人，再辨别相同的角色或 Guardian 限制查的是谁。暂列本家族的静态扩展，候选成本和精度待盲测。[实验 229](../../experiments/229-pair-gt-census/REPORT.md)

229 另记录三种待验证关系。其一是同一方法所用业务键分别来自 caller 或自由参数，接近本家族但 B 只有数据流约束。其二是按来源域及地址确认资格，消费资格时丢失域维度，暂归授权对象绑定，与跨合约调用关系线对照。其三是代存时改写既有仓位的提款门槛，归入权益状态写入与后续资格使用；需与既有扣减或子步骤家族核对重叠。各方向已有源码例与合法对照，尚无独立 Detector 评测。[候选关系及证据](../../experiments/229-pair-gt-census/REPORT.md#另外可研究的三种关系)

**代办入口中的持有人限制。** 对照 229 的 registry 247 登记根因，能给出“同一权益记录、同一限制 P、代办路径只查调用者而漏查持有人、独立入口 B 正确约束持有人”整套证据的仍为 Ethena M-01 和 LensHandles M-08。TraitForge M17 的业务预检查也以 caller 查询授权，但后续 NFT 销毁会按真实 owner 认证执行合约，登记后果是合法代办受阻。[TraitForge 预检](../../datasets/test_cases/traitforge-m17/buggy/NukeFund.sol#L4032) · [NFT 端检查](../../datasets/test_cases/traitforge-m17/buggy/NukeFund.sol#L4478)

两个库外项目提供了独立的审计记录。Union Finance M-03 和 Ender V1 ED1-21 都是同一余额账本的普通与代理转账对照。B 的普通转账把扣款账户绑定为 caller，共享检查中的白名单因此覆盖实际持有人。A 的 transferFrom 经 allowance 处分另一个账户的余额，同一检查只查询 caller。Union 可对照竞赛源码，Code4rena 定为中危并获项目确认。Ender 的 Secure3 报告列为 Informational、项目 Acknowledged，本次依据报告的代码摘录和调用说明。两者复现同一种 ERC-20 实现形态，均属提出假设之后检索到的外部旁证。候选分支可与现版共享“同一权益记录上的业务授权义务”叙事，需分别实测候选成本与命中，并按来源与代码形态区分验证样本。[Union 原始 finding](https://github.com/code-423n4/2021-10-union-findings/issues/69) · [Union 竞赛合约](https://github.com/code-423n4/2021-10-union/blob/4176c366986e6d1a6b3f6ec0079ba547b040ac0f/contracts/token/UnionToken.sol#L66-L75) · [Ender 审计 ED1-21](https://secure3-public-docs.s3.us-west-2.amazonaws.com/pdf/533/3765db00.pdf#page=68)

**GT 候选状态。** Union Finance M-03 的最终报告日期为 2021-12-08，处于收集时间窗内，已移入[下次扩充候选清单](dataset-expansion-queue.md)。Ender V1 ED1-21 的报告日期为 2024-06-04。因缺少与该次审计提交匹配的完整合约，registry 249 已删除这个案例，Ender 仅作为上述模式的文献旁证。[Union 正式报告](https://code4rena.com/reports/2021-10-union) · [登记变更](../dataset-workbench/GT_ADDITIONS.md)

**先筛 A 再检索 B。** 234 在原四案的 102 个入口中独立保留 38 个有按键写入的 A。检索 B 后，8 个 A 形成 11 对，与 202 的四案全量候选及其权限证据一致。原 8 对目标参照全部保留，覆盖同一组 6 个入口、4 个根因。此结果支持以 A 的业务效果组织原家族；能否进一步收紧 A 的筛选或添加持有人检查扩展，仍需另测。[四案回放](../../experiments/234-a-first-pair-replay/REPORT.md)

235 已在 registry 247 全库验证这个检索顺序。113 份去重源码输入有 801 个 A，其中 14 个找到 B。全部 17 对与旧版逐项同向且权限证据一致，沿用 228 的 4 个已确认目标根因及 3 个误报。持有人限制扩展另行验证。[全库回放](../../experiments/235-a-first-pair-corpus/REPORT.md)

**V1 已冻结。** 静态 235、终审 228，作为后续扩展的比较基线。V2 拟从可代办的权益效果定位持有人 H，检索同一策略 P 在参照入口约束 H 的证据。235 的 A 清单已漏掉 Ethena 的提款及 Lens 的授权入口，故须从全部入口提取这条分支。本轮开发目标仅为 registry 249 的 Ethena M-01 和 LensHandles M-08，V2 的自动检出待测。[冻结版本](../../experiments/235-a-first-pair-corpus/v1/RELEASE.md) · [两案及验证口径](pair-holder-policy.md)

[实验 236](../../experiments/236-holder-policy-a/REPORT.md) 在两案上先实现了持有人 A 分支。30 个可写入口独立生成 3 个新候选，覆盖两个开发目标的三个预定入口。V1 原有 3 个 A 的证据全部保留，合计 6 个 A。B 的适用性和全库成本待测。

[实验 237](../../experiments/237-holder-policy-pairs/REPORT.md) 已完成两案的独立 B 检索。V1 在相同源码上为零对，扩展增加 8 对、3 项待审，按登记根因静态净增 2 个开发目标。替换 B 的角色、受检者或 token 键会移除相应参照。保留在权限参照函数对家族，留出项目新增误报及终审效果待测。

[实验 239](../../experiments/239-holder-policy-taint/REPORT.md) 将上述三个 A 分开终审。沿用 228 的提示后，三个入口均报告登记机制，开发目标去重 2/2。纯正例队列未估计留出集误报率、重复运行稳定性。

[实验 240](../../experiments/240-pair-corpus-evaluation/REPORT.md) 已在当前 117 个纳入案例上评测冻结 V1 与持有人分支。25 对形成 20 个终审任务。按原先冻结的 8 个按键目标，6 TP、3 FP、2 FN；新增 2 个根因，新增 FP 为 0。扩展分支在其余项目均未形成新义务，20/113 份输入未取得所需类型信息。 [两项 FN 的范围复核](../../experiments/240-pair-corpus-evaluation/scope-review.md) 将公开 helper 未绑定真实所有人和缺少代办额度归为语义邻例。八项中符合冻结规则的六项均命中。

**V3 提案撤回。** #53 Land 与 #76 ReaperVaultV2 保留为同账本权限差异的语义邻例。前者的直接证据是公开销毁子步骤信任外部传入的持有人，后者是第三方扣减持有人份额缺少授权。两案都能找到参照入口，现有证据仍不足以支持一条可复用的新增配对规则。实验 229 的覆盖清单已分别记录公开子步骤、第三方扣款等检测线的命中。[范围决策与原提案](pair-holder-policy.md#v3-提案处分既有权益时的权属与代办授权) · [覆盖清单](../../experiments/229-pair-gt-census/cohort.json)

**V2 已定版。** 选用 240 的冻结 V1 与持有人策略分支。V1 的 17 对全部保留，持有人分支新增 Ethena 和 LensHandles 两个开发根因，新增误报为 0。独立新项目的效果未测。Scanner 相对已有选定版净增六个根因。[发布记录](../../experiments/240-pair-corpus-evaluation/v2/RELEASE.md)

### 身份比较结果未用于鉴权

**选题候选 · 2026-11-23。** registry 235 的 Curves H-05（机制 #10）尚无七家族确认命中，位于②跨合约 v2 的 11 项开发目标之外。登记源码的 `Security.onlyOwner` 和 `onlyManager` 各有一条独立的身份比较表达式。布尔结果被丢弃，比较为假时仍进入函数体。同文件的 `Ownable.onlyOwner` 经内部函数执行 `require`，提供同名合法对照。两处失效比较属于同一登记 finding。[登记源码](../../datasets/test_cases/curves-h5/buggy/Security.sol#L9) · [手工类别](../../datasets/ac_categories.json) · [覆盖及与②的局部重叠](../../experiments/115-cross-contract-public-substep-scope/review.json)

候选判据从调用者与授权主体或角色的比较出发，沿成功路径核对该布尔值是否决定敏感效果能否提交，以及其他检查是否独立落实了同一授权。⑥能追问谁可改写鉴权地址，②能解释此案的一个跨合约记账分支；该判据直接定位二者以外也可能复用的失效修饰器。暂列为授权执行有效性的候选方向，是否独立成家族待议。开发样本仅复核源码，自动检出、误报与留出项目净增覆盖均未测。

**窄版形式定义。** 给定入口 `f`、具体效果 `E`，以及在鉴权点求值的身份谓词 `P`。v1 只接收这样的意图证据：作用于 `f` 的限权 modifier 在进入函数体前，显式比较调用者与相应授权地址或查询相应角色，且表达式结果被丢弃。须有依据将 `P` 解释为提交 `E` 的必要条件；合法替代授权未厘清时留待复核。期望性质是每条经该入口实际提交 `E` 的执行在鉴权点均满足 `P`。若存在一条可达执行在该点使 `P` 为假，交易成功且 `E` 生效，则确认不一致。提前返回、其他有效门禁、整笔回滚都可能使局部可疑比较无法构成该反例。

**全库 GT 范围 · 2026-11-23。** Registry 235 的 165 个去重机制中，Curves H-05、Lybra H3 和 RabbitHole H-01 符合定义，均在七家族之外，也均在②跨合约当前开发的十项未覆盖目标之外。前两种证据形态为直接丢弃比较结果（Curves、RabbitHole）和丢弃仅返回布尔值的角色查询（Lybra）。查询内部可自行回滚时须另判。实测新增覆盖与误报待测。[实验 122](../../experiments/122-unenforced-identity-predicate-scope/REPORT.md)

**语义扩展提议 · 2026-11-23。** 以手工类 [Authorization Enforcement Gap（鉴权约束失效）](../../datasets/ac_categories.json) 为上位问题。针对实际提交的效果 E，从协议的角色任命、对象归属、操作许可或认证上下文中独立确定必要资格 P。若同一路径已有针对 E 的鉴权机制 G，却能在 P 为假时成功提交 E，且差异可定位到 G 获取身份或操作、计算资格或控制效果的过程，即符合候选语义。命名只能提供线索。检查正常执行而另一项业务义务完全缺失时，应按该义务另行归类。

按 registry 235 对照旧类 13 个案例所指的具体 finding，可暂按鉴权失效的位置组织研发：拒绝结果与效果的衔接（Curves、Lybra、RabbitHole、TSURUWrapper）；准入条件接受无效记录或凭据（Gro、BGeoToken、MIMO H-02）；以替代特征认定身份资格（Axelar、JPEG’d、SafeMoon 的 AC-ROUTER-01）；所查主体或操作与实际执行不一致（Holograph、TIME V-1、MIMO H-04）。这是对既有样本的工作分组。七家族在这 13 项中仅确认 SafeMoon，另 12 项尚无命中。扩展语义在旧分类之外的范围以及自动检出效果尚未评估。实验 122 的三项保留为第一组的一种可直接识别的实现形态。[冻结覆盖表](../../experiments/115-cross-contract-public-substep-scope/review.json) · [实验 122](../../experiments/122-unenforced-identity-predicate-scope/REPORT.md)

**Detector A 的范围提议 · 2026-11-24。** 第一版可专查承担身份或角色准入职责的 Solidity modifier，以其在具体使用点绑定的参数和授权配置为上下文。先确认存在本应被排除的身份，再检查修饰器及其调用的辅助函数是否对任何身份实施了拒绝；跳过函数体和事后回滚都可落实拒绝。若身份不符始终不会触发拒绝，记录修饰器级缺陷；另核对具体入口的其他约束及敏感效果，再判断 GT。Curves H-05、RabbitHole H-01、Lybra H3 在这个范围内。Gro H-03 的恒真检查写在普通函数体中，可用作语义相同而语法范围不同的对照。此为设计提议，端到端效果未测。[三项修饰器案例](../../experiments/122-unenforced-identity-predicate-scope/REPORT.md) · [Gro 检查](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L1686)

**Detector A 的双入口提议 · 2026-11-24。** 保留 modifier 内身份谓词结果被丢弃的候选，新增函数体及 modifier 内显式 `require`、`if (…) revert` 的拒绝分支检查。将二者按同一授权义务归并送 Taint。令 D 为检查前的可行状态，R 为该检查拒绝的条件；在 D 内确认检查点可达，且 D 与 R 不可同时成立时，记录“该检查无法拒绝”。区分谓词自身恒放行与前序相同门禁导致的局部冗余，保留未知。还需核对条件求值中的辅助函数回滚等行为，以及敏感效果是否仍由别处落实同一身份约束。Gro 的 uint256 索引在 N_COINS = 3 时，单独将原条件的否定交给 Z3 得到 unsat；把 OR 换为 AND 后，条件的否定得到 sat。仅验证这一个布尔式。批量提取、工作量与端到端效果均待测。[Gro 检查](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L1687) · [历史 SMT 路径条件提取](../../experiments/73-smt-path-feasibility/REPORT.md)

**Detector A v1 实测 · 2026-11-24。** 在 registry 235 的 99 个生产源码包运行两类筛选，7 个 modifier 候选和 6 个 SMT 显式检查候选共发出 13 份独立 Taint 请求。Curves、RabbitHole、Lybra 和 Gro 全部入队，5 份有效确认命中四个独立开发 GT，相对原七家族重叠 0、净新增 4。正常数值断言有 3 份被排除，另有 4 份未决、1 份答复 ID 无效。已确认报警中没有新增 FP；独立项目上的正例召回与泛化精度未测。[实验 135](../../experiments/135-always-passing-auth/REPORT.md)

**显式检查的编码范围 · 2026-11-24。** registry_version 235 的 3,930 条未编码检查中，按首个失败点计，函数调用占 1,033 条，显式转换占 813 条，普通成员读取占 713 条。源码试验表明，支持地址与简单读取后，可额外编码 1,033 条完整条件。后续可优先试验实际定义可解析的身份 helper，分别度量编码覆盖和鉴权 GT 命中。[实验 137](../../experiments/137-smt-encoding-gaps/REPORT.md)

**Detector A v2 实测 · 2026-11-24。** 99 个生产包均逐包复算，两项扩展新增 1,033 条可编码检查。恒放行从 6 条增至 8 条，候选从 13 份增至 15 份。新增两份均为 Gro 的定长数组长度检查，Taint 逐份排除。已确认的四个开发 GT 全部保留，新增 GT 和已确认误报均为 0。[实验 138](../../experiments/138-always-passing-auth-v2/REPORT.md)

### 简短判据的备选方向

**全量旧分类重投影 · 2026-11-24。** 对当前剩余的 60 个机制逐一按稳定身份匹配旧语义主类与实验 62 矩阵。最大的旧主类是权属与同意（17 项）。优先评估“未经授权改变他人已有权益”能否形成一个 Detector：从消费领取权、转换或修改已有对象、推迟存量退出等效果定位原权利人和请求可决定的状态变化，检查变更是否获准。7 个优先样本来自 6 个项目，Maple 的代还属于政策条件项，BendDAO 与 PoolTogether 的收款人绑定可比较实验 60 的既有分支。与③④的区别在于即使没有直接扣款、最终收款人仍为本人，调用者也可能改变其旧权益；与②的区别在于不要求正常父调用边。语义覆盖和跨项目检测成本有待实测。[60 项交叉表及开发边界](detector-selection-historical-crosswalk-r235.md)

**选题比较 · 2026-11-24。** 下列样本均已核对在[扣除两条在研线后的 60 项选题池](detector-selection-pool-r235.json)中。每行是少量既有 GT 的回顾性对照；全库范围、候选规模、留出表现及误报均待测。

| 授权问题 | 开发线索与范围 | 与既有 Detector 的关系及合法对照 |
|---|---|---|
| 谁能决定新增代币供应？ | cERC20/Melo #27 与 UERII #51 都有公开入口直达新增供应效果，前者的交易标识只用于日志，后者的单次数量固定。可先查直接发行，再比较 landNFT #91 的受托发行。 | ③检查扣减既有余额；此处检查新增供应的依据。协议明确允许的公开发行、由真实入金换取份额均需区分。 |
| 谁能替换协议采信的外部数据源？ | Curves H-04 #9 的费用账本与 Rikkei #37 的价格源都沿相同存储地址串起非授权写入和受信读取。 | 与⑥的地址写入和⑦的外部身份相关；关键是被换的源提供协议共同采信的数据。只影响调用者自己的查询配置可作对照。 |
| 代理操作时，持有人政策检查了谁？ | Ethena M-01 #82、Lens M-08 #94 的业务准许代理，但附加限制没有覆盖实际持有人。Lens 的转移路径提供按持有人检查的对照。 | 有效 allowance 或 operator 许可可与持有人限制并存。应要求有依据证明规则保护持有人；按设计约束操作者本人时排除。 |
| 只有合约 A 能调用 B.g，A 是否有合法转调路径？ | TraitForge M8 #130 和 Wildcat H-03 #170。前者的结论取决于仓库部署配置。 | 与②的公开子步骤方向互补，此处预期操作被阻断。仅在操作应保持可用、绑定清楚且调用方源码足以排查通用转发、代理和动态调用时确认。 |

**可计量权益增记的依据 · 2026-11-25。** 从实验 177 的 19 项扣除⑥-B 实验 206 新覆盖的 4 项，registry 247 留下 15 项。按 GT 所述的当次效果，核对受益人、净增量及本次可归给该人的对价、既有权益或授权。#27、#51、#65、#91 涉及代币或 NFT 增记，#46 涉及支出额度，#99 涉及 LP 份额归属，共 6 项。把既有资产直接转给无相应权益的收款人也计作余额增记时，再加 #167，共 7 项。#105 还款资金来源、#110 旧本金解锁时间、#123 已有领取权的行使时机均另记。#3、#20、#21、#155 属配置，#85 重组既有债权。此为已知 GT 语义适配；公开免费发行、有效代付和已获授权的代办均需作为合法对照。[冻结源码证据](unguarded-write-excerpts-r237.md) · [⑥-B 新增覆盖](../../experiments/206-business-config-full-e2e/RELEASE.md)

**候选定义：缺少依据的权益增记。** 记 K 为资产、权益类型及其账本实例，b 为受益人（支出额度还须固定资产持有人），π 为从公开入口正常提交的路径，a 为原始发起人。第一版的效果为发行或初始分配余额、分配凭证份额，以及授予支出额度。按同一权益键计算交易前后差额 q。若 a 可触发 q>0，且该业务有独立证据表明这笔增记应受约束，而路径允许实际增量超出本次归给 b 的有效额度，则与该根因匹配。有效额度取决于获准发行或分配的主体、归属正确的实收对价与兑换规则、尚可兑现的既有权益，或协议明示的公开免费政策；允许代理和代付。检查本次业务时绑定资产、主体、数量和阶段，按需核对额度消费及重放。源码缺少足够的政策或路径证据时记待定。

按③的账本筛选和⑥-B的阶段划分，静态层只产生候选；终审须解释具体增记、所需依据、已有检查及缺口。#27、#51、#65 是本地增记；#46 需外部额度语义；#91 需上游批次与下游铸造的身份关联；#99 需跨实例的出资归属和 LP 接收关系。把现有资产转给接收人的余额增量纳入会引入普通付款，#167 在该扩展下依赖有争议的救援政策，单列条件项。六项为已知 GT 的定义适配，不能代替 E2E 召回率。合法对照至少包含自有资产 approve、获准发行、指定受益人的代付和获准的公开领取。[③既有筛选](../../experiments/69-token-debit-census/REPORT.md) · [⑥-B语义判据](../../experiments/195-business-callee-gt-scope/DEFINITION.md)

[实验 215 初版](../../experiments/215-entitlement-credit/REPORT.md) 独立实现增记方向，与③共享持有人和数量对齐要求。#167 仅涉及资产转移，回放未入队。六个开发目标均入队，终审确认 #65，四项待证，#51 错误排除；四项合法对照全部明确排除。仅一次报警，0 FP、0 Other_TP。该项与 Scanner 既有覆盖无重叠，开发集净新增 1；留出项目未评，不作选版。Decider 硬筛会同时暂缓 #65。

[实验 227](../../experiments/227-credit-obligation-taint/REPORT.md) 将同一增记方向接入③④的冻结模板。开发集命中 #27、#46、#51、#91、#99，丢失 215 命中的 #65；与 215 净增四项、零重叠。四项合法动作零误报、一项弃权。五个命中均为 Scanner 潜在新增，留出泛化及政策依据的充分性待验证。

[实验 230](../../experiments/230-credit-full-source-replay/REPORT.md) 对 #65 单独扩大源码范围。一次终审由待核变为错误排除，模型误将普通 public 函数解释为构造函数；开发覆盖未增加。

[实验 231](../../experiments/231-taint-function-declarations/REPORT.md) 在三类共用 Taint 的 46 份证据包上离线核对了 376 个函数声明，明确区分 #65 的公开入口和真正的构造函数。此次只更新证据组装。

[实验 232](../../experiments/232-credit-declaration-retest/REPORT.md) 用完整合约和独立的编译器声明重测 #65 一次，仍判 refuted，仍将发起人当作部署者。本轮没有新增覆盖。

[实验 233](../../experiments/233-compiler-authoritative-taint/REPORT.md) 为共用系统提示增加通用的入口声明读取规则。与 232 同输入单次配对，#65 恢复同根因命中，归入原权益增记家族；全队列误报与旧目标保留情况待评。

[实验 234 · 共用 Taint 回测](../../experiments/234-economic-taint-regression/REPORT.md) 在冻结开发集上命中③ 6/6、④ 7/7、权益增记 5/6。#65 两种源码范围均恢复命中，#99 截断，目标命中总数相对 225/227 无净增。17 个合法对照中 1 个误报，另有 1 个非目标候选误报、3 个报警待裁。19/19 发布条件未达成。

[实验 238](../../experiments/238-economic-taint-budget-replay/REPORT.md) 在统一 20,000 预算下只补测 234 截断的三项。#99 恢复同根因确认，另两项合法扣款均排除。与 234 合并后三家族开发目标全部命中（6/6、7/7、6/6），全队列仍有 2 个既有 FP、3 条待裁报警。

**经济操作授权的未覆盖根因复核 · 2026-11-27。** 在 Scanner registry 247 的 44 项余集中，#11、#35、#168 直接对应 E3，Anyswap AC-PERMIT-ORDER-01 对应 E2。#35 已生成含批准检查的局部片段，#168 已定位发行但上下文构建失败，#11 和 Anyswap 需恢复正确的静态效果。另有 5 项需要额外的主体或准入政策证据。可独立研究“既有仓位处分授权”：谁可以改变他人原有仓位的条款、解锁条件或结算状态？#85、#110、#123 有具体线索，#105 依赖提前还款政策。与 E1 的账户扣减、E3 的增记区别在于此次授权针对既有权益条件的改变。下一步可用不改变旧仓的正常代存、协议明示的公开结算验证边界。以上为适用性与定向静态复核，尚无新增终审。[实验 245 与逐项裁决](../../experiments/245-uncovered-economic-authorization/REPORT.md)

**E2 内联编码的代扣。** 实验 245 发现，Anyswap 的同一条调用同时编码并发送代扣指令，224 仅恢复分开编码和分发的形态。实验 250 扩展效果识别后，同一入口的候选从 0 增至 1，原 E2 终审单次确认了付款人对代扣与对本笔指令授权范围的差异，新增命中开发根因 AC-PERMIT-ORDER-01。全库候选增量、误报与留出效果待测。[实验报告](../../experiments/250-inline-encoded-order/REPORT.md)

**E2 全库差分。** 在 registry 247 的 3,360 个生产入口上，候选 24 → 27，新增均为 Anyswap 同一根因的入口。相对 E2 V1 新增 1 个登记根因，相对实验 250 新增 0 个。三项终审均 confirmed，增量 FP 为 0。已裁根因 Precision 8/10，预设 Recall 8/8，3 条历史报警仍待裁。[实验 251](../../experiments/251-order-corpus/REPORT.md) [E2 V2](../../experiments/251-order-corpus/v2/RELEASE.md) 已定版并发布，Scanner 联合覆盖为 131/171。

#### E3 三个新增覆盖目标

[实验 320](../../experiments/320-credit-bound-payee-regression/REPORT.md) 对 319 选出的外部收款入口进行局部证据回放。4 个入口中 1 个清空，35 个既有回归根因保留，手续费不能替代质押本金。结果限于已核对的项目版本与操作位置。

2026-12-07 · E3 角色图研究原型评估局部二分类。原投影对 GYM 的 userInfo 本金字段与 Reward 的数组追加均未生成增记检查。目标为 #13、#31，并用 #34 扣减作为方向对照。[实验 317](../../experiments/317-credit-decider-panel/REPORT.md) 在原前端上加入模型恢复 #13；补齐数组追加后，纯静态与加模型均命中两个增记根因。9 笔真实合法写入中的 FP 由同候选纯静态的 2 增至 3，仍在同两个入口。该模块作为抽取实验保留，未升级发布版或改动全库覆盖矩阵。

按用户确定的顺序逐项验收，以 Scanner registry 247 为基线。每项需由 E3 在对应生产入口生成候选，经 Taint 得到有效报告，再核对报告是否指出登记 GT 的同一授权根因。实验 247 已完成 3/3。三案均在基线余集中，新增投影 3 项。新版全库精度和重复性尚未测量。[立项依据](../../experiments/245-uncovered-economic-authorization/REPORT.md) · [终审回执与回归](../../experiments/247-economic-credit-targets/REPORT.md)

[实验 248](../../experiments/248-economic-credit-corpus/REPORT.md) 核对相同的全库范围，增加 3 个候选，另有 19 个既有候选首次可组包，20 份差分终审全部有效。INIT 对固定 CORE 的开放额度与 PoolTogether 公开归集余额共触发 8 条重复报警，计 2 个 FP。相对 247 新增 GT 为 0，TSURUWrapper 的两个额外静态入口均被排除。合并已有回执，已审范围根因 Precision 9/11，预设目标 Recall 9/9；480 个未变入口仍缺终审。[E3 V2](../../experiments/248-economic-credit-corpus/v2/RELEASE.md) 已在原 Scanner 发布，新增 #11、#35、#168，联合覆盖 130/171。

| 顺序 | GT 与入口 | 同根因验收结果 |
|---|---|---|
| 1 | #35 BGeoToken · `mint` | 原版任务确认空签名集合仍能通过发行批准。 |
| 2 | #168 PoolTogether · `mintYieldFee` | 修复上下文构建并补入费用归属。终审确认调用者可把已累计份额铸给其他接收人。 |
| 3 | #11 TSURUWrapper · `onERC1155Received` | 恢复共享余额更新函数中的发行候选。终审确认未受信来源可在没有对应入金时触发包装币发行。 |

[实验 217](../../experiments/217-mint-entry-census/REPORT.md) 将发行分为直接铸造与受托铸造。静态保留 118 与 6 个入口；#27、#51、#65 与 #91 保留，#46 额度和 #99 出资归属另计。四个合法对照均退出。未产生新终审结论。

registry 407 已将 LAND #91 按材料不足归档。当前 E3 有 7 个评测目标，既有裁决命中 7 个。[当前目标与成绩](../../experiments/296-overgrant-evaluation-r407/REPORT.md)

**与③④共用 DeFi 语义层的可行性评估 · 2026-11-26。** 候选方案从实际扣减、增记、授额及其调用来源提取逐路径的账本事实，记录各层操作人、权利人、计量单位和生效条件。用可独立取证的政策解释谁可以决定这些效果。旧版③④分别确认了 6/6、7/7 个冻结目标，增记初版的六个开发目标均入队，终审确认 1/6。统一表示和统一授权判据可先验证，取消家族专用提示能否保留检出效果仍是开放问题。建议在同一登记版本、项目范围和预算下对比旧版并集、共享事实加分家族裁决、共享事实加统一裁决。用合法代付、签名订单、公开领取作对照，分阶段报告候选保留、正确根因、误报、弃权和审阅成本，另做项目留出。这一提案处于方案评估阶段。[③基线](../../experiments/86-full-detector-e2e/REPORT.md) · [④基线](../../experiments/89-delegated-payer-trust/REPORT.md) · [增记基线](../../experiments/215-entitlement-credit/REPORT.md)

[实验 218](../../experiments/218-function-semantics/REPORT.md) 先实现共享语义层。registry_version 247 的五个生产入口覆盖扣减、订单代扣、协议授额、初始分配、代存。每项输出以函数、调用层和源码字节位置标识，独立验证转写语义及其边界，覆盖矩阵沿用各家族的冻结结果。

五个入口的源码到 IR 转写已通过[独立核验](../../experiments/218-function-semantics/VERIFICATION.md)。十份产物均可离线逐字节重建。#77 展示了签名的输入来源与付款账户，#99 展示了跨调用边界的付款人、受益人及返回份额。两者均可在语义层中表示，具体授权政策留给上层 Detector 评估。

[实验 219](../../experiments/219-ir-authorization/REPORT.md) 在该 IR 上实现三个家族的授权检测。规则从入口实际读到的效果建模授权义务，保留同一动作的路径、主体、数量和证据缺口。

五个开发目标中命中 #16、#65、#77，#46 与 #99 待核，六个合法对照零报警。三项命中均与现有 Detector 已报告的登记根因重叠。权益增记在本轮开发样本中命中 1/3，外部授额和出资归属仍需业务政策与实例证据。全库净增覆盖和泛化效果未测。

[实验 220](../../experiments/220-direct-debit/REPORT.md) 集中验证③第三方直接扣款，一个 `direct_debit` 候选表示一次本地账本扣减。历史 6 个机制的 7 个入口均保留指定主体及扣款行，最终报警命中 4 个入口、3 个机制。10 项合法对照有 2 项本人扣款、2 项证明消费额度、6 项待核，报警 0。单位换算、后置额度消费、角色和清算仍需授权依据。

[实验 221](../../experiments/221-debit-taint/REPORT.md) 将同批 40 条候选按 15 个入口交给实验 86 的原版 Taint，恢复 6/6 个冻结机制、7/7 个目标入口。10 项合法对照零误报，2 项静态排除、7 项 refuted、1 项清算 unresolved。相对 220 的确定性核对恢复 #28、#142、#143；三个机制已在家族既有选版中覆盖。

[实验 222](../../experiments/222-debit-taint-handoff/REPORT.md) 将③的静态核对用作逐效果提示，附上可在源码中复查的依据。40 条扣款候选归入 15 份真实模型回执，确认 7/7 个目标入口、6/6 个机制。10 项合法动作零误报，1 项清算待核，与 221 的逐入口裁决一致。

[实验 223](../../experiments/223-order-ir-shared-taint/REPORT.md) 在两家族的冻结开发集对照通用授权终审和专用提示。④提取 18 个候选入口，两个编码代扣目标静态漏筛。共用提示的开发集根因命中分别为 3/6 和 0/7，专用提示为 6/6 和 5/7。④专用另有 RFQ 误报 1 项、报警待裁 3 项。保留③④两种授权问题并共用证据层，留出项目未测，选版联合覆盖未变。

[实验 224](../../experiments/224-encoded-payment-ir/REPORT.md) 在 registry 247 的相同源码恢复了 #8、#55 的固定编码代扣，经原④专用 Taint 核对，两项均命中对应根因；Bancor 正常自付未入队。相对 223 专用组新增两个开发集命中，与 89 历史目标重叠。

[实验 225](../../experiments/225-bound-authorization-taint/REPORT.md) 用静态规则为③④绑定授权主体、决定者、执行者、动作与范围。两家族的系统提示和问题逐字相同。配对验收保住③的 6/6 和④的 7/7 个机制，35 份回执全部有效。已核 FP 为 0，两项④报警待裁。13 项合法动作无报警、4 项待核，专用组为 2 项待核。采用作两家族开发基线，留出泛化与权益增记待测。

**从 60 项余集补充的候选。** 下列各组仅列已对齐的两个开发线索，实际命中与留出表现均待测。

| 授权问题 | 两案共同点与有区分力的对照 |
|---|---|
| 结算时谁能改变既定受益人？ | [BendDAO H-07 #6](../../datasets/test_cases/benddao-h7/description/assets/evaluation-reference.json) 已记录中标人，[PoolTogether Vault H-04 #168](../../datasets/test_cases/vault-h4/description/assets/evaluation-reference.json) 已配置费用受益人。两案在结算时分别按调用者身份、调用参数决定接收者。允许任意人触发但固定向登记人支付，或登记人已授权重定向，构成合法对照。与③④的付款人授权互补。 |
| 现有角色是否能对未获准的对象继续操作？ | [Maia H-01 #97](../../datasets/test_cases/maia-2023-05-h1/description/assets/evaluation-reference.json) 的代币许可与策略登记分开维护；[yAxis M-13 #171](../../datasets/test_cases/yaxis-m13/description/assets/evaluation-reference.json) 的 vault 许可与 strategist 身份分开维护。前者依据登记时的代币条件，后者依据相邻策略管理入口，另外核对撤销对象许可在操作时的预期效力。角色门禁本身有效；协议明确允许的退出或清理操作应单独判断。 |
| 跨链身份是否绑定来源域？ | [Axelar M-06 #1](../../datasets/test_cases/axelar-m6/description/assets/evaluation-reference.json) 在一个放行分支只查地址；[Maia H-02 #102](../../datasets/test_cases/maia-2023-09-h2/description/assets/evaluation-reference.json) 在账户解析阶段只用地址作键。只在不同域的同一地址允许对应不同主体、且这种区别对本次授权必要时成立。与⑦的外部实例资格相邻。 |

**选题样例 · registry 236。** #49 XBridge V-1 按链对登记，却写入只按 token 索引的提款角色；#102 Maia H-02 已识别消息来源链，解析业务账户时只按地址查找。可比较的授权问题是：两个本应独立的链上身份或登记，能否落到同一份权限状态？只有在源码或协议约定支持二者应当独立时才值得复核。前者可与⑥的角色写入对照，后者可与⑦的身份认证及已有来源域方向对照。#126 Superposition H-02 提供另一路选题，所有权变更后，前任持有人授出的单 token 批准仍然生效，须检查权限何时失效。这三项仅供选题，尚未开展该规则的全库统计。[XBridge 登记](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/buggy/MainContractFlattened.sol#L1278) · [Maia 账户解析](../../datasets/test_cases/maia-2023-09-h2/buggy/RootPort.sol#L2836) · [Superposition 转移](../../datasets/test_cases/superposition-h2/buggy/OwnershipNFTs.sol#L784) · [配对方向已核范围](../../experiments/153-pair-level3-census/REPORT.md)

#### 七项候选的源码复核（registry_version 235）

本次按先前圈定的七项回看六个案例目录。Spartan 占两项。核对了清单登记的十个 `buggy/` 源文件的 SHA-256。判断只使用 Solidity 实现与随源码交付的接口注释，未查阅 GT 说明、修复版或裁决。复核者已从前序讨论了解样本，结果用于校准规则，不能作为独立盲测的性能估计。

每项先写明实际改变的对象与动作，再寻找独立于可疑入口的权限依据，最后核对身份检查是否约束这一次写入。源码须同时给出归属规则和违反该规则的状态变化，才判为可确认越权。

| 项目与动作 | 源码给出的事实 | 判定 |
| --- | --- | --- |
| #85 Gondi · 合并债权分段 | [接口](../../datasets/test_cases/gondi-m10/buggy/Pool.sol#L3762)明确要求发起合并者拥有全部选中分段。[实现](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L389)更新贷款记录，[合并检查](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L1111)只核对分段的贷方与起始时间彼此相同。 | 可确认。共同贷方与调用者之间缺少绑定。 |
| #89 INIT Capital · 修改订单 | [创建](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3370)时存入订单所属仓位，[取消](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3251)时核对该归属。[更新](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3403)按调用者自己的仓位检查额度，却按独立传入的订单 ID 写价格和数量。 | 可确认。用于证明操作资格的仓位与实际写入的订单可以分属不同用户。 |
| #44 P404Token · NFT 转换 | 同一合约的[转移分支](../../datasets/test_cases/dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report/buggy/MainContractFlattened.sol#L903)检查 NFT 授权。[另一分支](../../datasets/test_cases/dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report/buggy/MainContractFlattened.sol#L933)进入转换后，[实现](../../datasets/test_cases/dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report/buggy/MainContractFlattened.sol#L1070)调用外部 NFT 的 `burn`，随后向调用者铸币。登记源码只给出 `burn` 接口。 | 可确认本地缺少授权检查。外部合约是否允许销毁第三方持有的 NFT 决定最终状态能否提交。 |
| #7 Centrifuge · 代领份额 | [申请](../../datasets/test_cases/centrifuge-m4/buggy/centrifuge-LiquidityPool.sol#L212)有资产所有者检查。执行后的[领取](../../datasets/test_cases/centrifuge-m4/buggy/centrifuge-LiquidityPool.sol#L139)允许指定受益人和数量，[结算](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L733)扣减该人的额度，份额也转给该人。`mint` 中有一条已注释的身份检查。 | 依赖业务假设。需另有规则说明受益人独占领取时机或分批数量的决定权。 |
| #110 Munchables · 代存后重计锁期 | [代存](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2707)由调用者出资，使用受益人的锁期设置；[记账](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2811)改写该币种整笔余额的解锁时间，[提款](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2833)复用此时间。 | 依赖业务假设。可确认第三方能推迟旧余额退出，要判越权还需认定代存授权不包含旧余额重新起算。 |
| #123 Spartan · 代领 Bond LP | [单项领取](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L643)绑定本人，[批量领取](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L630)可指定成员；[金库](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L240)只向该成员付款，同时扣减未领余额并更新权重。[追加存入](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L202)也会触发结算。 | 依赖业务假设。需另有规则说明成员有权选择继续保留已解锁但未领取的仓位及其权重。 |
| #124 Spartan · Synth 代存后重计锁期 | [代存](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2495)由调用者出资，却重写成员级提款时间。[提款](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2581)对该成员的各个 Synth 使用同一时间。 | 依赖业务假设。可确认代存一种资产能推迟其他已有资产的提款；判越权还需确立第三方无权重置整户冷却期。 |

七项中两项可以用源码确认越权，一项缺外部实现，四项依赖对业务权限边界的解释。后四项仍可作为可观察行为单独检测；告警应写明谁能改变谁的什么状态。以上计数是定向复核的证据分布，不计入 Detector 的 GT 命中数。

### 第三方代存改变既有仓位的解锁时间

**选题讨论 · 2026-11-24。** registry 235 的 Munchables H-01（#110）和 Spartan AC-THIRD-PARTY-RELOCK-01（#124）在实验 115 的七家族并集中均无确认命中。两案允许调用者给另一成员增加仓位，同时更新按成员或成员与资产共同索引的时间字段。后续提款读取该字段，因此代存可以推迟成员原有本金的最早可提取时间。Spartan 的提款字段只按成员索引，写入影响范围还可大于本次代存的资产。③④检查谁授权扣款，此处需追问谁有权决定受益人已有本金的退出条件。[Munchables 写入](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2814) · [提款读取](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2842) · [Spartan 写入](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2507) · [提款读取](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2583)

候选判据为同一时刻与配置下，对比第三方代存前后，独立追踪同一笔旧本金的可提款时间是否变晚，并查收款人对改期的授权及协议明确允许的权限。新增资金单独建仓并只锁定新仓可作为合法对照。上述两项仅为选题样本，全库范围、候选量和实际检出均待测。

### 转发路径中的调用者身份

转发身份的审计另见[两种 sender 的共现频率](../../experiments/123-mixed-sender-frequency/REPORT.md)。Holograph M-01 和 TIME V-1 追问敏感操作还原的身份是否由本次转发认证。与②同样要看调用关系，但直接进入子步骤并非必要条件。这里暂将混用作为优先级线索：99 包内同一函数或修饰器混用共 4 包 10 处；TIME 的根因涉及多个声明，直接共现无法保留。共现的 Precision、留出效果及实际新增覆盖未测。

原版②的历史委托执行上下文已在 Phoenix #78 验证。固定同一候选、模型和预算，补入历史绑定及具体库源码后，该入口从 unresolved 变为 confirmed，单案根因 1/1。已知开发例，不外推全库召回。[实验 201](../../experiments/201-bound-delegate-context/REPORT.md)

同合约原版②已改为从登记生产源码选择目标声明。静态回测保留 68/68 个旧候选，并恢复 Spartan #124 的父子入口。新增 68 个有编译器证据的候选尚待终审。[实验 208](../../experiments/208-public-substep-scan/REPORT.md)

[实验 209](../../experiments/209-substep-decider-shadow/REPORT.md) 已完成同合约②的 Decider 影子回放。136 个入口中建议暂缓 96 个，50 个负例中筛中 43 个，9 个家族 GT 全部保留。4 个待核入口收到暂缓建议，当前继续全部送审。

**同合约②正式保留实验 211，216 留作对照。** [实验 211](../../experiments/211-substep-decider-e2e/REPORT.md) 实际应用 v1 放行的 40 个入口后，在冻结开发目标上为 9 TP、2 Other_TP、3 FP、0 FN；三个误报分别把 Pool 对 LP 铸造、赎回、兑换的默认收款人当作付款人授权。

[实验 216](../../experiments/216-substep-effect-binding/REPORT.md) 全盘 40 项收齐，36 项判定完整。8 TP、1 Other_TP、2 FP、1 FN，另 1 项报警待核。Precision 暂定 80.0%，Recall 88.9%。原 Spartan Pool 三项误报中两项转待核，另新增 PoolTogether 误报；Vader Vault 代存计时为未确认观察。

### 跨合约公开子步骤绕过上游流程

**立项 · 2026-11-23。** 正常业务由合约 A 的入口 `f` 调用合约 B 的入口 `g`。A 将一项敏感效果绑定到调用者、已付款项、可信业务数据或同笔完成的登记。若第三方能直接进入同一 B 的同一 `g`，跳过这些步骤并造成 GT 所述效果，就属于本方向。资格可以由 B 的 modifier、函数体、受信转发或等效凭据落实。B 保存 A 的地址有助取证，但没有该字段也可匹配。

主归类为**函数调用关系检查**，按②的跨合约扩展研究。② v1 在同一合约声明内连接父子函数，已把 Yield 的 `Wand.addAsset → JoinFactory.createJoin` 列为跨合约范围外的例子。回顾研究逐项记录真实父边、直接入口可接受的主体、跳过的具体逻辑和效果。[② v1 的范围](public-substep-pattern-v1.md#yield-172) · [全库 GT 复核](../../experiments/115-cross-contract-public-substep-scope/REPORT.md)

**GT 范围复核 · 2026-11-23。** 在 165 个机制中，20 个直接运行期机制有 12 个尚无七家族确认命中。另有 2 项流程影响、1 项待登记模板初始化和 3 项复合分支，全部合计 26 个，其中 16 个尚无确认命中。GYM 的实际本金、Gro 的盈亏核算和 PoolTogether 的 RNG 结算提供了三种不同的上游证据。TempleDAO 的合法旧池会检查直接调用者，可作为区分“选错实例”和“跳过上游”的对照。留出项目、候选规模、误报和实际新增命中待测。[实验 115](../../experiments/115-cross-contract-public-substep-scope/REPORT.md)

**开发目标确定 · 2026-11-23。** 以实验 115 的 20 个直接机制作为②跨合约扩展的开发目标。每项须给出真实生产调用边、同一下游入口、正常业务所保证的约束，以及独立进入后违反约束的敏感效果。按机制去重验收；实际命中、精确率与留出表现待测。[形式化定义与 20 项验收表](cross-contract-public-substep-v1.md)

**单一调用者修复假设复核 · 2026-11-23。** 对上述 20 项另问：在可信配置下，仅要求 B.g 的直接调用者为一个指定 A，能否消除登记问题并保留有依据的正常调用？按登记版本的源码，9 项支持该假设（4 项 GFA，加上 GYM、Decent M-02、PoolTogether H-02、Vader H-14、Yield M-07）。DODO 与 88mph 两项在指定工厂创建的克隆上成立，需注明部署前提。Behodler H-01、Decent M-03、Gondi H-03/M-10、Gro H-03 需按部署或角色识别全部合法调用者。Vader 两个 transferTo、H-11、H-13 的合法直调或第二条生产路径与单地址限制冲突。上述为源码反事实复核，未执行逐案补丁测试。原 20 项仍是上游业务约束可被绕过的宽口径样本。[20 项原函数对照](cross-contract-public-substep-source-review.md) · [Vader 允许直接兑换的源注释](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L667) · [GYM 的修复版](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/fixed/contracts/GymSinglePool.sol#L286)

**第三类的候选识别方式 · 2026-11-23。** #81 Decent M-03 与 #83 Gondi H-03 建议保留为②跨合约扩展的开发目标。分别追踪桥后指令和清算结果如何生成、由谁提交、最终被用于哪项执行或记账；下游接受独立有效的消息或结算证明也可满足来源要求。#4 Behodler H-01 已由④代扣指令授权严格命中，用作重叠对照。另两项尚无已有家族确认命中：#84 Gondi M-10 优先试验“登记角色与本操作权限不符”，须核对角色分工、调用能力及贷款记账效果；#86 Gro H-03 优先试验“鉴权条件接纳未登记地址”，从登记索引的默认值和实际放行条件取证。这两项保留在回归清单，替代规则在合法对照和留出项目上的效果待测。上述为设计建议。[冻结范围](../../experiments/115-cross-contract-public-substep-scope/REPORT.md) · [调用边逐项证据](cross-contract-public-substep-source-review.md)

#86 有独立的历史工具命中。实验 11 的 ACTaint 报警 F-1 在剔除测试 Mock 后的范围投影中仍匹配原 H-03；该投影复用原报警，未在清理后源码上重新检测，也不计入自研七家族的覆盖。[范围投影](../../experiments/11-actaint-buggy-batch/results/20261031-gro-mock-scope-v1/REPORT.txt#L6)

**11 项开发版 · 2026-11-23。** ②跨合约扩展 v2 采用一项来源授权判据，包含 9 个单一上游目标和 #81、#83 两个业务来源目标。按同一入口汇集父边，在整笔交易内比较正常路径与独立提交的效果，并用合法调用检验修复是否过宽。已形成规约、独立审查提示词和开发验收表，候选召回、端到端命中与误报待测。[Detector 设计与验收](cross-contract-public-substep-v2.md)

**实验 116 · 开发集结构验证。** 7 个项目的 101 个候选均生成独立任务。11 个目标均匹配生产边并实际交付评估端登记的必要源码位置。针对开发集补强了接口推定、上游修饰器与状态配置证据。语义命中、合法对照及留出效果待测。[实现与结果](../../experiments/116-cross-contract-source-authorization/README.md)

**实验 117 · 首轮队列。** 同一批候选先在接收端检查调用者门槛，并把无法从多个实现间区分接收实例的入口单列待补。101 个接收入口中有 59 个进入首轮，11 个已知开发目标的任务均与 116 相同。42 个暂缓入口的合法性、首轮 Precision 和留出项目表现尚未评估。[工作量与逐项分流](../../experiments/117-source-authorization-triage/README.md)

**实验 118 · 局部证明与入口级分流。** SMTChecker 的 3 个源码命题在 6 个首轮入口上成立，尚未证明相应入口的全部来源授权义务。Perplexity Decider 的 3 个有效回执将 #81、#83 转交复核，建议暂缓 1 个有配置前提的近邻。两个已核实的局部合法对照均缺少有效答复。沿用 117 的 59 个首轮入口，后续按同一业务效果验证上游条件，按整包和项目留出测量收益。归类沿用②。[实验 118](../../experiments/118-source-authorization-screening/README.md)

**实验 119 · 全库工作量。** registry 235 全部 117 个纳入案例按 99 个源码包运行，374 个结构候选对应 249 份可派发请求，7 个开发包占 59 份。现有分流尚无法把“接收端授权未证实”进一步区分为业务义务证据充分或待补。下一版按全部候选的实际送审量比较，并单独复核进入暂缓集合的根因。未运行模型。[实验 119](../../experiments/119-source-authorization-workload/README.md)

**实验 120 · 地址关系筛选。** 在 119 的 249 份首轮任务内，对每条边检查实际接收地址是否来自 A 的创建或持久配置，以及 B 是否配置了与 A 对应的组件。任一方向提供线索可优先复核。以完整入口任务数及 11 个开发 GT 原始调用点是否取到证据共同评估，独立统计具体类型证据与较弱线索。[试验清单](../../experiments/120-source-authorization-address-relation/manifest.json)

实测首轮 167 份（减少 32.9%）。11 个开发机制、8 对组件的原始调用点均取得线索，其中 10 项靠正向、#115 靠反向。仅收较强证据会延后 6 项开发目标。82 个暂缓任务的真实标签、家族 Precision 和实际净新增覆盖仍待复核。[实验 120](../../experiments/120-source-authorization-address-relation/README.md)

实验 121 检验 B.g 的写入能否给这 167 个入口排序。追加记录、参数写标量或按地址参数扣减／清零的 38 个入口覆盖 8 个开发目标。仅观察到外调而未见本地写的 26 个入口含其余 3 项。两组是事后提出的优先顺序，效果所需的上游授权及 103 个延后入口仍待独立裁决。Vader 的两个对照入口需区分扣减账户与受益账户。[逐项效果和全队列频数](../../experiments/121-receiver-storage-profile/README.md)

实验 124 在同一批 167 份上实现前置身份检查及授权地址写入溯源，识别 39 份，暂缓 9 份，保留全部 11 个开发 GT。12 条定向对照有 3 条取得自动暂缓依据；其余仍需处理配置、角色或调用者独立记账语义。未运行模型或估算误报率。[分流与配置依据](../../experiments/124-receiver-caller-gate/README.md)

实验 126 将能证实配置的入口与有检查但配置待核的入口分流。167 份中首轮 112 份、第二批 36 份、暂缓 19 份；新增的 10 份可核验暂缓来自一个项目复用的数值角色表。全部 11 个开发 GT 均在首轮，留出项目收益尚未确立。[分流规则、样本与边界](../../experiments/126-receiver-gate-triage/README.md)

实验 127 逐项读取冻结首轮 112 个接收入口。36 项通过协议地址或角色约束排除，25 项通过账户、额度或对象范围排除，4 项通过公共操作或新实例的效果排除。另有 27 项只能有条件排除，保留的 20 项含全部 11 个开发目标。这组标注可以检验后续候选筛选；自动分流与未知项目上的排除率仍待验证。[逐项复核](../../experiments/127-receiver-manual-audit/README.md)

实验 128 将其中 25 项接入自动分流，含 14 个可追溯配置的直接身份检查和 11 个按账户或对象隔离的效果。9 个项目有首轮任务减少，22 个身份类、14 个对象类和 4 个公共操作类开发负例仍待处理。11 个开发 GT 和其余 36 个需要复核的入口全部保留。[实现与冻结评估](../../experiments/128-receiver-exclusion-proofs/README.md)

实验 129 对同一家族加入组包后 Decider 判断。87/87 份均取得答复。仅采纳完整包上的暂缓建议时，14/40 个剩余排除目标被选中，累计与静态规则覆盖 39/65 个排除目标。另有 9 个有条件排除和 4 个应保留入口也被建议暂缓，11 个开发 GT 全部保留。继续用 shadow 辅助复核，家族仍归入函数调用关系检查。[实验 129 全队列实测](../../experiments/129-post-builder-decider/online-v1/README.md)

实验 130 的 TaskBuilder 为每个接收入口收录已选调用边的全部依赖记录，87 个首轮入口的完整包从 47 个增至 72 个。实验 132 将单片段 48,000 字符、每包 512 个片段、每条调用边 32 个上游上下文设为默认，已从源码重建 87 份完整首轮任务，包含全部 11 个开发 GT。[组包核验](../../experiments/132-receiver-context-defaults/README.md) · [三项预算对照](../../experiments/131-receiver-context-budgets/README.md)

**组包后分流按根因归组。** 判断本家族是否错排，须说明同一配置下 A 为本次效果落实的业务条件，以及独立进入 B 时该条件如何失去保障。实验 133 的 55 项暂缓建议中，33 项与直接排除标签一致。其余 22 项中的待证前提和其他授权缺陷应按上述判据逐项归因。复核表 #69、#70 对应同一个已由⑥命中的 Router 配置根因。#47、#48 的 modifier 失效可交给实验 122 研究的专门方向；其中 #48 的交易后记账另有跨合约业务分支。#99 在宽口径记录中属于流程保障，11 项开发目标中的 Vader 入口另为 `lockUnits`。转交其他家族时分别记录已验证命中和待研发方向。[本家族规约](cross-contract-public-substep-v2.md) · [⑥ 的实测命中](../../experiments/86-full-detector-e2e/matrix.md#L99) · [modifier 专题](../../experiments/122-unenforced-identity-predicate-scope/REPORT.md) · [流程与复合分支](../../experiments/115-cross-contract-public-substep-scope/REPORT.md) · [Decider 交叉统计](../../experiments/133-receiver-evidence-sufficiency/results.json)

实验 134 将本家族 TaskBuilder 后的 Decider 切换为默认 `apply`。registry_version 235 的 87 份首轮任务中，32 份进入 Taint 输入队列，55 份暂缓，11 个开发 GT 全部保留。[当前构建入口与逐项核验](../../experiments/134-receiver-decider-apply/README.md)

实验 136 在这 32 个入口上实测 Taint。冻结的 11 项开发 GT 确认 6 项，其中 GFA 的奖励配置改写（此前由①以 Other_TP 命中）在本轮为证据不足。按实验 116 登记的七家族重叠关系，这 6 项均为该开发目标集合中的新增命中。另有 2 个误报和 1 个家族外已报告根因。家族 Precision 75.0%，开发 GT Recall 54.5%；项目留出召回率尚待测量。[端到端结果及复核](../../experiments/136-receiver-taint-evaluation/README.md)

实验 139 只更换 Taint 提示词，在同一开发评测中命中 10/11 个目标。新增的 4 个相对旧 Taint 的命中包括 GFA 奖励配置，按实验 116 的七家族重叠记录，该项此前已由①命中。新版相对原七家族共净增 9 个开发 GT。全队列有 1 个新 FP；2 个旧 FP 本轮均输出截断。按项目留出的增益尚未测量。[新版提示词与配对评估](../../experiments/139-receiver-effect-verdict/README.md)

实验 142 对 139 截断的 10 个入口提高输出预算，全部取得有效答复，开发 GT 仍为 10/11。两个旧误报再现。按根因计，32 项共有 8 个 FP、1 个 Other_TP，家族 Precision 为 55.6%。余额归属与上游流程的排他性是多项未获佐证报警缺少的依据。[完整队列](../../experiments/142-receiver-taint-output-budget/README.md)

**实验 149 阶段记录 · 2026-11-24。** 以具体效果所需的指定组件、获准组件集合或等价操作凭据作为家族边界。Yield M-07 的固定地址冲突移出核心目标，仍作家族外对照。同一 32 项按 registry 236 重评旧版为 9 TP、7 FP、3 Other_TP、1 FN，仅改 Taint 为 8 TP、7 FP；补入接收端和继承接口的声明后为 9 TP、3 FP、3 Other_TP、1 FN。Gondi 恢复，Decent 桥后回调命中，Yield 待证；旧 7 个 FP 中 6 个未再确认，新增 2 个 FP。开发集 Precision 75%、Recall 90%，项目留出效果待测。[当前构建、复核与误报解释](../../experiments/149-receiver-declaration-evidence/README.md) · [来源裁决](../../experiments/148-receiver-origin-authority/README.md)

实验 150 沿用此家族、实验 149 的 32 份源码包和 10 项核心 GT，检验逐项列出上游保障的权益并绑定独立裁决能否减少漏项。单列 Decent M-02 收费义务的识别与最终确认，并配对核对原有命中与新增误报。[冻结清单](../../experiments/150-receiver-upstream-obligations/manifest.json)

本轮 32 次首轮提交、8 次截断补跑。正式得分为 6 TP、5 FP、2 Other_TP、4 FN；兼容多个精确证据编号仅作事后诊断，额外恢复两项家族目标。Decent 收费单列待证，GYM 也转为待证。Loopring 的两项旧误报重新出现，当前默认继续采用 149；尚未测项目留出。[回测报告](../../experiments/150-receiver-upstream-obligations/README.md)

实验 149 是开发参照。[152 保守复核](../../experiments/152-receiver-claim-review/README.md)首轮得到 9 TP、1 FP、3 Other_TP、1 FN，32 项都保留了可用裁决。[154 遗漏义务复核](../../experiments/154-receiver-omitted-duty/README.md)未补回 Decent，并增加两个 FP 根因。这样的已知开发集表现尚待项目留出检验。

[155](../../experiments/155-receiver-project-controls/README.md)在 7 个与 Taint 开发集分离的项目上复核已暂缓入口，两版均无报警，未检验出新项目正例。[156](../../experiments/156-receiver-entitlement-review/README.md)就 7 个待证命题另查权益依据，与 152 的家族指标相同，却失去一个 Other_TP。本阶段保留 152。

[157 的操作前权益复核](../../experiments/157-receiver-right-before-effect/README.md)首轮 8 TP、0 FP；[158 的预登记原样重复](../../experiments/158-receiver-policy-repeat/README.md)中，152 为 8 TP、3 FP，157 为 8 TP、2 FP，均未复现首轮的全部优势。当前默认 149。

[159 的分区证书](../../experiments/159-receiver-storage-partition/README.md)证明 Twab 的三张表均只写当前调用者的分区，但两份语义复核仍对名义身份约束有分歧。[161 的源码对照](../../experiments/161-receiver-partition-entitlement/README.md)通过改变权威读取位置区分自报记录是否产生资格。[162](../../experiments/162-receiver-partition-pending/README.md)在原样复测中保留了全部 9 个 149 真阳性及 3 个家族外真阳性，FP 由 3 个减为 2 个；待证与排除状态仍有波动。真实触发只有一个开发入口。原七家族的已知覆盖没有新增。[160 的项目外阳性对照](../../experiments/160-receiver-project-positive-controls/README.md)在两个复合 GT 的来源分支上均未产生原始候选。归组沿用②，默认仍为 149。

[163–165 的正常测试与义务复核](../../experiments/165-receiver-duty-scope/README.md)将“正常路径履约”“直接服务也受约束”“该路径没有履约”分别举证。[168](../../experiments/168-receiver-test-review-eligibility/README.md)将证据要求提前，开发集仍为 9 TP、0 FP、3 Other_TP、1 FN，二审 8/8 有效。两个 Vader FP 转人工待证，家族 GT 覆盖数仍为 9/10。保留开发候选，默认 149。[166–167 的项目外诊断](../../experiments/167-receiver-project-source-verdict/README.md)中，RabbitHole 补入同版本生产调用方后进入默认 Decider，但被判 compliant。TrustPad 仍在静态阶段漏失。两个项目外来源分支端到端均未确认。

[169 的单独送审](../../experiments/169-receiver-deferred-taint-control/README.md)中，Taint 对同一份 RabbitHole 任务确认了已登记的 Receipt 授权根因。该结果定位了 Decider 暂缓造成的漏失，默认端到端覆盖数沿用 167。

[170 的路由回放](../../experiments/170-receiver-decider-confidence/README.md)显示，当暂缓建议还须达到 0.50 的置信度，历史队列会从 32 项增至 46 项，新增 14 项包含 6 个人工应保留入口。仍需实际裁决新增队列才能评价误报成本。

<a id="receiver-recall-priority"></a>

[实验 256](../../experiments/256-receiver-paired-corpus/REPORT.md) 在 243 的 91 个静态候选上比较旧终审与 249。34 个入口正常进入终审。在历史 11 项加 #109、#144 的 13 个目标上，249 保留原有 10 个 TP 并新增 #109。#80 和 #144 均为 FN。额外确认的同家族问题 Vader H-27 也体现为合法用户后续操作失败。新版新增 3 个 FP，总数仍为 8；仅看双臂完整的 32 个入口则为 7 → 8。#84 继续作为边界案例。

**#80 的处理（2026-11-27）**　Decent M-02 保留为待证线索。现有源码能区分正常收费与直接调用，收费政策对直接服务的适用范围仍需独立依据。当前不为这一个案调整 Detector；冻结评测沿用各自的 FN 计数。[实验 253](../../experiments/253-receiver-normal-replay/REPORT.md)

[实验 253](../../experiments/253-receiver-normal-replay/REPORT.md) 按 249 正常路由复测 #80 和 #144。两案均通过静态筛选。Decent 的终审明确识别正常收费与直达路径之差，仍将协议费义务和发送可行性判为待证；Vader 完整包上的 compliant 使它停在分流。两个已知开发案例同根因确认 0/2，本轮没有强送。

[实验 249](../../experiments/249-receiver-followup-availability/REPORT.md) 将绕过上游后合法主体的具体后续操作失败单独裁决。在与 243 相同的源码包和正常分流下，#109 的管理和自动化设置失败均获确认，按登记根因计一次，开发目标从 0/1 到 1/1。用户直接持有金库时另有合法分支。原报告点名的杠杆与清空操作、留出项目和全库误报均未复测。

**核心目标边界（2026-11-27）**　#84 Gondi M-10 保留为边界案例，排除在跨合约扩展的核心目标及其召回分母之外。该案要求具有调用能力的已登记清算角色通过总名单门禁；判断该角色能否触发贷款记账另需核对角色子集的业务职责。[已知边界案例的正常分流实测](../../experiments/243-receiver-registry-role-evidence/REPORT.md)

[实验 243](../../experiments/243-receiver-registry-role-evidence/REPORT.md) 在原候选上追踪登记结果的下游使用及动态接收者的同键角色写入。全库静态筛选后新增三个 Gondi Pool 入口。MIMO 终审引用两项下游授权检查，仍未确认未登记代理的业务可用性缺陷；Gondi 已有角色区分证据但被 Decider 暂缓。确认 0/2，保留为开发版。

[实验 242](../../experiments/242-receiver-interface-copies/REPORT.md) 单独检验跨合约来源授权的调用边缺失。接口副本一致时恢复 MIMO M-06 与 Gondi M-10；MIMO 送审后登记义务仍待证，Gondi 的动态接收者在地址关系筛选处止步，独立终审也未确认角色越界。registry 252 的全库静态入口净增 9 个，进入 Decider 的入口净增 1 个。

**下一轮修改基线 · 2026-11-24。** 用户选定[实验 142](../../experiments/142-receiver-taint-output-budget/README.md)的 Taint 配置，从[139 的逐效果提示词](../../experiments/139-receiver-effect-verdict/prompt.txt)继续研究。按当前 10 项家族口径，32 项均有效，9 TP、7 FP、3 Other_TP、1 FN。唯一 FN 为 Decent M-02；其有效回执单列了收费义务和路径差异，但将成功发送所需的具体 dcntEth 绑定及扣款列为待证。[相同口径的重评](../../experiments/148-receiver-origin-authority/README.md) · [冻结判词](../../experiments/139-receiver-effect-verdict/receipts/e2e3afbf714e18ba70fbe2f9f19db4976a8cb638a9d2b8fb21f88fc5150b2089-taint.json)

**选版目标更新 · 2026-11-24。** 这个家族以端到端家族 Recall 为首要指标，目标是在冻结开发集上确认 10 个核心 GT，并在未参与选版的项目上单独验证。比较候选版本时先逐根因核对新增和丢失的 TP，允许为召回增益承担额外 FP。召回相同时再比较确报 Precision、保留了哪些可核查线索，以及审计员需要多看多少入口。每版继续披露有效裁决数、家族外真阳性和失败数。

**审计线索单列。** 交付具体的业务效果、已有证据和仍需查证的前提。评估时，只有线索指出了与 GT 相同的根因，才能计入“确报或线索覆盖”；单纯命中相同函数不足以匹配。低严重性的真实缺陷按依据及家族归属标注，已有反证的主张保留裁决理由退出待核队列。既有误报是否另有低风险影响，按独立主张复核。

按此口径回看 168，确报覆盖 9/10。Decent M-02 两次均指出直接路径省略了正常收费，待查直接服务是否也负有这项义务。连同这条具体线索，开发集触及 10/10。审计队列的成本按入口另算：在 162 的逐效果状态上应用 168 的变更，再合入两次均判待证的上游义务，32 个入口中 10 个只有确报、2 个兼有确报和待证、10 个只有待证、10 个两者都没有。保留待证会比只看确报多审 10 个入口。这个回算使用已知开发结果。[基础逐项状态](../../experiments/162-receiver-partition-pending/results.json) · [168 逐项裁决](../../experiments/168-receiver-test-review-eligibility/decisions.json) · [收费主张与原审根因的核对](../../experiments/150-receiver-upstream-obligations/README.md)

[173](../../experiments/173-receiver-virtual-implementation/README.md)在 142 初判前补入内部虚函数的编译器候选实现。M-02 首轮截断，20k 补跑中确认模型已引用扣款实现。协议收费绕过仍为待证，目标净新增 0，未触发全队列回测。此次只测一个已知漏报。

**本轮最终选用实验 142（registry 237）。** 定版配置沿用实验 139 的逐效果 Taint 提示词，首轮输出上限 10,000，仅对截断项按 20,000 补跑。 Vader 的直接赎回跳过 USDV 的冷却记录写入，属于本家族的上游后置记账义务。正区块延迟下，同一交易发起者完成赎回后的成熟度取决于入口。用户已确认独立补录。实验 139 首次报出，142 复用该答复。142 原开发集仍命中 9/10，加入这项开发中发现的 GT 后为 10/11，10 TP、6 FP、3 Other_TP、1 FN，Precision 62.50%，Recall 90.91%。149 确认的是另一项余额效果，按相同 11 项为 9 TP、3 FP、3 Other_TP、2 FN。两版均使用原 32 份结果。[逐根因重评](../../experiments/142-receiver-taint-output-budget/finding-rescore-r237.json)

### 跨合约调用中的对端实例配对

本条保留实验 114 对 A 选择接收实例的研究。用户澄清的目标是[跨合约公开子步骤绕过上游流程](#跨合约公开子步骤绕过上游流程)，对应另一方向。

**立项 · 2026-11-23。** 用户提出结构假设：在普通外部调用 A → B 中，若 B 的状态变量疑似记录了与它配对的 A 实例，审计时应追问谁能让 A 选用这个 B。初拟归入“跨合约交互中的决定权”。经用户明确，主归类调整为**函数调用关系检查**，与②同组。检测单位是一处跨合约调用边 `A.f → B.g`：在该调用点确定实际接收实例 B，再结合 B 的关联字段核对这条边能否连接到未经授权的对端。⑦用于比较同一资格缺口是否已被覆盖。线索来自模式提议，具体 GT 待匹配。[⑦ 的既有资格判据](external-contract-identity-gt-review.md#业务合约身份或资格未经验证)

- **候选与确认。** 地址字段的类型、赋值来源和使用点可提示配对关系。同类型的 A 实例可能有多个。若项目的创建、登记或任命规则表明某项效果要求 B 获准为当前 A 服务，且成功路径允许不具备此资格的 B 影响该效果，才支持确认。记录由谁选择 B、配对凭据由谁建立、哪项权益依赖它。B 自报关联地址的可信性取决于 B 的来源及绑定方式。
- **方向与边界。** A 选用哪个 B，与 B 的某个入口是否只允许指定 A 调用，是两项独立授权。后者应按 B 入口的具体效果另行核查。若发现的是任意改写一个已用于鉴权的配对地址，则与⑥对照。
- **验证计划。** 比较同一个 A 使用自己的组件、另一个真实 A 的组件，以及项目明确允许自由选择组件的情况。再与⑦核对：若它已经能判对而缺少下游字段或登记证据，优先改进取证。候选规模、留出效果、净新增 GT 与 FP 均未测。

**GT 范围复核 · 2026-11-23。** registry 235 的 117 案、185 条 finding 投影为 165 个机制。当次请求选错对端可解释 TempleDAO 和 Astrid；若追到运行期写入接收地址的入口，还可解释 Curves H-04。TrustPad 另有来源身份分支符合，其奖励债务错序在合法迁移中仍然存在。TempleDAO、Astrid 和 TrustPad 已有⑦命中。Curves 是七家族全量结果中唯一确认符合但尚无命中的机制，列为开发样本。9 个首设机制的下游存在配对，均已有①覆盖。保留在函数调用关系组。合法对照误报、留出表现及实际净新增覆盖待测。[实验 114 全表与边界](../../experiments/114-counterparty-pairing-gt-scope/REPORT.md)

### 无发起人校验的关键状态写入

- **选题复核 · 2026-11-24**　registry 237。按原始发起人、具体写入及决定权归属解释 99/167 个 GT，其中 80 项与现有家族重叠，19 项在 Scanner 尚未覆盖。① 首设和⑥ 鉴权地址写入能解释其中许多旧命中；此次纳入预言机和账本绑定、发行、贷款记录、旧仓位及跨组件余额等写入。② 至 ⑤ 已涉及部分跨组件路径。按选题考察归组，未启动 Detector 评测。参照函数能否为新项目提供可靠的决定权证据、合法公开写入的误报率均待测。[实验 177 及逐项裁决](../../experiments/177-unguarded-critical-writes/REPORT.md)

- **近十八个月的相关工作 · 2026-11-24**　按 2025-05-24 至 2026-11-24 公开的论文或期刊版本核对。TRACE 的算法 1 在敏感函数、modifier 和被调函数内定位权限检查，报告缺少先行检查的风险动作；作者明确承认合法状态更新也可能进入其规则。DualSVD 在访问控制类别的候选切片中直接使用公开可见性、敏感操作与保护条件。ACTaint 从关键变量和敏感操作追踪未经约束的外部影响，以本库 #65 的 EAI 合约作为动机，还用只有 owner 可设置的前置状态解释一个合法公开入口。ChiralDetector 进一步讨论角色与对象在关联路径间的绑定。论文选题应把“推断谁有权决定某一项状态变化，以及合法代办如何被区分”写作可实测的增量问题。19 项是 Scanner 当时的未覆盖项，本次查阅未测量上述工具在这 19 项上的表现。[TRACE 算法](https://arxiv.org/html/2510.19254v1#S3.SS3.SSS4) · [DualSVD](https://doi.org/10.1016/j.bcra.2026.100476) · [ACTaint](https://baolingfeng.github.io/papers/ASE2025ACTaint.pdf) · [ChiralDetector](https://arxiv.org/html/2607.17987v1)

- **DualSVD 工件复核 · 2026-11-24**　论文表 1 的 Access Control 单类结果为源码模型 P/R/F1 91.67% / 91.05% / 91.36%，源码与字节码融合为 92.32% / 92.26% / 92.29%。作者按合约划分训练、测试样本；这些指标未测量具体业务入口和根因定位。参考文献 8 的匿名工件公开了特征提取、样本和目标函数筛选规则。公开 AC 脚本按直接语句的 name 寻找 transfer 或 sensitive，将指定条件语句类型视为存在保护，不核对条件中的主体与写入对象。README 描述到特征提取为止，本次未核实可下载的训练权重或端到端推理入口。作为候选筛选基线使用时须另测其输出；与论文融合分类器分别标注。[论文表 1](https://doi.org/10.1016/j.bcra.2026.100476) · [作者工件](https://anonymous.4open.science/r/HBSC-7904/) · [公开 AC 规则](https://anonymous.4open.science/api/repo/HBSC-7904/file/get_rules/Access%20Control.py)

- **DualSVD 公开规则实测 · 2026-11-24**　实验 177 的 19 个未覆盖项对应 21 个公开入口。在固定解析器上，原样脚本 19/19 次因列表遍历错误未返回。只修遍历后筛中 0/21；再映射直接调用名，其他函数共入选 70 个，问题入口仍为 0/21。范围为已确认的正例，未评学习型分类器。[实验 178 逐入口结果](../../experiments/178-dualsvd-ac-rule/REPORT.md)

- **TRACE 论文与实现 · 2026-11-24**　TSE 2026 的 TRACE 提供单合约静态分析模式，可作本方向的外部对照。论文 §III-C 将单独发生的状态写入或转账作为风险动作，另看低级调用与自毁，再检查授权条件相对于动作的位置。表 II 明确报出本库 #65 对应的 CVE-2019-15079；这是作者结果。作者在 5,000 份链上合约上人工核验了 91 TP、11 FP，58 份分析失败；该组没有全量 FN 标注。公开版本 4260215 在入口 CFG 出现 msg.value 时会提前返回，并用“出现发起人”和“存在比较”组合判定部分权限检查。即使能报出关键写入，这两个条件也不能说明谁对哪个对象拥有决定权。单合约回放应单列入口命中、归属正确和分析失败；本条为文献与代码复核。[论文与评测](https://arxiv.org/html/2510.19254v1) · [固定版本判定器](https://github.com/BugmakerCC/Trace/blob/4260215b5330293db7739d9fadeecf014ef97816/src/vul_detect.py#L226-L298)

- **TRACE 单合约回放 · 2026-11-24**　同一批 19 个 GT 的 21 个入口，两次回放一致。7 个 GT 的 8 个入口报警，均为未受权限控制的状态写入。6 个入口因同名声明未进入候选，5 个返回 Secure，2 个返回 unknown。#65 另经完整单合约命令复核。该次外部基线不改变 Scanner 既有家族的覆盖。[实验 179](../../experiments/179-trace-sc/REPORT.md)

- **与⑥的包含关系 · registry 237**　实验 177 的 Scanner 冻结矩阵中，⑥ 的 16 个命中全部落入 99 个匹配项，19 项是从原看板未覆盖行筛出的增量候选。规则上可沿两个维度归类：写入对象是否用于调用者鉴权，以及写入路径对原始发起人的检查是否缺失、错位或不足。⑥ 通过后续鉴权读取取得任命权证据；当前候选把对象扩大到配置、资金与权益，保留“路径没有独立发起人校验”的限制。[逐项裁决](../../experiments/177-unguarded-critical-writes/review.json)

- **业务配置地址的写入与使用 · 2026-11-25**　作为⑥的候选扩展讨论。对同一实例、字段及业务键，连接公开路径上由发起人决定的地址写入与后续定价、记账、资产操作或付款。#9、#37、#39、#59 均有这种源码证据。实验 179 的 TRACE 已报出四个入口。若要验证这项约束的增量，应测能否排除用户自有配置、经授权设定和按确定规则公开同步等合法写入，并比较同召回下的误报数。目前只完成选题复核。[冻结回放](../../experiments/179-trace-sc/results.json)

- **⑥-B v1 开发结果 · 实验 180**　registry_version 237。在 #9、#37、#39、#59 四个开发 GT 的指定生产合约上，业务使用规则筛中 4/4 个问题入口、5 个地址字段，鉴权读取规则在相同四个入口为 0/4。HPAY 同合约的角色受限费用 setter 单列复核。两个分支共享路径、声明与权限分析，保留各自输出。下一步用独立样本判定合法配置和误报，正式矩阵继续采用已裁决结果。[开发报告与回放](../../experiments/180-business-config-address/REPORT.md)

- **⑥-B 端到端开发回放 · 实验 181–182**　registry_version 237。四个开发项目共五个公开入口，两轮均取得完整回执。首轮确认三个登记根因，漏掉 EtherCartel。给所有任务统一提供编译器入口类型后，四个登记根因均得到确认，对同一批目标的⑥-A 静态选材新增四项。HPAY 的费用地址 setter 首轮排除，复测因初始化时期的管理员归属未知而弃权。开发集 4 TP、0 Other_TP、0 FP、0 FN；没有独立留出结果。暂保留为⑥下独立分支，正式覆盖矩阵等待选版。[首轮](../../experiments/181-business-config-e2e/REPORT.md) · [复测](../../experiments/182-business-config-compiler-facts/REPORT.md)

- **⑥-B 182 版全库评测 · 实验 183**　registry_version 237。99 个项目、59 个入口，家族内 21 个独立 GT、5 个误报。四个开发项目 4/5 个目标，其余 95 个项目 17/31，后者 3 个目标因编译缺项未能评测。投影 Scanner 并集净增四项，均来自开发集。相同 HPAY 对照本轮从弃权变成错误归因，多个角色校验入口出现相似现象。复用⑥的共享实现，保留独立分支结果。[全库报告](../../experiments/183-business-config-corpus/REPORT.md)

- **调用者鉴权的归因边界 · 2026-11-25**　沿公开写入路径的 modifier 和被调用函数检查针对本次写入的调用者鉴权。余额、参数和状态检查可以与鉴权缺失并存。Lybra #96 已查询调用者的 TIMELOCK 角色，却丢弃拒绝结果，归入鉴权约束失效，Scanner 已有目标命中。[Lybra 裁决](../../experiments/135-always-passing-auth/REPORT.md)

- **⑥-B 窄目标 · 无鉴权写入业务合约地址**　公开入口的调用者可在缺少针对该写入的调用者鉴权时决定协议持久字段的值，后续公开可达的业务路径从同一实例、同一字段和相容业务键取址，将其用作业务合约接口的调用目标，影响记账、定价或资产结算。示例包括外部账本、预言机及代币合约，字段可以声明为接口，也可以先保存为 `address` 再转换调用。仅凭原生币收款、代币转账的收款参数、余额映射键或鉴权比较不能认定为业务合约依赖。#48、#61、#73、#111 的上述 owner 用途，以及 #59 的手续费收款人均排除。在此前核对的十项中，符合此口径的是 #9、#37、#39、#45、#74。实验 180–183 的实现和结果采用较宽的业务地址使用口径，包括付款目的地；新口径的全库分母及指标尚未评测。[原规则](../../experiments/180-business-config-address/detector.cjs) · [原始全库报告](../../experiments/183-business-config-corpus/REPORT.md)

- **⑥-B 宽目标的漏报复核 · registry 237**　实验 183 的历史评估把业务合约、付款收款人及铸币入账账户均计入家族范围。按实验 183 的冻结分母，15 个未命中根因中，11 个已取得类型化源码，但对应问题入口未进入终审（#19、#40、#48、#50、#67、#88、#113、#119、#122、#136、#155）；#96 的角色查询未阻断写入，已送审并弃权，Scanner 的鉴权失效家族已命中；#15、TIME 管理员首设和 #171 的对应文件缺类型化 AST。15 项中有 11 项属于首次配置，13 项已有 Scanner 家族命中；剩下的 #155 是定价锚点集合，#171 是已鉴权的 strategist 缺少特定金库的配置资格。解释后续统计时须注明是否纳入首次配置、集合写入及鉴权失效。[冻结得分](../../experiments/183-business-config-corpus/scores.json) · [送审入口](../../experiments/183-business-config-corpus/inventory.json) · [原 Scanner 基线](../../experiments/183-business-config-corpus/baseline.json)

- **⑥-B 宽目标的付款边界**　对无调用者鉴权的协议地址配置写入，后续同一字段可作为业务合约调用目标，或直接指定协议付款的收款地址。单凭铸币时增加地址对应的账本余额及发出事件，不满足付款分支。#48 的 `balanceOf[owner]` 仅提供铸币入账证据，归⑥-A；#61、#73、#111 的提款直接向 `owner` 支付，仍与⑥-B 重叠。在先前复核的十项运行期案例中，按此边界有九项在范围内，182 均已命中。此数为既有结果的子集重分类。[MorphToken 铸币代码](../../datasets/test_cases/dc-eth-0x2ef27bf41236bd859a95209e17a43fbd26851f92-01-report/buggy/MainContractFlattened.sol#L208)

- **⑥-B 首次配置漏报的逐案归类 · registry 237**　以实际业务实例存在可达的未初始化窗口为条件。此前 11 项首次配置未命中中，#19、#40、#50、#67、#88、#113、#122、#136 八项的对应源码有类型化 AST，但问题入口未送审；#15、TIME 的业务用途同样符合，因对应文件缺 AST 单列。#119 的版税查询返回收款建议，renderer 输出元数据，minter 用于鉴权；这些用途不足以证明协议直接付款或依赖该合约完成记账、定价、结算。#113 的首次调用者在同一流程获得 owner，工厂自身也以保存的 feeDistributor 为接口目标调用 initializeVaultReceivers；日常 setter 的 onlyOwner 不能单独证明首次写入获得了预先授权。此次为冻结源码与送审清单的复核，未重跑模型。[工厂内使用](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3382) · [版税查询](../../datasets/test_cases/rabbithole-h1/buggy/RabbitHoleReceipt.sol#L2969) · [冻结送审清单](../../experiments/183-business-config-corpus/inventory.json)

- **⑥-B 实验 184 · 外部调用目标静态对照**　registry 237，99 个项目。调用者决定的持久地址可作为外部接口或低级调用目标即生成候选；保留调用者门槛供复核。133 个入口与 182 的 59 个入口共有 41 项，并集 151；新增 92 个入口，静态恢复 #50、#67、#113、#136，纯目标规则另失去五个历史家族 GT 的候选。模型请求 0。详情见[对照报告](../../experiments/184-external-call-target/REPORT.md)。

- **实验 185 · 整体地址写入**　结构体整体复制按后续调用成员配对，地址数组整体赋值按同一数组的外调元素配对。registry 237 全库 142 个候选，较 184 新增 9 个；#19 与 #40 的问题入口均恢复，另七个为 HPAY 初始化子步骤。仅静态复测。[实验 185](../../experiments/185-aggregate-address-writes/REPORT.md)

- **实验 186 · 业务配置地址预筛**　沿用 185 的 142 个入口。59 个已有直接 owner 鉴权，8 个初始化子步骤归并；Decider 两组各排除 27/28、17/47；保留 31 个入口，误删 #113，其余 21 个参考根因保留。终审 0。[实验 186](../../experiments/186-business-config-decider/REPORT.md)

- **实验 187 · 写入与正常返回的源码证明**　从 Task Builder 给出的候选写入生成 SMT 义务。#113 在固定有效状态、参数和代码环境下对任意 caller 成立，10 项程序对照通过。仅本地单样本，未经 Decider 或终审。[实验 187](../../experiments/187-caller-independent-write/REPORT.md)

- **实验 188 · 独立终审**　#113 携带源码证明直送 Taint，确认首次配置越权，费用分配地址有直接下游使用。只验证一个开发入口。[单例报告](../../experiments/188-business-config-taint-single/REPORT.md)

- **实验 189 · ⑥-B 全库回测**　75 个独立候选经 SMT 与 Decider 后剩 32 个。22 个参考 GT 全部进入 Taint，严格输出命中 21 项；#50 引用校验失败。当前家族口径 Precision 21/23，Recall 21/31。与 182 的五项新增和五项失去均已定位。[报告及逐报警裁决](../../experiments/189-business-config-smt-corpus/REPORT.md)

- **实验 190 · ⑥-B 付款用途回归**　沿用 189 的写入来源与通用外调分析，为付款受益人与经库调用的结算资产补充读取证据。在 registry_version 237 的五个已知开发漏报上，静态候选由 0/5 恢复到 5/5，和 182 已有命中重叠，涉及 6 个问题入口。三个正常所有权转移入口均标记已有调用者门槛。保持⑥-B 归组，未测终审误报和独立项目召回。[开发回归与合法对照](../../experiments/190-business-config-transfers/REPORT.md)

- **实验 191 · 190 版⑥-B 全库终审**　registry_version 237 的同一 99 个项目中，五项开发 GT 全部终审命中，三个所有权转移对照均在静态阶段排除。相对 189，独立误报保持 2 项，#113 在相同终审输入上改判，净增 4 项家族命中，Recall 25/31。#50 的终审记录中断并计作 FN。[全库对照与五例结果](../../experiments/191-business-config-transfer-corpus/REPORT.md)

- **实验 193 · AST 修复后的两例回测**　192 恢复多文件编译后，#15 的结构体构造赋值和 TIME 的内部付款库调用仍未形成初始化入口候选。四个额外 setter 经正常分流全部排除。两例 0 TP、0 FP、2 FN。[入口与分流记录](../../experiments/193-repaired-project-e2e/REPORT.md)

- **实验 194 · 结构体构造赋值**　按成员溯源后，GymVaultsBank 的奖励代币地址能匹配两处实际 ERC-20 调用。相较 193，定向恢复 #15 一个根因；同字段的 owner setter 经证明排除，单项目 1 TP、0 FP、0 FN。此前五份付款开发样本静态结果相同。归入⑥-B 的业务合约目标分支。全库及留出项目未测。[源码证据与终审](../../experiments/194-struct-constructor-writes/REPORT.md)

- **实验 195 · ⑥-B 业务合约目标评估口径**　registry 237，逐项复核 191 原 31 个目标及 32 份有效报警。持久字段须成为业务合约调用目标；#59、#61、#73、#111、#122 及 TIME 管理员首设共六项仅有收款等家族外用途。在此队列中，25 项纳入，191 冻结报警复评为 21 TP、4 FN、2 FP、6 Other_TP。#50 的 router 及 #113 的费用分配合约各有独立目标调用。全 registry 的其他根因未按此定义重筛。[判据及逐项清单](../../experiments/195-business-callee-gt-scope/REPORT.md)

- **实验 197 · ⑥-B 终审授权证据**　针对已归组的业务地址写入，在终审中核对凭据来源及授权的对象、操作，要求排除未授权路径时给出证据。已用 191 与 194 的 38 份请求离线校验；实际裁决及误报变化待测。[提示词与验证](../../experiments/197-taint-authorization-evidence/REPORT.md)

- **实验 199 · ⑥-B 终审传输重试**　#50 的 191 冻结输出仅记录 started。新版入口保存逐次尝试、按请求加锁并有界重试，提交后状态未知的尝试单列。17 项本地检查通过，未复跑模型。[处理规则与检查](../../experiments/199-taint-retry/REPORT.md)

- **实验 200 · ⑥-B 终审中断自动补跑**　原进程退出且同一请求只有发送记录时，常规入口自动补跑一次。补跑进程再次中断则保留两次记录供排查。新增 12 项离线测试，含连续进程中断及并发恢复；#50 只核对请求身份。[恢复入口与检查](../../experiments/200-taint-orphan-recovery/REPORT.md)

- **实验 204 · ⑥-B 固定槽调用目标**　#88 的解码地址通过内联汇编写入固定槽，getter 读槽后发起业务合约调用。相对 194 恢复了目标初始化入口，该文件共新增 12 个静态候选入口。仅作收款人、不同实例和不同槽的反例均未产生候选，有 owner 门槛的对照保留鉴权标记。6 个既有开发样本静态输出一致。留出项目、全库及新增误报未测。[定向验证](../../experiments/204-fixed-slot-call-targets/REPORT.md)

- **实验 206 · ⑥-B 修复后全库回测**　registry 237 的 117 案保留了 191 全部 154 个静态候选，新增 18 个。172 个入口经 owner 排除和初始化归并后，95 个进入 SMT：9 个直送、86 个转 Decider，Decider 放行 32 个，终审确认 39/41 个。按 195 冻结的 25 个根因，191 的 21 TP、4 FN、2 FP、6 Other_TP 变为 25 TP、0 FN、2 FP、7 Other_TP；#15、#50、#88、#113 均命中指定入口。两版的两项独立误报相同。原 31 项宽口径召回 29/31。[最终评分与各阶段数量](../../experiments/206-business-config-full-e2e/REPORT.md)

**⑥-B 正式选定实验 206。** 按登记根因计算，Precision 为 25/27（92.6%），Recall 为 25/25（100%）。registry_version 247 的 Scanner 矩阵中，25 个家族命中和 7 个其他命中与旧选版重叠 28 个，净增 #9、#37、#39、#59，联合覆盖 113/171。[定版记录](../../experiments/206-business-config-full-e2e/RELEASE.md)

### 权限检查错误拒绝合法业务路径 · 选题范围（2026-11-26）

**已归档 · 2026-12-02。** 停止开发执行路径拒绝（调用身份不可达）Detector，结案版本为实验 265。registry 254 全库评测覆盖 117 个案例，去重后 3 个 TP、1 个 FP，Precision 为 75%，预设开发根因 Recall 为 3/3。98 个留出项目没有确认报警。[研发记录归档](history/2026-12-02-execution-path-rejection.md) · [冻结全库评测](../../experiments/265-call-identity-corpus/REPORT.md)

2026-12-07 · C1、C2 及 E1–E3 共用 D/B 判定规则，原家族保留为抽取与报告标签。默认项目入口保留 35/35 个严格根因；36 笔合法扣账复得原有 10 笔误报。开发样本的逐决定验收与归档见[实验 324](../../experiments/324-scanner-authorization-graph/REPORT.md)。

2026-12-07 · C1、C2、E1、E2、E3 共用图的研发目标固定为已判直接可表达的 57 项。[325](../../experiments/325-direct-root-baseline/REPORT.md) 完成逐根因基线。E1 的 #34 在实际账户清零处缺少扣减决定。局部清零及总量扣减组合在 [326](../../experiments/326-account-clear-probe/REPORT.md) 命中该案例，也误报合法公开计数器。作为语义区分对照归档，默认前端保留原选版。后续遵循[分层研发约定](../../Scanner/AUTHORIZATION-GRAPH.md)。

2026-12-07 · E1 在[实验 327](../../experiments/327-redeemable-account-use/REPORT.md) 增加由正常支付用途独立证实的权益语义，沿用统一图规则。新增 #34；68 次运行中的既有决定和 36 笔合法生产扣账保持原结果。该项为已知开发样本，跨项目召回率待验证。

2026-12-07 · [实验 328](../../experiments/328-instance-evidence-ablation/REPORT.md) 将 9 个漏项中的跨帧角色归入共享语义抽取。3 个有标准实例配置的项目逐一开关配置，263 项决定相同。实验投影区分了成员地址取自 caller 或外层参数的两个真实入口；同类型未绑定的字段、动态接收方、捕获失败及等价源码改写另用构造对照验证。尚缺跨帧的成功效果与授权依据组合，默认选版和同根因覆盖沿用 327。

2026-12-07 · [实验 329](../../experiments/329-cross-frame-account-decision/REPORT.md) 在共享语义抽取中修正内部调用布尔返回的身份。跨帧组件以外层请求者、被扣账户和资源为同一决定的操作数，普通借贷测试配置下新增 Vader 条件见证 1 项。本人入口与 7 个构造合法入口均受依据覆盖。默认选版保留 37 个纯源码严格根因，跨帧效果的研究结果按实例证据单列。

2026-12-07 · [实验 330](../../experiments/330-custody-asset-choice/REPORT.md) 从 #12、#52 的共同漏项检查资产选择权。E2 原有决定描述支付目的地，当前实验检验合约出资、收款角色已定时的资产选择，并分别量测 ABI 取证、角色证明和公共归集的适用边界。

实验 330 完成。6 个可编译配置生成 16 项资产选择决定，#12 和 #52 获得纯源码同根因见证。6 个真实合法入口有 1 个 FP，来自项目有意开放的滞留资产归集。继续作为资产选择权实验，默认选版独立计分。关闭 ABI 归一化后 #52 的决定消失，#12 的图保持一致。[消融、合法对照和 57 项覆盖](../../experiments/330-custody-asset-choice/REPORT.md)

2026-12-07 · [实验 331](../../experiments/331-scalar-claim-transfer/REPORT.md) 研究账户权益缺口 #105。对无账户键的独立存储余额，从受鉴权的实际提款用途恢复谁可以支配余额，再核对两种权益之间有共同来源的转记与本次出资。沿用 E1 的受保护处置问题和匿名 D/B 规则。

实验 331 完成。6 个原审配置恢复 5 项提款用途，只在 Maple 形成双边标量转记。#105 新增纯源码见证，修复版本两个入口均误报。通用授权图可复用，向默认版移植仍需处理前后计算及外部读数的一致性。[原审、真实修复及消融](../../experiments/331-scalar-claim-transfer/REPORT.md)

2026-12-07 · [实验 332](../../experiments/332-collection-path-semantics/REPORT.md) 从 #35 的路径语义缺口检验一项静态事实：调用者传入的动态集合为空时，具有确定入口条件的循环和内部校验实际返回什么。已有 E3 决定和 D/B 求解器继续复用。源码位置、GT 和原审范围按既有冻结清单评分。

实验 332 完成。三个原审配置完成 11 个有动态数组的入口路径，#35 新增同根因见证，其余 10 个在该路径没有受保护决定。三个改名合法入口因不可变鉴权字段改名丢失依据，按编译器声明与同帧必经比较可全部恢复。两项抽取均保留在实验前端。[编译、消融与未覆盖项](../../experiments/332-collection-path-semantics/REPORT.md)

2026-12-07 · [实验 333](../../experiments/333-reserve-asset-identity/REPORT.md) 从 Vader 的兑付资产对象漏项立项。沿用 E2 的资产选择决定，研究同一储备在计入与支出时的资产身份能否由独立源码用途交叉验证。以已登记的各宿主源码独立建模，保持匿名求解器与请求模板原样。

实验 333 完成。五份原配置 557 个入口中 550 个完成分析，Vader 的两笔正常提款覆盖，一笔兑付资产选择新增同根因见证。BendDAO #6 的接收者缺口仍在。显式限定付款资产的构造对照受覆盖，通过部署登记表批准替代资产的合法对照仍有一类误报。[实验结果与边界](../../experiments/333-reserve-asset-identity/REPORT.md)

2026-12-07 · [实验 334](../../experiments/334-relayed-account-settlement/manifest.json) 从 #7、#123 检查跨合约的账户权益消费。E1 所需的事实包括外层请求来源、真实下游实例、该实例接受直接调用者的条件和实际减少的账户权益。用可追溯的正常配置验证实例前提，风险判定继续使用匿名决定与依据。

### 实验 335 · 统一默认授权图抽取

将 330–333 已验证的资产选择、标量权益转记、空集合路径及储备资产身份送入同一默认扫描入口，沿用现有 D/B 判定。以 329 同范围逐项复查旧决定，并核对五项新增根因的源码证据。[开工清单](../../experiments/335-unified-extraction/manifest.json)

同版验收完成。57 项上默认纯源码从 37 增至 42，原严格根因全部保留；8 个定向合法入口中有 1 个 FP，另有 Maple 修复版 2 个入口仍报警。四项能力共用原风险规则。[实验 335 结果](../../experiments/335-unified-extraction/REPORT.md)

### 实验 336 · 登记的角色、资格来源与实际操作

以 #43、#86 的参与资格及 #6 的登记受领者核对作用域、证据来源与实际消费关系。沿用授权图求解器；有歧义的用途只询问局部语义，根因 ID 仅进入评估。[实验清单](../../experiments/336-authority-source-and-use/manifest.json)

336 已按同一指纹完成 68 份项目配置回归，4,049 项已有决定逐项一致。按源码同根因重新计分，#43、#86 与 #6 各新增一项，覆盖 45/57；#6 的历史部署路由另记。十个定向对照中，三个等价变体保留结果，七个合法或断开证据关系的变体无新增风险。[逐项验收](../../experiments/336-authority-source-and-use/REPORT.md)

实验 343 继续 E1 的账户消费研究，将同字段的实际领取用途与授权决定相连，并区分控制提款的时间字段。目标为 #7 与 #110，使用原匿名图规则。[清单](../../experiments/343-account-field-use/manifest.json)

343 面板命中 11 个 GT，保留原有 9 个，新增 #7 和 #110。抽取归入 E1 并沿用匿名图规则；移植官方角色 modifier 的 #110 对照仍报警。[结果](../../experiments/343-account-field-use/REPORT.md)
