# 当前研究接续

实验 371 在 15 份历史配置上完成控制面声明用途分类。617 份不同的最终请求均有有效回执，583 份已裁用途中的 548 份相符。当前 CLI 仍是 dev27，T4 的操作级报警和 GT 命中尚未测量。[面板与指纹](experiments/371-control-plane-declarations/manifest.json)

实验 370 在 registry_version 412 修订 2 的 91 个场景中尝试 100 份配置，dev25 全库离线基线有 99 份报告、1,945 条报警、31/123 个独立 GT。七份生产配置补齐两轮共 1,481 份回执后，1,213 个入口有 463 条报警，恢复 #34、#142、#143，保留 dev19 在七配置的全部 8 个命中（面板共 19 个 GT）。142 条已裁 FP 中，37 条消警、13 条改报、92 条仍报原决定。全库的唯一运行异常已定位到 E2 归一化 IR 临时视图缺少引用表；修复应另行选版回归。[结果、逐决定差异和异常调用栈](experiments/370-dev25-full-backtest/REPORT.md)

实验 369 将受维护的角色与操作逐项配对。Stax L216 生成授权依据，手续费会员不能因此指定收款人。九个入口的 29 项决定中报警 10 → 9，三个 GT 的五处原报警全部保留。[回归与证据](experiments/369-role-operation-authority/REPORT.md)

实验 368 按规则总表完成六处对齐。七份生产配置的 1,213 个入口从 269 条报警增至 280 条，旧报警全部保留。新增九条 C1 目标选择和两条 E3 增记。#31、#72、#133 均保留，Talos 的两项转记决定均可从图上直接追到 L97。[逐项差异及复核](experiments/368-authorization-rule-alignment/REPORT.md)

实验 367 将两类节点、七种边和基于事实的授权求解接入五族正式入口。七份配置中九个已审入口的 17 项决定、9 条报警和三个 GT 均保留。七份配置的全部入口合计 252 → 269 条报警，面板外差异尚未逐根因裁决。[规则总表](Scanner/AUTHORIZATION-RULES.md#统一图规则) · [配对和独立项目验证](experiments/367-typed-authorization-graph/REPORT.md)

实验 366 已把额度检查和 NFT 批准绑定到实际转移。在七份配置的九个入口中，Talos 3 → 0，P404NFT 4 → 2，Backd 的 `userCheckpoint` 保留账户选择报警。#31、#72、#133 的原根因均保留。[规则总表](Scanner/AUTHORIZATION-RULES.md#授权依据总表) · [配对复测](experiments/366-scoped-transfer-checks/REPORT.md)

实验 365 已将账户写入的语义裁决与 caller 影响证据分开。语义先行模式仅接受对应方向的肯定回执。五个入口按原回执重编，P404NFT L129 停止生成增记 D，#31、#72、#133 的原根因保留。P404NFT L97 仍获肯定回执，属于模型语义判断的边界。[规则总表](Scanner/AUTHORIZATION-RULES.md#语义怎样进入图) · [定向回归](experiments/365-semantic-write-decisions/REPORT.md)

实验 364 已把 owner 和付款依据接入默认与语义先行模式。20 个入口的 10 条原误报消失，默认模式另报 6 条 FP，语义先行另报 3 条 FP，#31、#72、#133 均保留。当前缺口集中在实际收款差额和带有奖励结算的入金。[规则总表](Scanner/AUTHORIZATION-RULES.md) · [同口径复编与求解](experiments/364-owner-and-payment/REPORT.md)

实验 363 已接入可选的源码语义前端。10 份配置、20 个入口由 37 条报警降至 31 条，三项 GT 命中，预选 FP 消掉 1/14。Yul 身份提议尚未绑定到具体授权，异源留出的两处目标 FP 都保留。[实验与源码核验](experiments/363-semantic-first/REPORT.md)

实验 362 已完成五个图 Detector 的全库配对复测。默认 dev19 报警 2,580 → 2,578，已登记的 47 个同根因 GT 保留。347 条已裁基线 FP 中有 7 条在同一效果处消警，16 条更正操作类型后仍报。相同的匿名图仍然可以分别对应已裁 FP 和 GT，三个可直接验证的碰撞包括 #31、#72 和 #133。[全库诊断与原始图](experiments/362-principal-and-operation-scope/REPORT.md)

实验 361 在原三项目外复核了 dev18 的误报。9 份配置、286 条报警中，15 条精确匹配分层样本的历史 FP。另对 7 个项目的 11 条签名额度误报逐图验证，8 条缺代交签名的依据，3 条将操作额度解释为余额增记。建议先研究签过的角色如何绑定到实际授权写入。[跨项目实证](experiments/361-other-project-fp-review/REPORT.md)

实验 360 已将完整入口身份检查与同账本、同币种的出资及兑付依据接入默认 Scanner dev18。三项目报警 48 → 30，已裁 FP 41 → 23，其余 7 行保留。12 份配置里的 10 个对照 GT 均保留。剩余 FP 中有 10 条资金或同账户权益流转、6 条收益结算、4 条字段用途、3 条实例选择。[逐类结果与可复核运行](experiments/360-scoped-authorization-bases/REPORT.md)

实验 359 已逐条解释 dev17 三项目的 48 条剩余报警。41 条有明确 FP 证据，其中 14 条漏接完整入口角色检查，14 条缺少本次资金或同账户权益依据。另有 2 条完整 GT、1 条 GT 中的证明来源缺口、1 条登记外来源风险和 3 条待证。[逐类源码与原图复核](experiments/359-three-project-alert-review/REPORT.md)

实验 358 将 caller 影响具体决定位的源码证据接入默认 Scanner dev17。三个指定 FP 决定全部消失，三个项目报警 56 → 48，12 份配置保留预选的 10 个 GT。Munchables L420 仍有一条本人兑付 FP，LiquidXv2Zap 的代扣定位到 caller 指定的付款账户，TrustPad L413 的历史误报 9 → 4。[逐入口与同根因回归](experiments/358-decision-influence/REPORT.md)

实验 357 对六个项目的 dev16 误报逐条复核。三处在指令、收款人或权益增记的决定生成时就偏离源码，另三处的 minter、登记实例或签名条件已进入成功路径，但缺少对具体决定的覆盖。六张原图与三组条件绑定对照均已复算。[逐决定诊断](experiments/357-decision-and-basis-review/REPORT.md)

实验 356 的 Scanner dev16 按旧基准与同账户入账式的关系识别结算写入。三个开发项目的 15 条既有目标误报消掉 6 条，ShadowFi 和 Behodler 两个留出项目为 0/8。历史已命中的 47 个 GT 和上一轮面板 13 个 GT 均保留。直接付币或铸币后的基准推进仍需独立的交付证明。[实验 356](experiments/356-account-claim-checkpoint/REPORT.md)

实验 355 在未参与结算规则开发的 HPAY 和 TrustPad 上冻结重测。两处结算起点有 15 条历史 E3 误报，dev15 开关规则均保留 15 条。HPAY 通过 helper 返回累计值后赋值，TrustPad 保存账户已计收益；后续讨论泛化以这两种写法为边界。[逐位置结果](experiments/355-checkpoint-holdout/REPORT.md)

默认 Scanner dev15 将五个授权图 Detector 接入共享操作事实。Backd 的五次单开与一次合开在 126 个入口逐项一致，第 156 行的增记有依据，第 159 行识别为结算起点，报警 61 → 51。实验 353 面板原有 12 个 GT 和额外的 #13 均保留。[实验 354](experiments/354-shared-operation-facts/REPORT.md)

实验 353 的 Scanner dev14 将成功返回时仍须成立的授权检查用于账内转账。在 15 条已裁转账误报上，dev13 消掉 1 条，dev14 消掉 5 条；13 份配置 587 → 581，保留面板内 12 个 GT。Backd 剩余 61 条中有 37 条来自三个奖励检查点。[适用范围](experiments/352-transfer-rule-scope/REPORT.md) · [同口径回归](experiments/353-committed-transfer-authority/REPORT.md)

实验 351 已将同账本转记的来源指令绑定到扣减和收方增记。Backd 第 168、169 行在本人和合法代理分支均消警，项目 63 → 61，BancorNetwork #55 保留。[两份配置的小范围回归](experiments/351-ledger-transfer-instruction/REPORT.md)

实验 350 已把基于同一账户旧值的扣减写回接入默认 Scanner。Backd 第 168 行改判为扣减，第 169 行已关联来源和数量，外部调用后的余额版本和代理授权仍未覆盖收方决定。第 230 行的当前版本可证。Backd 63 → 63，BancorNetwork 7 → 7，#55 同根因保留。[专项回归](experiments/350-snapshot-debit-writeback/REPORT.md)

实验 349 实测了从账本写入触发算术语义判断的成本。三个真实声明文件的 23 个写入中，8 处调用归并成 4 个静态可解的辅助函数，主流程模型请求 0 次。Backd 的 3 处减法仅 L230 能证明写回使用当前旧值；定点重编把增记改判为扣减，63 条报警总数不变。L168、L173 均缺跨外部调用的旧值有效性证据。下一步可以用读写间隔和实际操作人的授权范围作为两项独立条件验证。[实验 349](experiments/349-account-write-decider/REPORT.md)

实验 348 已按项目与决定类型复核 278 条 dev11 剩余报警，188 条明确 FP、18 条已有同根因 GT、72 条证据不足。优先检验持有人或其代理的指令如何覆盖同次转记。41 条相关 FP 中，22 条有账户额度证据，涉及 19 个项目标签。先比较 Spartan 已有条件性额度依据与 Backd 收方增记没有依据的两种情况，以 BancorNetwork #55 的外层指令作为保警对照。沿用固定图规则，在未参与调规则的项目上验收。[实验 348](experiments/348-stratified-authorization-review/REPORT.md) · [四个源码与原图对照](experiments/348-stratified-authorization-review/EVIDENCE.md) · [授权图研发约定](Scanner/AUTHORIZATION-GRAPH.md#从误报中选择可复用的语义)

Maia 以外 98 份配置的 dev11 输出已补齐，共有 2502 条报警。在 435 条直接指向 caller 的付款和增记报警中，源码确认 19 条同量额度兑付 FP，另有 47 条需解释份额、奖励或凭证的 FP。确认的 66 条中有 61 条是 E2 付款目的地。[实验 347](experiments/347-cross-project-quota-review/REPORT.md)

Scanner 1.0.0.dev11 已从额度的使用方式识别本人领取。Maia 208 条报警降至 156 条，准确消掉实验 345 标出的 52 条 FP，#99 的 LP 发行报警保留。38 份配置上的原有 47 个同根因 GT 全部保留。后续复核 Maia 时，余下 127 条明确 FP 可直接沿用实验 345 的逐条裁决。[实验 346 与快速验证入口](experiments/346-account-quota-settlement/REPORT.md)

Maia DAO 2023-05 的 208 条 dev10 报警已逐项复核。179 条有明确误报证据，6 条消警需要实例绑定，22 条证据不足，1 条与 #99 同根因。优先回归 bHermes 和 vMaia 的本人领取，涉及 26 条已领计数与 26 条付款；按稳定编号检查相邻的不同授权决定。[实验 345](experiments/345-maia-dev10-fp-review/REPORT.md) · [逐条裁决](experiments/345-maia-dev10-fp-review/decisions.json)

后续 FP 处理使用实验 344 的 Scanner 1.0.0.dev10 全量基线。91 个场景的 100 份配置均已结束，2742 条报警，47/123 个同根因 GT；开发集 46/57，开发集外 1/66。原有 45 个全部保留，新增 #7、#110。Decider 回执全部齐备。按稳定报警编号抽取专项面板可直接回查入口、源码位置和决定。[报告](experiments/344-dev10-full-retest/REPORT.md) · [100 份配置排名](experiments/344-dev10-full-retest/RANKING.md) · [逐条报警](experiments/344-dev10-full-retest/alerts.jsonl.gz)

Scanner 1.0.0.dev10 按实际兑付和时间门槛识别账户字段。实验 343 的面板共命中 11 个 GT，保留原有 9 个，新增 #7、#110。角色登记查询尚有一个修复对照 FP。[实验 343](experiments/343-account-field-use/REPORT.md)

Scanner 1.0.0.dev9 在转账专项的 25 份配置上将报警从 1343 降到 1294。179 条目标增记消掉 32 条，其他操作消掉 17 条，新增 0 条。面板内 20 个同根因 GT 全部保留。剩余 147 条中，Safemoon 和 ROIToken 的 67 条集中在 19 个源码位置，可用于验证多账本的条件绑定。最近一次全库实测为实验 340 的 2847 条、45/123。[实验 342 与快速回归入口](experiments/342-transfer-credit-authority/REPORT.md)

Scanner 1.0.0.dev8 在选定的 8 份配置上把报警从 449 降到 383。减少的 66 条对应 33 个已授权 NFT 转记入口的扣账与收款人决定，面板 6 个同根因 GT 全部保留。最近一次全库实测仍是实验 340 的 2847 条、45/123。下一批可从 785 条没有任何依据的账本增记里，优先检查集中在两个转账接口的 179 条。[实验 341 与小面板](experiments/341-scoped-transfer-authority/REPORT.md)

Scanner 1.0.0.dev7 用已入金、已扣减的账户权益解释本次兑付。253 条合约向 caller 付款的报警中消掉 1 条 Lybra FP，总报警 2848 → 2847，45/123 个同根因 GT 保留。开发时可先重放两个真实宿主的 9 个决定，再跑源码正反对照。下一步可从 20 条仅受同宿主其他入口未建模操作影响的报警中检验能否缩小存储影响范围。[实验 340 与快速回归入口](experiments/340-claim-funded-payout/REPORT.md)

Scanner 1.0.0.dev6 在相同 100 份源码配置上将报告行从 3231 降至 2848，净少 383 条，原有 45 个同根因 GT 保留，开发集为 45/57，全量为 45/123。剩余的 1154 条账本增记和 777 条转账目的地决定可作为后续误报复核重点。[实验 339](experiments/339-ledger-authority/REPORT.md)

[实验 338](experiments/338-full-decider-replay/REPORT.md) 已补齐 656 个缺失的权益增记语义回执并重跑全部 100 份配置。按同一根因条件仍为 **45/123**，原有 45 项全部保留，57 项开发集之外新增 0 项。627 项新增图决定中 559 项有可行风险；逐项核对了涉及此前未命中 GT 的新增决定。

[实验 337](experiments/337-full-cohort-graph/REPORT.md) 将当前授权图扩到论文完整清单。91 个审计场景、100 份编译配置按源码同根因计 **45/123**。原开发集为 45/57，其余 66 项新增 0 个命中。结果使用冻结回执离线求解，656 个独立语义请求缺回执。

[实验 336](experiments/336-authority-source-and-use/REPORT.md) 在 registry_version 412 修订 2 的 57 个开发根因上，按源码检出同一根因计 **45/57**。复核使用已有 68 份扫描结果。原有 42 项保留，新增 SafeMoon #43、Gro #86、BendDAO #6。#6 的部署路由另记。剩余 12 项中，优先用 Vader 已有的跨调用见证与 #7、#123 对照，再验证 #83 的贷款通知授权。[逐项缺口](experiments/336-authority-source-and-use/REPORT.md#剩余-12-个根因)

[实验 335](experiments/335-unified-extraction/REPORT.md) 已把实验 330–333 的语义抽取接入同一默认 Scanner。registry_version 412 修订 2 的 57 项开发根因上，同版实测纯源码严格覆盖 **42/57**，原有 37 项和新增 5 项均通过。68 次默认扫描及对照使用同一指纹。尚有 15 项缺纯源码严格命中。

[实验 333](experiments/333-reserve-asset-identity/REPORT.md) 从同一储备的互补入账与正常兑付恢复资产身份，为 Vader 的兑付资产选择新增纯源码同根因见证。两个正常提款入口受覆盖，原案的人工加固对照均通过。综合纯源码 42/57，默认 37/57，另外三项分层证据，尚余 12 项。构造的登记表授权第三种结算资产仍报风险。

[实验 332](experiments/332-collection-path-semantics/REPORT.md) 新增 #35 的纯源码同根因见证。独立前端证明集合校验可以在没有成员参与时接受，并将结果连接到原增记决定。改名对照另发现 3 个合法增记丢失鉴权依据，显式不可变身份比较全部恢复。默认纯源码 37/57，合并实验纯源码 41/57，另有三项分层证据，尚余 13 项。

[实验 331](experiments/331-scalar-claim-transfer/REPORT.md) 从提款行为恢复标量余额的支配角色，Maple #105 新增纯源码实验见证。实际修复版的 makePayment 和 closeLoan 仍各有一笔 FP。余额观测与应付额的前后同值关系是区别两个版本的瓶颈。默认纯源码严格 37/57，合并实验见证后纯源码 40/57，跨证据层尚余 14 项。

[实验 330](experiments/330-custody-asset-choice/REPORT.md) 以同一条图规则识别了合约出资时的资产选择权。新增 #12、#52 两个纯源码实验见证，6 个真实合法入口有 1 个公开归集误报。默认纯源码严格 37/57，合并实验前端后纯源码 39/57，各类证据合计尚有 15 项缺同根因见证，其中 8 项缺跨合约关系。

[实验 329](experiments/329-cross-frame-account-decision/REPORT.md) 修复默认 Scanner 对不同内部调用布尔返回的混淆。68 次回归的 3,906 项既有决定保留原判。跨帧实验在正常测试实例配置下首次将 Vader 的外层请求、下游份额扣减与同一成员的抵押记账连到一条可行路径；本人借款受覆盖。默认纯源码严格 37/57，含历史实例 38/57。普通测试条件见证 1 项、类型命中 1 项另列，纳入实验见证后尚余 17 项。向默认扫描移植时需保留实例生效阶段及调用点绑定证据。

[实验 328](experiments/328-instance-evidence-ablation/REPORT.md) 核对 9 个跨合约漏项。3 个有标准实例配置的项目完成 6 次配对扫描，6 条事实均可读回，288 个入口的 263 项决定逐项相同。独立的抽取实验按调用帧区分了 Vader 本人借款与为参数指定成员借款。后续需要把实际生效路径、下游扣减和上游授权依据连到同一项决定。57 项的计分沿用实验 327。

[实验 327](experiments/327-redeemable-account-use/REPORT.md) 已将基于实际兑现用途的账户扣减接入 E1。#34 在正常付款路径中有确定的同账户读、消费与付款证据，默认图规则在直接清零处新增严格命中。纯源码严格 37/57，加入部署证据 38/57，另有 1 项仅类型命中。18 项仍缺同根因见证。

当前目标是覆盖 registry_version 412 修订 2 中已判直接可表达的 57 个根因。[实验 325](experiments/325-direct-root-baseline/REPORT.md) 的基线为纯源码严格 36/57，含实例证据 37/57，另有 Maia 类型编译命中。19 项没有同根因见证。迭代按[授权图研发约定](Scanner/AUTHORIZATION-GRAPH.md)进行。[实验 326](experiments/326-account-clear-probe/REPORT.md) 表明，#34 的局部清零结构也能出现在合法公开计数器中，后续需要独立的权益语义证据。

[实验 324](experiments/324-scanner-authorization-graph/REPORT.md) 已将五族 D/B 图规则接入 Scanner 默认项目扫描。55 次源码运行恢复五个开发根因，七个已知合法决定均受覆盖。35/35 个严格 TP 保留，36 笔合法扣账的逐笔判定与旧版相同。BabySwap 的跨实例判断需要历史部署证据。[冻结图与逐笔结果](experiments/324-scanner-authorization-graph/results.json)

[实验 323](experiments/323-decision-coverage-graph/REPORT.md) 验证了 v1 的决定与依据接口。对五族各一个已知根因，判定器仅看匿名图，逐项命中全部五处原缺陷；七个应受覆盖的真实决定均通过。输入沿用已核实的路径、实例与政策，构图仍有人工映射。

[实验 322](experiments/322-e3-auto-payee-regression/REPORT.md) 已将自动收款绑定接到 v1 角色图 E3。四个入口中 Vader 与 Behodler 的两处增记自动消警，保留 35/35 个 TP；外部手续费不能放行本金。当前两种结构未恢复 Lybra 和 Router 原先手工消警的分支。[按项目运行 E3](experiments/322-e3-auto-payee-regression/e3_project.py)

[实验 321](experiments/321-source-payee-extraction/REPORT.md) 在两个开发项目的 253 个生产函数定义中，从编译后的源码结构恢复了 Vader 与 Behodler 的收款关系。Vader 的增记受付款成功返回约束，Behodler 能恢复付款意图和池角色的复用。

[实验 320](experiments/320-credit-bound-payee-regression/REPORT.md) 用源码核实的收款关系专项复测 4 个入口。按 318 的转账边口径完全消除 2 处报警，只有 Vader.upgrade 清空全部 E3 报警；收紧付款成功证据后消除 1 处。外部手续费单独存在时本金仍报，35 个既有回归根因全部保留。

[实验 319](experiments/319-credit-external-payee-survey/REPORT.md) 调研分离的收款与记账角色。10 个直接 E3 根因中只有 #31 明确有同笔分离的正常流程，但项目源码至少有 6 个协议、8 种业务采用该形态。额外收取手续费的质押入口是通用放行规则的负对照。

[实验 318](experiments/318-role-only-credit-funding/REPORT.md) 仅用付款方、收款方与同路径资产转入作 E3 出资依据。在实验 317 的面板中保留 #13、#31，GYM 两笔正常入金误报消失；Vader 的一个分支仍缺少转入边。

[实验 317](experiments/317-credit-decider-panel/REPORT.md) 用 13 笔生产写入比较权益增记 Decider 与纯静态规则。原前端加模型恢复 #13；独立补齐数组追加后，纯静态也命中 #13、#31。相同候选上加入模型增加一笔已实际出资的本金写入误报。旧授权公式没有把该笔付款的资产绑定到权益。在这组开发样本上，一条完整写入即可完成语义二分类。

[实验 315](experiments/315-role-graph-regression/REPORT.md) 把 v1 角色图的日常回归缩到本机中位 0.85 秒。36 笔源码确认合法的生产扣减中，实验 314 消除 3 个误报，19 笔获真阴性判定、10 笔误报、7 笔尚无目标义务。8 笔专门触发规则的合法对照揭示两个新增误报，涉及持有人为具体资产授予的受托身份和按量额度。全部 5,515 个入口用缓存重新求解并与从源码运行逐项对齐约需 9 秒。[日常回归入口](experiments/315-role-graph-regression/bench.py) · [合法样本逐笔证据](experiments/315-role-graph-regression/NEGATIVES.md)

[实验 314](experiments/314-role-graph-local-account-index/REPORT.md) 的 v1 角色图原型从同一帧内的一对账本加减识别账户键。Vader #133 的 `lockUnits` 正确识别扣方 `member`，反向 `unlockUnits` 扣 caller 自有份额，判为无风险。重编译并求解 registry_version 412 修订 2 的全部 91 个场景后，严格同根因命中从 32/123 升至 33/123，先前判断可直接表达的 57 项从 32 项升至 33 项，原有严格命中全部保留。[冻结结果](experiments/314-role-graph-local-account-index/results.json)

[实验 313](experiments/313-role-graph-project-solve/REPORT.md) 已从全部 91 个登记场景的源码自动选择入口，完成 100 份原版编译配置和 7,276 次 Z3 检查。registry_version 412 修订 2 的 123 个独立根因中，32 个具有执行宿主字节码和同根因求解证据。此前判断可直接表达的 57 项严格命中 32 项，含原配置仅通过类型编译的 Maia #101 则为 33 项。此前仅复核过表达能力的 45 项中实测命中 23 项。七个合法操作对照中有两个误报。逐项缺口及回执见[计分矩阵](experiments/313-role-graph-project-solve/MATRIX.md)。

[实验 312](experiments/312-role-graph-coverage/REPORT.md) 已按 registry_version 412 修订 2 的全部 123 个独立 GT 复核四类角色图。五种受保护决定能直接表达 57 个根因，25 个只覆盖相关路径，41 个超出范围。除去实验 311 使用的 5 个根因，直接可表达的还有 52 个。在七个其他审计场景选定源码路径和政策后，7 条 GT 路径判有风险，7 条合法对照判无风险。未直接覆盖的 66 项中，31 项涉及角色或配置写权限，18 项涉及状态历史或生命周期。完整项目的自动发现效果另见上述实验 313。[逐根因表](experiments/312-role-graph-coverage/MATRIX.md)

Scanner v1 的角色图模块只输出“有风险”或“无风险”。在已分析的源码路径中，只要 caller 或其输入能决定受保护的动作、对象或去向，而该路径上的鉴权、签名或本笔出资未能覆盖这项选择，函数就报有风险。其余函数在本模块覆盖的模式下报无风险。后续模块核实项目是否允许公开代办、运行时绑定的实际合约以及既有资金归属。按此口径，实验 311 的 BabySwap 路由和 PoolTogether 使用闲置资产的存款路径均报有风险。[原始对照](experiments/311-production-role-graphs/results.json)

Scanner v1 的四类角色图已在 C1、C2、E1、E2、E3 的五个已知项目上做源码对照。给定政策与路径，五个历史构建的 12 组得到 6 个绑定缺口、4 个已绑定和 2 个待核。另一个版本的代交转账证明了收款人可以来自输入，只要付款人的签名覆盖实际入账地址。实验 313 已验证从项目范围自动选取入口与恢复授权义务的回顾性覆盖，独立留出项目评测另待开展。[生产源码对照](experiments/311-production-role-graphs/REPORT.md) · [有限子语言的穷举与反例](experiments/310-finite-role-graphs/REPORT.md)

Scanner 0.3.10 的 B3 在 SMT 前增加按创建路径核验的原子初始化证明。同一批 91 个审计场景排除了 NFTX 子金库和 XToken 的两组误报，独立 FP 从 11 降至 9，保留 5/5 个目标和全部 4 个 Other_TP。Rubicon BathToken 的迁移登记路径仍缺实例创建绑定。[实验 309](experiments/309-b3-atomic-initialization/REPORT.md) · [实验 308](experiments/308-b3-initialization-filter/REPORT.md) · [运行入口](Scanner/README.md) · [移植验收](Scanner/MIGRATION.md)

新实验使用 registry_version 412 修订 3，按 Scanner 1.0.0 目标纳入 93 案、112 条 finding、108 个独立根因。[当前入口](datasets/cohorts/current.json)

实验 305、306 使用 registry 412 修订 2。移出 30 个首次初始化抢跑根因及 EtherCartel #60 后，该版纳入 104 案、127 条 finding、123 个独立根因。Behodler 的配置期关闭权仍在该版 GT 清单。移出 B1 后，论文选版命中 88/123，完整项目扫描的冻结裁决按修订 2 投影为 77/123。[实验 306](experiments/306-scanner-retire-b1/REPORT.md) · [冻结清单](datasets/cohorts/overgrant-r412-v2.json) · [实验 305](experiments/305-initialization-scope-review/REPORT.md)

[实验 303](experiments/303-scanner-037-full-rescan/REPORT.md) 已完成 Scanner 0.3.7 的 169 个项目审计场景复测。正式库命中 113/154，独立 FP 136 个，Recall 73.38%、已裁 Precision 45.38%，另有 24 个主张待核。0.3.2 全盘命中的 92 项全部保留。新窗待复核区命中 7/147。详见[逐根因对照](experiments/303-scanner-037-full-rescan/ROOTS.md)和[各 Detector 的成绩](experiments/303-scanner-037-full-rescan/DETECTORS.md)。

B1 的 56 个正式库 FP 已逐项追溯。50 个实现首次随审计扩围纳入，0.3.2 全项目扫描已经报过这 50 个。开发阶段审过的 6 个入口中，5 个已有正向报警，NFTX 子金库则在独立版丢失工厂的同次初始化证据后改判。[实验 304](experiments/304-b1-fp-attribution/REPORT.md) · [56 项对照](experiments/304-b1-fp-attribution/MATRIX.md)

registry 412 将 Carrot #36 以“评测所需材料不足”归档。实验 301 的清单纳入 108 案、174 条 finding、154 个独立根因，Scanner 论文选版命中 125 项。[排除记录](datasets/excluded_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/index.html) · [实验 301](experiments/301-overgrant-evaluation-r412/REPORT.md)

实验 302 的清单纳入原 30 项漏报中的 27 项，定向复测已恢复 22 项。Scanner 0.3.7 对补齐下游实现的两个入口各终审一次。Vader V1 的 A1 确认了指定成员既有 LP 份额的抵押，Yield #173 的 C1 仍未决。回执考察了 Pool 的 owner 和 Router 自持资产，未判断持有人授予 Router 的额度。剩余的 #31、#57、#124、#173 均有终审记录，#115 仍缺目标候选。[实验 302](experiments/302-downstream-context-retest/REPORT.md) · [实验 300 的证据对照](experiments/300-scanner-downstream-context/REPORT.md)

registry 411 补录了 Carrot #36 在 BSC 区块 22,055,611 的 [Pool 运行字节码及创建回执](datasets/excluded_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/assets/evidence/pool-runtime-block-22055611-r1.json)。后续 Pool 的 8,534 字节可执行部分与它完全一致，两份部署的 Solidity 仍未取得。C1 离线复查在 `transReward` 返回 `missing_target_code`。[源码检索与部署对照](misc/dataset-workbench/source-supplement-runs/20261203-carrot-pool/assessment.json)

[实验 299](experiments/299-recovered-candidate-review/REPORT.md)完成实验 295 所余五个根因的定向终审。NOVO #29、Apollo Vault、DODO FeeRateModel 和 WalletLibrary #169 均命中，DODO 由 B2 检出。额外复测的 Vader H-19 在 C2 终审未决。本轮冻结范围中累计恢复 21/28 项。

[实验 297](experiments/297-pooltogether-direct-instance/REPORT.md)核实 PoolTogether #115 的同链部署。registry 408 登记了拍卖合约指向 Direct relayer 的不可变字段。Scanner 0.3.6 能读回这条关系，A2 在地址关系筛选阶段仍未使用它。八月完整范围中，有无这条绑定均未生成目标候选。

[实验 295](experiments/295-project-input-recovery/REPORT.md)用 Scanner 0.3.6 复测上轮差距中的八个输入问题。NOVO、Apollo、DODO、WalletLibrary、Vader 在原范围或已核验的部署中恢复静态候选。PoolTogether #115 在完整原审范围停在 A2 的地址关系筛选，#116 在七月生产范围有候选，八月是依赖。LAND #91 因根因所在 Minter 缺原始 Solidity，已于 registry 407 排除。三份真实槽值快照已登记在 registry 406。论文 Recall 仍引用已有终审。

[实验 294](experiments/294-target-candidate-review/REPORT.md)完成 23 个候选 GT 的定向终审，17 个命中原根因。修复后新出现候选的 17 项中恢复 15 项，已有候选的 6 项中恢复 2 项。#168 由 E3 命中。六项仍未命中的逐项原因及原回执见[根因表](experiments/294-target-candidate-review/ROOTS.md)。

[实验 293](experiments/293-foundry-project-inputs/REPORT.md)补齐 PoolTogether 七月原审四个 Foundry 子项目锁定的导入。14 份生产文件、56 份依赖全部取得类型信息。E3 在 Vault 第 394 行恢复 #168 的静态候选，项目级静态对照合计 23/30。重审时从[当前项目输入索引](datasets/scanner_inputs/r405/projects/index.json)选择 `formal-c4-pooltogether-july`。

[实验 292](experiments/292-preaudit-miss-triage/REPORT.md)在原审生产范围内仅补编译依赖，恢复了 Connext #8、Vader V1 的 LP 抵押、Vader V2 #166 的静态候选。此前 30 个开发命中中，跨轮有 22 个曾在项目范围生成对应入口，含三个兼容依赖对照。重审前可优先处理 #115 的导入消歧、#173 的项目映射与直接调用取证，以及 #131 的证据引用编号。

[实验 291](experiments/291-project-audit-scope/REPORT.md)把 registry 405 的 101 个历史部署构建按 81 个项目、84 个审计场景整理。Scanner 0.3.5 在同一份生产清单中分析 GYM 的 Bank 与 Pool 后，A2 在 Pool 第 286 行恢复 #13 的静态候选。按项目继续静态复测从报告的 `projects.py scan` 进入。

[实验 290](experiments/290-a2-scope-state/REPORT.md)固定 GYM 的源码和版本，单独比较 Pool 的审计角色与实例指向。0.3.4 只在两端都属生产目标时生成 #13 的候选，依据始终为接口兼容性。实例指向参与调用边解析的设计可用此结果检验候选去重。

[实验 289](experiments/289-target-static-recovery/REPORT.md)在 28 个审计构建上复测了开发命中、284 未确认的 30 个目标 GT。Scanner 0.3.4 将有对应静态候选的 GT 从 6 个恢复到 18 个，其中 3 个由 GFA 的生产构造关系恢复。单独开关实例状态的 5 组对照均未增加候选。本轮只测到静态阶段。

[实验 288](experiments/288-scanner-instance-state/REPORT.md)验收了 Scanner 0.3.4 的部分实例状态接口。GYM 的历史字段保持未知；登记显式本地假设后，同一字段可定位到独立源码中的 Pool。普通扫描可通过 `--instance-state` 交付当前阶段的读取结果。

[实验 287](experiments/287-scanner-auxiliary-evidence/REPORT.md)核对了历史检测实际收到的项目辅助信息。八个项目有记录，六个含实例指向。GYM 的 Bank 代理实现区间已确定，事发时的 `singlePoolAddress` 待证。报告区分了部署场景、历史槽值和执行观察，供设计统一实例输入时使用。

[实验 285](experiments/285-target-gt-alignment/REPORT.md)对齐了[全部 120 个家族目标](experiments/285-target-gt-alignment/TARGETS.md)。开发选版已命中、本轮未复现的 30 项中，9 项涉及生产范围或构建拆分，7 项缺所需编译结果，8 项未生成对应静态候选，5 项进入终审但未获有效确认，1 项涉及根因归属差异。未发现原命中路径被 Decider 直接筛掉的实例。

[实验 284](experiments/284-scanner-audit-scope/REPORT.md)使用 Scanner 0.3.2 按原审文件或历史生产部署重扫 registry 405。265 案对应 191 个构建，共 847 条确认报警完成根因核对。论文主集为 92/157（58.60%），正式库整体为 98/174，窗内待复核为 7/147。论文主集两轮均命中 80 项，新增 12 项，上轮命中的 21 项本轮未能确认。#48 的生产继承入口经 B2 终审确认。[逐根因对照](experiments/284-scanner-audit-scope/ROOTS.md) · [范围清单](experiments/284-scanner-audit-scope/scope-lock.json) · [回执与报告核验](experiments/284-scanner-audit-scope/verification.json)

Scanner 0.3.2 增加[按审计文件范围运行](Scanner/README.md#选择源码与编译器)。实验 283 的 267 个包采用登记组件范围。此前用同一源码和 solc 0.4.18 对 #48 做离线回归，B2 在只列生产文件和沿用原 `MorphToken` 组件配置时都定位到继承的 `Owned.owned()` 第 16 行。实验 284 使用已验证部署源码，该处对应第 12 行。

[实验 283](experiments/283-scanner-r405-evaluation/REPORT.md)已使用 Scanner 0.3.1 重测 registry 405。579 条确认报警均已核对登记根因，正式库实测 106/174，论文主集 101/157，窗内候选 5/147。论文主集有 5 个完整未命中、51 个仍待判断；窗内对应为 6 个和 136 个。[逐根因复核表](experiments/283-scanner-r405-evaluation/ROOTS.md)

Scanner 0.3.1 将 A2 的证据检查前移到 Decider 之前。旧输入的 40 个截断包逐项标记待补证；在 registry 252 的 91 个完整包上，实际分流仍为 57 个暂缓、34 个送终审。#144 的上游记账和补偿操作已经交付给 Decider，当前仍在分流阶段漏报。[旧包明细与正常流程回测](Scanner/validation/receiver-preflight.md)

registry 405 的 Scanner 输入复核已完成。23 个正式案例需要补接已有的编译上下文；另有跨合约操作缺下游原始实现，例如 Carrot 的 Pool 和 LAND NFT 的 Minter。待复核区 147 个案例中有 146 个缺本案导入。[逐项目补源清单](experiments/281-scanner-source-readiness/PROJECTS.md) · [复核口径与案例](experiments/281-scanner-source-readiness/REPORT.md)

[实验 282](experiments/282-scanner-source-intake/REPORT.md)已补齐上述 23 案的编译输入，以及 BabySwap、P404Token 的下游实现。待复核区的 23 个链上事件和 113 个 Code4rena 案例已通过 Scanner 编译与生产范围验收。另有 3 个可用的局部输入。待办是核实 Blackhole、Karak、IQ AI 的历史依赖版本，恢复 Ekubo 精确编译器。[逐案状态](experiments/282-scanner-source-intake/CASES.md) · [导出 Scanner 输入](datasets/scanner_inputs/README.md)

registry 405 将实验 280 的窗内新增 147 个根因以及旧窗 Union Finance M-03 移入[待人工复核区](datasets/pending_review/README.md)。下段计数来自扩充实验的冻结版本。

[实验 280 · 公开越权数据集扩充](experiments/280-public-overgrant-expansion/REPORT.md)已裁决 1,241 条来源，完成 342 条排除项复核，窗内候选清零。registry 403 共确认 148 个窗内独立根因（147 新增、1 已在原库），与 registry 257 基线合并为 304 个。新增根因中 59 个有直接家族映射，88 个尚无直接映射，Detector 尚未运行。Union Finance M-03 于 registry 404 作为旧窗独立根因补录，映射 A3，尚未运行。[发布清单](experiments/280-public-overgrant-expansion/release.json) · [实验冻结合并清单](experiments/280-public-overgrant-expansion/expansion-cohort.json) · [边界案例](experiments/280-public-overgrant-expansion/BOUNDARIES.md)

registry 409 的 155 项越权清单移除了 PoolTogether 重复登记 #116，保留官方 #117。该版复用开发阶段裁决，Scanner 命中 126 项，另有 29 项未命中，已裁独立 FP 为 29。ACTaint、TRACE GPT-4o、TRACE Luna 兼容组分别命中 80、16、30 项。E1 的 7 个目标均已命中，含 Bean V-1。[该版清单](datasets/cohorts/overgrant-r409.json) · [该版工具成绩](experiments/298-overgrant-evaluation-r409/results.json)

论文聚焦操作级越权。Registry 257 恢复了 AzukiDAO / Bean V-1，该版共 157 个独立根因。[Bean 单案补测](experiments/277-bean-tool-comparison/REPORT.md) 已完成。Scanner 和 ACTaint 报对根因，TRACE 三种配置均未命中根因，其中 Luna 兼容组定位到入口。Bean 已归入 E1「未授权直接扣款」，当前目标命中 7/7，归类复用单案回执。[E1 目标集重评](experiments/278-e1-bean-target-set/REPORT.md) 原 registry 256 的范围复核保留 156 个根因，移出的 17 项中有 6 项材料不足、11 项超出范围。恢复 Bean 后，历史排除集剩下的 52 案中，两类分别占 22 案和 30 案。[准入记录](misc/dataset-workbench/case-imports/20261201-bean-readmission/applied.json) · [原范围复核与筛选依据](experiments/276-overgrant-cohort-audit/REPORT.md)

[实验 275 · 148 个纯过授根因的工具表现与问题分布](experiments/275-overgrant-distribution/REPORT.md) 将 29 个业务首设、2 个共享实现未锁定、7 个其他顺序依赖和 110 个普通业务状态中的越权分开。Scanner 的 Precision 与 Recall 均为 80.41%，去掉业务首设后 Recall 为 90/119（75.63%）。29 个业务首设中有 26 个在首次收录后补入。

[实验 274 · 164 个确认根因上的工具对比](experiments/274-authorization-scope-rescore/REPORT.md) 复用 registry 256 的冻结报警。Scanner 的 Precision 为 129/158（81.65%），Recall 为 129/164（78.66%）。ACTaint、TRACE GPT-4o、TRACE Luna 兼容组分别命中 81、16、30 个。Scanner 在 8 个单纯误拒根因中命中 2 个。

[实验 273 · 论文目标定义的全量复核](experiments/273-authorization-definition-review/REPORT.md) 已完成。registry 256 的 173 个独立根因中，164 个符合操作级授权不一致，6 个条件成立，3 个属于其他根因。53 个排除案例另行逐案裁决，Stader M-01、Bean、LaunchZone 在问题定义上成立。分歧保留在研究表中，Scanner 的冻结检出数仍为 134/173。

[实验 272 · 两项 E2 发现准入](experiments/272-e2-gt-rescore/REPORT.md) 后，registry 256 有 193 条案例级 finding、173 个独立根因。Scanner 命中 134 个，整体 Precision 为 134/163，E2 为 10/13。ACTaint、TRACE GPT-4o、TRACE Luna 裸 JSON 分别命中 83、16、30 个。[整体对比](https://scanner-detector-progress.chritch.chatgpt.site/coverage) · [系统详情](https://scanner-detector-progress.chritch.chatgpt.site/coverage?table=system)

[实验 271 · 待裁报警复核](experiments/271-pending-precision/REPORT.md) 的 6 个独立问题已全部结案。按[用户最终裁决](experiments/271-pending-precision/alp-claim-decision.json)，ALP 奖励兑换计 FP。Scanner 整体 Precision 为 132/161，C1 为 4/7。TRACE 两组为 16/64 和 30/65，ACTaint 为 83/164。GT 使用 registry 254。[六项裁决](https://scanner-detector-progress.chritch.chatgpt.site/coverage?view=precision-review)

[实验 270 · 工具对比 Precision](experiments/270-comparison-precision/REPORT.md) 已按 registry 254 的 171 个 GT 根因复核四组报警。Scanner 跨 Detector 只有 NFTX 一项重复，合并后独立 FP 为 26，已裁决 Precision 为 132/158，另有 5 项待裁。[整体对比与误报明细](https://scanner-detector-progress.chritch.chatgpt.site/coverage?table=overall)

[实验 269 · TRACE 裸 JSON 兼容对照](experiments/269-trace-luna-json/REPORT.md) 已完成。复用同一批 Luna 识别回执后，3,699 个候选产生 101 条案例报警，全部复核，命中 30/171 个根因。与 GPT-4o 共同命中 13 个，兼容组独有 17 个，GPT-4o 独有 3 个。原始 Luna 仍单列为 0/171。三组合计估算 35.17 美元。

[实验 268 · TRACE 全库比较](experiments/268-trace-repo-corpus/REPORT.md) 已完成 GPT-4o 原始组合。75 条案例报警复核后命中 16/171 个根因，37 案存在运行缺口，估算 30.92 美元。Luna 同案对照的 163 份原始 JSON 均未通过作者围栏检查，进入静态阶段 0 个。两组合计估算 31.48 美元。

[实验 266 · TRACE 仓库模式](experiments/266-trace-benchmark/REPORT.md) 已完成两案试跑。30 次 GPT-4o 调用，23 个候选均为 Secure。DDQ 在候选识别阶段遗漏，Lybra 的 16 个候选因带修饰器直接通过静态判定。全库比较需先确定大文件输入预算和仅依赖段的目标范围。

[实验 264 · ACTaint 对照](experiments/264-actaint-gt-rescore/REPORT.md) 已按 registry 254 完成 191 条 GT 重标。私有站点的整体对比按 171 个根因展示 Scanner 132、ACTaint 83、TRACE 原始 GPT-4o 16、兼容裸 JSON 的 Luna 30。系统效果详情单列 Scanner 的 5 组、12 个 Detector。[整体对比](https://scanner-detector-progress.chritch.chatgpt.site/coverage) · [系统效果详情](https://scanner-detector-progress.chritch.chatgpt.site/coverage?table=system) · [部署回执](experiments/269-trace-luna-json/scanner-publication.json)

[实验 256 · 跨合约终审配对回测](experiments/256-receiver-paired-corpus/REPORT.md) 已完成。91 个候选正常分流，34 个进入终审。249 保留旧版全部 10 个目标 TP，新增 #109，#80 和 #144 仍为 FN。两版各出现 8 个 FP，其中新版独有 3 个。新版有 2 份输出截断。

[实验 253](experiments/253-receiver-normal-replay/REPORT.md) 复测 #80、#144。沿用 249 正常流程，Decent 在终审对收费义务与发送可行性保留疑问，Vader 在 Decider 暂缓，命中 0/2。

[E2 未授权代扣指令 V2](experiments/251-order-corpus/v2/RELEASE.md) 已定版并发布到原 Scanner 私有站点。生产候选 24 → 27，三个 Anyswap 入口合并命中 AC-PERMIT-ORDER-01。已裁决 Precision 8/10，预设 Recall 8/8，另有 3 条历史报警待裁。registry 247 的联合覆盖为 131/171，剩余 40 项。[部署回执](experiments/251-order-corpus/v2/scanner-publication.json)

[实验 250 · E2 内联编码的代扣](experiments/250-inline-encoded-order/REPORT.md) 在 Anyswap 登记入口恢复 1 个候选。原 E2 提示单次终审确认了付款许可与业务指令的授权缺口，命中 AC-PERMIT-ORDER-01。全库增量与误报待测。

[实验 249 · 跨合约子步骤与后续合法操作](experiments/249-receiver-followup-availability/REPORT.md) 在实验 243 相同的源码包与正常分流下命中 #109。终审确认漏登记可使管理和自动化设置失败。原报告点名的杠杆、清空路径及全库误报尚未测量。

[实验 248 · E3 全库差分](experiments/248-economic-credit-corpus/REPORT.md) 在 registry 247 的相同单元上完整回放两版，候选 510 → 513。19 个旧候选首次成功组包。20 份差分终审全部有效，新增 0 个 GT、2 个独立 FP。已审根因 Precision 81.8%，目标 Recall 9/9，[E3 V2](experiments/248-economic-credit-corpus/v2/RELEASE.md) 已定版并发布到原私有 Scanner，registry 247 联合覆盖 130/171，剩余 41 个。[部署回执](experiments/248-economic-credit-corpus/v2/scanner-publication.json)

[实验 247 · E3 三个新增覆盖目标](experiments/247-economic-credit-targets/REPORT.md) 已依次验收 #35 BGeoToken、#168 PoolTogether、#11 TSURUWrapper。三份有效回执均与登记根因相符。registry 247 的 Scanner 合并投影 130/171，正式选版仍为 127/171。新版全库误报与稳定性尚待评估。

[实验 245 · 经济操作授权余集](experiments/245-uncovered-economic-authorization/REPORT.md) 已复核发布 Scanner 的 44 个未覆盖 GT。4 项直接对应现行义务，优先复测 #35 BGeoToken；另有 #85、#110、#123 及有条件的 #105 可研究第三方处分既有仓位。尚未进行新的 Taint 评测。

[实验 243](experiments/243-receiver-registry-role-evidence/REPORT.md) 已将登记的下游使用及动态接收者名单证据纳入跨合约任务包。MIMO 进终审但未确认业务可用性缺陷，Gondi 进 Decider 后被暂缓。registry 252 下原始候选 383 个，静态筛选后 88 → 91，新增均为 Gondi Pool 入口。

[实验 242](experiments/242-receiver-interface-copies/REPORT.md) 修复跨合约重复接口声明的解析。MIMO 与 Gondi 均恢复目标边；仅 MIMO 进入正常终审，两案均无确认命中。registry 252 的全库原始候选从 374 增至 383 个，进入 Decider 的从 87 增至 88 个。

[权限参照函数对 V2 已发布](experiments/240-pair-corpus-evaluation/v2/RELEASE.md)。实验 240 合并 V1 和持有人策略分支，新增 Ethena 与 LensHandles 两个开发根因。Scanner 按既有 registry 247 覆盖矩阵加入实验 240 确认的六个根因，联合覆盖 127/171，剩余 44 个。[私有站点部署回执](experiments/240-pair-corpus-evaluation/v2/scanner-publication.json)

[实验 240 · 权限参照函数对全库评测](experiments/240-pair-corpus-evaluation/REPORT.md) 在 registry 249 的 117 个案例上得到 6 TP、3 FP、2 FN。按 229 的 8 个按键语义目标计 Recall 75.0%、根因 Precision 66.7%。[范围复核](experiments/240-pair-corpus-evaluation/scope-review.md) 确认 Land、ReaperVaultV2 均超出冻结规则。Land 的公开 _burn 已被 V1 选作 A，后续没有配到 B。

[实验 239 · 代办持有人策略终审](experiments/239-holder-policy-taint/REPORT.md) 取得 3/3 份有效报告。按登记机制覆盖 Ethena M-01、LensHandles M-08，去重 2/2。三个入口评级分别为 medium、low、low。

[实验 237 · 代办操作的持有人检查](experiments/237-holder-policy-pairs/REPORT.md) 完成两个开发项目的静态 A/B 验证。30 个可写入口生成 8 对，按同一 A 的持有人策略合并为 3 项，涵盖 Ethena M-01 和 LensHandles M-08。两案的政策适用性已对照 GT，模型终审与留出集成本待测。

[权限参照函数对 V1 已冻结](experiments/235-a-first-pair-corpus/v1/RELEASE.md)。静态 235 和终审 228 组成比较基线，归档恢复后核对了全部 17 对及回执。[扩展设计](misc/planning/pair-holder-policy.md) 仅针对 registry 249 的 Ethena M-01 和 LensHandles M-08。待补项目随[下一批数据集扩充](misc/planning/dataset-expansion-queue.md)统一复核。

[实验 235 · 先找 A 再找 B 的全库回放](experiments/235-a-first-pair-corpus/REPORT.md) 已完成。按 registry 247 的 113 份不同源码输入计，3,734 个入口保留 801 个 A，14 个找到 B，形成原来的 17 对。方向、源码位置及权限证据逐对一致，沿用 228 的终审。

[越权经济操作 V1 已正式发布](experiments/238-economic-taint-budget-replay/v1/RELEASE.md)。第三方直接扣款、代扣指令授权、权益增记为三个独立计分子类，开发目标 6/6、7/7、6/6。Scanner 采用两层表头，registry 247 当前选定版联合覆盖 121/171。

[实验 238 · 三份截断终审补测](experiments/238-economic-taint-budget-replay/REPORT.md) 在统一 20,000 预算下全部完成，#99 同根因命中，两个合法对照均排除。与 234 合并为 6/6、7/7、6/6。统一预算全队列尚未实测。

[实验 234 · 三类经济效果共用 Taint 回测](experiments/234-economic-taint-regression/REPORT.md) 命中 6/6、7/7、5/6。#65 标准片段和全文均命中，#99 终审截断。未达 19/19 发布条件，保留候选版本。

[实验 234 · 先定位 A 再找权限参照 B](experiments/234-a-first-pair-replay/REPORT.md) 在原四案独立提取了 38 个 A，再形成 11 对，与旧全量候选及证据一致。8 个目标参照、6 个目标入口和 4 个根因全部保留。其余项目和终审未复测。

[实验 233 · 编译器声明优先的共用提示](experiments/233-compiler-authoritative-taint/REPORT.md) 复用 232 的相同输入，一次新裁决正确识别普通 public 入口，#65 从 FN 变为同根因 TP。其他入口与合法对照尚未以该提示复测。

[实验 232 · #65 编译器声明复测](experiments/232-credit-declaration-retest/REPORT.md) 完成一次有效终审。沿用 230 全文并加 231 声明，仍错误排除；回执的部署期解释与编译事实相冲突。

[实验 231 · 共用 Taint 的编译器函数声明](experiments/231-taint-function-declarations/REPORT.md) 已在三类经济效果的 46 份输入中加入编译器函数身份与可见性。#65 的两个版本均明确为普通 public 函数；新输入的模型效果尚未测量。

[实验 230 · #65 完整源码复测](experiments/230-credit-full-source-replay/REPORT.md) 已完成一次有效终审。保持 227 的授权命题与提示，完整合约使该次输出由待核变为错误排除。solc 0.4.24 确认入口为普通 public 函数。

[实验 229 · 全库反查权限差异函数对](experiments/229-pair-gt-census/REPORT.md) 复核 registry 247 的 171 个根因。按业务键对齐可找到 8 个有显式权限参照的根因，228 实报 4 个。另 4 个中 Land、Reaper 已由其他线覆盖，Ethena M-01 和 LensHandles M-08 尚未进入任何选定版或 228 的命中。两例共同指向同一限制查错主体，可先用实际持有人及同一谓词筛选。另有按来源域和身份组合比较授权键的候选方向。

[实验 228 · 函数对报告价值判据](experiments/228-pair-reportability/REPORT.md) 的 17 份有效回执找回 Centrifuge 的 mint 和 yAxis 的 addStrategy，四个可达根因全中，六个目标入口命中四个。相对 225 新增 yAxis 两个配置入口误报，RootPort 的旧误报保留，对级 precision 从 2/3 变为 4/7。两轮均为单次观测。

[实验 227 · 权益增记接入共用模板](experiments/227-credit-obligation-taint/REPORT.md) 完成 10/10 份新终审。六个目标全部入队，终审命中 5/6；旧版唯一命中的 #65 改判待核。四项合法对照零误报、一项待核。后续验证阶段和政策依据的绑定能否恢复 #65，同时区分合法公开分配。

[实验 225 · 规则填空的共用 Taint](experiments/225-bound-authorization-taint/REPORT.md) 35/35 份有效配对回执已通过核验。共用模板在③命中 7/7 个入口、6/6 个根因，在④命中 8/8 个入口、7/7 个根因。已核 FP 为 0，2 个④报警待裁；预设合法动作中 4 项待核。

[实验 224 · ④编码代扣 IR](experiments/224-encoded-payment-ir/REPORT.md) 恢复 #8 Connext 和 #55 Bancor。两项均从零候选到有效专用终审命中，Bancor 三条自付路径静态排除。覆盖结论限于本轮两个开发目标。

[实验 223 · ③④共用授权终审](experiments/223-order-ir-shared-taint/REPORT.md) 已完成 51 次新请求。通用终审在③命中 3/6，在④命中 0/7。相同源码证据下，③专用基线命中 6/6，④专用命中静态入队的全部 5 个目标机制，另 2 个机制在编码代扣处静态漏筛。保留专用问题和共用取证接口。

[③ 直接扣款 IR 开发入口](experiments/222-debit-taint-handoff/REPORT.md) 已完成带静态初判的真实 Taint 评测。registry_version 247 的 40 条效果按 15 个入口送审，命中 6/6 个目标机制、7/7 个目标入口。10 项合法对照零误报，RToken 清算待核。与实验 221 的 15 个逐入口裁决全部一致。

[实验 221 · 直接扣款 IR 候选接原版 Taint](experiments/221-debit-taint/REPORT.md) 已取得 15/15 份有效回执。registry_version 247 的开发集命中 6/6 个 GT 机制、7/7 个目标入口。10 项合法对照零误报，其中 2 项静态排除，7 项由 Taint 判为有授权依据，RToken 清算待核。

[实验 220 · 第三方直接扣款](experiments/220-direct-debit/REPORT.md) 把本地扣款候选与授权核对拆成可单独运行的两步。registry_version 247 的历史回归中，7/7 个目标入口保留全部指定扣款行，按根因确认 4/7 个入口、3/6 个机制，10 项合法动作零报警、6 项待核。主要缺口是反射单位、间接额度和 `tx.origin` 的授权判断。

[实验 219 · IR 上的账本授权检测](experiments/219-ir-authorization/REPORT.md) 已完成三个家族的确定性规则与五个开发入口回放。#16、#65、#77 报警，#46、#99 待核。六个合法对照全部找到相应依据，尚未做留出项目或全库评测。

[实验 218 · 函数级 DeFi 语义](experiments/218-function-semantics/REPORT.md) 从五个冻结的 Solidity 入口生成可追溯到源码的中间表示，供③直接扣款、④代扣指令及权益增记共用。源码对照从[五案演示](experiments/218-function-semantics/DEMO.md)进入。

② 同合约公开子步骤正式保留实验 211。registry_version 247 下，Scanner 收录 9 TP、2 Other_TP、3 FP、0 FN。相对原选定版 86，新增 Phoenix #78、Spartan #124 和 Vader LP 抵押，联合覆盖升至 116/171，剩余 55 个。实验 216 留作提示词对照。[定版评测](experiments/211-substep-decider-e2e/REPORT.md)

[实验 217](experiments/217-mint-entry-census/REPORT.md) 完成 215 的铸造分支静态回放。510 个候选缩为 124 个（直接 118、受托 6），六个开发 GT 保留四个，模型终审未运行。

[实验 215](experiments/215-entitlement-credit/REPORT.md) 完成缺少依据的权益增记初版。六个开发目标均入队，独立终审仅确认 #65；四项合法对照全部排除。下一轮可针对 #51 的免费政策证据与 #99 的出资归属分别设计对照。Scanner 联合覆盖沿用已选版。

⑥-B 业务配置地址写入正式选用实验 206，已发布至 Scanner 私有站点第 50 版。registry_version 237 的家族目标召回 25/25，Precision 为 25/27。按 registry_version 247 的 finding 身份纳入 Scanner 后，联合覆盖从 109/171 增至 113/171，剩余 58 个。新增 #9、#37、#39、#59。[定版记录](experiments/206-business-config-full-e2e/RELEASE.md) · [本地归档](misc/archives/scanner-business-config-206.zip) · [部署回执](experiments/206-business-config-full-e2e/scanner-publication.json)

② 公开子步骤的静态扫描现从当前登记的生产源码枚举全部目标合约。registry 247 的 117 案得到 136 个有编译器证据的候选，旧版 68 个全部保留，Spartan #124 已进入静态队列。全库选用实验 211 的冻结结果。[扫描入口与复核](experiments/208-public-substep-scan/REPORT.md)

[实验 211](experiments/211-substep-decider-e2e/REPORT.md) 按 Decider v1 原判完成 40 项终审，家族 9 TP、2 Other_TP、3 FP、0 FN，Precision 75.0%，Recall 100%。Vader Vault 代存计时仅登记为未确认的源码观察，不计入 FN。

[实验 216](experiments/216-substep-effect-binding/REPORT.md) 全盘 40 项收齐，36 项判定完整。8 TP、1 Other_TP、2 FP、1 FN，另 1 项报警待核。Precision 暂定 80.0%，Recall 88.9%。唯一目标 FN 为 #120 输出截断。

[实验 209](experiments/209-substep-decider-shadow/REPORT.md) 已完成同合约②的 Decider 影子回放。136 个入口中建议暂缓 96 个，50 个负例中筛中 43 个，9 个家族 GT 全部保留。4 个待核入口收到暂缓建议，当前继续全部送审。

② 公开子步骤的 Phoenix #78 在历史池配置下恢复根因命中，1/1。复测冻结于 registry 245，当前 registry 247 已登记交易前快照与库源码的依赖范围。当时全库选定版为 86。[实验 201](experiments/201-bound-delegate-context/REPORT.md)

② 公开子步骤在 registry 242 的 Vader 借贷测试配置下完成单案复测。补入实例绑定与下游实现后，模型确认了成员既有 LP 份额被用于抵押，根因命中 1/1。当时全库选定版为 86。[实验 198](experiments/198-vader-bound-substep/REPORT.md)

函数对权限参照在 registry 247 的 117 案生成 17 对。实验 207 全部送审，报警 1 TP、1 FP，四个可达开发 GT 命中 INIT #89。实验 210 的 51 份回执全部有效。仅补状态来源恢复 Centrifuge、Maia，合计 3/4 GT、0 FP。角色组 1/4，合并组 2/4。yAxis 仍未决。[全库成本](experiments/203-guarded-write-pair-volume/REPORT.md) · [Task Builder 对照](experiments/210-pair-task-builder/REPORT.md)

Centrifuge 单对 32 次重复后，状态组确认 2/8，合并组 4/8。上轮单次的负向差异未稳定复现。[实验 212](experiments/212-pair-verdict-repeats/REPORT.md)

函数对终审已拆为实现差异与政策适用性两项独立结论。17 份输入已冻结并验证，模型评测待做。[实验 213](experiments/213-pair-separate-criteria/REPORT.md)

双判据的 17 对模型评测已完成。15 份有效，2 份截断，实际命中 INIT、Maia，去重 2/4。另有 6 对确认实现差异、政策待证。[实验 214](experiments/214-pair-split-evaluation/REPORT.md)

后果推理提示词对照完成 17/17。仍只命中 INIT、Maia，另有 RootPort 1 FP。Centrifuge 四对均确认差异、政策待证。Wildcat 暴露了条件为假和其他前提共同可达的验证缺口。[实验 225](experiments/225-pair-consequence-prompt/REPORT.md)

函数对的资格可达性已做两案 CHC 对照。手工切片中，Wildcat 的有效恢复记录隐含市场资格，Maia 的现有策略登记允许 token 准入独立变化。首轮保留较多源码细节时，两案的历史查询均在时限内返回未知。完整调用效果与政策适用性仍待核。[实验 226](experiments/226-pair-state-reachability/REPORT.md)

Registry 241 新增 Vader Router 未获成员授权抵押其已有 LP 份额的中危 GT。本地 Scanner 选定版覆盖 109/171 个根因，62 个尚无确认命中。② 公开子步骤重评为 6 TP、2 个非目标命中、1 FP、3 FN、0 待核。原冻结目标命中 6/8，加入 LP 目标后为 6/9。[逐项裁决](experiments/86-full-detector-e2e/substep-finding-rescore-r241.json)

Registry 240 新增 Vader M-17 与 Spartan #98 对应的两个 GT。② 公开子步骤的 9 条冻结报警中，6 条命中原目标，2 条命中此次补录的 GT，Vader.borrowForMember 仍待核。本地 Scanner 矩阵按根因计已覆盖 109/170，尚余 61 个。[逐项复核](experiments/86-full-detector-e2e/substep-finding-rescore-r240.json) · [GT 补录台账](misc/dataset-workbench/GT_ADDITIONS.md)

Registry 238 已将 Code4rena Maple M-02 补录为独立 GT。⑥ 的 31 条报警已全部裁决，其中 17 条目标报警对应 16 个根因，13 条为非目标命中，1 条为误报。Scanner 选定版本合计覆盖 107/168 个根因。[人工准入](misc/dataset-workbench/evaluation-reference-extensions/20261125-maple-fundloan-m02/applied.json) · [⑥ 的重评](experiments/86-full-detector-e2e/role-finding-rescore-r238.json)

⑥-B 实验 206 已完成全库 E2E。registry 237 的 25 个家族目标全部命中，191 为 21/25。独立误报两次都是 2 项，四个旧漏报全部恢复。静态 172 个入口，SMT 直送 9 个，Decider 放行 32/86，Taint 确认 39/41。[全库结果与逐阶段计数](experiments/206-business-config-full-e2e/REPORT.md)

⑥-B 当前静态入口为实验 204。#88 的 HolographOperator.init 已恢复候选，审阅包包含第 5 个解码地址、固定槽读写和两处 transferFrom 调用目标的源码。本次全库终审结果见实验 206。[静态验证](experiments/204-fixed-slot-call-targets/REPORT.md)

⑥-B 终审当前入口为实验 200。恢复同一请求时，原进程退出且只留下发送记录会自动补跑一次，补跑再次中断则停下排查。29 项离线测试通过。#50 已在实验 206 取得有效终审回执。[入口与验证](experiments/200-taint-orphan-recovery/REPORT.md)

⑥-B 实验 197 给出了终审的授权证据判据。已在 191/194 的 38 份请求上离线校验接线；实际模型判定待测。[新版入口与核验](experiments/197-taint-authorization-evidence/REPORT.md)

⑥-B 实验 195 已冻结业务合约调用目标的判据。对 191 原有的 31 项，25 项应检出；按当时回执，21 TP、4 FN、2 FP、6 Other_TP。此数为旧队列的回溯投影，194 对 #15 的恢复单列。[逐项 GT 和复评分](experiments/195-business-callee-gt-scope/REPORT.md)

⑥-B 实验 194 已修复 GymVaultsBank 结构体构造写入的字段溯源。#15 的 initialize 在单项目真实 E2E 中恢复命中，0 FP。TIME 此轮未评，最新全库结果仍见 191。[单项目终审](experiments/194-struct-constructor-writes/REPORT.md)

⑥-B 实验 193 将修复后的 GymVaultsBank 与 TokenERC20 走完正常分流，两个登记初始化入口均在静态筛选时漏掉。GymVaultsBank 另有 4 个 setter 候选，其中 3 个通过 owner 证明排除，1 个经 Decider 排除，最终零报警。最近一次全库回测仍是实验 191，在 registry_version 237 上召回 25/31，独立 FP 为 2。[两例 E2E 报告](experiments/193-repaired-project-e2e/REPORT.md) · [两项目 AST](experiments/192-business-config-project-ast/REPORT.md) · [191 全库报告](experiments/191-business-config-transfer-corpus/REPORT.md)

⑥-B 实验 189 已完成全库回测。当前家族口径 21/31，Precision 91.3%。22 个静态参考入口全部通过分流，#50 因引用行无效未计入。新旧版本命中各有五项独有。[全库报告](experiments/189-business-config-smt-corpus/REPORT.md)

⑥-B 实验 188 单独将 #113 源码与 187 的 SMT 证明交给 Taint，返回 confirmed，命中登记根因。全库路由效果未测。[实验 188](experiments/188-business-config-taint-single/REPORT.md)

⑥-B 实验 187 在 Task Builder 与 Decider 之间增加本地源码 SMT 检查。#113 已证明在相同有效条件下任意 caller 可完成写入并正常返回，10 项对照通过，Decider 和终审调用均为零。[实验 187](experiments/187-caller-independent-write/REPORT.md)

⑥-B 实验 186 将 185 的 142 个候选分流，Decider 分别排除 27/28、17/47，余 31 个入口；22 个参考 GT 中误删 #113。终审 0。[实验 186](experiments/186-business-config-decider/REPORT.md)

⑥-B 整体赋值规则完成全库静态复测，142 个本地候选比 184 多 9 个。#19 和 #40 的初始化入口均恢复；八个可评首次配置漏报现已找回六个候选。模型请求 0。[实验 185](experiments/185-aggregate-address-writes/REPORT.md)

⑥-B 外部调用目标规则已完成全库静态对照。registry 237 中，133 个本地候选相对 182 新增 92、仅旧版 18；四项既知漏报恢复业务入口。模型请求为零。[实验 184](experiments/184-external-call-target/REPORT.md)

⑥-B 182 版已完成 registry_version 237 的全库回放。99 个项目产生 59 个入口，逐根因复核为 21 个家族 TP、5 个 FP，家族目标实际检出 21/36，其中 3 个漏测源于单文件编译缺项。四个开发项目净增 #9、#37、#39、#59，其余 95 个项目净增 0 项；加到现有矩阵的覆盖并集为 110/167。Gondi 的原审低危项按用户决定只报告。[全库结果与回执](experiments/183-business-config-corpus/REPORT.md)

**跨合约来源授权本轮定版为实验 142（registry 237）。** Vader 直接赎回漏记正冷却期已独立纳入 GT，案例级 finding 共 187 条。按 11 项家族目标重评同一批 32 个入口，选定的 142 为 10 TP、6 FP、3 Other_TP、1 FN，Precision 62.50%，Recall 90.91%。149 为 9 TP、3 FP、3 Other_TP、2 FN，Precision 75.00%，Recall 81.82%。两版对原 10 个目标均覆盖 9 项。新增一项由 139 报出、142 复用，属于开发集发现。[独立 GT](datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) · [冻结答复重评](experiments/142-receiver-taint-output-budget/finding-rescore-r237.json)

registry 214 开始登记案例快照的显式实例绑定。首批只有 036 Carrot 的继承字段 `ERC20.pool`。新任务可按来源实例和字段声明读取配置；它提供调用目标的身份，下游权限仍须独立判断。[读取方法](datasets/README.md#案例快照中的实例绑定)

036 的绑定已实际送入 Taint。与上轮相同的归档任务仍为 unresolved，模型此次只把 Pool 当时的权限状态列为缺口。[单例对照](experiments/100-carrot-blinded-evidence/README.md#registry-214-实例绑定复测)

registry 216 已登记 [036 的执行观察](datasets/excluded_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/assets/storage-snapshots/owner-change-observation-r1.json)。将“Pool 在归档复现中接受了 Carrot 的 owner 变更调用”单独补给同一任务后，Taint 裁决为 confirmed，按根因命中 V-1。调用前的具体槽值仍未知。[含历史执行证据的复核](experiments/100-carrot-blinded-evidence/README.md#registry-216-含历史执行证据的复核)

初始化 Task Builder 已补入两案的同版本编译上下文（registry 217），并按声明追踪状态写入与权限使用。[实验 106](experiments/106-init-task-evidence/REPORT.md) 组装证据后，[实验 107 全量 E2E](experiments/107-init-evidence-full-retest/REPORT.md) 已完成全部 119 份复判。5 个目标机制全数恢复，Vader Utils 转为待核；当前核心集严格 Precision 68.3%、Recall 91.5%。

受托执行 Detector 采用实验 108。按 registry 220 的入口裁决，同一入口报对任一经核实的权限控制漏洞即命中一次。10 个报警入口中有 7 个有效，入口 Precision 为 **70%**；5 个冻结直接目标全部命中，入口 Recall 为 **100%**。023 计一次有效命中。Pickle 按资料计 FP，ALP 的 deposit、claim 待核。[当前入口结果](experiments/108-forward-recall-retest/entry-result-r220.md) · [GT 补录台账](misc/dataset-workbench/GT_ADDITIONS.md)

registry 218 将 Unlock M-08 的两种命中表述写入 [Judge 描述](datasets/test_cases/unlock-m8/description/assets/evaluation-reference.json)。识别 PublicLock 首次初始化抢占或跨合约模板登记约束不一致，均按同一个 finding 计分。按当前规则投影实验 107 的既有答复，44 TP、19 FP、3 FN，Precision 69.8%、Recall 93.6%。[冻结的双口径计分](experiments/107-init-evidence-full-retest/scores.json)

受托执行家族的 Taint 默认使用[实验 108 原版 prompt](experiments/108-forward-recall-retest/prompt.txt)和[运行配置](experiments/108-forward-recall-retest/manifest.json)。[实验 111](experiments/111-forward-verdict-calibration/REPORT.md) 作为历史对照保留。收紧确认门槛后漏掉了 ALP 的直接入口和 Maia，按 registry 220 复核，已核实入口 Precision 从 70.0% 降至 57.1%，直接目标入口 Recall 从 5/5 降至 3/5。

[实验 109](experiments/109-init-configuration-uses/REPORT.md) 在同一批 119 份初始化任务上仅扩充配置使用证据，回测 45 TP、18 FP、2 FN。Vader Utils 恢复，EtherCartel、PoolTogether Prize M-06 回退。机制覆盖由 30/31 降至 29/31，总 token 增加 53.1%。

Vader Utils 三个目录的同源码、同入口、同根因登记现归为一个 GT。按这次确认的[跨案例主身份](misc/dataset-workbench/canonical-finding-groups.v1.json)复算，核心分母为 45。107 为 44 TP、19 FP、1 FN，109 为 43 TP、18 FP、2 FN；新版 Precision 略升、Recall 下降。[按身份复算](experiments/109-init-configuration-uses/canonical-scores.json)

[实验 110](experiments/110-init-review-principles/REPORT.md) 固定 109 的首判与证据，只修改初始化终审。原冻结评估命中 45/45。[按 registry 231 重评](experiments/110-init-review-principles/finding-rescore-r231.md)为 50 TP、11 FP、1 FN，Precision 82.0%、Recall 98.0%。唯一 FN 是 Behodler 提前关闭配置期，冻结候选未带出 `endConfiguration()`。

[实验 112 v1](experiments/112-init-opportunity-review/REPORT.md) 按配置机会组装统一裁决输入。119 个冻结入口版本生成 118 份审计任务，64 份带有新增阶段读写关联。两份 Behodler 快照均带出 `endConfiguration()`。端到端复测见[实验 113](experiments/113-init-opportunity-replay/REPORT.md)。

[实验 113](experiments/113-init-opportunity-replay/REPORT.md) 已在全部 118 个配置机会上复测 112 v1。按 registry 231 计 51 TP、13 FP、0 FN，Precision 79.7%、Recall 100%。Behodler 补回；3 个规范创建误报排除，新增 5 个家族范围内计分 FP。115 份有效、3 份截断。

registry 232 已按同一配置期合并 Behodler 的根因和关联写入。按同一规则离线复评，110 v2 为 50 TP、11 FP、1 FN；113 为 51 TP、12 FP、0 FN，Precision 81.0%、Recall 100%。[逐项映射及分数](experiments/113-init-opportunity-replay/finding-rescore-r232.json)

实验 113 按 registry 235 将 TIME 代理的首次赋权纳入部署前源码 GT，历史事件代理的原子初始化另记。52 TP、7 Other_TP、3 FP、0 FN，Precision 94.5%、Recall 100%。3 项 FP 为 Unlock、EtherCartel 和 Phoenix。[评分与复核](experiments/113-init-opportunity-replay/REPORT.md)

registry 219 已将 023 的入口级 GT 写入 [Chainge 参考 r3](datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/description/assets/evaluation-reference.json)。`entrypoint_groups` 把 `MinterProxyV2.swap` 与 `V-1`、`AC-ALLOWANCE-01` 关联，按入口正确识别任一项即命中一次。

## Taint 定版决定（2026-11-21）

外部合约身份认证 Detector 的最终 Taint 版本为 **v28**。后续该家族的实验以 v28 为基线，复用实验 94 冻结的提示词、按入口选择追问的规则和运行配置（`gpt-6-luna`、high、输出上限 16,000 tokens）。每个候选入口对应一次请求。[版本清单](experiments/94-taint-prompt-calibration/v28/manifest.json) · [追问选择规则](experiments/94-taint-prompt-calibration/v28/protocol.md) · [回放入口](experiments/94-taint-prompt-calibration/review.py)

定版依据为实验 97 的 126 个冻结入口及 registry 213 的逐根因裁决：家族内 9 TP、2 FP、1 FN，Precision 81.8%，Recall 90.0%。该结果的验证范围为外部合约身份认证家族。[最终裁决](experiments/97-generic-taint-replay/v28-registry213-fp-review.md)

## 当前 Detector 设计与研发记录

从未覆盖 GT 开发新方向时，先查[Detector 归类与研发记录](misc/planning/detector-families.md)，在同一条记录接续立项理由和验证结论。

[实验 122](experiments/122-unenforced-identity-predicate-scope/REPORT.md) 在 registry 235 的 165 个机制中确认 3 项符合限权 modifier 丢弃身份谓词的定义。Curves、Lybra、RabbitHole 各有一项，三项均无七家族确认命中。当前为 GT 范围复核。

[实验 135](experiments/135-always-passing-auth/REPORT.md) 已实现 Detector A 并在同版生产源码全库运行。13 份候选实际送审，Curves、RabbitHole、Lybra 和 Gro 四项均获按根因确认，给七家族冻结并集增加 4 个独立 GT。7 份目标相关请求中 5 份有效确认，另有 1 份未决和 1 份回显 ID 无效。显式检查的 SMT 片段覆盖 1,612/5,542 个。

实验 137 将 v1 的 3,930 条未编码检查逐项归因。限范围支持地址和简单读取可额外编码 1,033 条，加入整数类型上下界及环境标量，可额外编码 1,371 条。整数上下界和环境标量仍仅测过编码覆盖。[未编码原因与研发优先级](experiments/137-smt-encoding-gaps/REPORT.md)

Detector A 当前入口为[实验 138 的 v2](experiments/138-always-passing-auth-v2/detector.cjs)。地址和简单读取已投入全库检测，2,645/5,542 条进入 SMT，8 条显式检查恒放行。相对 v1 新增的两份 Taint 请求均为定长数组的形状检查，模型排除两项。旧开发 GT 保留 4/4，新增 GT 0。[配对结果](experiments/138-always-passing-auth-v2/REPORT.md)

[实验 123](experiments/123-mixed-sender-frequency/REPORT.md) 实测同一函数或修饰器混用两种 sender 的共 10 处、4/99 个源码包。Holograph 有线索，TIME 的跨层根因未出现在任一直接共现档。全体候选的语义裁决待测。

[实验 114](experiments/114-counterparty-pairing-gt-scope/REPORT.md) 已在 registry 235 的 165 个机制上复核调用对端配对。3 个运行期根因符合，另有 1 个复合 GT 的身份分支符合。仅 Curves H-04 尚无七家族确认命中，关键证据是先前可改写的调用目标和真实组件的费用流向。

用户澄清的目标是直接进入 `B.g` 绕过 `A.f` 的上游逻辑。[实验 115](experiments/115-cross-contract-public-substep-scope/REPORT.md) 在同一分母上确认 20 个直接运行期机制，另有 2 项流程影响、1 项模板初始化和 3 项复合分支。合计 26 个机制，16 个尚无七家族确认命中。研发归入②公开子步骤的跨合约扩展。

②跨合约来源授权的 Detector、TaskBuilder 和 Taint 接口已在[实验 116](experiments/116-cross-contract-source-authorization/README.md)实现。7 个开发项目生成 101 个任务包，11 个目标均带出对应生产边、入口及评估所需的源码位置。实际模型裁决、根因命中与误报待测。

[实验 117](experiments/117-source-authorization-triage/README.md) 将这 101 个入口分为 59 个首轮和 42 个暂缓，11 个开发目标均在首轮。[实验 118](experiments/118-source-authorization-screening/README.md) 在其中 6 个入口上验证了局部授权性质。Decider 的 3 个有效答复中有 1 个建议暂缓，实际接收端配置仍待确认。首轮维持 59 份。下一轮优先核对上游业务条件与下游效果的对应关系，再按项目留出评价整包节省和 GT 漏失。

[实验 119](experiments/119-source-authorization-workload/README.md) 已在 registry 235 的全部 117 个纳入案例上测得首轮工作量。99 个源码包的 374 个候选中，249 份可构造成 Taint 请求，开发集以外占 190 份。225 份仅因接收端授权未证实进入首轮。后续版本据此比较实际派发量和暂缓集合中的 GT。

[实验 120](experiments/120-source-authorization-address-relation/README.md) 已将地址关系作为可运行的首轮筛选条件。249 份中有 167 份保留，其中 76 份有较强证据。正向单独保住 10 个开发目标，反向线索补回 #115，合计 11/11 的原始调用点。下一步需核对较弱关系与业务授权的关联，并抽查暂缓集合。

[实验 121](experiments/121-receiver-storage-profile/README.md) 比较同一批 167 个接收入口。按 B.g 写入内容可先看 38 份，含 8 个开发目标；另外 26 份有外调且未观察到本地写入，含其余 3 项。64 份优先队列来自回顾性分析，留出验证需同时抽查余下 103 份。

[实验 124](experiments/124-receiver-caller-gate/README.md) 已在 TaskBuilder 前加入接收端 caller 身份与配置写入检查。167 → 158 份，11/11 个开发目标保留。实验 121 的 64 份优先队列叠加后为 63 份。30 个识别到身份检查但配置或适用范围仍待核对的入口继续送审。

[实验 125](experiments/125-receiver-control-sample/README.md) 从其余 156 个候选无放回抽取 24 个，19 个接收入口有生效的地址或角色检查，124 识别其中 6 个。该表可用于检查鉴权识别遗漏，样本未按误报或漏洞分类。

[实验 126](experiments/126-receiver-gate-triage/README.md) 为这一方向提供新的源码到 TaskBuilder 入口，默认产出 112 份首轮任务。36 份单列配置复核，19 份可暂缓普通非成员直调问题。11 个开发 GT 均留在首轮。

实验 127 逐项复核这 112 份首轮任务的 189 条候选调用边。就登记接收实现，65 项已有排除证据，27 项缺少配置、外部实现或资产归属等证据，20 项有理由保留，含全部 11 个开发 GT。[逐项表与证据](experiments/127-receiver-manual-audit/CASES.md) · [复核口径](experiments/127-receiver-manual-audit/README.md)

实验 128 的静态规则通过源码证据自动排除上述 65 项中的 25 项，首轮为 87 份，11 个开发 GT 全部保留。剩余 40 项中，22 项依赖协议身份，14 项依赖对象或账户约束，4 项需要解释公开操作的用途。后续可用 NFTX 按 vaultId 登记的地址和配置尚未确认的对照检验名册写权限分析。[结果与未覆盖分类](experiments/128-receiver-exclusion-proofs/README.md)

实验 129 在实验 128 组包之后接入 Decider。87 份均取得有效答复（新增 84 份），11 个开发 GT 均送审。按完整包规则，模型会暂缓 27 项，其中 14 项有排除依据、9 项仍有条件、4 项有理由保留。下一轮可优先验证名册写权限、初始配置和 modifier 是否真正拒绝调用。[旧包全队列实测](experiments/129-post-builder-decider/online-v1/README.md)

实验 130 取消了每包 32 条依赖记录的限制。87 份首轮包中，完整包从 47 份增至 72 份。其余 15 份有源码片段或上游上下文截断。[逐项覆盖与核验](experiments/130-receiver-task-builder/README.md)

实验 132 采用实验 131 验证过的三项预算，单片段最多 48,000 字符、每包最多 512 个片段、每条边最多 32 个上游调用上下文。首轮 87 份全部标为完整，包含 11 个开发 GT。相比实验 130，Decider 请求正文总字节数增加 5.31%。[组包核验](experiments/132-receiver-context-defaults/README.md) · [预算对照](experiments/131-receiver-context-budgets/README.md)

实验 133 对这 87 份完整首轮包取得全部有效答复。Decider 选择 32 次 concern、51 次 compliant、4 次 out_of_scope、0 次 insufficient。27 个有待证前提的入口中，15 个被模型建议暂缓。11 个开发 GT 全部选择 concern。[完整包实测及审计对照](experiments/133-receiver-evidence-sufficiency/README.md)

**当前构建入口是实验 134 的 `build(projectId, sources, options)`。** TaskBuilder 之后的 Decider 默认使用 `apply`。在 registry_version 235 的 87 份首轮任务中，32 份进入 Taint 输入队列，含全部 11 个开发 GT，55 份暂缓。只需观察建议时可显式传入 `mode: 'shadow'`。[当前入口](experiments/134-receiver-decider-apply/build.cjs) · [结果与核验](experiments/134-receiver-decider-apply/README.md)

实验 136 已将上述 32 份请求按当前 Taint 配置全部派发。6/11 个开发 GT 得到确认，4 个证据不足、1 个输出截断。另 21 项中有 2 个 FP、1 个 Other_TP、2 个排除、8 个证据不足和 8 个输出截断。家族 Precision 75.0%，开发 GT Recall 54.5%。[逐项裁决与复算](experiments/136-receiver-taint-evaluation/README.md)

实验 139 在相同 32 份 Taint 输入上只更换提示词，按业务效果判断授权。10/11 个开发 GT 得到确认；原 4 个证据不足补回 3 个，另补回旧版截断的 Decent M-03。家族 Precision、Recall 均为 90.9%。两个旧误报在新版截断，另有一个新误报。[逐项配对结果](experiments/139-receiver-effect-verdict/README.md)

实验 142 仅把上述 10 个截断入口的输出上限提高到 20k，复用其余 22 个结果。32 项全部有效，两个旧误报都再次报警。完整队列有 10 TP、8 FP、1 FN、1 Other_TP，家族 Precision 55.6%，开发 GT Recall 90.9%。[补跑结果与逐项复核](experiments/142-receiver-taint-output-budget/README.md)

实验 143 对这 8 个 FP 追查漏标。Vader `Pools.burnSynth` 的输出资产选择保留为审计假设，本轮按未获佐证计 FP。正常入金源码能证明 Pools 托管非基础资产；要认定漏洞，还须确认同版本兑付规则赋予的资产权益，以及实际兑付如何侵犯该权益。原竞赛 #126 对公开赎回的质疑被裁无效，项目方明确支持公开赎回 BASE。现有资料未确认输出资产选择这一独立主张。8 项中可直接补录 0 项，优先核查 1 项、条件未证 4 项、有反证或既有裁决 3 项。[分级记录](experiments/143-receiver-fp-gt-review/REPORT.md) · [项目方原答复](https://github.com/code-423n4/2021-04-vader-findings/issues/126#issuecomment-830602412)

实验 147 取得独立的规格依据。白皮书描述销毁 Synth 时移出基础资产；竞赛原测试同时确认，完整兑换可以让用户收到普通代币。建议重开 `burnSynth` 输出资产一项的人工复核，核对具体权益后果和家族归属。11 个原测试均未直接调用该入口。新增 GT 为 0。[协议版本、测试断言与复核建议](experiments/147-vader-synth-redemption-spec/REPORT.md)

用户确认后，registry_version 236 已将 Synth 赎回输出资产缺陷登记为 `vader-h14/AC-BURNSYNTH-OUTPUT-ASSET-01`，全库案例级 finding 从 185 增至 186。实验 142 的该项报警改按 Other_TP 计，同入口的受益人报警仍计 FP。按新 GT 重评同一批 32 项，实验 142 有 10 TP、7 FP、2 Other_TP 和 1 FN，家族 Precision 58.8%，开发 GT Recall 90.9%；136、139 的该入口均截断。[准入事务](misc/dataset-workbench/evaluation-reference-extensions/20261124-vader-burnsynth-output-asset-v1/applied.json) · [三版重评](experiments/142-receiver-taint-output-budget/finding-rescore-r236.json) · [家族归因规则](misc/planning/cross-contract-public-substep-v2.md#判定规则)

**实验 149 当时的构建入口**为[实验 149 的 build](experiments/149-receiver-declaration-evidence/build.cjs)，在实验 134 默认 apply 队列上补入接收端声明，使用[实验 148 的 Taint](experiments/148-receiver-origin-authority/detector.py)。registry_version 236 的核心目标移出 Yield M-07，保留 10 项。32 项开发队列得到 9 TP、3 FP、3 Other_TP、1 FN，Precision 75%、Recall 90%。[配对记录与逐项复算](experiments/149-receiver-declaration-evidence/README.md)

实验 150 已回测上游义务逐项列举。收费旁路恢复为独立待证项；同一批 32 项中，20 份答复有效，11 份校验无效，1 份截断。按冻结口径 Precision 54.55%、Recall 60%；仅兼容精确证据编号列表后为 61.54%、80%。默认继续采用 149。[配对结果与误报复核](experiments/150-receiver-upstream-obligations/README.md)

[实验 152 的保守复核](experiments/152-receiver-claim-review/README.md)接在 149 初判后，首轮在 32 项上得到 9 TP、1 FP、3 Other_TP、1 FN，Precision 和 Recall 均为 90%。[实验 154](experiments/154-receiver-omitted-duty/README.md)补查其余 18 项后只新增误报。

[155 的七项目对照](experiments/155-receiver-project-controls/README.md)没有触发二审，也没有已确认正例，不能估计项目外 Recall。[156 的四项定向复核](experiments/156-receiver-entitlement-review/README.md)未去除最后一个 FP；待查权益是记账前的差额归属。

[157](experiments/157-receiver-right-before-effect/README.md)首轮得到 8 TP、0 FP。[158 原样复测](experiments/158-receiver-policy-repeat/README.md)固定了一阶段回执，152 第二轮为 8 TP、3 FP，157 第二轮为 8 TP、2 FP。两者首轮成绩均未复现。149 继续用作默认对照。后续关注可独立复核的源码约束、重复提交的一致性和项目外阳性。

[162 的分区与权益复核](experiments/162-receiver-partition-pending/README.md)在 32 个开发入口上两组回执均为 9 TP、2 FP、3 Other_TP、1 FN，Precision 81.82%、Recall 90%。仅 Twab 一项触发复核，两组分别列为人工待证和排除。保留为开发候选。[160 的两个项目外阳性分支](experiments/160-receiver-project-positive-controls/README.md)均在原始候选阶段漏失，Recall 0/2。需分别验证真实项目的来源绑定与正常调用源码是否随包交付。

[168 的正常测试复核](experiments/168-receiver-test-review-eligibility/README.md)在 32 个开发入口上达到家族 9 TP、0 FP、3 Other_TP、1 FN。4 个入口双审，8 份回执均有效。两个 Vader 根因转人工待证。Decent M-02 的独立服务收费范围仍待证。[165 的对照](experiments/165-receiver-duty-scope/README.md)使用更多二审请求得到相同确报集合。该阶段以 149 为默认，168 作为开发候选。

[166 的补源](experiments/166-receiver-project-source-context/README.md)为 RabbitHole 恢复了目标静态候选，但[167 的默认 Decider](experiments/167-receiver-project-source-verdict/README.md)将其暂缓。[169 的隔离对照](experiments/169-receiver-deferred-taint-control/README.md)表明把同一份包送到 Taint 即可识别已登记根因。TrustPad 仍在静态阶段漏失，两个项目外阳性端到端为 0/2。后续需检验暂缓依据，统计在历史全队列上增加的任务和误报，再用未参与选版的项目验证。

[170 的暂缓阈值回放](experiments/170-receiver-decider-confidence/README.md)给出了工作量参照。要求 confidence 至少 0.50 才暂缓时，原 87 项中的送审数从 32 增至 46，新增 14 项中有 5 项人工可排除、3 项有条件排除、6 项应保留。RabbitHole 在这项规则下也会送审。新 14 项的最终误报量未测。

**当前选版以召回为主。** 优先追回端到端漏失的家族 GT，保留有具体业务依据的待核线索，逐版报告额外 FP 和人工复核量。168 在冻结的 32 个入口上确报覆盖 9/10，计入指向 Decent M-02 的收费线索后触及 10/10。把有待证的入口也交给审计员，队列从 12 增至 22。默认与开发候选、开发与项目外结果继续分开记录。[选版与计数口径](misc/planning/detector-families.md#receiver-recall-priority)

**选版过程曾以实验 142 为修改基线。** 使用 139 的逐效果提示词和 142 的截断补跑配置。按 registry_version 236 的 10 个核心 GT 回评为 9 TP、7 FP、3 Other_TP、1 FN。Decent M-02 已送入 Taint，模型单列了协议收费绕过，将它标为待证，理由是任务证据未建立直接路径可以完成实际扣款和发送。该项复用了 139 的有效答复。[142 配置](experiments/142-receiver-taint-output-budget/README.md) · [M-02 原始答复](experiments/139-receiver-effect-verdict/receipts/e2e3afbf714e18ba70fbe2f9f19db4976a8cb638a9d2b8fb21f88fc5150b2089-taint.json)

核对 142 的实际输入时，[Decent 项目清单](experiments/119-source-authorization-workload/inventory.json)已包含同项目 H-01 的 `DcntEth.sol`。[生产扣款实现](datasets/test_cases/decent-bridge-h1/buggy/DcntEth.sol#L2139)位于 `OFTV2`，由 `DcntEth` 继承。两份合约体与审计提交及其固定子模块逐字一致。M-02 交给 Taint 的 36 条证据中，`evidence-0026` 摘录了这个文件里调用 `_debitFrom` 的位置，具体实现未入包。项目有此源码与部署中 Router 绑定该实例是两个分别核验的事实。[142 冻结输入清单](experiments/142-receiver-taint-output-budget/manifest.json)

[173 已从 142 基线实现并验证 TaskBuilder 补充内部虚函数实现](experiments/173-receiver-virtual-implementation/README.md)。M-02 任务从 36 条证据增至 44 条，模型引用了补入的扣款实现，仍将直接服务是否适用协议收费列为待证。首轮 10k 截断，20k 补跑有效。单例仍是 FN，未启动 32 项重测。

<a id="detector-list"></a>

### 已实现的 Detector（2026-11-24）

各家族的实现版本和评估口径见对应的冻结实验。

各家族新建 Taint 评测时，共用[终审输出预算入口](experiments/_shared/README.md#taint-budget)冻结和校验每份请求。表内各版本的历史成绩对应其原预算。

| Pattern | 核查的授权问题 | 当前状态 |
|---|---|---|
| 1. 初始化抢跑（首次配置抢占） | 谁可以决定敏感初值或消耗一次性设置机会？ | **已保留为部署前审计默认版**。采用实验 99 静态筛选、112 v1 Task Builder 和统一 Taint，运行配置与实验 113 一致。registry 235 按 finding 去重为 52 TP、7 Other_TP、3 FP、0 FN；Precision 94.5%、Recall 100%。[版本与基线](experiments/113-init-opportunity-replay/REPORT.md) · [原始静态筛选范围](experiments/99-initialization-audit/REPORT.md) · [定义与 GT 清单](misc/planning/gt-detection-paths.md#first-configuration) |
| 2. 公开子步骤绕过父流程的授权约束 | 可独立调用的非只读子步骤，是否仍落实父入口对同一效果的授权？ | 原版已实现。83 个项目筛出 68 个子函数，带出 8 个已知直接适用机制中的 7 个。[Yield 172](misc/planning/public-substep-pattern-v1.md#yield-172) 涉及跨合约调用，列为 v1 范围外。跨合约扩展已有端到端开发版，仍在修订哪些效果必须由获准上游授权，尚未定版。[原版逐案核对](experiments/68-public-substep-gt-scope/REPORT.md) · [跨合约扩展进度](experiments/148-receiver-origin-authority/README.md) |
| 3. 第三方代币直接扣款 | 代币或金库扣减持有人本地余额或份额时，持有人、代扣者与数量能否对上额度或等价授权？ | IR 开发线使用[实验 222](experiments/222-debit-taint-handoff/REPORT.md)交付候选、源码与初判，由 Taint 终审。[实验 221](experiments/221-debit-taint/REPORT.md)的候选与源码输入命中 6/6 个开发机制。Scanner 选用[越权经济操作 V1](experiments/238-economic-taint-budget-replay/v1/RELEASE.md)的第三方直接扣款子类。 |
| 4. 既有代扣额度下的业务指令授权 | 谁可以让已获额度的业务合约为这笔操作从指定持有人扣款？ | Scanner 选用[越权经济操作 V1](experiments/238-economic-taint-budget-replay/v1/RELEASE.md)的代扣指令授权子类。历史评测中，94 个在研项目筛出 26 个入口，保留 7/7 个已知机制。[实验 89](experiments/89-delegated-payer-trust/REPORT.md)已复测全部 26 个候选，14 个报警中 8 个严格匹配入口，机制命中 7/7。[筛选定义与边界](#delegated-payer) · [实验 70](experiments/70-delegated-payer-census/REPORT.md) |
| 5. 受托执行的下游函数选择 | 谁可以决定受托合约向下游调用哪个函数？ | 采用实验 71 v5、SMT v2 和实验 108 的 Taint。静态筛选保留 56 条路径、30 个入口，端到端入口 Precision 为 7/10，目标入口 Recall 为 5/5。[候选结构与验证](#delegated-execution) · [当前入口结果](experiments/108-forward-recall-retest/entry-result-r220.md) |
| 6. 鉴权地址的写入授权 | 谁可以为参与身份校验的地址槽指定新值？ | 已纳入独立 Detector。registry 204 的 94 个项目筛出 43 个直接复核入口，保留 16 个已知机制的全部 17 处入口与赋值。[实验 86](experiments/86-full-detector-e2e/REPORT.md)已测试全部 43 个候选，31 个报警中 17 个严格匹配入口，机制命中 16/16。[筛选定义与边界](#authority-slot-writes) · [实验 75](experiments/75-authority-slot-writes/REPORT.md) |
| 7. 外部合约身份认证 | 被选中的外部合约凭什么为这项权益作证或支配资源？ | Taint 定版为 v28。[复核入口](experiments/94-taint-prompt-calibration/review.py) · [冻结裁决](experiments/97-generic-taint-replay/v28-registry213-fp-review.md) |
| 8. 鉴权恒放行（Detector A） | 本应限制身份或角色的检查能否实际拒绝不合资格的主体？ | **已实现，当前版本 v2。** registry_version 235 的 99 个生产源码包中，SMT 可编码 2,645/5,542 条显式检查（47.7%）。8 条恒放行检查及 7 个丢弃身份谓词的 modifier 产生 15 个 Taint 候选，按根因确认 4/4 个开发 GT。[实现入口](experiments/138-always-passing-auth-v2/detector.cjs) · [全库结果](experiments/138-always-passing-auth-v2/REPORT.md) |

外部合约身份认证的 v2 在同批 94 个项目中保留 8/10 个已知机制，候选入口从 96 增至 126。新恢复 025 BabySwap 的跨函数金额传播和 043 SafeMoon 的修饰器成功分支写入。新增 30 个入口的精度待核。[v2 结果](experiments/77-external-contract-identity/v2/REPORT.md) · [v1 误选归因](experiments/77-external-contract-identity/candidate-cause-review.md)

实验 79 在上述 126 个入口的全部 380 份证据包上实测 Decider。将「有疑点」和「证据不足」转交 Taint，得到 102 个待审入口，保留全部 8 个已命中根因，分流 21/57 个已知噪声。另有 3 个被分流的入口待裁决。[全量分流结果](experiments/79-decider-path-census/REPORT.md)

实验 80 仅对原 smoke 的 10 条观察改用中文版五选一。相同源码上，已知噪声从分流 2/5 提高到 5/5，但 GT 路径从保留 5/5 降至 1/5，暂不采用五选一直接剪枝。[配对小测](experiments/80-decider-zh-pattern-smoke/REPORT.md)

实验 81 逐一核对这 4 条 GT 的实际输入，并仅将三项正常定义改写为更直白的中文。10 条路由均未改变，4 条 GT 仍被原正常选项误剪。可见的局部检查与被授予资格、受影响对象或独立结算依据之间仍有缺口。[边界核对与配对结果](experiments/81-decider-pattern-boundaries/REPORT.md)

实验 82 单独检验 Taint 的确认能力，直接复用实验 77 v2 入选入口的冻结源码材料，跳过 Decider。66 回合已结束，4/10 个目标机制获完整确认，另 1 个部分命中。57 个对照中 1 个报警、30 个排除、24 个弃权、2 个未完成。[验证与逐案结果](experiments/82-external-identity-taint/REPORT.md)

实验 83 以相同模型和逐行相同的源码，验证入口内标注分支、接收地址和效果。严格命中 4/8→5/8，57 个对照报警 1→2、明确排除 30→36；两版至少部分命中均为 5/10。[配对验证](experiments/83-identity-task-builder/REPORT.md)

实验 84 给其余五个运行期家族和首次配置审计类各配一条 Taint 授权问题。24 份冻结证据包在两臂共完成 48 回合，运行期 GT 严格确认均为 5/10，首次配置 2/2 获得带部署前提的确认。明确裁决极性与入口归属后，12 个合法对照从 3 个报警降到 0 个，仍有 6 个弃权。已有运行期直接静态命中并集为 46/120，另有 1 个条件项。下一项验证是从实际静态候选自动补齐授权相关的中间证据，并在未参与调优的项目上测端到端覆盖。[家族结果及逐案矩阵](experiments/84-family-taint-replay/REPORT.md)

实验 85 已在五个开发项目上跑通六个运行期 Detector 的所有候选，24 个任务全部完成。严格入口 Precision 为 9/10，适用机制 Recall 为 6/6，按五项目全部运行期机制为 6/8。一次家族外报警对应单列的初始化 042。该次仅评估五个开发项目。[逐家族结果](experiments/85-detector-e2e/REPORT.md)

实验 86 已验完六个运行期 Detector 的全量冻结候选。94 个项目（公开子步骤沿用 83 个），360 个任务均有最终回执，98 个报警、177 个排除、63 个弃权、22 个截断。严格 Precision 46/98，直接适用机制 Recall 39/47，全库运行期 Recall 39/120。剩余报警有 19 项偏离家族目标，33 项待独立标注。[全量分项结果](experiments/86-full-detector-e2e/REPORT.md)

实验 87 将两个直接目标的输出上限单独提至 16,000，各复测一次。025 使用 1,508 个输出 token 后排除，078 使用 1,578 个后弃权。[复测用量与裁决](experiments/87-output-budget-replay/REPORT.md)

实验 88 将外部合约身份家族的 126 个归档入口拆为 352 项独立裁决，共享各入口的源码。056 开发样本一次返回全部 21 项，区分了转换器白名单与两端 Jar 身份。其余入口的风险判断和家族指标尚待实测。[设计、实测与局限](experiments/88-relation-taint/REPORT.md)

实验 89 给代扣业务指令 Taint 加入可信执行者按职责履职的约束，26 份原输入配对实测。该家族严格 Precision 8/14，机制 Recall 7/7，新增命中 008。只替换该家族后的六家族严格 Precision 47/99，适用机制 Recall 40/47，全库运行期 40/120；待独立复核的报警仍有 33 个。[逐项复核与统计](experiments/89-delegated-payer-trust/REPORT.md)

实验 90 改为一个入口一次请求，按 Detector 指出的地址复核并汇总，126 个入口共 138 个地址判断。056 实测仍确认两端 Jar，总用量从 15,809 降至 10,142 tokens；其余 125 个入口尚未推理。[接口与配对结果](experiments/90-entry-parameter-taint/REPORT.md)

实验 91 补跑了其余 125 个入口。全量机制 Recall 从 5/8 提高到 7/8，新增 056 和 057；严格入口 Precision 从 6/18 降至 8/30，已知对照报警从 2/57 增至 4/57。025 BabySwap 仍弃权。[全量配对验证](experiments/91-full-entry-parameter-taint/REPORT.md)

实验 92 的当前入口是 [review.py](experiments/92-authorization-effect-review/review.py)。在 19 个符合代码结构条件的入口上校准 Taint，复核修饰器执行顺序及地址选择的授权边界。全量严格 Precision 8/26，Recall 7/8，57 个冻结对照零报警（43 排除、14 待核）。18 个未登记报警仍需复核。[实验结果与限制](experiments/92-authorization-effect-review/REPORT.md)

实验 93 对这 126 个入口重新推理，逐参数分别记录授权依据、覆盖范围和独立效果。严格 Precision 6/12、机制 Recall 5/8，Pickle 和 Anyswap 退至待核，57 个对照新增 1 个报警。保留 92 为默认裁决器，可按入口查看两版依据。下一步需要核对已提供的下游消费者，以及最终裁决是否回答当前参数的同一项授权问题。[配对结果与逐案复核](experiments/93-evidence-judgment/REPORT.md)

实验 94 已在 registry 204 的 126 个冻结入口采用 v28 作为外部合约身份家族的[默认 Taint 裁决入口](experiments/94-taint-prompt-calibration/review.py)。全量严格 Precision 8/16（50.0%），仍命中实验 92 相同的八个入口及七个机制，57 个合法对照零报警，12 项待核、0 项不完整，025 正确指出缺计奖端实现。开发外 106 项严格匹配从 5/20 到 5/12；一个应予复核的未登记相邻入口被排除。[验收结果与限制](experiments/94-taint-prompt-calibration/REPORT.md)

[实验 95 留出对照](experiments/95-identity-prompt-holdout/REPORT.md)已冻结两版，并在 5 个调优外项目的 10 个手工候选入口上完成 26 次调用。v26 / v28 严格 Precision 分别为 4/4 和 3/4，入口 Recall 为 4/5 和 3/5，去重机制均为 3/4。Hybra 单池和批量入口对相同缺失依赖采用不同确认门槛；Shop 的报警翻转也出现在 v26 原样重复中。本轮未复现调优集上的增益。

[实验 96 直接实参消融](experiments/96-direct-argument-ablation/REPORT.md)在相同的地址、实参和源码证据上单独测试追加追问。首次两臂均判断正确 10/10，重复时追问臂将一项反向委托判为合法；三个留出项目的四个真实入口均无裁决变化。仅一项独立真实正例，尚未观察到额外问句的稳定增益。

[实验 97 全入口回测](experiments/97-generic-taint-replay/REPORT.md)逐项保留 v28 的证据，去掉全部定向追问后对 126 个入口重新实测。两版严格命中相同 8 个入口、7/8 个机制，通用版报警从 16 增至 22，严格 Precision 为 36.4%，合法对照均零报警。全量默认保留 v28。

[实验 98](experiments/98-babyswap-mining-evidence/REPORT.md)仅向 BabySwap 的 9 个入口补充事件版本计奖源码，保持两版原 prompt。通用版严格命中从 0/9 升至 9/9，v28 从 0/9 升至 7/9。v28 仍将两条指定输出量路径排除。

<a id="delegated-payer"></a>

### 既有代扣额度下的业务指令授权

记 `U` 为付款人，`S` 为向代币请求扣款的业务合约，`C` 为调用业务入口的人。`allowance[U][S]` 表示代币允许 `S` 在额度内从 `U` 扣款。审查业务入口时要问，`C` 凭什么让 `S` 为**这笔业务**动用 `U` 的资金？

- **Detector 的候选。** 公开可变入口能到达源码写定的同质化代币代扣，付款人可追溯到入口参数或其字段，且可识别的必经校验未将该付款人限定为当前调用者。每个入口计一次，保留付款人、扣款位置和调用路径。筛选无需读取链上额度。[冻结规则](experiments/70-delegated-payer-census/PROTOCOL.md)
- **Taint 的判断。** 核查这笔指令是否有授权依据。例如，订单中被扣款的 maker 是否签署了覆盖交易资产和数量的订单，或受信 Router 是否把上游已验证的用户传为付款人。这些合法代扣同样可以进入静态候选。023 Chainge 和 173 Yield 的指定路径由下游调用内容决定效果，另归受托执行研究。[合法对照](experiments/70-delegated-payer-census/REPORT.md) · [GT 范围](misc/planning/token-authorization-case-comparison.md)
- **已验证的范围。** 26 个静态候选中包含 004、008、026、055、077、095、166 的全部 8 个入口，166 占两个。94 个在研项目平均 0.28 个候选，单项目最多 4 个。已知缺口是本地构造结构体时可能丢失字段来源，Quixotic 的合法买单因此漏选，同项目 GT 卖单已入选。[逐入口匹配](experiments/70-delegated-payer-census/evaluation.json) · [逐项目计数](experiments/70-delegated-payer-census/results.json)

<a id="delegated-execution"></a>

### 受托执行 Detector（2026-11-22 调优结束）

2026-11-27 修订了 [C1 的研究定义](misc/planning/detector-families.md#c1-public-forwarding)。[实验 259](experiments/259-public-forwarding-authority/REPORT.md) 在 30 个冻结入口上验证了静态筛选和新终审。静态 r2 保留 24 个，覆盖 108 的全部 10 个报警入口。新终审按指定根因命中 1/5，108 在同一筛选下仍为 4/5。继续采用 108。

[实验 262](experiments/262-forward-authority-direction/REPORT.md) 已修正前置额度的授权方向，#24 单列。8 个已见入口中，分项终审命中 #18、#173，根因 Recall 2/5。#23 仍待核，另补同源码接口声明也未恢复。#36 的局部下游视图被误读为函数选择受限。

[实验 267](experiments/267-forward-holder-context/REPORT.md) 在这 8 个入口上只补了正常收款业务和持有人、提交者的区分。#23 仍待核，#24 单列。#18 转待核，#173 输出截断，端到端根因命中 0/5。采用 108 的选版结论持续有效。

本轮定版采用实验 71 v5 的静态筛选、SMT v2 和实验 108 的 Taint。按入口验收，Precision 为 7/10（70%），冻结目标入口 Recall 为 5/5（100%）。[定版记录](experiments/108-forward-recall-retest/entry-result-r220.md)

Yield 173 在只给模拟地址绑定时仍待核，人工补入下游源码后按 LP 额度根因命中。共享 Task Builder 现可从该入口的字段查询定位模拟返回实例，并沿编译器继承链自动带出实现。实验 105 实际交付 762 行源码，一次 Luna High 复核命中同一 finding。[实验 104 人工对照](experiments/104-yield-pool-evidence/REPORT.md) · [实验 105 自动任务](experiments/105-bound-implementation-task-builder/REPORT.md)

实验 71 v4 沿用 94 个项目，在 registry 204 新增 081 同版本执行器。按接口签名保留条件性调用后，原入口范围从 35 增至 37 个候选，结构路径从 80 增至 92 条。新增入口为 Decent UTB 的 `receiveFromBridge` 与带修饰器的 `swapAndExecute`。081 的原生币和 ERC‑20 两条路径分支条件相容，实际执行取决于执行器配置。新增执行器也作独立目标时共 39 个入口。旧五项业务分支继续匹配。056 在 v3 中仅保留转换器末帧。[v4 复测](experiments/71-forwarding-census/v4/REPORT.md) · [v3 复测](experiments/71-forwarding-census/v3/REPORT.md) · [v2 复测](experiments/71-forwarding-census/v2/REPORT.md)

实验 72 在单函数片段上实测了 Decisions API。人工准备的 16 道局部属性题中，两种选项顺序均答对事实的有 16/16，均同时选对证据行的有 15/16。接入静态程序自动出题后，两个函数的 4 个属性中仅 1 个在两种顺序下都答对值与证据。当前只记录旁路反馈；后续重点是备选生成和操作数级的证据核对。[原子能力与接入验证](experiments/72-decision-local-properties/REPORT.md)

实验 73 复用实验 71 v4 的 92 条冻结路径，按调用点和实参自动抽取局部验证条件。SMTChecker 证明 26 条不可达，10 条源码相容的相邻分支与 5 条登记业务分支全部保留。后续审查仍覆盖 37 个入口，证据缩至 66 条，其中 38 条局部相容、28 条未知。未知中有 12 条受冻结依赖限制，16 条未提取到可表达的条件。[实验 73](experiments/73-smt-path-feasibility/REPORT.md) · [逐路径结果](experiments/73-smt-path-feasibility/run-3/matrix.md)

registry 205 补入 Centrifuge M-04 同审计版本的 IERC4626。受影响的 5 条路径均已通过源码解析并提交求解，其中 3 条在转发前没有分支，2 条有尚未展开的 `auth` 修饰器。沿用其余 87 条结果后，28 条未知中剩 7 条受编译依赖限制，21 条没有提取到条件。[依赖来源与复测](experiments/73-smt-path-feasibility/centrifuge-imports/REPORT.md)

实验 74 在 registry 205 上重跑全部 92 条路径，将指定子调用成功、各层函数及最外层修饰器正常退出作为验证目标。61 条组合到了入口，26 条已知不可达仍全部排除，15 条保留对照均保留。最终 38 条条件相容、28 条未知，新增排除 0 条。Centrifuge 的 5 条均识别了调用后的失败检查，`mint` 与 `burn` 同时识别了继承的 `auth`。后续审查仍覆盖 37 个入口、66 条路径。[实验 74](experiments/74-smt-normal-return/REPORT.md) · [逐路径前后对照](experiments/74-smt-normal-return/run-1/matrix.md)

实验 71 v5 在 registry 204 的同一 94 个项目和 150 个单元上重扫，分别记录普通调用的接收地址、calldata 前四字节与其余 ABI 参数。4 个调用点获得固定前缀证明，候选由 92 条路径、37 个入口降至 82 条、30 个。叠加实验 74 在 registry 205 的 26 条冻结不可达证明后，送审规模由 66 条降至 56 条。原 5 项 GT 的见证、081 的两条条件性路径及 15 条保留对照均核验通过。[实验 71 v5](experiments/71-forwarding-census/v5/REPORT.md) · [冻结对照评估](experiments/71-forwarding-census/v5/run-1/evaluation.json)

实验 71 v5 已将 82 条筛选结果接入 SMTChecker，沿用 registry 205 的编译依赖和实验 74 的预算。76 条提交求解，重新证明 26 条不可达，最终保留 56 条路径、30 个入口。15 条对照、原 5 条 GT 见证和 081 的两条条件性见证均保留。[实际复跑评估](experiments/71-forwarding-census/v5/smt/run-1/evaluation.json)

SMT v2 复用 ALP 与 Pickle 的同版本依赖，补充虚派发和条件抽取后重新求解这 82 条路径。22 条未知全部转为条件相容，新增排除 0 条。原 5 条 GT 见证包含在 15 条全部保留的对照中，081 的两条条件性见证也保留。056 仍只匹配转换器末帧。[SMT v2 复跑报告](experiments/71-forwarding-census/v5/smt/v2/REPORT.md) · [逐路径评分](experiments/71-forwarding-census/v5/smt/v2/run-1/evaluation.json)

逐条核对这 56 条的源码执行流后，新增能证明必然回滚的路径为 0。现阶段沿用 SMT v2，后续关注 Detector 的候选质量。原 5 个 GT 加上 081，共对应 6 个入口、7 条登记核对路径。其余 49 条中，21 条来自 Revert Lend 的同一处路由调用，7 条是 ALP、Maia 的源码副本，5 条是 Centrifuge 转发固定入口选择器。去掉这 5 条的审计投影为 51 条、25 个入口，15 条保留对照均在。[逐路径执行流审计](experiments/71-forwarding-census/v5/smt/v2/execution-audit/REPORT.md)

实验 76 在冻结的 56 条上实现了固定选择器复核，保留 51 条、25 个入口，含全部 7 条 GT 见证和 15 条保留对照。再让 Decisions 判断入口是否要求直接调用者具有特定身份，两种匿名表示共实测 60 次，按预设门槛都没有额外分流。静态规则可以给 11 条路径、6 个入口附上明确的调用者身份条件。其中有两条必须保留的业务回调，因此这些身份信息适合交付 Taint 复核。[实验 76](experiments/76-post-smt-decision-screen/REPORT.md) · [两组实际响应与分流](experiments/76-post-smt-decision-screen/infix/results.json)

<a id="authority-slot-writes"></a>

### 鉴权地址的写入授权

记 `R =（存储实例，地址槽）`。当有状态操作用 `R` 核对调用者身份，改写 `R` 可以改变谁有权执行该操作。

- **Detector 的候选。** 找到这项身份校验，并从公开可变入口追到对同一个 `R` 的写入。新值须来自入口参数或调用者身份。跨合约调用按接收实例区分存储，无法确定接收实例时保留条件性路径。写入前缺少可证身份约束的运行期路径进入直接复核。可确认的首次设置或空槽写入转入初始化复核。仅凭一次性标志，仍需复核已有角色能否被改写。[筛选语义与初始化边界](experiments/75-authority-slot-writes/REPORT.md)
- **Taint 的判断。** 核对调用者在当前状态下是否有权指定新地址。两步交接要核对谁能提名，以及接受者是否与当前提名一致。写入受另一角色约束时，核查该角色的上游授权依据及赋值路径。[交接与写入对照](experiments/75-authority-slot-writes/reference.json)
- **已验证的范围。** 94 个项目共 159 个结构候选，其中 43 个进入直接复核，平均每项目 0.46 个，最多 4 个。16 个已知 GT 机制的 17 处入口与赋值全部保留。Spartan 的 20 条错误构造路径全部退出。原先 13 个初始化相关入口均标记初始化复核，其中 12 个同时保留直接复核。[逐项目计数与 GT 匹配](experiments/75-authority-slot-writes/results.json)

## GT 范围与分类研究

registry 235 的相近函数授权参照已完成逐 GT 范围复核。22 个直接候选中 10 个位于实际未覆盖的 61 项内，含 8 项越权及 2 项合法调用受阻。适合从可迁移的单项检查建立函数关系审计候选，未运行新 Detector。[实验 144](experiments/144-paired-function-authorization-scope/REPORT.md)

[实验 145](experiments/145-pair-retrieval/REPORT.md) 已在上述十份源码上完成每臂每案 5 对的检索。论文特征重建基线找回直接参照 0/10，对象与主体对齐版为 1/10，仅 INIT。两臂对 yAxis 均优先选中共缺门禁的策略增删。十项属于开发回顾，现有家族正式覆盖继续按原评估计。

[实验 146](experiments/146-chiral-path-retrieval/REPORT.md) 已修正调用路径、存储键和价值流提取。同十案每案五对，新整入口摘要找回 INIT（1/10），按局部路径最高分为 0/10。前十分别为 3/10 和 1/10。已构造逐对语义筛选请求，尚无模型评估结果。

[实验 151](experiments/151-pair-evidence-levels/REPORT.md) 将相近函数的 12 个已覆盖机制与 10 个未覆盖机制用同一尺度分层。最严格层分别为 8/12、1/10；已覆盖组内有六项在位 owner 改写。

[实验 153](experiments/153-pair-level3-census/REPORT.md) 对 registry 236 的 166 个机制重找第③层参照。更正后 16 项达到门槛，含未覆盖集合中的 4/61。原三项外增加 Centrifuge。TraitForge 为②，NFT 在下游对业务合约执行的授权超出当前 Detector 的定义。低候选预算下的实际检出待测。

[实验 176](experiments/176-common-write-pairs/REPORT.md) 已将共同写入作为源码筛选规则运行。31 个合约平均 18.71 对，每合约前二完整找回 7/16 个既定参照，四个历史未覆盖项中找到 Maia BranchPort。INIT 排第 3，yAxis 两个入口分别排第 23、30，Centrifuge 未入榜。

registry 203 保留 153 个去重机制、173 条登记 finding。初始化抢跑作为审计类单列，共 33 个机制、49 条 finding。其余 120 个机制、124 条 finding 用于运行期形式化分类。按具体 finding 区分首次抢占与可重复的运行期重写。[范围与边界](misc/planning/gt-detection-paths.md#first-configuration)

F1 v2「同一关键状态的写入授权不一致」用于对照 GT，当前处于逐案复核阶段。55 个候选机制涉及 59 条 finding，其中直接依据 36 个机制、40 条 finding，条件待核 19 个机制、19 条 finding。范围内另有 65 个机制、65 条 finding 留给用户分类。[工作定义与总表](misc/planning/gt-detection-paths.md#f1-definition) · [候选逐案代入](misc/planning/gt-authorization-bindings-v2.md) · [待分类清单](misc/planning/gt-detection-paths.md#unclassified)

排除两个固定 Pattern 后，对原 F1 队列的 49 个机制完成了源码参照初筛。按“可比路径实际落实了 GT 所缺的同一项授权”检视，19 项有直接参照，5 项有参照但实例或适用条件待核，11 项的两路授权是否可比待核，14 项的现有对照不支持。其中原列直接依据的 32 项保留 19 项。013 GYM 的普通存款验证到账，代记账所缺的 Bank 身份检查未在同类记账路径中找到。逐案裁决以工作表内的源码为依据。[49 项对照与判断依据](misc/planning/f1-review-after-fixed-patterns.md)

逐案审查 041 SafeMoon 时，整理了 15 个机制作为横向参照。6 项涉及代币或份额入口的扣款授权，其中 142 和 143 共享一种实现设计。非 ERC-20 的池内份额仍待划界。另有 7 项归入既有代扣额度下的业务指令授权，023 Chainge 和 173 Yield 留作受托执行权限研究的对照。收款人和业务权益的归属用于说明影响。[代币扣款与委托授权的 GT 对照](misc/planning/token-authorization-case-comparison.md)

就公开子步骤而言，实验 67 在 83 个项目的目标合约及其基类中得到 68 个候选，平均每项目 0.82 个。实验 68 对全部 120 个在研机制复核，已确认 8 个可由公开父子入口的差异直接解释。冻结候选实际带出其中 7 个，另 1 个 Spartan 位于选材之外。Malt 需要后续解除质押的证据，单列为条件项。[候选工作量](experiments/67-public-substep-frequency/REPORT.md) · [逐案覆盖与边界](experiments/68-public-substep-gt-scope/REPORT.md)

## 历史实验口径

下列数字属于各次实验的冻结口径。当前归属以本页上方的分类总表为准。

| 实验 | 已确定的结论 |
|---|---|
| [63 · 两条规则的并集](experiments/63-authorization-rule-union-audit/REPORT.md) | 在 registry 203 上，同对象对照（R1）与授权依据写入（R2）可解释 93/153 个去重机制、107/173 条登记 finding。 |
| [64 · 并集之外的机制](experiments/64-residual-gt-classification/REPORT.md) | 对剩余 60 个机制、66 条 finding 完成归类。其中业务配置占 14 个机制、20 条 finding，是实验 65 的完整复核范围。 |
| [65 · 业务配置的决定权](experiments/65-config-decision-audit/REPORT.md) | 14 项复核中，1 个机制是 R1 漏计，扩展 R2 独立增加 5 个机制。沿用其他样本的冻结裁决，主口径合计 99/153 个机制、115/173 条 finding。 |
| [66 · 写入频率](experiments/66-shared-scalar-frequency/REPORT.md) | 88 个入样项目中，313/1,046 个可变入口直接写共享标量；在 38 个不带 modifier 的非初始化直接选值候选中，23 个实际执行调用者检查。 |

## 其他接续入口

- [执行路径拒绝 Detector 的研发归档](misc/planning/history/2026-12-02-execution-path-rejection.md)。
- 如需恢复此前的 Atomic Binding Replacement 工作，从[实验 61 接续说明](experiments/61-atomic-binding-replacement-task-builder/CONTINUE.md)读取已冻结的任务与待验证事项。
- 指定实验从[实验索引](experiments/README.md)按编号进入。实验 01–62 的历次进展、当时的下一步和旧运行入口见[原接续页归档](misc/planning/history/2026-11-18-CONTINUE-through-62.md)。
- **跨设备恢复**：本次交接时，当前 Git 提交 `ab37d2b6e` 收录至实验 26。实验 27–65 位于此工作区的 `experiments/`，尚未由该提交收录。转移工作前请核对所需目录、上游输入及其归档或提交位置。
