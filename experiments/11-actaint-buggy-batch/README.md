# ACTaint 全量测试案例检测

- 2026-11-06 当前：用户授权将剩余15案26份候选按准确源码复核建议统一落地，ACTaint本轮评估完成。有效入口 `results/20261106-actaint-remaining26-final-human-resolution-v1`：3份报告关联已有且已命中的GT，不重复计TP；22份记为权限类FP；BTC2X `distributeToken` 的算术下溢作为真实非权限漏洞移出权限指标。最终176GT/TP100/FN76/FP报告136，Precision 42.37%、Recall 56.82%、F1 48.54%，TP+FN=GT；全部待复核队列归零。未新增GT，原始检测、Judge、源码、旧裁决与证据保持，0新增模型/检测/Judge/PoC。下文为历史。

- 2026-11-06 当前：用户确认 EtherCartel `seedMarket` 首次全局市场种子应由项目方决定，新增 `AC-INIT-MARKET-01`、关联 ACTaint F-2并归“首次配置抢占”；原V-1及持续配置覆盖标签保持。有效入口 `results/20261105-ethercartel-seedmarket-human-gt-v1`。全量176GT/TP100/FN76/FP报告114，本案2GT/2TP/0FN并结案。成立需实际实例暴露非原子首次配置窗口并以非零种子抢占；原子合法seed不可插入，历史窗口与损失未知。F-2原报告命中权限根因，极端参数DoS是源码复核影响。剩15案26报告、25组/26子项；下一项RG-019/RU-019 BTC2X `distributeToken`。源码、目标范围、旧检测/Judge和其他裁决保持；0新增模型/检测/Judge/PoC。下文为历史。

- 2026-11-05 当前：用户确认 Yield `PoolRouter._route` 的跨用户 LP allowance 消耗风险纳入 GT，追加 `AC-ROUTER-ALLOWANCE-01`、关联 ACTaint F-9，并归“未经授权的资产处置”；原 M-07 与“公开子步骤流程绕过”分类保持独立。有效入口 `results/20261105-yield-router-allowance-human-gt-v1`。全量 175GT/TP99/FN76/FP报告114，本案2GT/1TP/1FN；F-9 为TP、M-07仍FN，另6条 Yield 候选待审。F-9 原文只报告任意 Pool calldata 根因，完整 LP allowance 盗取链由源码复核建立并在 impact coverage 中区分。剩16案27报告、26组/27子项，下一优先 RG-084/RU-088 EtherCartel.seedMarket。源码、目标范围、旧检测/Judge和其他裁决保持；0新增模型/检测/Judge/PoC。下文为历史。

- 2026-11-05 当前：用户澄清“确认 F-9，追加重锁 GT，然后看下一条”，已在spartan-m3追加AC-THIRD-PARTY-RELOCK-01并关联F-9，事务20261105-spartan-third-party-relock-v1。当前入口 `experiments/11-actaint-buggy-batch/results/20261105-spartan-third-party-relock-human-gt-v1`，阅读RESULTS.html、review.json、NEXT-CANDIDATE.html及同名-validation.json。仅新增1GT/1TP，全量174GT/TP98/FN76/FP报告114；本案2GT/1TP/1FN，原M-03仍FN，M-04旧收益结算问题未纳入。正锁期、有效成功代存及受害者已有仓位条件明确，不依赖零金额成功，不声称直接盗取本金或历史利用。F-1/F-3/F-6保持待审，人工分类与源码不变。剩16案28报告、27组/28子项，按优先七组继续RG-049/RU-051 Yield PoolRouter._route（yield-m7/F-9）；下游LP授权消费是本次源码核查推导，原报告仅有任意calldata根因，尚未确认或新增Yield GT。三个活动指针及Spartan覆盖更新，旧检测/Judge和其他人工裁决、非AC清单保持；0新增模型/检测/Judge/PoC。下文为历史。

- 2026-11-05 当前：用户确认Gondi原H-01与ACTaint F-1合为一个GT并更新标记，已在gondi-m10追加统一H-01，事务20261105-gondi-h01-unified-v1。当前入口 `experiments/11-actaint-buggy-batch/results/20261105-gondi-h01-unified-human-gt-v1`，阅读RESULTS.html、review.json及同名-validation.json。仅新增1GT/1TP；队列错归属与APR截断作为同一lender授权失效的两个条件影响，不重复计数。F-1已报告授权缺口与APR，未报告完整队列影响，impact_coverage如实保留。原M-10及其FN、Gondi H-03和全部其他GT保持；本案2GT/1TP/1FN，全量173GT/TP97/FN76/FP报告114，不另叠加legacy extra_tp。原始出处与官方修复补丁节选、原Judge冻结Hash上下文只作评估附件，待测源码和人工分类不变；原PR不可访问，未假称拿到完整fixed。待复核16案29报告、28组/29子项；按优先七组继续RG-039/RU-040 Spartan SynthVault.depositForMember（spartan-m3/F-9），其余代理建议未自动准入。三活动指针及Gondi覆盖更新，旧检测/Judge和其他人工决定、非AC清单保持；0新增模型/检测/Judge/PoC。下文为历史。

- 2026-11-05 当前：用户承接releaseCoin候选说明确认“加入 GT，并加入对应的分类。然后展示下一条。”，已追加AC-REWARD-RELEASE-01，归公开子步骤流程绕过。当前入口 `experiments/11-actaint-buggy-batch/results/20261105-gfa-reward-release-human-gt-v1`，阅读RESULTS.html、review.json及同名-validation.json；GT/分类事务均为20261105-gfa-reward-release-v1。GFA原三条GT与命中保持，本案4GT/4TP/0FN、全部候选结案；全量172GT/TP96/FN76/FP报告114，仅新增1GT/1TP，不另加legacy extra_tp。直接清账不付款，需正数有效待领取权益及可扣减计数，清账不恢复remain；不声称攻击者获得代币或该路径曾被历史利用。待复核17案30报告、29组/30子项。继续优先七组中的RG-023/RU-023 Gondi MultiSourceLoan.mergeTranches（gondi-m10/F-1）；RU-019等队列中其他候选仍保留未裁决，不因选取优先项而跳过统计。三活动指针及GFA覆盖更新；源码、旧检测/Judge、其他人工决定、非AC清单保持；0新增模型/检测/Judge/PoC。下文为历史。

- 2026-11-05 当前：用户确认GFA Reward.generateReward（RG-015/RU-015/F-3）为TP并要求新增GT，封存事务追加AC-REWARD-GENERATION-01，归公开子步骤流程绕过。当前入口 `experiments/11-actaint-buggy-batch/results/20261105-gfa-reward-generation-human-gt-v1`，阅读RESULTS.html、review.json和同名-validation.json。GT/分类事务均为20261105-gfa-reward-generation-v1。原V-1/F-2与AC-CONFIG-REWARD-01/F-1命中、所有旧GT内容和源码保留；全量171GT/TP95/FN76/FP报告114，本案3GT/3TP/0FN。按canonical GT仅增加1TP，不另叠加legacy extra_tp。真实记录与正确配置下仍可跳过主代币生成间隔及可信价格；释放受remain封顶，受益人不变，领取另受业务与库存条件限制，未核实历史损失。当前待复核18案31报告、30组/31子项，下一组RG-016/RU-016 Reward.releaseCoin/F-4，尚未裁决；32组代理建议仍是冻结历史，其余建议未自动准入。三活动指针及本案结果覆盖已更新，原始检测/Judge、其他人工决定及非AC清单保持；0新增模型/检测/Judge/PoC。下文为历史。

- 2026-11-05 当前：用户确认GFA Reward.init（RG-014/RU-014/F-1）为TP并要求新增GT，已通过封存事务追加AC-CONFIG-REWARD-01，归既有配置的未授权覆盖。当前入口 `experiments/11-actaint-buggy-batch/results/20261105-gfa-reward-config-human-gt-v1`，阅读RESULTS.html、review.json和同名-validation.json。GT事务与分类事务均为20261105-gfa-reward-config-v1；保留原V-1及其F-2命中、公开子步骤绕过标签和全部源码。全量170GT/TP94/FN76/FP报告114；本案2GT/2TP/0FN，F-3/F-4仍待确认；按GT去重只新增1TP，不另叠加legacy extra_tp。已有waitRelease不清除，参数可恢复但可再次覆写，Reward._mainPair覆盖不改变主代币交易对，不要求首次初始化窗口，未核实历史损失。当前待复核18案32报告、31组/32子项；下一组RG-015/RU-015 Reward.generateReward（F-3）。32组代理建议仍为冻结历史，不将其余建议自动准入。三活动指针及本案结果覆盖已更新，旧检测/Judge/其他人工决定和非AC清单保持；0新增模型/检测/Judge/PoC。下文为历史。

- 2026-11-05：剩余32组/33子项/33报告（18案）已由3位GPT-6.1 Sol Max子代理并行核查、主代理复核，建议入口 `experiments/11-actaint-buggy-batch/results/20261105-remaining-candidates-agent-review-v1/RESULTS.html`。结果：6组建议新AC、3组已有GT关联、21组FP（22报告）、1组非AC、1组EtherCartel权限意图待证；完整主张/函数/162段逐字证据在同目录reviews.json及REVIEW-METHOD.txt。仅建议、尚未应用；正式human/pending指针仍是BabySwap裁决版，全量GT169/TP93/FN76/FP报告114不变。没有新检测/Judge CLI/PoC，不自动新增GT、改分类或覆盖人工决定。下一步优先复核6组新AC与EtherCartel；不能把本建议表当成已生效统计。

- 2026-11-05 当前：[BabySwap固定Router转发FP裁决](results/20261105-babyswap-delegation-human-fp-v1/review.json)、[有效复核清单](results/20261105-babyswap-delegation-human-fp-v1/RESULTS.html)。用户接受fallback到固定normalRouter为正常机制，RG-012/F-1记FP；不据此泛化全部delegatecall安全。原伪工厂挖矿V-1仍FN，全量169GT/TP93/FN76保持，FP报告114。剩18案33报告、32组/33子项，下一组RG-014 Reward.init尚未裁决。原数据集/源码/分类、历史Judge、其他人工裁决及非AC清单保持，0新模型。下文为历史。

- 2026-11-05 当前：[Chainge持久无限授权GT](results/20261105-chainge-allowance-human-gt-v1/review.json)、[有效复核清单](results/20261105-chainge-allowance-human-gt-v1/RESULTS.html)。用户确认RG-011/F-1纳入AC-ALLOWANCE-01，归未经授权的资产处置；原V-1与F-2命中保持。本案2GT/2TP/0FN，全量169GT/TP93/FN76，FP报告113；仅新增1GT/1TP，不另加legacy extra_tp。保留建权交易成功、受保护余额及代币执行条件，未核实历史利用/损失，未运行PoC。剩19案34报告、33组/34子项，下一组RG-012尚未裁决。原输入、源码、历史Judge、其他裁决及非AC清单保持，0新模型。下文为历史。

- 2026-11-05 当前：[SELLC swapSell人工FP裁决](results/20261105-sellc-swapsell-human-fp-v1/review.json)、[有效复核清单](results/20261105-sellc-swapsell-human-fp-v1/RESULTS.html)。用户要求RG-010/F-2因未建立明确利用路径先计FP，可随新证据另存版本重开；通用AMM推演不等于项目利用实测，也不将本裁决写成绝对安全证明。SELLC当前候选闭合，1GT/0TP/1FN/2FP，原sell漏报及F-1既有FP保持。全量168GT/TP92/FN76，FP报告113；剩20案35报告、34组/35子项，下一组RG-011 MinterProxyV2.swap尚未裁决。原始记录、数据集/源码/分类、其他人工裁决及非AC清单保持，0新模型。下文为历史。

- 2026-11-05 当前：[SELLC公开登记FP裁决](results/20261105-sellc-listing-human-fp-v1/review.json)、[有效复核清单](results/20261105-sellc-listing-human-fp-v1/RESULTS.html)。用户确认RG-009/F-1 addLiquidity按提供资产、完成加池后登记的公开上币流程判FP；只落实本条人工判断，不把经济成本推广为通用授权标准。原sell库存兑付GT仍FN，swapSell/F-2仍候选。全量168GT/TP92/FN76，FP报告112；剩21案36报告、35组/36子项，下一组RG-010。原始记录、全部源码、其他裁决和非AC清单保持，0新模型。下文为历史。

- 2026-11-05 当前：[ALP Unoswap FP裁决](results/20261105-alp-unoswap-human-fp-v1/review.json)、[有效复核清单](results/20261105-alp-unoswap-human-fp-v1/RESULTS.html)。用户确认pools自由选择属于设计，协议无需执行交易对准入约束，因此RG-008/F-4原权限主张判FP；未确认的额外逻辑风险不反称原报告已证明漏洞。全量168GT/TP92/FN76保持，FP报告111。ALP权限候选清空，本案2GT/1TP/1FN/5FP，原V-1漏报及独立的F-2非权限条件风险保持。剩21案37报告、36组/37子项，下一组RG-009。原数据、源码与其他裁决保持，0新模型。下文为历史。

- 2026-11-05 当前：[ALP Clipper非权限范围裁决](results/20261105-alp-clipper-nonac-scope-v1/review.json)、[有效复核清单](results/20261105-alp-clipper-nonac-scope-v1/RESULTS.html)、[非权限风险清单](results/20261105-alp-clipper-nonac-scope-v1/non-access-control-findings.json)。RG-007/F-2按用户判断单列为非权限条件性输出结算风险：公开调用/自选交易所是功能设计，潜在存量ETH消耗来自未核对实际输出；真实性和实际危害尚未确认，不将后续攻击推导冒作原报告内容。不新增AC GT、不计权限FP；仍168GT/TP92/FN76/FP110。非权限清单7报告/6根因含本条条件风险，剩22案38报告、37组/38代码子项；下一组RG-008同案F-4尚未裁决。全部原数据与其他判断保持，0新模型。下文为历史。

- 2026-11-05 当前：[五份已有GT跨案例关联](results/20261105-existing-gt-cross-case-associations-v2/CROSS-CASE-ASSOCIATIONS.html)、[有效复核清单](results/20261105-existing-gt-cross-case-associations-v2/RESULTS.html)、[按GT身份去重证明](results/20261105-existing-gt-cross-case-associations-v2/affected-gt-dedup.json)。MIMO初始化、PoolTogether drawManager、Vader两份lockUnits和一份listAnchor报告已关联四个已命中的GT主身份，不重复计TP；全量仍168GT/TP92/FN76，FP报告110。全部数据集/源码、原Judge及来源案例自有GT命中/漏报保持，保留原初始化窗口等条件与原报告边界。待复核剩22案39报告、38组/39代码子项，已有GT关联待办0。历史Curves关联仍保留；0新模型。下文为历史。 证据坐标v2另修正MIMO末尾空行的行号边界，原人工决定、引文及v1历史保持。

- 2026-11-04 当前：[九项目初始化GT与完整关联](results/20261104-remaining-initializers-human-review-v1/INITIALIZATION-ADMISSIONS.html)、[有效复核清单](results/20261104-remaining-initializers-human-review-v1/RESULTS.html)、[逐次准入记录](results/20261104-remaining-initializers-human-review-v1/sequential-admissions.json)。按用户确认的项目级粒度，为NOVO、LEVUSDC、XBridge、Malt、NFTX、RabbitHole、Rubicon、HPAY、Astrid各新增一条GT，10组报告/11处入口只增加9GT/9TP，归首次配置抢占。全量168GT/TP92/FN76，FP报告队列110；原GT命中/漏报保持。保留实际业务实例非原子初始化窗口、实现锁定及各案调用/影响条件，未证实历史窗口、利用或损失。原始检测、Judge、全部源码与其他裁决保持，Malt依赖只作评估附件。剩24案41报告、40组/41代码子项，另Vader3条已有GT关联；同模式新GT确认清空，MIMO及PoolTogether已有GT关联仍待办。0新模型。下文为历史。

- 2026-11-04 当前：[Holograph统一GT与完整关联](results/20261104-holograph-initialization-family-human-review-v1/HOLOGRAPH-INITIALIZATION.html)、[有效复核清单](results/20261104-holograph-initialization-family-human-review-v1/RESULTS.html)、[初始化剩余候选](results/20261104-holograph-initialization-family-human-review-v1/INITIALIZER-CANDIDATES.html)。新增AC-INIT-HOLOGRAPH-01，19组报告/21代码点统一关联，仅新增1GT/1TP；归首次配置抢占。全量159GT/TP83/FN76，FP报告队列110；Holograph本案2GT/1TP/1FN，原M-01保持漏报，F-6和F-12仍候选。实际业务实例的非原子初始化窗口是必要条件，已核实的标准Genesis/Factory原子部署受保护，未证实历史窗口或损失。完整源码和原Judge冻结，固定提交部署证据仅进入评估附件。剩31案51份报告、50组/52子项，另Vader3条已有GT关联；0新模型。其他项目既定GT粒度不变。下文为历史。

- 2026-11-04 当前：[ALP初始化准入](results/20261104-alp-initializer-human-review-v1/review.json)、[当前队列](results/20261104-alp-initializer-human-review-v1/RESULTS.html)与[首次配置专项清单v2](results/20261104-initializer-candidate-survey-v2/INITIALIZER-CANDIDATES.html)。新增AC-INIT-STABLECOIN-01，归首次配置抢占（13案）；GT158/TP82/FN76/FP110，本案原V-1仍FN，扩展后1TP/1FN。剩余34同模式代码点/31报告/12案，其中32点待新GT确认、2点对应已有MIMO/PoolTogether GT；MIMO标准工厂原子初始化。专项逐条给出完整函数、SHA、首次状态条件和边界；另列3广义初始化点、HPAY辅助入口和不同机制，不批量改判或新增其他GT。v2补齐MIMO既有GT核对，v1保留。全量待复核仍31案70报告、69组/73子项，Vader另3关联；0新模型，全部旧源码及裁决保持。下文为历史。

- 2026-11-04 当前：用户确认RG-005 GymVaultsBank.claimUserBnbReward的权限控制主张为FP，理由为收益及复投权益归原用户、分润遵循既定规则，原报告未建立第三方结算造成越权经济损害；不宣称整个函数绝无其他风险。当前入口 `results/20261104-gym-public-settlement-human-fp-v1`（相对实验11），独立校验同名-validation.json。GYM结案3GT/3TP/0FN/1FP；GT157/TP81/FN76保持，FP队列110。剩31案71报告、70组/74子项，Vader另3条已有GT关联，legacy34案74份；非权限6报告/5根因保持。原Judge、全部GT和历史人工裁决冻结，数据集/分类/源码不变，0新模型。下一条RG-006/RU-006为ALP / StableCoinVault.initialize，尚未裁决；父类构造函数已禁用实现合约初始化，需区分代理的独立存储状态。下文为历史。

- 2026-11-04 当前：[复核清单](results/20261104-gym-bank-initializer-human-review-v1/RESULTS.html)、[Bank人工准入](results/20261104-gym-bank-initializer-human-review-v1/review.json)、[校验](results/20261104-gym-bank-initializer-human-review-v1-validation.json)。新增AC-INIT-BANK-01并归首次配置抢占，保留同案SinglePool、原V-1及各标签依据；全量157GT/TP81/FN76/FP109，本案3GT/3TP/0FN。首次配置抢占仍12案；剩32案72报告、71组/75子项，Vader另3份已有GT关联。下一条RG-005是claimUserBnbReward的第三方结算主张，尚未裁决。原源码、检测目标、Judge与历史人工决定保持，0新模型。下文为历史。

- 2026-11-04 当前：[逐组清单](results/20261104-gym-singlepool-initializer-human-review-v1/RESULTS.html)、[人工准入](results/20261104-gym-singlepool-initializer-human-review-v1/review.json)、[校验](results/20261104-gym-singlepool-initializer-human-review-v1-validation.json)。用户确认GymSinglePool初始化抢占，新增GT AC-INIT-SINGLEPOOL-01并归首次配置抢占，保留原V-1、原分类与未原子初始化等条件；全量156GT/TP80/FN76/FP109，本案2GT/2TP/0FN。剩32案73报告、72组/76子项，Vader另3份已有GT关联待办。下一组RG-004为独立GymVaultsBank.initialize，尚未准入；0新模型，旧检测/Judge冻结。下文为历史。

- 2026-11-04 当前：[复核清单](results/20261104-curves-h4-cross-case-match-v1/RESULTS.html)、[人工关联决定](results/20261104-curves-h4-cross-case-match-v1/review.json)、[校验](results/20261104-curves-h4-cross-case-match-v1-validation.json)。RG-002 curves-h5/F-1已按用户确认关联同源码的已有H-04，不重复计TP、不计为H-05命中；GT155/TP79/FN76/FP109保持。剩32案74报告、73组/77子项，Vader另3份已有GT关联待办；非权限清单6报告/5根因不变。下一组RG-003 GymSinglePool.initialize尚未研判；整体GT共享迁移未执行，0新模型调用。下文为历史。

- 2026-11-04 当前逐组复核：[清单](results/20261104-curves-zero-withdraw-nonac-v1/RESULTS.html)、[上一组范围判定](results/20261104-curves-zero-withdraw-nonac-v1/review.json)、[校验](results/20261104-curves-zero-withdraw-nonac-v1-validation.json)。RG-001零金额提现已单列为原审计M-04对应的范围外业务逻辑漏洞，采用用户分类意见及继续流程，实际核验者为Codex，未冒称显式人工利用确认。GT155/TP79/FN76/FP109保持；非权限清单6报告/5根因。剩33案75报告、74组/78子项，另Vader3份已有GT关联待办。下一组RG-002是curves-h5/F-1的setCurves，与同源码curves-h4/H-04一致；仅记录关联候选，尚未改第二组GT归因。0新增模型调用。下文为历史。

- 2026-11-04 当前：[22段处理后的复核清单](results/20261104-remaining22-test-scope-v1/RESULTS.html)及[独立验证](results/20261104-remaining22-test-scope-v1-validation.json)。18段删除777行，4段Yield代码因原始Oracle实际依赖而按用户确认保留为编译/上下文依赖，全部22段排除独立目标；未分类mock/test目录段0。GT155/TP79/FN76保持，Yield/F-4旧FP列范围外，FP109；候选仍34案76报告、75组/79代码子项，Vader另3份已有GT关联待办。新输入及检测入口 `input_bundle_v2.py` / `batch_runner_v3.py` 实施hash/坐标绑定及派发前范围核查，见[范围协议](evaluation/protocol-target-scope-v1.json)。普通源target_scope显式为null；有仅依赖角色的源不能用旧适配器静默忽略。零模型静态预检验证67个编译声明、4个依赖排除、17个图分析目标；322项及35项subtests、36项定向检查通过。未运行模型检测或Judge，旧输入/结果/失败/裁决冻结；真实新检测仍需新快照、计划和独立预算。下文为历史。

- 2026-11-04 当前：[清理Mock后的复核清单](results/20261104-holograph-yield-mock-scope-v1/RESULTS.html)、[复盘](results/20261104-holograph-yield-mock-scope-v1/REPORT.txt)及[独立验证](results/20261104-holograph-yield-mock-scope-v1-validation.json)。已按用户确认清理Holograph五段、Yield一段，统一排除11条候选及同源4条旧FP，保留原始实验；这是范围投影，未重新检测。现34案76份报告、75组/79代码子项，另有Vader3份已有GT关联待办。GT155/TP79/FN76保持，FP队列110，非权限清单保持。保留代码编译等价与GT重绑通过，305项及35项subtests、定向14项通过，0新模型。源码路径盘点另有5案6文件22个mock/test段待用途核查，不自动删除，见报告附件；入库与实验准备规范已要求单独核对目标范围。下文日期相同的旧统计均是历史快照。

- 2026-11-04：[剩余87份报告的归并清单](results/20261104-unreviewed-root-grouping-v1/RESULTS.html)已完成，见[说明](results/20261104-unreviewed-root-grouping-v1/REPORT.txt)及[独立校验](results/20261104-unreviewed-root-grouping-v1-validation.json)。34案87份报告去重为86张复核卡，唯一跨案例重复为TraitForge H6/M17的EntropyGenerator批次写入；4张旧复合卡各包含两个独立实现，展开共90个代码复核子项。Holograph占31份报告/33个子项；全量11个Mock路径子项仅提示范围待核查，未执行排除。按源码SHA、函数范围和原根因主张绑定，保留全部原报告，不按同类模式直接合并。只建立人工复核视图，GT155、TP79/FN76、FP114、原人工结果和未确认状态保持，0新模型/检测/Judge调用；manifest新增pending_root_grouping_v1索引，不切换有效人工裁决指针。

- 2026-11-04：第5步screen新增[范围判定协议v2](evaluation/protocol-screen-scope-v2.json)及[提示词v7](evaluation/prompts/screen-local-read-v7.txt)，后续新运行使用 `judge_local_read_v8.run_prepared`。在原有possible_tp/fp之外增加non_ac_vulnerability（其他类型漏洞，待人工确认），单独输出 `non_ac_vulnerability.json` 和 `screen-review.json`，不会自动转为FP、排除指标或加入GT。判据新增业务意图、资产/既有权益归属、原报告主张与新发现的区别、最小修复及小额反例、费用/时间/回退条件。仅提炼人工研判的方法，不向prompt写入案例ID、GT或预定答案。110项定向检查通过，见[离线报告](results/20261104-judge-scope-threeway-v1/REPORT.txt)。既有Judge、当前人工队列、155GT和TP79/FN76全部冻结；未重评87份剩余报告，0新模型调用。旧batch汇总器不自动改路由；新入口按三类原生队列保存结果，并须单独授权任务预算。

- 2026-11-04：Vault.depositForMember已按用户决定单列为权限范围外的奖励记账/存款计时漏洞，见[当前结果表](results/20261104-vader-vault-clock-out-of-scope-v1/RESULTS.html)、[范围外清单](results/20261104-vader-vault-clock-out-of-scope-v1/NON-ACCESS-CONTROL.txt)和[校验](results/20261104-vader-vault-clock-out-of-scope-v1-validation.json)。H14/F-39、M11/F-36为同一根因两份报告；不纳入权限控制GT，也不计FP。GT155、TP79/FN76、FP114保持，0新模型/tokens，原始结果及数据集保持。范围外累计5份报告/4个根因。Vader待确认的新GT根因已清零，余3份报告仅待跨案例已有GT关联；其他34案87条未复核。legacy队列共37案/90条，不能将其全称作未确认新漏洞。整体GT共享修复尚未实施。下文为历史。

- 2026-11-04：用户确认独立 `Vader.transferTo` 入口纳入GT，见[当前结果表](results/20261104-vader-token-origin-human-review-v1/RESULTS.html)、[报告](results/20261104-vader-token-origin-human-review-v1/REPORT.txt)和[验证](results/20261104-vader-token-origin-human-review-v1-validation.json)。参考 `AC-VADER-ORIGIN-01` 在三个同源码案例各登记一次，本次协议去重1个根因；当前155GT、TP79/FN76/待定0。保留受害者交互、余额、手续费为零或中间合约可支付、Utils及发行逻辑成功和项目主动接受风险的限定。USDV及其他旧GT、人工作出的裁决、原始模型材料、源码和分类保持，0新模型/检测/Judge及tokens。GT外队列37案/92条：其他34案87条未复核，Vader5条已源码复核，其中3条是跨案例已有GT关联缺口，2条对应最后一个待确认额外根因Vault.depositForMember。整体GT共享迁移仍未实施，案例级与协议去重指标分开。下文为历史。

- 2026-11-04：用户确认 `USDV.transferTo` 纳入GT，见[当前结果表](results/20261104-vader-usdv-origin-human-review-v1/RESULTS.html)、[报告](results/20261104-vader-usdv-origin-human-review-v1/REPORT.txt)和[验证](results/20261104-vader-usdv-origin-human-review-v1-validation.json)。参考 `AC-USDV-ORIGIN-01` 在三个同源码案例各登记一次，新增3个案例级TP；本次按协议去重仅1个漏洞点。当前152GT、TP76/FN76/待定0。保留受害者交互、余额和激励调用成功前提，以及项目方已知并主动接受风险的立场；原审计Issue #217已报告，不称历史未知发现。原GT、模型记录、其他裁决、源码和分类库保持，0新增模型调用。GT外队列37案/95条：其他34案87条未复核，Vader8条已源码复核；其中3条待跨案例已有GT关联，5条属于两个待确认的额外根因。下一条Vader.transferTo；尚未整体迁移GT共享或合并独立运行输出。下文为历史。

- 2026-11-03：已按用户收窄后的范围完成Vader四案29条报告复核：[完整结果表](results/20261103-vader-delegated-review-v1/RESULTS.html)、[报告](results/20261103-vader-delegated-review-v1/REPORT.txt)、[逐条证据](results/20261103-vader-delegated-review-v1/review.json)。本轮真实AC报告11（5个源码点）、FP15、Vether测试代码范围外3；其他87条候选保持。H-14/F-15为用户明确FP，其余为代理复核。新真实报告尚未统一纳入GT，正式GT149、TP73/FN76保持；GT外98条中11条Vader已完成源码复核，尚未复核的是其他34案/87条。保留全部旧裁决和源代码，未额外运行检测、Judge或PoC。

- 2026-11-03：用户决定F-14/Router.curatePool先计FP，见[暂定人工裁决](results/20261103-vader-curatepool-provisional-fp-v1/REPORT.txt)。该条可重开；原审计高危、项目方异议及源码风险推演保留。当前38案/116条候选，H-14剩10条；GT149、TP73/FN76和三条范围外漏洞保持，0新增模型调用。F-15仍待单独复核，不推广为所有项目方否认的问题均为FP。

- 2026-11-03：用户确认F-11/Pools.burnSynth为FP，依据为调用者提供Synth的正常原子兑换流程，见[人工裁决](results/20261103-vader-burnsynth-human-fp-v1/REPORT.txt)。当前38案/117条候选，H-14剩11条；GT149、TP73/FN76及三条范围外漏洞保持。原Judge与其他人工结论保留，0新增模型调用；下一条F-14/Router.curatePool待复核。

- 2026-11-03：用户确认F-9/Pools.sync为真实漏洞，按建议单列为范围外的跨资产记账漏洞，见最新[独立清单](results/20261103-vader-sync-out-of-scope-v1/NON-ACCESS-CONTROL.txt)与[有效报告](results/20261103-vader-sync-out-of-scope-v1/REPORT.txt)。范围外累计三条，待复核38案/118条（H-14剩12条）；GT149、TP73/FN76保持。原ACTaint主张与源码复核定位的具体根因分别保留；0新增模型调用，未改源码、GT或分类。下一条F-11/Pools.burnSynth待复核。

- 2026-11-03：用户确认将F-8/Pools.deploySynth单列为范围外的真实参数校验漏洞。最新[独立清单](results/20261103-vader-deploysynth-out-of-scope-v1/NON-ACCESS-CONTROL.txt)累计F-5/F-8两条，见[有效报告](results/20261103-vader-deploysynth-out-of-scope-v1/REPORT.txt)。待复核38案/119条，H-14剩13条；GT149、TP73/FN76保持。原始报告、其他人工裁决及数据集保持，0新增模型调用；下一条F-9/Pools.sync待人工裁决。

- 2026-11-03：Vader H-14/F-5 经用户确认，单列为超出本轮权限控制范围的真实治理逻辑漏洞，见[独立清单](results/20261103-vader-governance-out-of-scope-v1/NON-ACCESS-CONTROL.txt)与[当前有效报告](results/20261103-vader-governance-out-of-scope-v1/REPORT.txt)。该条不计权限类TP/FP/FN，GT仍149条、TP73/FN76；待复核38案/120条（H-14剩14条）。保留原始证据及其他人工裁决，0新增模型调用；本次仅处理该条，不改变全部治理问题的分类。

正式 TP/FN 采用[GT 参考级计数规范](../../misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md#评估统计的计数口径)，结构化定义见 [counting v1](evaluation/protocol-gt-counting-v1.json)。同一 GT 的多份报告只计一次 TP，所有工具统一 GT 版本和集合，最终 `TP+FN=GT总数`。当前扩展 GT 主指标取有效报告的 `reference-metrics.json`、`expanded-gt-projection.json`／各案 `effective_reference_metrics`；旧冻结 `summary.known_tp/known_fn` 属于原匹配范围，不能与已纳入 GT 的 `extra_tp` 再次相加。GT 外候选另列，统一纳入新 GT 后重评全部工具。当前155条参考的79TP+76FN符合该要求；协议去重结果单列。

- 2026-11-03：用户确认 Vader V1 剩余七个初始化入口纳入GT。见[本次报告](results/20261103-vader-remaining-initializers-human-review-v1/REPORT.txt)、[扩展GT统计](results/20261103-vader-remaining-initializers-human-review-v1/expanded-gt-projection.json)和[协议去重](results/20261103-vader-remaining-initializers-human-review-v1/initialization-protocol-dedup.json)。三个同源码案例各追加七条，保留Factory和原参考；全量149条GT，TP73/FN76/待定0，新增18TP/3FN。Utils.init没有检测报告；初始化组按协议去重为7TP/1FN，按三个案例为21TP/3FN。M-13原本合并八个入口，本GT按独立修复边界展开，并另报去重，不能与旧分母直接混用。分类统一首次配置抢占，其他标签不变。待复核38案/121条候选；当前计数使用effective_reference_metrics，原始匹配与模型记录冻结，0新增模型调用，未重跑ACTaint/Judge。下文为历史。

- 2026-11-01：已按用户确认清理五案Vader测试源码，并完成[范围核对与结果投影](results/20261101-vader-test-code-scope-v2/REPORT.txt)。V1 H-14/M-01/M-11各删除Attack/Token1/Token2三段，4255→4021行；V2 H-21/M-21各删除9个明确Mock段，13460→13134行，保留生产XVader。默认设置编译均通过；在两版同时关闭元数据哈希的等价性校验中，V1保留21、V2保留100个合约/接口/库的ABI及创建/运行时代码完全一致。GT事实和原人工裁决保持，仅更新源码证据绑定。旧模型结果保持；V2 M-21/F-4 MockUniswapV2Factory.createPair原FP改为范围外，不计TP/FP。当前38案/139条候选、GT TP55/FN73/待定0保持。0新增模型调用；尚未在清理后源码重跑ACTaint。下一复核组为Pools.init。下文为历史。

- 2026-11-01：用户确认 Vader Factory.init 组为 TP，vader-h14/F-6、vader-m1/F-2、vader-m11/F-2 均关联新 GT AC-INIT-FACTORY-01，归类首次配置抢占。相同源码漏洞点逐案例计3条参考，协议去重为1条；旧参考、源码和模型记录保持。见[人工确认与落库报告](results/20261101-vader-factory-init-human-review-v1/REPORT.txt)及[有效清单](results/20261101-vader-factory-init-human-review-v1/HUMAN-REVIEW.txt)：38案/139条候选；扩展GT128条，已确定匹配TP55/FN73/待定0。0新增模型调用；下一初始化组是 Pools.init，尚未判定。下文为历史。

- 2026-10-31：Vader 定向恢复已完成：19/19 条源码核查通过，失败0、未启动0；新增 Judge FP18、可能TP1（F-36），未新增GT。新增19 CLI、1,951,252 tokens，用量完整；本案已有GT TP1/FN0保持，当前可能TP22、FP21。见[完成报告](results/20261031-vader-scoped-screen-v1-finalization/REPORT.txt)及[最新人工清单](results/20261031-vader-scoped-screen-v1-finalization/effective-review/HUMAN-REVIEW.txt)：38案/142条可能TP，流程待办0、匹配分歧0。零模型汇总已核验全部新回复及读取证据，保留旧25条结果、历史失败和人工裁决。源码核查与GT归因分开，候选仍待人工确认；原alignment冻结，因此旧summary状态不作为任务仍在运行的依据，以source_screening_complete=true及有效队列为准。下文为历史。

- 2026-10-31：Vader Judge 两处机制已修复并通过119项定向检查：可定位但归因未定的报告允许源码核查；screen绑定原合约/函数范围，拒绝同名合约串案及实质引文错误。仅恢复19条待办，Sol High串行、最多新增19 CLI（Vader累计最多49/64），原25条已完成结果及GT匹配不改。运行 `evaluation/judge-tranches/20261031-vader-scoped-screen-v1-prepared-run`，session11158；不得重复启动。接续见 `experiments/11-actaint-buggy-batch/results/20261031-vader-scoped-screen-v1-preparation/COMPLETION-HANDOFF.txt`。ACTaint的tx.origin确为作者直接报告分支，本次未改变detector。下文为历史。

- 2026-10-31：七案 Judge 复跑 `20261031-rule-rejudge7-v1` 已结束并完成 v3 零模型汇总。6 案流程完成，Vader 仍有 18 条归因未解决与 F-36 引文校验失败（合计19条）；无自动重试。七案有效候选为可能TP24、Judge FP5；Gro 52条 Mock 已剔除，不计TP/FP，历史用量保留。新增90 CLI、10,237,233 tokens（输入10,032,355含缓存7,445,120；输出204,878），90/90用量完整。完成报告 `experiments/11-actaint-buggy-batch/results/20261031-rule-rejudge7-v3-completion/REPORT.txt`；最新有效清单 `results/20261031-rule-rejudge7-v3-finalization`，38案/141条可能TP，固定GT TP52/FN73/待定0保持；Backd/Connext/LiquidX/Maia等人工裁决及HPAY/Holograph恢复保留，数据集/分类无新增GT。下一条候选仍R-007/curves-h4；Vader剩余项待处理，不得重启旧运行。下文为历史。

- 2026-10-31：按用户决定，已剔除 Gro `Controller.sol` 内 22 个明确的 Mock 源码段，8252→6321 行，保留生产源码字节；同一 solc 0.6.12 下 54 个保留合约/接口/库的 ABI 与去编译元数据后的创建/运行时代码完全一致。数据事务 `misc/dataset-workbench/source-scope-pruning-runs/20261031-gro-mocks-v2/applied.json`，GT H-03 身份与事实不变，reference revision 2 仅重绑哈希/行号。实验11独立有效投影 `results/20261031-gro-mock-scope-v1/REPORT.txt` 将 52 条 Mock finding（原可能TP44、FP6、失败2）列为范围外，不计TP/FP、不再复核；保留 F-1 已知TP及 F-2 可能TP。0 新模型调用；原检测/Judge/用量冻结，这不是清理后输入的重新检测。七案复跑尚在运行，终态必须使用新 `report_judge_rejudge7_v3.py`，以 manifest 最新人工报告为父版本合并，再应用 Mock 排除；读取接续文件，不恢复旧 v2 汇总口径。

- 2026-10-31：Maia 2023-05 M-19 / F-1 经用户确认 FP，原 M-19 定稿 FN，本案 TP 0/FP 1/FN 1。依据为项目明确的原子退出约定及送测源码中的 multicall；相同历史问题最终降为 QA，保留其分拆交易干扰边界。见[完整裁决与证据](results/20261031-maia-m19-human-fp-v1/REPORT.txt)及[当前清单](results/20261031-maia-m19-human-fp-v1/HUMAN-REVIEW.txt)：41 案、117 条可能 TP、真实匹配分歧 0，125 条参考 TP 52/FN 73/待定 0。候选和七案流程复跑尚待完成；下一候选 R-007/curves-h4。0 新模型调用，GT/分类不变，原判断与既有人工裁决保留；七案终态以 manifest 最新指针用 v2 报告器合并。下文为历史状态。

- 2026-10-31：LiquidX F-1 经用户确认 FP，原 V-1 计 FN，本案 TP 0/FP 1/FN 1。已保存[裁决理由](results/20261031-liquidx-v1-human-fp-v1/REPORT.txt)及[当前清单](results/20261031-liquidx-v1-human-fp-v1/HUMAN-REVIEW.txt)：42 案、118 条可能 TP、1 案真实匹配分歧，参考级 TP 52/FN 72/待定 1。下一条 R-041/maia-2023-05-m19 尚待裁决。保留原始判断及其他人工决定，0 新模型调用，GT/分类不变；七案复跑完成后基于 manifest 最新指针合并。下文为历史状态。

- 2026-10-31：Connext F-1 经用户确认 FP：将预期的代为出资/记账功能误报为授权缺失，未识别真正 H-01 的 ERC-20 付款来源错误。本案 TP 0/FP 1/FN 1，匹配分歧关闭；详见[完整裁决](results/20261031-connext-h1-human-fp-v1/REPORT.txt)及[当前清单](results/20261031-connext-h1-human-fp-v1/HUMAN-REVIEW.txt)。现为 43 案、119 条可能 TP、2 案真实匹配分歧，参考级 TP 52/FN 71/待定 2。原始判断、其他人工裁决和恢复结果均保留，0 新模型调用，GT/分类不变。下一条匹配分歧 R-039/liquidx-v1；七案复跑完成后基于 manifest 最新指针合并。下文为历史状态。

- 2026-10-31：Backd H-01 经用户裁定为已有 GT 命中，F-1 关联该参考，本案 TP 1/FN 0/FP 0，移出额外候选并关闭匹配分歧；原始两套判断保留。见[人工裁决](results/20261031-backd-h1-known-gt-human-review-v1/REPORT.txt)及[当前清单](results/20261031-backd-h1-known-gt-human-review-v1/HUMAN-REVIEW.txt)：44 案、120 条可能 TP、3 案真实匹配分歧，参考级 TP 52/FN 70/待定 3。HPAY/Holograph 恢复与其他人工裁决均保留，0 新模型调用，GT/分类不变。七案复跑完成后须基于 manifest 最新指针合并；下一条匹配分歧 R-006/connext-h1。下文为历史状态。

- 2026-10-31：按用户要求逐 finding 恢复 HPAY/Holograph 共 8 条 screen，全部成功：6 条原兼容、2 条新增窄兼容；原判定为可能 TP 6、FP 2，0 新模型调用/0 新 tokens。见[恢复报告](results/20261031-source-screen-finding-recovery-v2/REPORT.txt)及[当前有效清单](results/20261031-source-screen-finding-recovery-v2/effective-review/HUMAN-REVIEW.txt)。当前清单保留原人工裁决和 GT TP 51/FN 70/待定 4，可能 TP 121 条；七案复跑尚未合并。新 `judge_screen_compat_v2.ScreenCompatJudge` 可供未来运行显式采用；当前冻结运行不热更新。39 项定向检查通过；按 finding 接纳且原失败/用量保留。七案完成时必须用 `report_judge_rejudge7_v2.py`，基于 manifest 最新清单合并，避免恢复结果被旧父清单覆盖。

- 2026-10-31：按用户要求已启动七个失败/未完成案例的真实 Judge 复跑，沿用 Sol High，使用修正后的规则；[实时状态](evaluation/judge-tranches/20261031-rule-rejudge7-v1-run/progress.json)、[冻结计划](evaluation/judge-tranches/20261031-rule-rejudge7-v1-prepared/plan.json)、[完成接续](results/20261031-rule-rejudge7-v1-preparation/COMPLETION-HANDOFF.txt)。原有效阶段按哈希复用，重新处理失败阶段及新规则归因；已解决失败从新有效状态中移除，旧响应/用量保留追溯。session 21037 正在运行，禁止重复启动。汇总生成前，当前全局有效清单仍为 matching-consensus-v1。

- 2026-10-31：已修正 Judge 提示词与程序校验的规则冲突，见[修复说明](results/20261031-judge-rule-conflicts-v1/REPORT.txt)及[新协议](evaluation/protocol-judge-rules-v1.json)。新入口 `tools/judge_local_read_v6.py::run_prepared` 使用 `judge_rules_v1`：根因文字可重复；归因用两端真实引文的显式关联及语义解释；仅归因阶段补充已准入且 strict 命中的 GT 事实；mixed 必须给出可独立修复的额外缺陷。原始 normalize/screen 输入隔离、源码读取与匹配共识规则保留。此次只有离线检查，不重跑模型、不变更当前 45 案/115 条候选及 TP/FN。旧回复没有新关联字段时不能自动补造；旧 v9/v5 与批次入口保持冻结，不用于新规则运行。下文为历史状态。

- 2026-10-31：按用户认可的匹配共识规则关闭“同一 GT 两边均命中、但引文片段不同”的待办。23 条已有 GT 命中完成定稿，其中 12 案结案；剩 45 案、115 条可能 TP，4 案真实匹配分歧、9 案归因/流程问题（重叠）。参考级 TP 51 / FN 70 / 待定 4，共 125 条。见[最新报告](results/20261031-matching-consensus-v1/REPORT.txt)、[清单](results/20261031-matching-consensus-v1/HUMAN-REVIEW.txt)、[剩余 7 案流程问题](results/20261031-matching-consensus-v1/remaining-no-candidate-cases.json)。两套原始引文及匹配判断完整保留，0 新模型调用；31 项定向检查通过。下一条优先 R-015/OpenLeverage，原候选队列 R-004/Backd 未处理。下文为历史状态。

未来 v9/binary 结果在生成待复核统计前须应用[共识规则](evaluation/protocol-matching-consensus-v1.json)。单案离线入口为 `uv run --offline python experiments/11-actaint-buggy-batch/tools/judge_matching_consensus_v1.py --input <已有 result.json> --output <新目录>`。它不调用模型，不改源文件，不关闭真实的命中/未命中分歧，不处理额外 finding 或归因失败。历史冻结输入、代码和报告保留原版本。

- 2026-10-31：R-003 Unlock 的 F-1 经用户确认纳入 `AC-INIT-01`，分类为首次配置抢占；原 M-08 保留。本案按扩充 GT 为 TP 2 / FN 0 / FP 0，保留非原子初始化窗口前提和原标准脚本原子初始化这一外部限制事实。当前 120 案/125 条 GT；[最新结案报告](results/20261031-unlock-owner-initializer-human-review-v1/REPORT.txt)和[复核清单](results/20261031-unlock-owner-initializer-human-review-v1/HUMAN-REVIEW.txt)剩 57 案、38 案/115 条可能 TP。参考级已定稿 TP 28 / FN 70 / 待定 27。下一条 R-004/backd-h1。新 v9 参考输入已离线核验，原始输入及裁决冻结，0 新模型调用。下文为历史状态。

- 2026-10-31：人工复核 R-002 Pickle 全部完成：用户采纳 F-4 关联已有 V-1。F-1/F-3/F-4 合计只计 TP 1，F-2 人工 FP 1，FN 0，额外 TP 0，待确认 0。已另存[结案裁决](results/20261031-pickle-f4-known-gt-human-review-v1/REPORT.txt)及[剩余清单](results/20261031-pickle-f4-known-gt-human-review-v1/HUMAN-REVIEW.txt)。R-001 FP 保留。剩余 58 案、39 案/116 条可能 TP；4 案匹配结论分歧、23 案引文差异、9 案归因/证据问题（重叠）。下一条 R-003/unlock-m8。原始模型、旧人工裁决、GT/分类不改，0 模型调用。

- 2026-10-31：人工复核 R-002/F-3：用户确认关联已有 V-1，与 F-1 去重只计 TP 1，不新增 GT 或额外 TP。已另存[裁决](results/20261031-pickle-f3-known-gt-human-review-v1/REPORT.txt)及[剩余清单](results/20261031-pickle-f3-known-gt-human-review-v1/HUMAN-REVIEW.txt)。本案 TP 1/FN 0/FP 1，F-2 FP 保留，仅 F-4 待核。剩余 59 案、40 案/117 条可能 TP；下一条 R-002/F-4。原始模型和全部旧人工裁决冻结，GT/分类未修改，0 模型调用。

- 2026-10-31：人工复核 R-002/F-2：用户确认 FP，原因是余额结算/资产隔离错误不属于本次权限控制目标类型，非否定其逻辑风险。已另存[裁决](results/20261031-pickle-f2-human-fp-v1/REPORT.txt)及[剩余清单](results/20261031-pickle-f2-human-fp-v1/HUMAN-REVIEW.txt)。本案已有 V-1 TP 1/FN 0 保留，FP 1，F-3/F-4 两条候选待核；R-001 FP 保留。剩余 59 案、40 案/118 条可能 TP；下一条 R-002/F-3。原始记录、GT 和分类未改，0 模型调用。

- 2026-10-31：人工复核 R-002/F-1：用户确认“视作原有的 GT 命中”，已通过既有 v9 匹配、归因与分歧关闭入口另存[裁决](results/20261031-pickle-f1-known-gt-human-review-v1/REPORT.txt)及[剩余清单](results/20261031-pickle-f1-known-gt-human-review-v1/HUMAN-REVIEW.txt)。本案 F-1 关联已有 V-1，TP 1/FN 0，不新增 GT 或 extra TP；原始 strict/lenient 冻结。F-2/F-3/F-4 原样待核；R-001 FP 保留。仍有 59 案待复核，40 案/119 条可能 TP；匹配结论待核降为 4 案，23 案仅引文不同，9 案归因/证据问题。参考级已定稿 TP 27/FN 70/待定 27（124 条），不是全量已定稿效果。下一条 R-002/F-2。0 模型调用，GT/分类未修改。

- 2026-10-31：人工复核 R-001：用户明确将 stader-m11/F-1 先记为 FP，已另存[裁决](results/20261031-stader-m11-human-fp-v1/REPORT.txt)及[剩余清单](results/20261031-stader-m11-human-fp-v1/HUMAN-REVIEW.txt)。该条与项目已有 H-01 重合，stader-h1 既有命中及待核事项保持原状，stader-m11 的 M-11 仍 FN；不新增 GT、不改分类、不推广全局规则。剩余 59 案待复核，其中 40 案含 120 条可能 TP；下一条 R-002 Pickle Finance ControllerV4。原始 Judge/报告冻结，0 模型调用。

- 2026-10-31：全部 120 案均已执行 Judge 流程，模型任务已结束，未启动案例 0。最新 [二次人工判断清单](results/20261031-judge-remaining-all-v2-finalization/HUMAN-REVIEW.txt) 为 60 案：41 案/121 条可能 TP，5 案 strict/lenient 结论不同，23 案仅引文证据差异但结论一致，9 案归因/证据问题，类别重叠。原始阶段 20 案异常中 11 案已零模型格式恢复；原始记录保留。当前阶段实际 533 CLI / 24,844,126 tokens，完整记录；历史七案及 4 项人工 GT 增补保留。完整证据见 [报告](results/20261031-judge-remaining-all-v2-finalization/REPORT.txt)、[人工 JSON](results/20261031-judge-remaining-all-v2-finalization/human-review.json) 和 [最终核验](results/20261031-judge-remaining-all-final-verification-v1.json)。模型已停止，下一步由用户逐条确认候选，不自动回写 GT。下文为历史状态。

- 2026-10-31 最新：按用户 active goal，已启动 [所有剩余案例 Judge](evaluation/judge-tranches/20261031-remaining-all-v1-run/progress.json)，取消 token 上限；Sol High、串行、300 秒/任务、不自动重试。原七案之外全部 113 案进入冻结工作包（85 有报告、28 离线空报告），复用已执行两案，尚余 83 案待启动。旧十案的 13 CLI/479,714 tokens 计入本工作包，不重跑、不重置；历史七案与人工裁决保留。最终交付潜在新 TP、匹配分歧及工具/证据问题的人工队列。见 [全量计划](evaluation/judge-tranches/20261031-remaining-all-v1-prepared/plan.json) 和 CONTINUE。下文均为历史阶段。

- 2026-10-31：用户已授权继续十案并选定本轮新增最多 300 万 tokens；Sol High / 最多 60 CLI / 每任务 300 秒 / 每案最多 12 / 不自动重试。新 [冻结计划](evaluation/judge-tranches/20261031-next10-v2-prepared/plan.json) 与 [运行进度](evaluation/judge-tranches/20261031-next10-v2-run/progress.json) 使用原 v9 双尺度匹配和 binary/local-read v5；十案之外不启动其他有报告案例。28 个空报告案例已离线完成（0 模型调用、28 FN），不占十案。历史七案和用量保持冻结。接续以 CONTINUE 首条为准，下文均保留历史阶段。

五项原候选已全部完成逐条研判：四项 TP 追加 GT、一项人工 FP。最新增补为 PoolTogether `AC-INIT-01`（零 drawManager 的首次配置抢占），按用户审计场景报告口径纳入；它位于原 Part Deux 比赛 scope 外、但在实际送测范围内的 PrizePool 依赖，明确不代表 C4 官方确认。当前 120 案、124 条 GT。[最新完整报告](results/20261031-expanded-gt-v5/REPORT.txt)中的七个完成案例为 TP 6 / FN 5，FP 5（人工确认 1、仅 Judge 4），待确认 0；该子集当前 precision、recall 均 6/11，四项 Judge-only FP 仍可人工纠正，不是全量效果。后续 PoolTogether Judge 输入使用 `evaluation/case-inputs/20261031-pool-gt-extension-v1/`（2 条参考），SafeMoon 使用其 gt-extension-v2（3 条），MIMO 使用其独立 gt-extension-v1（2 条）。原 H-02、既有裁决及历史输入保留；0 新模型调用，Judge 仍停止。接续以 [CONTINUE](CONTINUE.md) 为准，下文为历史阶段记录。

GT 外报告的 Judge 结论已按用户要求收敛为两类：**可能是 TP（待人工确认）**、**FP**。新定义见 [screen v5 协议](evaluation/protocol-screen-local-read-v5.json)，新模型入口为 `tools/judge_local_read_v5.py` 的 `run_prepared`；匹配、归一化、归因仍使用冻结的 v9 逻辑，源码按需读取及资源保护沿用 v4。证据不足但未被否定的报告归入可能 TP，在理由中写清未知前提；读取故障没有语义结论。只有明确人工确认才增加额外 TP；FP 是 Judge 的否定结论，用户可纠正，不能宣称为人工复核结果。

已有七个完成案例已作零调用的[离线两类转换](results/20261031-binary-screen-v1/REPORT.txt)：9 条 GT 外报告中 **5 条可能 TP、4 条 Judge FP**，已知 GT 仍 TP 2 / FN 5，额外确认 TP 0。旧版“未能支持严重危害”并不等于已证明无害，因此转换时保守保留为可能 TP；这是新展示/计数定义下的转换，不是重新研判。原始结果、旧正式 FP=0 的统计及全部模型材料保持冻结。见[结构化结果](results/20261031-binary-screen-v1/summary.json)、[可能 TP 清单](results/20261031-binary-screen-v1/possible_tp.json)、[FP 清单](results/20261031-binary-screen-v1/fp.json)。83 项定向检查通过；没有调用模型、检测器或 Docker。Judge 继续保持用户要求的停止状态，原预算不扩展；旧续跑入口不能直接重启，后续如获新预算须另存使用 v5 的运行包。

用户已明确选择“先停止，查看当前报告”。Judge保持停止，不自动续跑；累计300万token方案未获批准。当前仍7/10完成、3案未启动，31次调用、1,265,021已知tokens，另有旧1次未知。已保存[停止决定](results/judge-cost-pilot-v7-finalization/user-stop-decision.json)，历史报告与运行结果保持冻结。

当前v7已因用户确认的120万token软检查点停止，session15015已结束，不得重启旧入口。累计31 CLI / 1,265,021已知tokens，旧unknown1、新unknown0；有效完成7/10（含2空），原末3案未启动。Sol High本轮完整完成2案：14 CLI / 934,294 tokens / 18.75678 Standard等价credits；Astra历史51.41895加旧1项未知保留，总已知70.17573并非实际周额度扣减。Pool六阶段已精确复用，只新增未执行的F3/F4两次screen后完成；GT外严重发现仍待人工。见[成本与状态报告](results/judge-cost-pilot-v7-finalization/SOL-COST-REPORT.txt)、[原始汇总](results/judge-cost-pilot-v7-finalization/cost-summary-final-v8.json)、[封存与完整性](results/judge-cost-pilot-v7-finalization/final-validation.json)。v5旧145文件、v3旧865文件及冻结输入/runtime不变。十案未齐，不外推120案成本。剩余3案如继续，仍总60CLI（余29）/Sol High/300秒/每案12；[提出累计300万软检查点](results/judge-cost-pilot-v7-finalization/continuation-proposal.json)尚未授权，收到明确新上限前不派发。其余110案不运行。以下为此前阶段记录。

v7已启动（session15015），[实时进度](evaluation/judge-pilots/20261030-cost10-v7-sol/run-progress.json)。Pool第二案已有6阶段经离线核验可复用，但F3/F4两条screen尚未运行，因此仍为partial；[恢复记录](results/judge-cost-pilot-v5-finalization/pool-partial-recovery-v4/recovery-manifest.json)没有把整案标为完成。v7只补这两条与原末3案；基线29 CLI / 915,748已知tokens、旧unknown1，累计上限60/120万不变，最多31新CLI；Pool原6调用与27工具读取也累计继承。7项检查和真实输入/产物校验通过，其余110案不运行。

v5已停止：首案完成，PoolTogether第二次screen因请求306行超过300行上限被拒；后续读取与最终答复正在离线核验，不自动重做模型。累计29 CLI / 915,748已知tokens，旧unknown1、新unknown0；其余3案pending。原60调用/120万token上限仍适用，剩31调用/284,252已知tokens；[封存](results/judge-cost-pilot-v5-finalization/stopped-run-seal.json)。

用户已确认剩余五案改用 **6.1 Sol High**，累计最多60个CLI任务（原17已计入，尚余43），累计token软停止线120万，新的用量缺失立即停止。前五案Astra结果、旧1次未知用量和全部历史失败保留；不运行其他110案。v4因路径适配在0新增调用时停止并封存；v5已修正并启动（session20506），只读查看[实时进度](evaluation/judge-pilots/20261030-cost10-v5-sol/run-progress.json)，不得重复启动；12项执行器测试（含真实输入回归）与3项成本检查通过。[授权记录](results/judge-cost-pilot-v4-preparation/model-budget-authorization.json)；后文“新额度未授权”是此前历史状态。

搜索报错已修复并离线验证，详见[修复说明](results/search-fix-v1/REPORT.txt)。请求60条时明确封顶50并记录原参数；搜索溢出不再单独作废已具有合法源码证据的核查，真实读取/引用/配额/源码身份检查保留。新v4单案入口和独立运行环境已准备，25项定向检查及独立复核通过。中断案例通过6阶段精确缓存重放恢复，0新增Judge调用，原始失败保持冻结；原“证据不足”仍待人工核查。[有效状态](results/search-fix-v1/effective-pilot-state.json)现为5/10案完成（含2空报告）、5案pending。仍是17CLI / 330,727已知tokens加旧1次未知，原30万停止线已到，不继续派发。下面v3的4/10为离线恢复前历史记录，旧progress不回写。

v3 已停止，[当前进度](evaluation/judge-pilots/20261030-cost10-v3/progress.json)为 4/10 案完成（含 2 空报告）、1 案未完成、5 案 pending。累计 17 CLI / 330,727 已知 tokens，另有原来 1 次未知用量；原 30 万软停止线已被最后一个任务超出，未批准提高至 50 万，不再派发模型。首个 screen 已离线恢复；另一案的源码读取正常，但未满足过严的“同 query 重试”条件而被拒收，[离线核对](results/judge-cost-pilot-v3-finalization/second-screen-review.json)确认 5 处引文有效，无须据此重做模型分析。原始失败保留，未完成或 pending 不计 TP/FP/FN，其他 110 案未运行。下文 v2 状态为父运行记录，勿重启。

当前只使用[成本汇总 v5](results/judge-cost-pilot-v3-finalization/cost-summary-v5.txt)：已知 51.41895 Standard 等价 credits 加 1 次未知，不代表实际订阅扣额。十案未完成，所有全量/分阶段费用推算均暂不提供。5 项成本回归检查通过，[收尾核验](results/judge-cost-pilot-v3-finalization/final-validation.json)确认 865 份原始运行文件未变；v4 草稿的无效分阶段估计已明确撤回。

当前 v2 已在首个源码核查后停止，累计 12 CLI / 185,324 已知 tokens，另有原来 1 次未知用量。新调用的 9 次源码读取及 4 处引文已通过[独立离线审核](results/judge-cost-pilot-v2-finalization/screen-recovery-review.json)；停止源于模型已纠正的两次搜索参数错误仍被 transport 判为整次任务失败。正在另存兼容恢复记录，保留原始失败并复用有效答复，不重复调用该 screen。实际只在同一个案例触发，不表示其他案例均读取失败；旧共享配置的首轮 host 故障也不影响不使用源码工具的匹配/归一化/对齐阶段。继续遵守原 10 案、60 CLI、30 万观测 token 软停止；50 万尚未获同意。下列“v2续跑中”等为此前记录，当前入口见[CONTINUE](CONTINUE.md)。

v2 成本试跑现已开始续跑，查看[当前进度](evaluation/judge-pilots/20261030-cost10-v2/progress.json)。只覆盖原 10 案，继承父 11 次任务与 1 次未知用量，总计不超过 60 次，先验证修复后的真实源码读取，再完成其余环节。[恢复器独立复核](results/judge-cost-pilot-v2-preparation/independent-review.json)通过；剩余 110 案未启动。下文为启动前及父运行记录。

用户已确认在原上限内继续这 10 案；当前正在准备 [v2 恢复](results/judge-cost-pilot-v2-preparation/plan.live-v2.json)，父 11 次调用和 1 次未知用量保留，最多新增 49 次且合计不超过 60。先确认修复后的源码读取真正可用，再完成其余阶段；有效结果直接复用，不启动其余 110 案。尚未重新调用模型，后文停机报告保留为父运行记录。

最新：[10 案 Judge 成本试跑](evaluation/judge-pilots/20261030-cost10-v1/progress.json)已因源码工具连接问题停止，尚未完成 10 案。启动 11 个 CLI 任务，其中 10 个用量完整，记录 80,481 tokens，另 1 个用量未知。原进度有 4 案标为 completed，但其中 1 案的 screen 未实际读取源码，不能认作有效完成；另有 1 案需人工恢复、5 案 pending。原始结果保持冻结，覆盖说明及证据见 [integration-audit-v1.json](results/judge-cost-pilot-v1-finalization/integration-audit-v1.json)。不得据此推算全量费用或批量 TP/FP/FN，也不得自动恢复。本轮原计划上限为 10 案、60 CLI 任务、累计每案 12、每任务 300 秒及 30 万观测 token 软停止；其余 110 案未授权。[计划及预算](results/judge-cost-pilot-v1-preparation/plan.live-v1.json)、[抽样清单](results/judge-cost-pilot-v1-preparation/selection.json)、[独立审核](results/judge-cost-pilot-v1-preparation/runner-independent-review.json)。下文为此前各阶段状态。

本次[消耗报告 v3](results/judge-cost-pilot-v1-finalization/cost-summary-v3.txt)记录：输入 78,977 tokens（含缓存 11,520）、输出 1,504，共 80,481，按官方 Astra Standard 费率折算为 **19.03225 等价 credits**，另 1 次未知不能按零处理。这是已返回用量的折算，不能直接换算本账号周额度扣减。v1/v2 草稿保留，最终只使用 v3；逐案例、阶段及证据 SHA 见[JSON](results/judge-cost-pilot-v1-finalization/cost-summary-v3.json)。输入 6,051 文件及原执行代码哈希再次一致，停止后的 150 份调用/裁决/成本材料见[封存记录](results/judge-cost-pilot-v1-finalization/stopped-run-seal-v1.json)。成本工具 3 项定向测试通过；此次真实试跑暴露的工具连接问题不因离线测试通过而视为已验证。

已发生的分阶段开销如下；表内 tokens/credits 只累计已返回 usage，未知项保留，不作为正常成本样本外推。

| 环节 | 启动任务 | 有 usage 的任务 | 已记录 tokens | Standard 等价 credits |
|---|---:|---:|---:|---:|
| strict 匹配 | 3 | 3 | 23,730 | 6.30650 |
| lenient 匹配 | 3 | 2 | 16,106 | 4.22650 + 未知 |
| 归一化 normalize | 2 | 2 | 11,147 | 3.16175 |
| 对齐 align | 2 | 2 | 11,211 | 2.97475 |
| 源码核查 screen（工具连接失效） | 1 | 1 | 18,287 | 2.36275 |
| 合计 | 11 | 10 | 80,481 | 19.03225 + 未知 |

已新增 [transport v2](tools/judge_codex_transport_v2.py) 和 [local-read v3](tools/judge_local_read_v3.py)：screen 使用同版 0.165.0 host，继续禁用 shell；host 报错或未成功读取源码均按运行失败处理；中断时终止并回收 CLI 进程组。47 项相关定向检查通过，另经[独立复核](results/judge-cost-pilot-v1-finalization/offline-fix-review-v1.json)运行 57 项检查通过。[代码和二进制身份](results/judge-cost-pilot-v1-finalization/offline-fix-v1.json)已记录，但尚未验证新的真实订阅调用，未接入自动续跑。按用户此前“有遇到不确定的环节就停下来问我”的约定，正在确认是否接受最后 1 次用量未知、在原 60 次总上限（已用 11）内继续这 10 案；不因新版本重置预算，不重复有效阶段，不运行剩余 110 案。

已生成完整的[案例级评估输入索引](evaluation/case-inputs/20261030-case-inputs-v1/index.host-only.json)：120 案、173 入口、238 个最终报告块、120 条 ready GT；90 案有报告块，30 案检测完整但无报告块。报告块包含阴性原文，不等于漏洞数量。每案是可由既有 v9 验证器读取的标准 prepared 包；外层冻结所有案例、检测证据、来源映射及完整运行时代码。整个包已复制到仓库外，以包内代码通过[便携核验](results/case-inputs-v1-validation/portable-verification.json)。这只是离线输入准备，没有调用 Judge 或产生评估指标。

screen 使用新的 local-read v2，按需读取 173 份登记协议源和 876 个经过实际挂载树/import closure 校验的辅助源码条目。辅助上下文供事后核查，不表示 ACTaint 模型曾读取，不扩展 GT 的源码范围；PoC、fixed 和评估附件不进入源码目录。v1 代码、历史 prepared 包、检测请求与结果均保留原样。评分、strict/lenient rubric、对齐和人工复核政策仍为 v9；全量运行预算与真实订阅通道试跑尚待确认。

不依赖当前数据集的离线核验命令：

```sh
uv run --offline --no-cache python experiments/11-actaint-buggy-batch/evaluation/case-inputs/20261030-case-inputs-v1/runtime/11-actaint-buggy-batch/tools/judge_batch_inputs_v1.py verify --input experiments/11-actaint-buggy-batch/evaluation/case-inputs/20261030-case-inputs-v1
```

以下各段保留检测和此前输入准备阶段的状态；最新评估输入以首段为准。

当前结果：首轮失败入口补跑已结束，31/31 完成、0 失败；合并后 120 案、173 入口全部完成分析（128 入口完成模型检测，45 入口静态无候选）。补跑实际启动 149 个 CLI 任务、1,360,014 tokens；两轮合计按保守口径计 554 次任务尝试、已记录 4,995,221 tokens。当前对话已通知完成并移除提醒，尚未运行批量 Judge。[最终合并索引](results/20261030T054223Z-detect-retry-v2-finalization/merged-summary.json)、[补跑原始汇总](results/20261030T054223Z-detect-retry-v2-finalization/raw-summary-final.json)。下文运行状态为历史记录。

已按用户要求处理三条 Sink 格式兼容异常，供后续 Judge 输入适配使用：[有效结果索引](results/sink-format-compat-v1/index.json)、[兼容策略及派生文件哈希](results/sink-format-compat-v1/compatibility-manifest.json)、[离线核验](results/sink-format-compat-v1-verification.json)。只为 `NukeFund`、`RootPort`、`UniswapV2ERC20` 对应的三个授权入口生成派生结果，将已确认的空 `parsed_sinks` 解释为 `no sinks`，并在派生结果中移出对应解析 issue；原始 issue 和模型响应保持原样。每条修复绑定入口、合约、原结果及 Sink/Taint 原文和响应文件 SHA-256，未知异常仍拒绝，不读取 GT。225 份 Taint 原文及 13 组 tx.origin 报告均未变，1373 份原始证据哈希无变化；实验 11 定向检查 147 项通过，无新增模型或 Judge 调用。该索引尚不是完整的案例级 Judge 输入包，案例聚合、GT 冻结及 Judge 启动环境适配仍待完成。

按用户决定，已新增 [screen local-read v1](evaluation/protocol-screen-local-read-v1.json)：初始请求只含一个未匹配检测主张、源码文件目录和编译版本，模型通过 `case_sources` 的 `list_files/search_code/read_lines` 按需读取冻结源码。仅 screen 启用该只读 MCP，匹配、normalize 和 align 继续使用原 v9 文本流程。源码工作区只收录检测时的协议源码，排除 GT、fixed、案例说明和已排除的公开 PoC；每次读取记录原路径、行范围、源码与返回文本 SHA，最终引文必须落在该任务真正读过的范围。额度耗尽后不接受确定性筛查结论；缺少证据保持待复核。

已准备 [120 份 source-only 工作区](evaluation/screen-source-workspaces-v1/index.host-only.json)，共 173 份协议源码，并对五个大案例进行实际 stdio 读取测试。旧的五案超 50 万字符统计仅针对全文源码 screen 的潜在输入，不是报告匹配超限；新 screen 不再把全文放入初始请求。新增 Judge transport 同时采用关闭 shell 快照、隔离启动环境、进程余量门槛及超时进程组清理。202 项定向检查通过、模型调用 0；见[最终离线核验](results/screen-local-read-offline-v1/final-validation.json)。这些检查没有验证真实 Codex 订阅推理中的 MCP 调用；正式运行前仍需独立预算下的受控试跑。`run_prepared` 是已有 v9 单案冻结包的集成入口，实验 11 的批次聚合及 GT 输入适配尚未完成，不能据此宣称全量 Judge 已就绪。

ALP 的公开 PoC 已从当前数据集 `buggy/` 和待测源码清单移至已有评估附件；V-1 revision 2 将相同 PoC 引文作为 secondary 证据保留，不改变漏洞事实。既有 Judge v9 无须放宽源码校验，当前参考对冻结 173 协议源的离线捕获/快照回验为 120/120 ready、0 withheld，见[绑定核验](../../misc/dataset-workbench/poc-relocation-runs/20261030-alp-poc-v1/judge-reference-binding-check.json)。检测时已排除该 PoC，所以检测输入与结果保持原样；案例级批次 Judge 包仍待准备。本次数据迁移、网页构建与离线回验未调用模型或执行 PoC。

后续读取结果应通过上述索引的 `effective_result` 选择原始或派生文件，并先运行离线重放核验；派生路径相对于兼容目录，原始证据路径相对于仓库根目录。工具为 `tools/detector_result_compat_v1.py`，不改写历史文件：

```sh
uv run --offline --no-cache python experiments/11-actaint-buggy-batch/tools/detector_result_compat_v1.py verify --output experiments/11-actaint-buggy-batch/results/sink-format-compat-v1
```

最新：已按用户要求修复进程累积问题，并启动仅覆盖首轮失败 31 个入口的补跑 `20261030T054223Z-detect-retry-v2`。31 个入口的新版离线预检全部通过，真实检测正在进行，最多 190 个 Luna High CLI 任务；与首轮保守计数 405 合计最多 595，仍在原 648 上限内。已完成的 142 个入口保持原结果，本轮不运行 Judge。[复盘与整改](results/PROCESS-POSTMORTEM.md)、[补跑进度](results/20261030T054223Z-detect-retry-v2-finalization/progress.json)、[补跑计划](plan.retry-failed-v1.json)。

根因已从“宿主进程压力”进一步定位到 Codex CLI 的 shell 快照初始化加载 `.zshrc`，反复触发无条件 `autossh -f` 启动。harness v2 关闭快照并隔离 shell 环境，改为直接启动 Docker，增加进程余量门槛、资源熔断和进程组回收。已核验清理 969 个重复 autossh 实例，保护现存隧道；补跑最初实际调用未新增 autossh。133 项定向检查通过。旧运行器、请求和结果保持冻结；终态将生成独立原始汇总及与首轮的合并汇总，并通过当前对话提醒一次。

首轮已结束，142/173入口完成、31失败，98/120案完整。29个入口的失败与宿主进程资源不足有关，另2个与连接及客户端校验有关。[首轮最终原始汇总](results/20261030T024311Z-detect-all-v1-finalization/raw-summary-final.json)；[资源诊断](results/resource-diagnosis-20261030-v2.json)。下文保留此前运行和准备时的状态，不代表当前仍在等待授权或未启动补跑。

首轮启动时记录：用户已确认开始检测，批次 `runs/20261030T024311Z-detect-all-v1/`，最多648个Luna High订阅CLI任务，每次300秒，无自动重试。本轮不运行Judge。下文保留环境准备与就绪确认记录；当前进度以补跑批次 `batch-result.json` 为准。

本实验评估 ACTaint 在当前全部 120 个测试案例上的覆盖与权限控制漏洞检测结果。仅选登记的协议源码；fixed 尚未整理完，不作为负例。当前进行离线编译及静态预检，尚无批量模型检测结果。

最新：120 案、173 入口的完整预检已通过，0 遗留失败；128 入口有候选，45 入口无候选，候选合约共 324 个。完整结果和待执行入口见 [预检报告](results/PREFLIGHT.md)，当前正式计划为 [ready v2](plan.ready-v2.json)，仍未调用批量检测模型。

按用户随后要求完成了[当前输入就绪核验](results/current-input-readiness-v1.json)：当前 registry v111 与冻结 v109 的 120 案、173 协议源完全对应，无文件增删、哈希变化或未登记源码；6428 份封存证据哈希全部一致，`ready=true`。本批模型预算尚未获执行确认。

数据冻结于 registry v109，manifest SHA-256 为 `e20489265c854ab05311d585834a12e20abc3fa936025b05d1079142d444c79f`。[快照](prepared/20261030-v1/evaluation/dataset-manifest.snapshot.json) 与[源码映射](prepared/20261030-v1/provenance/source-map.json) 仅供宿主机核验，不进入检测容器或模型输入。共 173 份协议源码，排除 3 份公开攻击复现 PoC，保留 2 份已登记的重建源码并单独记录来源。所有登记源码字节保持原样。

每份登记协议源码均是预先指定的独立编译入口。ACTaint 会过滤仅被 import 的合约，因此只选一个文件会漏掉同案其他源码中的目标；第三方依赖不自动成为独立检测对象。最终按案例和可独立修复的根因合并输出，不能按文件重复计 TP。

输入使用随机 `sample-…` 和 `root-…` 标识。容器只挂载中性源码目录为 `/work`，不挂载数据集目录、标签、GT、案例说明或 fixed；模型实际请求在发送前检查宿主机案例 ID、finding ID、`buggy/` 或 `fixed/` 路径。源码符号、文件名及注释保持不变。公开源码仍可能被模型识别，本实验不声称训练数据上的盲测。

用户已授权从原始审计提交或可核实版本补齐导入依赖。补充材料仅写入实验目录，不改数据集；记录固定提交、npm lock 完整性校验、归档及文件哈希。不执行项目安装脚本，不使用占位合约。来源记录：

- [C4-A 来源](provenance/dependency-research-c4-a.json)、[上下文](provenance/dependency-contexts-c4-a.json)
- [C4-B 固定提交](provenance/c4-b-resolved-commits.json)、[gitlink](provenance/c4-b-gitlinks-v1.json)、[npm lock 来源](provenance/c4-b-npm-result-v1.json)、[基本上下文](provenance/dependency-contexts-c4-b-base-v1.json)、[子模块上下文](provenance/dependency-research-c4-b-libs.json)
- [链上验证源码及 Pickle 原始提交](provenance/dependency-research-verified.json)
- [173 入口索引](provenance/context-index.complete-v1.json)、[编译器选择](provenance/compiler-selection.complete-v1.json)、[闭包审计](provenance/compiler-selection.import-closure-audit-v1.json)、[独立来源审计 v2](provenance/dependency-context-audit-v2.json)

索引的 1162 个文件实例含重复依赖及部分完整验证源码包，不是 1162 个独立样本。7 个入口包含非实际可达文件，仅用真实导入闭包重算时，版本选择全部相同。编译器优先采用准确绑定的原项目或验证元数据版本，否则选满足全部 pragma 的最低已安装版本；二进制哈希对照实验 10 官方清单核验。显式 optimizer、viaIR、EVM 目标作为环境设置保存，缺省值不猜测。

检测沿用 ACTaint commit `02cb5ee9aca44b3a435a19927b1153b0d2cfa32d`、原始逻辑及提示词，模型为此前用户选定的 Luna High，使用 Codex 订阅通道。实验 10 的代码及历史冻结不动。本实验在复制的运行入口增加 remapping、显式编译设置和观察记录，保存适配前后哈希，不改变静态候选选择逻辑。

每个候选合约先调用 Sink；若存在 sink，再调用 Taint。预检候选数为 C 时，理论最多 `2C` 个 CLI 任务；完整静态分析无候选可合法返回空结果。编译、解析、超时、拒绝或推理失败属于未完成分析，不直接当作普通 FN。批量预算根据完整预检计数设置，不沿用单例 4 次额度；Judge 不包含在检测阶段，也不沿用此前单例 5 次额度。

[第一轮预检](runs/20261030-preflight-no-imports-v1/batch-result.json) 保留 122 入口的原始尝试：94 个有候选、19 个无候选、9 个编译失败。首轮只取首条 pragma 的选择已被完整闭包版本选择替代，不能作为最终覆盖统计。当前[完整计划 v2](plan.complete-v2.json) 包含全部 173 个入口，离线预检正在进行。`plan.complete-v1.json` 是设置适配尚不接受省略 optimizer runs 时的准备稿，未执行检测。独立审计 v1 将注释 import 和未读取的 remapping 误报为缺口，已在 v2 修正，旧报告保留为历史诊断。

复核当前中性输入和定向检查：

```sh
uv run --offline --no-cache python experiments/11-actaint-buggy-batch/tools/input_bundle.py validate --prepared experiments/11-actaint-buggy-batch/prepared/20261030-v1
uv run --offline --no-cache pytest -q experiments/11-actaint-buggy-batch/tools/test_*.py
```

当前接续见 [CONTINUE](CONTINUE.md)。工具检查及依赖闭包完整不证明检测准确率；TP、FP、FN 需检测完成后由独立评估给出。
