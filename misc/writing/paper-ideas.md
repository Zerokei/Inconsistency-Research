# 论文 idea 台账

每条围绕一个可检验的研究命题。新条目注明日期、可用于论文哪一部分、已有证据和结论边界。复测、反例或不同项目的证据追加到同一条，注明日期；如果证据改变判断，写明原判断和修订理由。

## P-001 · 首次配置的生命周期条件可以掩盖首次调用者授权缺失

2026-11-22 · 可用于基线局限与方法动机。固定版本的静态筛选规则可由实现核实；其在 DODO 上的筛选结果有运行记录。此局限影响多少项目仍待测量。

**论文主张。** 对“谁可以决定初始 owner”这一问题，`require(!initialized)` 只限定写入时机。固定初始化前状态，换一个调用者仍能通过条件，并能指定同一个实例的 owner。若候选筛选仅凭写函数存在关键状态条件入边，就跳过该函数的“无约束写入”检查，会漏掉这种首次授权缺失。这个局限来自 ACTaint 所测版本的静态规则，即使后续模型能正确判断，也可能收不到题目。

**实验证据。** 实验 11 使用 ACTaint 提交 `02cb5ee9aca44b3a435a19927b1153b0d2cfa32d`。DODO 的父合约 `InitializableOwnable` 和子合约 `FeeRateModel` 均已进入构图，二者的关键变量均包含 `_INITIALIZED_`、`_OWNER_`。该项目实际发生的 6 次模型调用全部属于 DVMVault、DVMTrader 和 DVM；两个所有权相关合约都没有进入 Sink。相同源码的后续实验 110 v2 明确指出首次调用者能选定 owner 并消耗首设机会。[实验 11 版本清单](../../experiments/11-actaint-buggy-batch/manifest.json) · [实验 11 逐合约构图和完整调用记录](../../experiments/11-actaint-buggy-batch/runs/20261030T024311Z-detect-all-v1/roots/root-1c7f12ec79a03a1450db/detect/output/result.json) · [实验 110 v2 冻结答复，任务 841f662e](../../experiments/110-init-review-principles/v2/results.json)

**机制解释。** 子合约图只为本合约声明的函数建节点，因此继承入口 `initOwner` 没有在子合约这一侧独立建点。父合约声明了该函数，另一条规则仍会起作用：修饰器读取关键状态可以形成指向函数的条件入边，而写函数一旦有入边，就会被跳过。两条规则共同解释了此例；运行记录保存了关键变量和调用清单，逐函数的入边归因来自对固定版本实现和 Solidity 源码的核对。[建点与条件入边](https://github.com/Smart-Contract-Security/ACTaint/blob/02cb5ee9aca44b3a435a19927b1153b0d2cfa32d/src/build_cv_graph.py#L61-L89) · [写函数筛选](https://github.com/Smart-Contract-Security/ACTaint/blob/02cb5ee9aca44b3a435a19927b1153b0d2cfa32d/src/build_cv_graph.py#L102-L119) · [无候选时跳过 Sink](https://github.com/Smart-Contract-Security/ACTaint/blob/02cb5ee9aca44b3a435a19927b1153b0d2cfa32d/src/analyze_smart_contract.py#L125-L135) · [DODO 同版本源码](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/buggy/MainContractFlattened.sol#L35-L87)

**边界与验证。** 其他静态规则仍可能把合约送入模型。本例支持一条具体候选规则存在盲区；初始化家族的总体漏报率、继承和生命周期条件各自的贡献都需要单独测量。可固定相同的 owner 写入，对照本地声明与继承入口，再分别使用单纯的一次性检查、一次性检查加调用者授权，逐阶段记录是否建点、是否送入 Sink 及最终裁决。源码裁决与历史暴露分开：已核材料没有证实实际采用的费率模型实例存在可抢先的部署窗口。[实验 99 原资料复核](../../experiments/99-initialization-audit/primary-review.md)

2026-11-22 人工裁决：DODO 的费用模型初始 owner 任命已独立补录为 `AC-INIT-FEE-MODEL-OWNER-01`，实际部署窗口未知。实验 110 v2 的准入前答复已指出同一根因。[GT 准入记录](../dataset-workbench/evaluation-reference-extensions/20261122-dodo-fee-model-first-owner-v1/applied.json)

2026-11-22 的部署路径对照。INIT Capital 的 `MarginTradingHook.initialize` 同样只有一次性门槛。原审计仓库的测试在创建业务代理时传入预定的 `swapHelper`，由代理构造器当场委托执行初始化。这样部署的代理在创建完成前已消耗首次设置机会。实验 110 v2 保留的是直接部署且尚未初始化的条件性分支。该对照支持在论文中按同一业务实例复核创建与首次配置，实际生产交易时序仍未知。[原审计版本的创建代码](https://github.com/code-423n4/2024-01-init-capital-invitational/blob/a01c4de620be98f9e57a60cf6a82d4feaec54f58/tests/hook/TestMarginTradingHelper.sol#L25-L35) · [代理构造器](https://github.com/code-423n4/2024-01-init-capital-invitational/blob/a01c4de620be98f9e57a60cf6a82d4feaec54f58/contracts/common/TransparentUpgradeableProxyReceiveETH.sol#L6-L10) · [依赖的构造器委托调用](https://github.com/OpenZeppelin/openzeppelin-contracts/blob/v4.9.3/contracts/proxy/ERC1967/ERC1967Upgrade.sol#L59-L63) · [110 v2 冻结答复](../../experiments/110-init-review-principles/v2/results.json)

2026-11-23，用户将 INIT Capital 的首次 `swapHelper` 配置纳入源码级 GT `AC-INIT-SWAP-HELPER-01`。测试夹具展示了一个已关闭窗口的实例。成立条件是同版本业务实例在初始化前已可被普通主体调用，实际生产窗口未知。[准入与测试路径出处](../dataset-workbench/evaluation-reference-extensions/20261123-init-capital-swap-helper-v1/plan.json)

## P-002 · 从条件表达式提取关键变量会遗漏决定资金去向的配置

2026-11-23 · 可用于候选筛选的局限。实验 11 的 ACTaint 对 INIT Capital 构建了 `MarginTradingHook` 的图，记录的关键变量只有 `CORE`、`POS_MANAGER` 和 `WNATIVE`。`swapHelper` 由本合约声明的 `initialize` 写入，随后作为 `coreCallback` 的收款地址和兑换调用目标。ACTaint 将出现在条件、断言或布尔比较中的状态变量纳入关键变量，写入规则以这个集合为起点，因此没有从 `swapHelper` 产生候选。实测通过了分析预检，候选为零，Sink 和 Taint 调用均为零。归因限于固定提交与该快照。其他规则能否在更多样本中补足这类变量，需要单独测量。[预检记录](../../experiments/11-actaint-buggy-batch/runs/20261030T024311Z-detect-all-v1/roots/root-1a22c5b0468aed4f3c1c/preflight/output/result.json) · [检测状态](../../experiments/11-actaint-buggy-batch/runs/20261030T024311Z-detect-all-v1/roots/root-1a22c5b0468aed4f3c1c/detect/output/host-result.json) · [固定版本的关键变量提取](https://github.com/Smart-Contract-Security/ACTaint/blob/02cb5ee9aca44b3a435a19927b1153b0d2cfa32d/src/build_cv_graph.py#L32-L78) · [首次配置及业务用途](../../datasets/test_cases/init-capital-h1/description/assets/evaluation-reference.json)

## P-003 · 初始化反证必须对应同一存储实例和初始化版本

实验 306 在同一份 123 个 GT 的清单上复核了 B1 的独有贡献。论文选版中，移出 B1 后少命中 6 个根因、少计 1 个独立误报。完整项目冻结扫描中，少命中 5 个根因、少计 18 个独立误报。两次都保留其余 Detector 的重复命中，并按剩余报警重新归并误报。论文引用这些数字时应注明裁决来自哪一组审计范围。[两组离线复算](../../experiments/306-scanner-retire-b1/REPORT.md)

2026-12-03 · 实验 305 将依赖部署或开市窗口的 31 个根因移出主评测。该决定按机制逐项复核，涵盖原审计已报告的 Unlock M-08；后续补录的 Behodler 配置期关闭权仍计入。论文报告 B1 时应注明口径，实验 301 的目标数为 36，清单修订 2 的目标数为 5。两次成绩使用同一批冻结裁决。[范围决定和逐项依据](../../experiments/305-initialization-scope-review/REPORT.md)

2026-12-03 · 首设窗口的误判会由多个 Detector 报出。按实验 303 的同一项目、操作与后果去重，registry 412 正式库的 B3 有 34 组 FP，其中 31 组指向初始化入口，30 组与 B1 是同一主张。Stader 占 B3 的 14 组。新窗待复核区 B3 的 51 组 FP 都涉及初设或工厂创建，46 组与 B1 重合。因此衡量部署证据的作用时，还应检查依赖同一窗口的业务目标和鉴权地址写入告警。[冻结主张分组](../../experiments/303-scanner-037-full-rescan/scores.json) · [Stader 的业务目标写入裁决](../../experiments/303-scanner-037-full-rescan/judgments/formal-c4-stader.json#L269) · [Reserve 的创建路径裁决](../../experiments/303-scanner-037-full-rescan/judgments/pending-c4-2024-07-reserve-3f133997e186.json#L182)

2026-12-03 · 首次配置 GT 的来源会影响论文主评测的解释。以 2026-10-29 的首轮 GT 快照为起点，交叉核对正式补录回执与 registry_version 412 的 B1 目标。主评测的 36 个首次配置根因中，31 个是后续补录（52 条 finding 中占 47 条），其中 25 个来自 10 月 31 日至 11 月 5 日的 ACTaint 复核与源码扩查阶段。25 个中有 24 个在冻结 ACTaint 输出的后续评估中命中，补录回执明确指向实验 11 原始报警的有 4 个根因。正式库另登记 Basin 版本 2 的条件性首设，因缺少克隆自身承担正式业务的实例证据而未进入主评测。这个来源分布支持在论文中单列依赖部署窗口的条件性首设，避免用同一基线参与扩充的样本推断独立泛化。现有证据可以量化样本来源和复核负担，实际暴露发生率仍需单独测量。[首轮 GT](../dataset-workbench/evaluation-reference-runs/20261029-v1/summary.json) · [r412 登记与补录索引](../../datasets/manifest.json) · [主评测纳入及排除理由](../../datasets/cohorts/overgrant-r412.json) · [B1 目标与 ACTaint 命中](../../experiments/301-overgrant-evaluation-r412/results.json)

2026-12-03 · 评估首次配置权是否值得作为论文的独立贡献时，可以看它在其余 11 个 Detector 之上增加了哪些结果。固定实验 303 的检测输出、根因分组和已裁误报，离线移除 B1，registry 412 正式库的系统命中从 113/154 变为 104/154，独立 FP 从 136 变为 114。B1 独有 9 个命中和 22 个 FP。新窗待复核区里，B1 唯一命中的 Panoptic H-01 同时由 B2 检出；移除 B1 后仍命中 7/147，独立 FP 从 151 变为 94。这两个样本上的边际覆盖可用于讨论 Detector 的研究优先级。链上发生率和单次漏洞危害需要另外的证据。[冻结命中与误报分组](../../experiments/303-scanner-037-full-rescan/scores.json) · [B1 误报归因](../../experiments/304-b1-fp-attribution/REPORT.md)

2026-12-03 · 实验 304 对齐 B1 的 56 个正式库 FP。50 个扩围入口中，46 个终审回执同时给出“源码条件成立”和“创建窗口未知”。这些入口在 0.3.2 全项目扫描时已有相同回执，扩大生产审计范围会直接改变这种条件性告警的数量。NFTX 提供了另一项同实现对照。开发时，子金库终审收到工厂同次创建、初始化的原文后排除该主张。独立版的项目范围仍有工厂实现，送审包缺少创建证据，终审再次报出该主张。这一实例支持分别报告源码范围、实际送审证据与部署窗口，模型贡献仍需同输入对照实验估计。[56 项归因及新旧证据包](../../experiments/304-b1-fp-attribution/REPORT.md)

2026-12-03 · 实验 303 将 12 个 Detector 用于完整项目生产范围。B1 在正式库命中 33/36 个家族目标，同时产生 56 个已裁独立误报。在新窗待人工复核区，B1 命中 1 个登记根因，产生 109 个已裁独立误报。复核 Union 时，原审计提交中的部署脚本能将代理创建与初始化定位在同一条部署路径。单看实现合约的公开初设函数会漏掉这份反证。两库样本来源和时间不同，这组差异可用于讨论审计范围和部署证据对测量的影响，无法单独估计年代的影响。[全库结果](../../experiments/303-scanner-037-full-rescan/REPORT.md) · [Union 裁决](../../experiments/303-scanner-037-full-rescan/judgments/pending-c4-2021-10-union-4176c366986e.json)

2026-11-23 · Basin 的 Aquifer 检查初始化版本大于零。项目的创建辅助代码用 `initNoWellToken` 将克隆初始化到版本 1，该克隆的 `reinitializer(2)` 仍可执行。同版本测试创建外层 ERC1967 代理时原子完成版本 2，并分别在克隆与外层代理上调用业务入口。审计反证需要对应具体实例和具体版本。此项提供源码层面的版本差异，实际部署中版本 1 克隆的使用范围仍未知。[部署参数构造](https://github.com/code-423n4/2024-07-basin/blob/7d5aacbb144d0ba0bc358dfde6e0cc913d25310e/src/libraries/LibWellUpgradeableConstructor.sol#L15-L23) · [外层代理创建](https://github.com/code-423n4/2024-07-basin/blob/7d5aacbb144d0ba0bc358dfde6e0cc913d25310e/test/WellUpgradeable.t.sol#L92-L99) · [逐项复核](../../experiments/110-init-review-principles/unmatched-alert-review-r226.md)

2026-11-23，用户确认将独立使用的版本 1 克隆上版本 2 的首次配置纳入 `AC-INIT-WELL-V2-01`。该范围明确对应克隆自身存储，实际部署暴露仍未知。[GT 准入记录](../dataset-workbench/evaluation-reference-extensions/20261123-basin-well-v2-initializer-v1/applied.json)

2026-11-23 的同批回测支持 P-003 的实例与版本区分。实验 113 排除了旧版在 Basin 普通 Well、Lens 和 NFTX 子金库规范创建路径的三项误报，同时保留 Basin 版本 2 的条件性首次赋权与 NFTX 工厂本体的首设根因。实验同时调整取证范围与裁决规则，这项对照无法分别估计二者各自的贡献。[配对结果](../../experiments/113-init-opportunity-replay/REPORT.md)

## P-004 · 从受保护的决定出发组织授权审计

2026-12-08 · 函数级语义的复用与调用点授权可分别测量。Backd 三处使用同一纯减法，均满足无回绕边界，但只有一处在写回前能确认仍使用同一版本的存储。即使把该处改为显式减记，原图中的增记报警也只转为扣减报警，63 条总量不变。这组样本支持分别评估算术识别、旧值有效范围和授权覆盖。三个真实文件的辅助调用均可静态求解，模型的实测增益仅在构造对照验证。[实验 349](../../experiments/349-account-write-decider/REPORT.md)

2026-12-08 · 相同的持有人授权关系在真实报警图中有不同缺口。分层样本中，22 条 FP 有账户额度证据。6 条已有显式额度依据仍报警，15 条只有其他依据，1 条增记没有依据。Spartan 与 Backd 的源码分别显示后置额度校验和本人或代理的分支如何约束同一次转记。可在抽取层分别检验成功分支覆盖和跨效果的角色绑定；能消掉多少报警及能否跨项目泛化仍需实测。[实验 348 的源码和原图](../../experiments/348-stratified-authorization-review/EVIDENCE.md)

2026-12-08 · 跨项目复核将“源码里有没有这种语义”和“当前表示是否能抽到它”分开测量。除 Maia 外的 98 份配置没有产生额度兑付依据，但经 435 条按角色入选的报警复核，至少 19 条涉及同量本人兑付，另有 47 条可由份额、奖励或凭证的核销解释。确认的 66 条中有 61 条报在付款目的地。清零老余额、扣减结构副本再写回，以及 modifier 在付款后扣账都提供了原规则未抽出的同类授权。按候选取样限制了面向全库的频率外推。[实验 347](../../experiments/347-cross-project-quota-review/REPORT.md)

2026-12-08 · 同一次结算里，字段增加可以表示账户的剩余额度减少。Maia 的 13 个入口有 26 对相关操作，从同一账户的上界、已用量写入和兑付对象可以同时解释写入方向和付款授权，消掉人工确认的 52 条 FP。固定的个人限流额度也能满足这组条件，因此仅凭这组局部证据不能断言业务资格已经成立。此次 38 份配置保留 47 个已知根因，未测出这种歧义在其他项目的实际漏报率。[实验 346](../../experiments/346-account-quota-settlement/REPORT.md)

2026-12-07 · 在固定源码、模型提示和图规则后，补齐 656 个缺失的局部增记答复，新增 627 项决定和 559 项可行风险，论文全量同根因命中仍为 45/123。Munchables 的代存数量增记已被标出，GT 对应的既有仓位解锁时间仍未进入该决定。此配对结果区分了补齐已生成的语义请求与恢复缺失授权关系各自的作用；它度量的是这 656 份答复的边际贡献。[实验 338](../../experiments/338-full-decider-replay/REPORT.md)

2026-12-07 · 统一授权图在直接可表达的开发集命中 45/57，扩至相同论文清单为 45/123。额外 66 项中有 24 项在相关路径报出风险，却没有指向原授权缺口。Ethena 的份额扣减已被识别，图仍缺实际 owner 的限制资格。评价受保护操作的识别能力时，可以分别度量是否定位操作，以及是否恢复了正确的授权依据。此结果限于同版离线回执，完整在线模型的增益尚未测量。[全量同根因复核](../../experiments/337-full-cohort-graph/REPORT.md)

2026-12-07 · [实验 320](../../experiments/320-credit-bound-payee-regression/REPORT.md) 在四个外部收款入口上按具体操作匹配经复核的收款角色，完整消除两处增记误报，一处依赖把未校验返回值的 ERC-20 调用视为转入。分支被放行、源码位置停止报警和整个入口停止报警是不同的实验结果。手续费对照在两笔外部付款发生时仍须独立的本金证据；当前结果尚未测量自动恢复角色关系的能力。

2026-12-07 · [实验 321](../../experiments/321-source-payee-extraction/REPORT.md) 将两个项目的业务名称和位置移出匹配输入后，静态结构仍可独立恢复两处收款关联。两者的可观测差别在于付款返回值是否约束后续增记。外部角色与操作的关联可抽取，并不单独证明付款已成功；结果限于两个已知开发实例。

2026-12-07 · [实验 318](../../experiments/318-role-only-credit-funding/REPORT.md) 在 13 笔写入上以出资角色匹配替代资产和数量匹配。2 个增记 GT 保留，9 笔合法写入的误报由 3 降至 1。可将“授权或操作是否由正确角色发出”的离散检查与经济价值等价检查分别建模。该面板未检验同路径不相关付款导致漏报的程度。

2026-12-07 · [实验 317](../../experiments/317-credit-decider-panel/REPORT.md) 对 13 笔已选定的真实写入实测两种上下文。只给写入和补给声明、消费逻辑均答对 13/13；扩充数组追加之后，纯静态也能命中 #13、#31。模型新增的 GYM 本金写入既揭示已命中根因的另一条证据，也使正常入金增加一笔误报。这里的语义标签完全正确，出资与入账资产的绑定仍不完整。评价应分别计算语义准确率、独立 GT、误报位置和误报入口。新项目或符号名缺乏语义的输入仍待验证。

2026-12-07 · **待验证的命题：用局部二分类补全授权图中的业务语义。** 编译器可确定一次写入的操作、索引和路径，写入是否给该账户新增一项可主张的权益仍可能依赖合约语义。可让 Decider 对预先定位的写入、账户和少量相关读写回答一个具体问题，记录答复对应的源码位置，由统一规则检查该权益变化的授权。在同一批按项目留出的候选上，比较静态规则与加入 Decider 后的逐条语义准确率、同根因命中和真实合法对照误报，并记录每新增一个正确命中的调用成本。已知的 #133 用局部静态证据即可恢复账户键；新增模型的收益仍待单独测量。GPTScan 已用模型识别 Solidity 中的关键变量和语句，NESA 已将小片段上的语义子问题交给模型。可检验的贡献是哪些授权事实适合这样恢复，以及这些事实能否跨家族复用。[实验 314](../../experiments/314-role-graph-local-account-index/REPORT.md) · [GPTScan](https://arxiv.org/abs/2308.03314) · [NESA](https://arxiv.org/abs/2412.14399)

2026-12-07 · 调用帧也会改变权益主体的解释。Vader 两个真实入口在同一处调用同一下游方法，下游看到的 caller 都是 Router，但被扣账的账户分别取自外层 caller 和外层地址参数。给出普通测试中的实例关系后，可以直接用编译器实参绑定区分两者。要判断最终授权仍需组合上下游的成功路径、操作和依据。在 3 个项目中仅加入 6 条实例事实，默认图的 263 项决定均未变化，尚未测得该帧投影的独立检出增益。[配对扫描与角色对照](../../experiments/328-instance-evidence-ablation/REPORT.md)

2026-12-07 · 同一类布尔返回的显示形式可来自不同分支条件，误认成同一谓词会把可行的跨帧路径判为矛盾。保留真实的调用帧及分支，再把最终扣方、接收方与上游账户记账一起求解，在 Vader 的正常测试配置下区分了本人指令和为另一成员发指令的结果。独立贡献可在更多有实例依据的项目上测量。默认 68 次回归只改变 208 张图的条件表达，原有风险位均一致。[真实场景及真值表](../../experiments/329-cross-frame-account-decision/REPORT.md)

2026-12-07 · 合约固定收款角色后，资产种类仍可由入口 caller 决定。把资产作为 D 的对象，使普通 swap 内的预设资产支付与独立开放的同一费用子步骤获得不同结果，也在另一金库生成了带后续出售指令的见证。Behodler 明确鼓励公开清理特定滞留资产，表现出相同的角色流；单靠该局部决定无法判明公开调度是否符合项目意图。两项开发 GT、六个真实合法对照及其中一个 FP 仅支撑这一局部边界。[实验 330](../../experiments/330-custody-asset-choice/REPORT.md)

2026-12-07 · 当出款资产本身来自参数时，可以从同一储备的入账分类和独立的正常兑付反推计量资产，再用真实扣账与付款共用的求值串起操作。Vader 的两个正常提款包装共用一处扣账，另一入口的付款资产可偏离该储备类别。构造的登记表允许第三种等单位资产时仍报风险，说明从正常用途归纳的资产类别和这个入口实际认可的替代资产集合还需分别取证。[实验 333 的原审与对照](../../experiments/333-reserve-asset-identity/REPORT.md)

2026-12-07 · 对没有账户键的标量账本，另一个入口中实际受鉴权的提款可以揭示谁有权支配这项余额。Maple 的两个独立提款用途使原审还款转记获得同根因见证，另一项目的 Core 现金调度也说明支配角色未必是经济利益所有人。真实修复版仍有两笔误报，检查与效果之间的重复余额观察和重复应付额计算需要分别建立同值证据。此项仅有一个双边转记项目，修复前后区分仍有缺口。[实验 331 的源码与消融](../../experiments/331-scalar-claim-transfer/REPORT.md)

2026-12-07 · 对 #35，专门验证集合为空的成功路径，在原增记位置恢复了校验为何接受的证据。10 个真实空批次上的无操作和有合法鉴权的增记需要分别验收。把对照的业务名全部替换后，路径仍然一致，但 3 项合法增记丢失了基于字段名的鉴权依据；使用不可变地址声明和实际通过的调用者比较后均恢复。逐层比较改名结果可以定位真实的泛化缺口，目前只在这个实验面板检验。[实验 332](../../experiments/332-collection-path-semantics/REPORT.md)

2026-12-04 · 正确恢复权益主体后，既有的授权建模缺口也可能显现。两个完整的合法合约方法都让持有人给 caller 明确授权，旧版因资产键等于 caller 而放行，新版改查实际扣方后误报。八个构造对照的误报总数同为四笔，逐笔比较才看出两笔消除、两笔新增。36 笔真实合法扣减没有同方向的新增，本轮实际触发的真实合法写入集中在两个已见项目。[逐笔对照与适用范围](../../experiments/315-role-graph-regression/REPORT.md)

2026-12-04 · 同一权益账本的一对加减写入可为账户维度提供局部证据。在 Vader 的两个反向入口里，同量划拨只改变第二键，分别对应其他成员向 caller 划拨和 caller 向成员划拨。#133 的报警由检查资产地址改为检查实际扣款人，首次按根因命中，反向的本人扣减消除了报警。Curves 的四处调用也采用了这个维度，其中两处本人扣减消除了报警。证据覆盖两份项目源码，作用域是实际配对的写入。[全库差异与合法对照](../../experiments/314-role-graph-local-account-index/REPORT.md)

2026-12-04 · 在同一份 registry_version 412 修订 2 清单上，从项目输入自动发现入口并求解，先前可直接表达的 57 个根因中只有 32 项同时取得原配置宿主字节码和同根因证据。另有 1 项在原配置下取得类型化求解证据。其余 24 项中有 11 项没有提取对应义务，7 项在关键主体或对象上绑定不足，6 项只有相邻操作报警。#133 的真实扣款行即使被找到，把二层映射的 token 键解释成持有人也会改变判题对象。这个对照能把表达能力、源级提取能力和根因计分分别测量。[全项目实验](../../experiments/313-role-graph-project-solve/REPORT.md) · [逐项对照](../../experiments/313-role-graph-project-solve/MATRIX.md)

2026-12-04 · 收款人与付款人相同，第三方仍可能无权决定交易发生。Connext 的 ERC-20 入池分支从传入的 router 扣款，再给同一 router 增记份额。同入口的原生资产分支要求本次调用足额支付，因而允许选择受益人。两个分支在生产源码对照中得到不同的二值判定。扩展到 registry_version 412 修订 2 全部 123 个 GT，五种决定可直接表达 57 个具体根因，其中 52 个来自原开发场景之外。66 项表达不足中有 31 项需要表示角色或配置写权限，18 项需要状态历史或生命周期。逐根因复核衡量政策和路径给定后的表达能力，整项目自动检出率须另测。[源码对照与样本分层](../../experiments/312-role-graph-coverage/REPORT.md) · [逐项依据](../../experiments/312-role-graph-coverage/MATRIX.md)

2026-12-03 · 在 BabySwap 的同一条计奖路径上，登记池与计奖键的一致性可以证明，实际成交池与计奖键的一致性仍有缺口。Anyswap 的两份独立源码提供另一组对照。V4 路由所用的 token 许可覆盖 spender，转账去向另由参数给出。V6 代币的代交转账把接收人签入消息并用于实际入账，提交人、付款人和接收人可取三个不同地址。两项观察支持把授权标注在具体决定及其操作数上。五个项目使用预选路径和人工给定的政策，跨项目自动发现仍待验证。[实验 311 的源码、实例与分项判定](../../experiments/311-production-role-graphs/REPORT.md)

2026-12-07 · [实验 323](../../experiments/323-decision-coverage-graph/REPORT.md) 在相同案例上将受保护决定与独立依据分开投影，按作用域、决定位、被授权的选择者或对象及路径条件计算覆盖。匿名判定器在同一条路径上同时识别 Anyswap 的已授权 spender 和未获授权的指令去向，也区分 BabySwap 的计奖池与实际成交池。结论限于已投影且政策明确的五个开发根因与七个受覆盖决定。

同一笔付款可能同时要求合格的执行者与指定的收款人。以两项条件的四种真假组合构造匿名图，实际调用当前求解器时，把执行者和收款人作为同一决定的两条备选依据，会放过两种仅满足一项的组合。将二者分别标成需要覆盖的决定，四种输出均符合给定政策。这个构造对照说明，生成哪些授权义务以及哪些依据可以互相替代，属于独立于求解的建模问题。它在实际项目中导致多少漏报仍需源码对照。[现行决定覆盖规则](../../Scanner/scanner/authorization/rule.py)

2026-12-07 · NGFSToken 在同一行余额写入上分别执行收方净额和手续费入账。把依据绑定到本次扣款和内部调用的具体效果后，两种转账入口少报 9 条目标增记，其他路径在同一行仍有 12 条报警。该观察支持按具体执行效果衡量授权覆盖。限定在 25 份开发配置的配对测试中，179 条目标共消掉 32 条，原有 20 个根因见证保留。[源码证据与逐行对照](../../experiments/342-transfer-credit-authority/REPORT.md)

2026-12-07 · [实验 326](../../experiments/326-account-clear-probe/REPORT.md) 给出局部语义识别的信息边界。一个真实权益账本与一个构造的合法公开采样计数器有相同的按账户清零、扣减总量和返回旧值关系，风险意义不同。该反例限定了只使用此局部结构的识别器；同一账户数值在支付或兑现中的用途能否形成跨项目可复用证据仍待验证。

2026-12-03 · 四类角色可用于标记地址来源。把同类参数合为一个节点后，检查参数 a 和检查参数 b 的两个 Solidity 函数得到相同投影，对 a 的相同写入在本人登记政策下却有相反结论。即使保存完整源码，代登记是否开放也需要协议依据。同版 PoolTogether Vault 的两个入口有逐字段相同的增记效果，受益人的选择依据分别来自本笔出资和已计提费用的归属。等值守卫子语言的穷举支持在显式政策、对象绑定和成功路径齐备时精确判定；完整项目上的源码提取与政策恢复仍待验证。[实验 310 的证明、生产源码和复核](../../experiments/310-finite-role-graphs/REPORT.md)

2026-12-03 · 论文评测需要说明各家族开发时实际审查了哪些生产入口。registry_version 412 的 154 个 GT 上，0.3.7 的 136 组独立 FP 中有 80 组的报警函数在两套旧源码范围内均无实现，这 80 组在 0.3.2 扩围后都已报出相同主张。另有 17 组 E1 误报的实现早已在旧源码中，开发选版的 18 个指定入口及 Bean 补测均未审查这些函数。开发样本上测得的 Precision 与整项目运行中的审计负担需要各自报告。[源码范围与历史裁决对照](../../experiments/307-scanner-037-scope-fp-comparison/REPORT.md)

2026-12-03 · 按实验 303 的正式库冻结结果，移除 B1 后余下 114 组 FP，其中 80 组从未被该轮 B1 报出。E1 在这 80 组中占 23 组，E3 占 24 组，两者无交集。按已保存裁决中的主要理由归类，E1 的全部 23 组中有 14 组涉及协议授予的角色职责或上游对扣款主体的绑定。E3 的全部 29 组中有 10 组只确认请求人可以触发给既定执行器的额度，缺少请求人能支配这份额度的证据。另有 7 组假定池中未记账的余额已有特定出资人享有排他权益。这些数字描述本次已裁误报的构成。[正式库冻结成绩](../../experiments/303-scanner-037-full-rescan/scores.json) · [Lybra 的销毁角色](../../experiments/303-scanner-037-full-rescan/judgments/formal-c4-lybra.json#L15) · [INIT Capital 的固定额度](../../experiments/303-scanner-037-full-rescan/judgments/formal-c4-init-capital.json#L256) · [DODO 的余额差额](../../experiments/303-scanner-037-full-rescan/judgments/deployment-7f265eb7a5bd0f8b.json#L16)

2026-12-02 · **分流所需的证据应在 Decider 之前备齐。** 实验 256（registry_version 252）的 91 个 A2 包均标记为完整且未截断，Decider 暂缓 57 项，其中包含 #144。组包标志衡量已枚举的边、依赖和源码位置是否收全；要归因 #144，还须核对决定授权的事实是否被枚举并交付。后续可固定候选、模型和分流问题，对照修订前后的取证规则，分别报告补齐的事实、改变的分流、保留的 GT 和终审工作量。取证前置能否同时改善召回和成本仍待检验。[任务包与分流记录](../../experiments/256-receiver-paired-corpus/REPORT.md) · [组包完整性计算](../../Scanner/scanner/rules/116-task-builder.cjs#L310)

正常转发的对照提示，入口参数提供 selector 只能说明谁提交了指令。Maia 的账户用户或已批准操作者可以直接决定指令；Vader 时间锁要求执行时的目标、金额、签名字符串、数据和时间与已排队记录一致。外部实现中，Safe 所有者以阈值确认整笔交易，ERC-2771 接收方通过受信转发器识别签名人，OpenZeppelin AccessManager 则按目标与 selector 为角色授权。这些例子支持将“谁提交”“谁批准”“批准覆盖哪些字段”分别取证。它们是有意选取的实现对照，生态频率与用于分类的准确率仍待测。[Maia 鉴权](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1886) · [Vader 执行](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L10912) · [Safe v1.4.1](https://github.com/safe-global/safe-smart-account/blob/v1.4.1/contracts/Safe.sol) · [ERC-2771](https://eips.ethereum.org/EIPS/eip-2771) · [AccessManager](https://docs.openzeppelin.com/contracts/5.x/access-control)

按 Scanner 的 registry_version 247 回看 C1，5 个预设目标根因中，#23 Chainge 与 #173 Yield 都涉及外层调用者决定如何使用持有人先前授给 Router 的 ERC-20 额度。实验 108 仅在 Yield 的终审中指出了这层关系，任务使用了模拟绑定的 Pool 实现并保留了余额和额度前提。同一轮 Chainge 报警命中 #24，额度方向恰好相反，由代理授给目标。#120 Revert Lend 提供了相邻例子，权利人授给工具的是 NFT 仓位操作权限。按资产持有人和授权方向区分同一入口的效果，可以解释入口命中与根因漏报并存；分别裁决这些效果能否提高召回，仍待对照实验。[C1 目标根因裁决](../../experiments/108-forward-recall-retest/target-review.json) · [Yield 组包方式](../../experiments/108-forward-recall-retest/assembly.json) · [Revert Lend 登记依据](../../datasets/test_cases/revert-lend-h4/description/assets/evaluation-reference.json)

2026-11-27，C1 的修订提出，#23 Chainge 的持有人代扣与 #36 Carrot 的 Pool 管理操作可以共用一个静态问题，即普通提交者能否在已有批准下自行改选下游函数。两例需要不同的权限证据。按这一解释，即使公开入口最终动用了受托权限，任何人均可触发且付款事项已确定的结算也符合授权。实验 108 已区分 #23 与 #24 的额度方向，并在含历史执行观察的任务中命中 #36。统一判据能否提高新项目上的根因识别率，仍待验证。[C1 研究定义](../planning/detector-families.md#c1-public-forwarding) · [逐根因裁决](../../experiments/108-forward-recall-retest/target-review.json)

实验 259 在相同证据包上要求逐项陈述授权边界。Chainge 的回执填入 `holder_allowance`，正文却将代理写成额度授予者，仍只匹配 #24。对 30 个历史入口的静态筛选保留了 108 的全部 10 个报警，指定根因的召回却随终审从 4/5 降为 1/5。另有回执将固定转账分支的效果归到可选函数的转发分支。这里可以分别核验授权方向和效果是否来自同一调用点。该次比较同时改变了提示、输出结构和预算，每项仅一次回执。[逐效果裁决及配对对照](../../experiments/259-public-forwarding-authority/REPORT.md)

实验 262 在 Chainge 上用已绑定的源码授予位置和参数校正了两条描述同一额度的记录，#24 按一个独立根因计。补入 13 行同源码资产接口声明后，终审仍未识别 #23。Yield 的同类持有人权限在含已绑定下游实现的归档包中被正确识别。这些开发对照区分了纠正已报告效果的归属与发现同入口另一项效果，两者的泛化仍待留出项目验证。[输入对照与逐根因结果](../../experiments/262-forward-authority-direction/REPORT.md)

实验 267 只改变终审提示，要求区分历史正常业务中的持有人 H 与当前提交者 A。Chainge 回执已在正文中区分两人，列出的入站额度效果却只引用 A 本次自付的行。由正常收款推断“B 可能受人委托”和证明“所选调用使用该委托”需要分别核对。该观察来自同一开发入口的一次配对，尚未测量独立样本上的频率。[配对回执和证据范围](../../experiments/267-forward-holder-context/REPORT.md)

实验 247 在三个已知目标上沿用同一 E3 授权命题与 Taint 提示，各取得一次同根因确认。#168 的放行条件已限制可铸数量；终审引用同一费用余额的累积说明与收款人设置，定位到受益人选择权。#11 提示同一余额更新函数中，发行与普通转账可由调用点绑定的零地址区分。该项目另有受信回调和退回兑换余数的发行候选，发现发行本身不足以判断越权。三个目标只做一次终审，候选成本和误报仍须另测。[同根因回执与静态差分](../../experiments/247-economic-credit-targets/REPORT.md)

实验 245 对 registry 247 的 44 个未覆盖根因逐项复核。在 #35 BGeoToken，正确的发行效果和批准逻辑可以同时进入局部片段。#168 PoolTogether 的发行也能定位，但组包报错，且证明谁应获得手续费还需入口以外的政策。#110 Munchables 与 #123 Spartan 显示，受益人仍持有资产或收到款项时，第三方也可能改变其既有仓位的退出或领取时点。研究上可以分别验证效果定位、政策证据送达、同根因裁决这三个环节。该次复核已知 GT，未测此拆分的泛化增益。[逐案与源码回放](../../experiments/245-uncovered-economic-authorization/REPORT.md)

实验 234 在四个已知开发案例上把检索顺序调为先抽取入口的按键写入，再查独立权限参照。102 个入口中 38 个通过第一步，8 个能找到 B，生成的 11 对与旧版逐对证据一致。这为“从受影响记录选择审计入口”提供了一个有中间分母的观察。单看 A 常常只能定位对象，B 才提供可检验的具体权限；在陌生项目上的筛选成本和覆盖效果仍待验证。[四案实验](../../experiments/234-a-first-pair-replay/REPORT.md)

实验 235 将同一检索顺序用于 registry 247 全库。3,734 个可修改状态入口中 801 个具有可进一步比较的记录写入，其中只有 14 个找到符合约束的独立参照，形成 17 对。四案之外分别为 3,632、763、6 和 6。由此可以分别报告定位受影响记录的成本和得到权限对照的比例。当前样本支持候选方向及证据等价，未测量两种实现的速度差异。[全库检索及证据差分](../../experiments/235-a-first-pair-corpus/REPORT.md)

2026-11-26 · 实验 229 对 registry 247 做 GT 知情复核。在选定 Scanner 与 228 均未命中的 51 个根因中，Ethena 与 LensHandles 的两个入口都出现了相关身份限制；同一权益记录的持有人给出了判断参数应指向谁的独立依据。观察支持在提取函数对时比较“对谁检查 P”，只有出现同名权限调用仍不足以证明主体受保护。该线索能否保持当前送审成本，需在源码盲筛时测量。[实验 229](../../experiments/229-pair-gt-census/REPORT.md)

实验 237 在这两个开发项目的 30 个入口中自动找回三个 A 及各自的直接参照。Lens 的四个 B 中，三个转移入口共用同一处清槽与同一持有人绑定。仅将它们的权属绑定换到另一 token，三个转移参照同时消失，独立取原持有人的 burn 仍成立。由此可以按同一 A 的策略义务合并多个 B，并保留各自的对象绑定证据。两案的 8 对合并为 3 项，能否在留出项目维持该成本仍待测。[开发集及对象键对照](../../experiments/237-holder-policy-pairs/REPORT.md)

2026-11-26 · 同一批 17 个函数对改按机制差异的报告价值报警，单独评估严重度。相对 225，四个新增报警中的两对恢复已知授权根因，另两对把同一金库的准入义务外推到配置操作，按原裁决计 FP。Centrifuge 与 yAxis 各只恢复一个入口，模型均评低危。这支持在评估中分列报告价值、影响等级、根因覆盖与入口覆盖。重复性以及配置类疑点对维护者是否有价值仍待验证。[实验 228](../../experiments/228-pair-reportability/REPORT.md)

2026-11-25 · registry 247 的 343 个叶子合约实例中，333 个未生成权限差异函数对；两个超过前二预算的实例均来自四个开发案例。其余 113 个案例产生 6 对，候选数量足以逐对复核，实际精确率与漏检仍需独立评估。[全库成本分布](../../experiments/203-guarded-write-pair-volume/REPORT.md)

2026-11-25 · 将写效果跨一个有类型的持久接收者归回入口，并把下游调用者与原始调用者分开表示后，Centrifuge 的两个 GT 入口均进入前二。四份开发快照上的完整找回从 2/4 上升至 3/4。源码唯一兼容实现仍不足以证明特定部署绑定，且同名金额参数的排序收益未经留出验证。[四案与对照](../../experiments/202-intercontract-guarded-writes/REPORT.md)

2026-11-25 · 在四个既知开发案例的 81 个共同写入候选中，加入记录归属绑定及按记录键的准入差异后保留 7 对。每合约前二完整找回从 1/4 升至 2/4。yAxis 第一名有真实的 strategy 准入差异，但 GT 对应 vault 的准入；共同写入多个字段不能保证两个谓词约束同一对象。三个本地可生成的案例，其目标函数都已包含部分权限检查。[实验 196](../../experiments/196-guarded-write-pairs/REPORT.md)

2026-11-25 · 待验证的配对规则：从 B 写入已有记录前实际执行的授权谓词出发，在同一记录类型的其他写入口中，寻找调用者能作出同类决定、但写入路径未建立等价授权的 A。INIT 中，取消和改写订单条款都由调用者决定如何处置指定订单，公开成交则执行订单中已保存的条款。源码还显示，更新入口已查到调用者的仓位，缺的是该仓位与目标订单的绑定。可在实验 176 的冻结候选上遮住已知函数对，按同一前二预算检验该证据能否改善排序。[取消与成交](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3251) · [更新](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3394) · [共同写入基线](../../experiments/176-common-write-pairs/REPORT.md)

2026-11-25 · 在 registry 237 的 31 个业务地址根因上，把持久地址的用途限定为实际业务合约调用目标后，同一批 191 报警中有 4 个旧 TP 与 2 个旧 FN 同时移出家族。XBridge 和 NFTX 则因同一入口存在独立的合约调用关系而保留。该队列的 Recall 从 25/31 变为 21/25，Precision 从 25/27 变为 21/23；两次评分共用原回执，差异来自目标语义与评估分母。对其他家族和样本的适用性需另行验证。[形式定义与逐根因对照](../../experiments/195-business-callee-gt-scope/REPORT.md)

2026-11-25 · 在实验 176 的冻结榜单上诊断多字段共同写入。按每个入口可达的业务写声明去重，至少共写两项时，31 个合约的 580 对缩为 234 对，完整登记参照由 14/16 降为 4/16。其中 30 对的全部共享声明只被该对的两个入口同时写入，只有 7 对还满足每个单独声明均被两个以上入口写入。Maia BranchPort 两本债务账各自都只有这两个写入口，第二本账加强业务解释，但单独任一本已能定位该对。联合写入频度可作排序特征的假设，尚未在独立数据上验证。[冻结榜单与统计口径](../../experiments/176-common-write-pairs/REPORT.md)

2026-11-24 · 为共同写入的变量贴语义标签，可能选对审计对象，却仍无法选定该对象上的正确参照函数。在实验 176 的冻结榜单中，按同一目标合约内两个入口的写声明交集完全相同计数（含参照对自身），Maia BranchPort 的双债务账只有 1 对，INIT 的订单表有 9 对，yAxis 的 vault 记录有 35 对。后两例需要进一步考察记录键的来源、写入的子字段，以及 B 的谓词与受影响对象的关系。三者的业务含义来自已知案例的源码回顾；这种区分能否提高全榜前二召回仍待独立重排验证。[冻结候选与评分](../../experiments/176-common-write-pairs/REPORT.md) · [逐对源码依据](../../experiments/153-pair-level3-census/pairing-signals.md)

2026-11-24 · 同写状态可生成相近业务入口的候选组，有限预算会显著改变能找到的授权参照。registry 236 的 16 个开发 GT 中，全榜生成 14 个完整参照，每合约前二保留 7 个；四个有潜在净增的 GT 则从 3 个减到 1 个。INIT 和 yAxis 的真正参照与其他写入者发生并列。该实验只测配对，尚未测量授权谓词能否改善同预算排名或最终报警表现。[实验 176 的冻结结果](../../experiments/176-common-write-pairs/REPORT.md)

2026-11-24 · 同一状态的写入者可作为寻找授权参照的入口。在 registry 236 的 16 个已知函数对机制中，12 项在入口中直接修改相同字段或按对应键写同一记录，展开内部函数后为 14 项。把六个重复的在位 owner 写入算作一组后为 9/11。四个潜在净新增中有三项在入口内呈现按键更新关系。写入联系能确定候选组，选择组内参照仍须比较具体权限，候选规模及泛化能力待测。[静态证据与竞争入口](../../experiments/153-pair-level3-census/pairing-signals.md)

2026-11-24 · 同一数据角色可以在不同入口以不同名称出现。Centrifuge 两侧的 receiver 与 owner 都对应被消费的权益持有人，原谓词可迁移。TraitForge 则给出一个边界例子：两个业务入口的批准表达式相同，NFT 在另一次操作中认证的是业务合约。这项下游证据不能建立原函数对的③级参照。按更正口径，registry 236 的 61 项历史未覆盖机制中有 4 项具备③级参照，比此前多 Centrifuge 一项。[第③层全库重查及更正](../../experiments/153-pair-level3-census/REPORT.md)

2026-11-24 · 授权参照的正例构成受已有 Detector 覆盖范围影响。22 个已有修复参照中，严格层有 9 项，其中 8 项已覆盖；把 6 项写入现任 owner 的结构合并后，严格层占比由 9/22 变为 4/17。另有虚拟账户带款变体、默认费率写入和订单归属三个不同实例。该对照支持并报机制数与重复结构的敏感性，能否在未知协议中低成本检出这些类型仍待测。[分层与逐案依据](../../experiments/151-pair-evidence-levels/REPORT.md)

2026-11-24 · B 的代码能说明 A 怎样修，和 B 能为 A 的预期权限提供独立依据，是两个可分别评估的问题。INIT 的订单更新和取消共享同一仓位归属等式；Gondi 在 B 检查新要约人，旧分段归属义务要由 A 的接口确立；TraitForge 的两端甚至写着相同的批准表达式，只有结合“调用者是否必为 owner”的前提才能看出区别。这些是十项已知开发案例的范围判断，跨项目可发现性和候选成本尚待实测。[逐项源码及判断](../planning/paired-function-source-witnesses-r235.md#十项中哪些能由函数对本身举证)

2026-11-25 · 实验 207 中，Centrifuge、Maia、yAxis 的 7 对登记有效参照均已送审，得到 3 次否决、4 次未决。Centrifuge 两份否决把 A 的映射谓词读成了 B 应逐字执行的条件。Maia 的输入含 token 准入和策略登记的读取，却漏掉策略登记写入。yAxis 的移除回执提出了下架后清退的可能，新增回执则明确指出清退解释不适用于新增。需要分别验证角色映射的表达、授权状态写入的检索和业务政策的举证要求。在同一队列上单独改变这些因素后，才能归因其对召回与误报的影响。[实验 207 回执](../../experiments/207-pair-taint/results.json) · [输入构造](../../experiments/207-pair-taint/packets.cjs)

2026-11-25 · 同一队列和终审设置下，仅补状态来源得到 3/4 个开发 GT，单独澄清角色为 1/4，两者合并为 2/4。Maia 在两组含登记状态来源的输入中均获确认；Centrifuge 的 mint 仅在状态组确认。三个版本均消去了原 RootPort 报警，开发样本外六对均无报警。单次对照支持进一步检验状态来源的价值，角色提示与状态证据的交互和跨项目表现都需要独立复测。[实验 210](../../experiments/210-pair-task-builder/REPORT.md)

2026-11-25 · Centrifuge 的相同状态包在八次新调用中确认 2 次，相同合并包确认 4 次。相同合并包曾分别得到确认、未决和否决；9 份确认均引用了同一条被注释的权限检查。因而 210 中相差一个 GT 的结果不足以归因于角色映射或追问。现有证据支持把可验证的账本主体和需独立证据的业务政策分开裁决。这项裁决改动的效果仍待验证。[实验 212](../../experiments/212-pair-verdict-repeats/REPORT.md)

2026-11-25 · 同一批状态来源输入采用分立判据后，15 份有效回执中 12 对被判有实现差异。其中 2 对判政策适用，6 对待证，4 对不适用。Centrifuge mint 和 yAxis 增删策略的目标参照都落在政策待证组，说明模型可以保留源码差异的结论，同时暂缓漏洞报警。本次另有 2 份截断，未测同请求重复性。[实验 214](../../experiments/214-pair-split-evaluation/REPORT.md)

2026-11-25 · 对照 214 的待证判词与登记 GT，Centrifuge 两份有效回执都看到了额度扣减，但理由没有把扣减与持有人原本可执行的全额领取联系起来；yAxis 两份回执都识别了角色与 vault 准入，却缺少围绕治理撤销后角色仍有效的条件对照。下一轮可测终审能否分别写出受影响主体、保持其他条件不变时变化的操作能力，以及支持合法代办或清退解释的证据。具体后果可验证，政策适用性仍须独立举证。两份 GT 均标注了相应政策推断，本观察不改变冻结裁决。[双判据回执](../../experiments/214-pair-split-evaluation/results.json) · [Centrifuge GT](../../datasets/test_cases/centrifuge-m4/description/assets/evaluation-reference.json) · [yAxis GT](../../datasets/test_cases/yaxis-m13/description/assets/evaluation-reference.json)

2026-11-26 · 实验 225 只改提示词后，17 对全部被判实现有差异，去重仍命中 2/4 并新增一项误报。Wildcat 的判词把已有到期记录和 market 不受控视为可并存，冻结裁决显示有效记录的创建受 market 准入保护且相关集合只增不删。条件对照本身应核对两个状态能否共存。RootPort 还显示共同配置写入与未见例外不足以推定初始化条件适用于更新。[对照回执与结果](../../experiments/225-pair-consequence-prompt/REPORT.md)

2026-11-26 · 两案 CHC 对照进一步区分了登记时检查与使用时仍有效的资格。Wildcat 的登记集合只增不删，恢复记录隐含当前资格。Maia 的 token 资格可独立撤销，策略登记时进行的检查不足以保证当前资格。两案的任意初始状态对照均允许资格差异，加入写入历史后才分开。该结果来自两个已知开发对照上的手工切片，自动提取与端到端效果待验证。[资格切片与对照](../../experiments/226-pair-state-reachability/REPORT.md)

2026-11-24 · 业务路径配对、直接权限参照检索和按根因发现问题需要各自的分母。实验 146 的同十份开发快照，在冻结的局部路径最高分榜单上把每案预算从 5 对提高到 25、50、100 对，十案总候选席位由 50 增至 250、495、927，完整找回登记参照的案例由 0 增至 3、5、7。该诊断只改变截断，没有增加语义评审。AurumNodePool 两个目标的最佳参照均为零分，与其他候选并列第 35 至 45，因此放宽预算也会纳入排序器本身无法识别的关系。ChiralDetector 在一个 Phi 协议上对 3,217 个静态路径对做语义筛选，最后按根因报告 13 项，文中没有这些根因首次出现的静态名次。两项结果可以同时成立。[实验 146 冻结排名](../../experiments/146-chiral-path-retrieval/results.json) · [AurumNodePool 原始分数](../../experiments/146-chiral-path-retrieval/frozen/S02.json.gz) · [ChiralDetector 表 5](https://arxiv.org/html/2607.17987v1#S6.SS3)

2026-11-24 · INIT 的添加抵押品和偿还债务共用转账库，连同库内的校验分叉都能配上。这一联系可以由源码验证，却没有提供订单归属的证据。从整个入口打分改为取局部路径最高分，真正的更新与撤单参照由第 2 降到第 8，同十案完整找回原参照的前五结果由 1/10 变成 0/10。值得在独立项目上检验，当参照路径中的检查直接约束同一业务对象时，它能否更可靠地支持权限迁移。[实验 146 的排序对照](../../experiments/146-chiral-path-retrieval/REPORT.md)

2026-11-24 · 语义最相近的两个函数可以共同省略同一项权限。yAxis 的策略增加和移除在两种源码排序下都排第一，能提供 vault 准入条件的排序入口在两臂都落选。INIT 的两个建单入口能说明订单归属从何而来，只有撤单入口实际检验既有订单归属。十个开发快照每臂每案五个候选时，两臂都在三案中包含目标入口，但直接参照召回是 0/10 和 1/10。可检验的后续假设是在同一对象的入口集合中选择能独立支持该项决定的参照，比较它与两两相似度排序的效果。[实验 145 的冻结对照](../../experiments/145-pair-retrieval/REPORT.md)

2026-11-24 · 函数对能否从源码选出，与参照中的权限能否迁移，是两个可分别检验的命题。INIT 的更新、撤单、成交都改写既有订单，只有更新和撤单还按调用者查自己的仓位。反过来，Decent 的两个入口以相同参数执行同一铸币操作，源码明确允许 router 与 owner 各走一个入口。后续评估应先冻结无标签生成的候选，再评估对具体授权差异的判断。[实验 144 的配对证据复核](../planning/paired-function-source-witnesses-r235.md)

2026-11-24 · 同一授权可以约束写入不同字段的业务函数。INIT 的订单更新与取消共享仓位归属，yAxis 的策略增删与排序共享 vault 准入。将“参照函数中执行的条件可直接消除登记根因且保留合法用途”作为证据门槛，registry 235 的 165 项中有 22 项满足，10 项位于当前覆盖之外。Spartan 的本人领取与可指定成员的批量领取表明，权限差异本身不能确定政策。此为基于已知 GT 的范围观察，预测精确率与跨项目泛化待测。[实验 144 的判据与逐案材料](../../experiments/144-paired-function-authorization-scope/REPORT.md)

2026-11-24 · “已有权益属于 H”和“本次处置由 H 决定”是两个不同命题。可把不同操作者能改变同一已有权益作为统一筛选条件；确认时另问，对本次具体改变的决定权能否从可疑入口之外独立建立，以及所有成功路径上的检查是否把决定权绑定到实际受影响对象。INIT Capital H-01 中订单保存的仓位标识和撤单时的归属校验提供可核查参照；Centrifuge M-04 中第三方可以消耗领取额度是代码事实，持有人应独占领取时机和数量则在登记 GT 中标为推断。公开结算与越权代办可以有相同代码形状。七项开发样本是语义研究队列，能按同一证据门槛从源码确认的数量待测。[INIT 登记](../../datasets/test_cases/init-capital-h1/description/assets/evaluation-reference.json) · [Centrifuge 登记与限定](../../datasets/test_cases/centrifuge-m4/description/assets/evaluation-reference.json)

2026-11-24 · 对同一“鉴权可否拒绝”问题，角色谓词的结果去向与显式门禁拒绝条件的可满足性提供了互补证据。全库 13 份任务中，前者恢复三个开发 GT，后者恢复 Gro。SMT 同时带出不承担鉴权职责的无符号数值断言。5 份有效确认对应 4 个独立 GT，4 份未决和 1 份无效保留在请求分母；结果支持分开度量结构筛选、语义裁决与根因去重。对未知项目的预测能力仍待验证。[实验 135](../../experiments/135-always-passing-auth/REPORT.md)

2026-11-24 · 同一冻结全库上只扩展地址和简单读取，SMT 可处理的显式检查增加 1,033 条，新证明的两条恒放行都是固定数组的长度断言。两者属于同一项目，Taint 均排除，鉴权 GT 增量为 0。这组配对结果量化了表达式覆盖、恒放行检查和授权根因在这次扩展上的不同增量。[实验 138](../../experiments/138-always-passing-auth-v2/REPORT.md)

2026-11-24 · v2 剩余 2,897 个位置中，函数调用或成员读取作为首个阻碍占 62.3%。从源码位置抽取的 80 条中，8 条直接检查调用者或消息来源，另 4 条核对参与者角色、所有权或权益。位置加权的抽样表明，为显式检查增加语言支持时，授权职责只占这批样本的一部分。同文本的数值转换 124 条集中在 4 个包，报告可同时给出位置数和源码包数。该抽样没有判断这些条件是否恒放行。[实验 141](../../experiments/141-detector-a-residual-profile/REPORT.md)

2026-11-23 · 在 registry 235 的 99 个源码包内，同一函数或修饰器直接混用原始和还原身份的共 10 处，集中在 4 包，其中 Holograph 占 6 处。源码分散到多个声明的 TIME 没有这种共现。频率可度量审计工作量，优先级的预测价值仍需按具体敏感效果复核。[实验 123](../../experiments/123-mixed-sender-frequency/REPORT.md)

2026-11-23 · 可以按“鉴权能否因身份不符而拒绝任何调用者”归并语法不同的缺陷。Curves、RabbitHole 丢弃身份比较，Gro 执行的区间析取对所有无符号索引恒真，Lybra 调用只返回角色布尔值的治理查询并忽略结果。这四例在相应配置下均使该鉴权环节的身份拒绝集合为空。可检验的前提是协议本应排除至少一种可达身份；确认权限漏洞还需把放行连接到受保护效果。该归并来自已复核案例，全库按新判据的数量待核。[Gro 的索引检查](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L1687) · [其他三项的范围研究](../../experiments/122-unenforced-identity-predicate-scope/REPORT.md)

2026-11-23 · 研究鉴权约束失效时，可分别记录指出局部异常所需的代码，以及确认未获授权的效果能够生效所需的证据。Curves、RabbitHole 的独立比较语句能直接显示布尔结果被丢弃，Gro 的范围析取本身对索引没有筛选力；三者仍须把局部异常连到受保护效果。Lybra 单独一行角色查询能否拒绝请求取决于被调用函数的失败语义，TIME 则须对照转发者、批处理和接收方对身份的约定。此区别来自登记案例回顾，尚未进行单行输入与完整证据的盲测。[旧类案例](../../datasets/ac_categories.json) · [实验 122](../../experiments/122-unenforced-identity-predicate-scope/REPORT.md)

2026-11-23 · “鉴权结果被丢弃”只覆盖授权意图与执行不一致的一种实现形态。更一般的可检验命题是：对某个具体效果，实际通过既有鉴权并提交效果的请求，应属于协议证据支持的授权集合。要让命题可证伪，预期资格须有独立于可疑判断的依据，并能把额外放行定位到现有鉴权的某一环。registry 235 的手工类有 13 个案例对应 13 项根因，丢弃布尔值的窄形态占 3 项；这是回顾性对照。跨项目的识别能力、误报和类外适用性仍待验证。[旧类与候选判据](../planning/detector-families.md#身份比较结果未用于鉴权)

2026-11-23 · 限权 modifier 丢弃身份谓词的窄定义在 165 个机制中得到三个不同项目的支持。Curves 与 RabbitHole 直接比较身份，Lybra 把同一判断交给治理合约并丢弃返回值。要确认第三例，还须辨明角色查询在拒绝时会返回 false 还是内部回滚。三项均为回顾性范围匹配，未知项目上的预测能力仍待测量。[实验 122](../../experiments/122-unenforced-identity-predicate-scope/REPORT.md)

2026-11-23 · 限权修饰器中显式写出的身份谓词，可以为同一入口的敏感效果提供一项可检验的必要条件。Curves H-05 的两个修饰器都计算了身份谓词，却丢弃结果；同文件另一份所有者修饰器经内部函数落实了拒绝。这里可直接对照源码暗示的权限与实际能提交效果的调用者。单案支持这一机制解释；窄版规则在其他项目中的精度和新增覆盖仍待测。[判据及同文件对照](../planning/detector-families.md#身份比较结果未用于鉴权)

2026-11-23 · 方法设计与研究问题。用户提出把七个 Detector 按审计时追问的决定权组织起来。工作假设是，先确定谁在替谁决定什么，再为这项决定收集授权依据，有助于区分合法用法与越权。四组允许重叠，也允许 finding 落在四组之外。

| 审计问题 | Detector | 区分合法与越权所需的证据 |
|---|---|---|
| 谁能为实例建立、改变或关闭关键配置？ | ① 首次配置、⑥ 鉴权地址写入 | ① 要核对实例、配置阶段和首设机会；⑥ 要对齐同一鉴权槽的任命权、写入和实际用途。 |
| 函数调用关系是否落实了受保护效果所需的授权？ | ② 公开子步骤、对端实例配对（候选） | ② 比较两条进入子步骤的路径；配对候选核对同一调用点能触达的接收实例及其与调用方的业务关系。 |
| 谁能决定动用某个持有人的资产？ | ③ 第三方直接扣款、④ 业务指令代扣 | ③ 核对本地余额、实际操作人和数量；④ 核对已获额度的业务合约凭谁的指令付款。 |
| 请求方有权决定跨合约交互中的什么？ | ⑤ 受托执行、⑦ 外部合约身份 | ⑤ 核对借谁的身份选择下游操作；⑦ 核对谁认可对端有资格作证或支配资源，以及它的选择影响谁的权益。 |

**已有观察。** Reaper 的公开赎回与公开存款都有父子调用结构，结果随谁承担扣款、谁拥有份额而不同。DODO 一次性设置条件与调用者资格的区别见 P-001。两例支持按授权问题选取证据。现有回放测量了各 Detector 的表现，四组结构带来的增益仍待独立测量。[父子流程及合法对照](../planning/public-substep-pattern-v1.md) · [家族实验与重合机制](../../experiments/86-full-detector-e2e/REPORT.md)

**判据与验证。** 对每个 finding 单独记录效果、授权依据的来源及适用范围、实际决定者，以及缺少等效授权的可行条件。只有参照证据可独立核实时才主张授权不一致。按项目和同源实现留出样本，请两位审计者在看不到 Detector 标签时独立标注问题类型、证据和范围外项。在相同模型、源码与预算下，比较通用审查与按问题取证和裁决，并报告逐家族及全库去重结果。既有工作已直接研究跨合约受托调用与代扣额度，应就重叠适用范围比较。[Confusum Contractum](https://www.usenix.org/conference/usenixsecurity23/presentation/gritti) · [Approve Once, Regret Forever](https://www.usenix.org/conference/usenixsecurity25/presentation/ruaro)

2026-12-08 · 实验 362 对 100 份配置的实际求解器输入作逐字节比较。三组匿名图各自同时含 FP 和同根因 GT，涉及 12 条已裁 FP 及 #31、#72、#133。一个具体机制是源程序的准入检查在翻译时消失，受限发行与公开权益增记随后得到相同输入。该结果给出当前表示的区分能力反例。扩大后的图表示能否在不同源项目中恢复该差别仍待验证。[全库对照和原始图](../../experiments/362-principal-and-operation-scope/REPORT.md)

2026-12-08 · 待检验的设计是让 Decider 对编译器枚举的操作先解释权益、权限或配置的业务含义，并提名可核对的鉴权语句；验证器回到原始实现，绑定真实资源、主体和成功路径。TRACE 已研究模型前置选取敏感函数，FLINT 已研究模型提议访问和检查、程序计算授权覆盖。对 Solidity 的研究问题是这种分工能否同时减少决定错认与依据漏接，并保持操作级召回。模型前置本身已有先例，Scanner 的净收益尚待配对实验。[文献与工业实践调研](../literature/searches/authorization-semantics-first-2026-12-08.md)

2026-11-23 · 函数调用关系组的待验证假设。下游组件 B 保存的上游实例引用，可以提示其资格取决于“为哪个 A 服务”。对照两个均由正规工厂创建、但服务于不同 A 的组件，可区分组件来源与具体实例配对这两项授权事实。公开选择组件可能是正当业务；只有效果确实依赖该配对时才支持不一致判断。尚无此方向的独立覆盖测量。[候选与合法对照](../planning/detector-families.md#跨合约调用中的对端实例配对)

2026-11-23 · 全库 GT 复核给出了这项假设的适用边界。TempleDAO 的旧池以单地址记录迁移方，Astrid 的合法凭证通过角色集合授权协议，Curves 的手续费和持仓账本靠两个实例的业务配置衔接。三个运行期根因中，唯一尚无七家族命中的是 Curves，它允许在较早的一次交易中替换后续调用目标。TrustPad 说明配对还能解释复合 GT 的一个分支，修正来源认证后仍须检查奖励会计。这些观察来自已登记 GT。比较同一协议内服务于不同实例的正规组件，仍需留出项目验证。[实验 114](../../experiments/114-counterparty-pairing-gt-scope/REPORT.md)

2026-11-23 · 同一条跨合约调用边的两个方向对应不同的审计问题。固定 B 后，比较经 A 调用与直接调用 B 的两条路径，可以解释上游真实付款、数据生成或配套记账被跳过。固定 A 后，比较其选择不同 B 的能力，则能解释对端资格问题。在同一个 165 机制分母上，公开子步骤方向得到 20 个直接运行期权限或状态机制，12 个尚无既有七家族命中。两种研究范围都能解释 TrustPad 的迁移来源分支。此观察支持按授权问题组织 Detector；未知项目的检出效果仍待测量。[实验 115 的实例与边界](../../experiments/115-cross-contract-public-substep-scope/REPORT.md)

2026-11-23 · 为调用边引入一个可证伪的修复假设：只允许指定上游调用下游时，登记问题应消失，正常功能应保留。GYM 的修复版本直接加上已有的 onlyBank。Vader 的 swap 明确支持用户直调，mintSynth 同时服务 Router 和 Vault；对它们实施 onlyRouter 会删去合法行为。这些反例给“调用者身份约束缺失”与“上游验证了输入、下游未验证”划出了可以检查的边界。[逐类计数及源码](../planning/detector-families.md#跨合约公开子步骤绕过上游流程)

2026-11-24 · 审查单个下游效果时，可以先问，脱离所选上游后，哪项业务仍有权产生同一效果。GFA 的 `releaseCoin` 清除指定用户待领额，正常付款由主币在返回后完成。Spartan 则有面向用户的 `Pool.add()`，明确复用 `addForMember(msg.sender)` 为本人铸造份额，建池流程也调用该函数。这两条合法路径反驳了对单个 Router 入口的专属性，但没有说明跨交易留存的差额归谁。待检验的是，在未知项目中，要求分别给出合法独立用途或必须配对的动作，能否减少对通用组件的误报并保留真实流程绕过。[GFA 清账](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L210) · [上游付款](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L873) · [Spartan 用户入口](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L1368) · [建池调用](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L1628)

逐项复核实验 142 实际命中的 10 个家族 GT（registry 236 重评）。GYM 的已付款入账、GFA 的质押登记、部署配置、周期计提与领取清账、PoolTogether 的配置中继开奖、Vader 的抵押锁份额均有具体上游流程。Gondi H-03 的公开修复复核进一步确认，`distribute` 只接受 owner 配置的单个 Liquidator，地址可更新。Decent M-03 则允许多个合法桥适配器，原审裁判建议按实际 caller 地址查白名单。Yield M-07 的修复保留公开创建，改用普通 CREATE 消除按资产预占确定地址造成的接入阻塞。若以接收端是否缺少必要的来源授权归因，前八项支持具体上游组件，Decent 一项支持合法组件集合，Yield 一项应归工厂部署与接入流程冲突。该回顾使用已知 TP，GFA 四项来自同一实现，未测留出项目；实验 142 的冻结计分另见原记录。[本轮入口](../../experiments/142-receiver-taint-output-budget/results.json) · [逐边源码](../planning/cross-contract-public-substep-source-review.md) · [Gondi 修复复核](https://github.com/code-423n4/2024-05-gondi-mitigation-findings/issues/43) · [Decent 原审 M-03](https://code4rena.com/reports/2024-01-decent#m-03-missing-access-control-on-utbreceivefrombridge-allows-utb-swaps-to-be-executed-without-spending-bridge-fees-while-bypassing-feeswap-instruction-signature-verification) · [Yield 修复版](../../datasets/test_cases/yield-m7/fixed/contracts/JoinFactory.sol#L14)

在同一队列按新边界计分，仅收紧裁决使 Gondi 的清算来源转为待证。将同版接收函数、合约和继承接口的声明注释交付给同一 Taint 后，Gondi 恢复，Decent 明确识别适配器集合，Loopring 两项未再确认。相反，TwabController 的 Vault-only 注释引出了本次新增误报，因为调用者只能写自己名下的 vault 命名空间。接口约定能解释某个身份为什么重要，业务效果仍需落实到真实受保护对象。这是已知开发队列的观测，尚缺按项目留出的验证。[仅修订裁决](../../experiments/148-receiver-origin-authority/README.md) · [补入声明后的逐效果对照](../../experiments/149-receiver-declaration-evidence/README.md)

2026-11-23 · 评估预筛时，路径证明和审计工作量使用不同单位。实验 73 证明 26 条候选路径不可达，37 个入口却各自仍有路径待审。跨合约来源授权的实验 118 在 6 个入口上证明了 3 类局部主体约束，也没有据此核销完整入口。值得在留出项目检验的是，当证明覆盖同一业务效果的全部授权义务时，是否能在保留 GT 的同时减少整包复核。[路径级计数](../../experiments/73-smt-path-feasibility/REPORT.md) · [入口级试验](../../experiments/118-source-authorization-screening/README.md)

2026-11-23 · 同一规则在 7 个开发源码包保留 59/101 个候选，在库中其余 92 包保留 190/273 个。另一方面，65 个零候选包中有 54 个仍存在未解析调用点。按整包报告筛选收益时，需要同时呈现实际请求分布和源码解析覆盖，才能解释工作量为何集中到少数项目。两组来源不同，差异的成因尚未隔离。[实验 119](../../experiments/119-source-authorization-workload/README.md)

2026-11-23 · 组件间的持久配置可以出现在调用边的任意一端。实验 120 在原始生产调用点上，靠上游持有接收地址保留 10/11 个开发目标。另一个中继在运行时接收 listener 参数，但 listener 自己配置了中继角色。加入反向条件，全库额外送审 6 份并保留这一目标。这个结果支持把地址关系用于筛选，效果专属性和合法调用方集合仍须单独检验；留出项目上的增益待测。[双向条件及消融](../../experiments/120-source-authorization-address-relation/README.md)

2026-12-02 · 跨合约调用中，由持久字段选择的接收方可以随实例和时点变化。已有材料支持两种程度的结论。Vader 的 `Router.POOLS` 绑定来自竞赛借贷测试的部署配置；Phoenix Finance 的 `phxSwapLib` 有指定区块末的原始槽值，可以据此解码出当时的接收地址。GYM 则有历史 Bank 实现及事发后的正常调用记录，事发时 Bank 代理的 `singlePoolAddress` 槽值仍待核实。可检验的设计是让各 Detector 共用按实例、时点和槽寻址的本地状态视图，仅为源码实际读取的字段取证。评测时将本地构造场景与历史实测快照分别标记，比较加入历史状态前后可确认的调用关系数、误绑定数和新增取证成本。对留出项目的收益尚待验证。[Vader 实例绑定实验](../../experiments/198-vader-bound-substep/REPORT.md) · [Phoenix 区块末快照](../../datasets/test_cases/dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report/description/assets/storage-snapshots/block-40067322-r1.json) · [GYM 证据时点](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/description/assets/bank-flow-evidence.json)

同一命题的输入盘点在八个项目中确认六个有实例关系。Yield 已用模拟实例、immutable 和指定参数的查询把 Router 关联到 Pool；Carrot 两次仅给实例关系都待核，加入一次执行观察后才获一次确认。可据此把“定位正确实现”与“证明该配置允许某次操作”设成两个独立的实验终点，比较有出处的部分状态在离线场景和历史状态上的解析效果。[实验 287](../../experiments/287-scanner-auxiliary-evidence/REPORT.md) [实验 288](../../experiments/288-scanner-instance-state/REPORT.md)已在 9 个案例目录区分了 12 次有依据的实例读取、4 次未知和 1 次只在显式假设下成立的读取；尚未测量对漏洞裁决的影响。

2026-12-03 · LAND #91 与 Carrot #36 揭示了受托执行案例在源码评测中的两种证据缺口。LAND 保留了 NFT 合约对 Minter 的鉴权，缺少 Minter 实现，无法核实谁能指令它。Carrot 保留了公开转发入口，缺少事发版本 Pool 的实现，无法从源码比较普通用户与 Carrot 更改 Pool 所有者的权限。两案按同一材料标准排除。[LAND 归档评测](../../experiments/296-overgrant-evaluation-r407/REPORT.md) · [Carrot 归档评测](../../experiments/301-overgrant-evaluation-r412/REPORT.md)

在两个先前未决的入口上，实验 302 逐行核对了补入的下游源码在终审中如何被使用。Vader 的回执引用成员 LP 份额扣减行，确认抵押未经持有人授权。Yield 的请求也含持有人额度读取，回执却沿 owner 和 Router 自持资产解释权限。这个对照支持分别测量“证据已交付”和“裁决是否识别受保护的具体权限”。显式列出额度的授予方和获授方能否改善后者，仍需配对验证。[两份终审与证据行](../../experiments/302-downstream-context-retest/REPORT.md)

2026-11-24 · 同一组 11 个开发目标全部通过跨合约来源授权的筛选并进入 Taint，最终 6 个按根因得到确认。另 5 项有两种可区分的观测：4 份有效答复指出业务职责或实例配置依据不足，1 份在输出上限处中止。论文中可分别报告送审覆盖、有效裁决和语义命中。补足业务证据或放宽输出预算能恢复多少命中，需要配对实验检验。[端到端回执与 GT 对照](../../experiments/136-receiver-taint-evaluation/README.md)

同一轮的判词还提供了一组对照。PoolTogether H-02 已指出接收端未核验结果来源，因缺部署配置而待证；Gondi H-03 的答复也列出未知部署绑定，却按条件确认了源码缺陷。Decent M-02 的输入和答复都提到了上游收费，但唯一裁决聚焦桥接扣账，没有单独判断已启用的协议费能否被绕开。待检验的解释是，按每项上游业务条件分别比较两条路径，并区分“源码上成立所需的配置”和“某个实例实际启用了该配置”，可以使裁决更一致。这个假设仍需在相同任务、模型和输出预算下与原提示词配对验证，同时复核新增误报。[PoolTogether 回执](../../experiments/136-receiver-taint-evaluation/receipts/5ce37199079a6c70bcb70fb9a3557350f6fdc17a31280a3ac338b845f874cde0-taint.json) · [Gondi 回执](../../experiments/136-receiver-taint-evaluation/receipts/2465d31c31f90457898b6966582e64293e99d27368bf0ad68bf1d8fd09bc00b3-taint.json) · [Decent 回执](../../experiments/136-receiver-taint-evaluation/receipts/d924c474c7cef521909d6059111fdb312d8ae44d4c150c89ebadc144855a07ba-taint.json)

2026-12-03 · PoolTogether H-02（#115）可用于论文的识别边界讨论。生产源码明确说明 RNG 结果应来自构造时指定的 `rngAuctionRelayer`，结算入口 `rngComplete` 却未核验该身份。审计者可以把配置值视为符号地址 `r`，检查入口是否落实这项约束。若要进一步认定某个拍卖实例的 `r` 就是 Direct，则需要该次部署的构造实参。项目的同链集成测试给出了这一实参。Scanner 0.3.6 在八月完整范围中找到了调用边，但两个具体 relayer 共享基类，名称线索无法唯一指向 Direct。加入同链配置后，实例读取成功，静态候选仍漏掉该入口。该次漏报揭示了现有 A2 在配对具体实例时的限制。同类限制的普遍性尚待跨项目验证。[源码中的来源约定](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L10400) · [结算入口](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L10454) · [同链部署实参](../../datasets/test_cases/pooltogether-draw-h2/description/assets/audit-fixtures/docs/scenario/DirectIntegration.t.sol.txt#L54) · [静态对照](../../experiments/297-pooltogether-direct-instance/REPORT.md)

2026-11-24 · 实验 139 固定原 32 个入口、模型与输出预算，只更换按效果裁决的提示词。原 4 个证据不足的开发 GT 补回 3 个，原 6 个命中全部保留。新提示词明确列出 Decent M-02 的费用义务，仍对效果可提交性弃权。端到端 FP 从 2 个降至 1 个，但旧版两项 FP 均因新版输出截断而未进入裁决，两版都完整答复的 20 项中反而新增 1 个 FP。论文评估宜同时报告逐根因配对变化与输出完成情况；这组开发数据不足以推断跨项目泛化。[配对实验](../../experiments/139-receiver-effect-verdict/README.md)

同一开发队列的实验 150 将每项上游义务显式关联到效果裁决。Decent 恢复了被省略的收费义务，最终仍待证；GYM 也因合法业务的适用范围未知而待证。把“是否提出正确义务”和“是否有依据确认其适用”拆开测量，可以呈现相同 FN 背后的不同原因。正式回测还发生 11 份校验无效和 1 份截断；仅兼容无损证据编号列表可恢复两个家族命中。输出协议引起的损失应与上述两种语义原因分别报告。这一对照仅来自已知开发集。[实验 150](../../experiments/150-receiver-upstream-obligations/README.md)

独立复核时，把“有反证”和“缺独立依据”作为不同结果具有可观测的影响。在同一 26 个初判效果上，仅撤回 3 个被反驳的主张会去除两项 FP 并保住全部 9 个家族根因；若同时撤回 7 个待证效果，就损失 3 个真实根因。Gondi 对资金划转的反驳与对清算通知的认可可以同时成立。这个结果限于已知开发队列，还需独立项目验证。[实验 152](../../experiments/152-receiver-claim-review/README.md)

在实验 294 的 GFA #31 上，A2 对 `setReward` 的前两条效果均正确引用了接收入口和生产调用点。模型额外确认了一条属于 `releaseCoin` 的效果，缺少本候选要求的两端引用，整份回执因此作废。这一例能把“模型识别了根因”与“工具最终报告了根因”分别计量。按效果独立校验能否改善整体精度，仍需连同误报对照评估。[23 个 GT 的定向终审](../../experiments/294-target-candidate-review/REPORT.md)

实验 156 显示，受益人在新份额生成后具有赎回权，并不能独立支持其在入账前对共享余额差额的权利。模型确认了前一个时点的账本关系所产生的赎回权，却没有建立误报所需的入账前归属。这个观察来自同一个开发案例，尚不能推断其他协议的同类报警必然有相同原因。[逐项判词及评审](../../experiments/156-receiver-entitlement-review/README.md)

同一 32 项上，保持初判和提示词字节不变，26 条二审命题有 8 条改变了三分类裁决。保守二审首轮减少两项 FP 且保持全部家族 TP，第二次则恢复两项 FP 并丢失一个家族 TP；按权益发生前状态确认的版本两次保留相同的 8 个家族 TP，但 FP 从 0 变为 2。因此后续选版需同时记录每轮根因和触发队列的变化。该观察来自一次独立提交的重复，不能外推为模型的一般翻转概率。[冻结复测](../../experiments/158-receiver-policy-repeat/README.md)

对一份以调用者作分区键的写入，授权效果还取决于哪个分区被业务读取。实验 161 的一对构造对照只替换读取时的第一层键，模型分别在两次裁决中排除名义越权和确认可自授的资格。Twab 真实入口的全部写入同样可以定位到调用者分区，但对外部是否采信该记录的裁决仍会变化。实验 162 两轮减少了同一个确认误报，第一次留作人工待证，第二次直接排除。论文可以分别度量确报精度与仍待人工解决的工作量。这里的正反差分来自一个构造对照，真实开发入口只有一个。[源码对照](../../experiments/161-receiver-partition-entitlement/README.md) · [重复裁决](../../experiments/162-receiver-partition-pending/README.md)

2026-11-24 · 相同提示词和模型下，将 10 个截断入口的输出上限提高至 20k，全部获得有效裁决，两个旧 FP 都再次出现。这 10 个入口均在开发 GT 之外，复核得到 7 个 FP 和 1 个家族外已知问题。完整队列的家族 Precision 从 90.9% 变为 55.6%，开发 GT Recall 仍为 90.9%。本例中截断集中在目标集合以外，比较输出预算时需报告缺失裁决的样本分布，以及补跑对指标分母的影响。[完整结果](../../experiments/142-receiver-taint-output-budget/README.md)

2026-11-24 · 同一入口的不同授权主张需要分别查证。Vader 项目方在 #126 认可公开兑付 BASE，既有人工裁决也排除了普通兑付中的受益人越权；这两份证据限定了反证的范围，并留下输出资产是否应与储备账本一致的独立问题。#127 则直接否定了两版 Taint 对同步流程排他性的共同推断。该例支持按主张核对证据及原始争议记录。[逐项复核](../../experiments/143-receiver-fp-gt-review/REPORT.md)

同版原测试还限定了证据适用的业务步骤。Vader 的组合兑换用例断言用户收到普通代币，而协议文档将其中销毁 Synth 一步的输出写为基础资产。评估独立效果时，需要同时标明在哪一步观察余额、谁的余额发生变化；只引用整笔交易的最终余额会给底层入口赋予过宽的兑付权限。[文档与断言](../../experiments/147-vader-synth-redemption-spec/REPORT.md)

2026-11-23 · 判断公开子步骤是否依赖上游授权时，还需要确定业务状态由哪一层提交。11 个开发目标中，7 项在接收合约保留业务变更，1 项本地写后清零并部署新合约，3 项经外调由其他合约改变状态。按追加、参数写标量和按地址键扣减／清零排序，167 份中 38 份包含 8 个目标；去掉占 4 项的 GFA 后为 4/7。Vader 的两个入口还表明，写同一 mapping 的两处加减，具体授权取决于谁承担扣减。对未裁决入口和新项目的预测力待测。[实验 121](../../experiments/121-receiver-storage-profile/README.md)

2026-11-23 · 接收函数验证 caller 与协议授权地址的来源可以分开测量。实验 124 在 167 个入口识别到 39 个身份检查，对其中 9 个追到受控配置写入；PrizePool 的开奖入口验证 manager，但允许在地址为空时公开首次设置。跨项目的可推广性和实际配置条件仍待验证。[实验 124](../../experiments/124-receiver-caller-gate/README.md)

在同一队列的概率样本中，19/24 个接收入口显式按地址或角色拒绝调用者，而当前工具仅在其中 6 个提取到身份门。估计目标是入口频率，存在同一项目复用 modifier；按项目推广和配置归属的证明仍需单独评估。[随机抽样与源码](../../experiments/125-receiver-control-sample/README.md)

继续这一对照，实验 126 将样本身份门识别从 6/19 提至 14/19。同一项目重复使用的角色检查带来 10 个可暂缓入口；不与开发样本共享项目的 14 份首轮数量未降。入口级工作量收益与跨项目复用能力应分别报告。[实验 126](../../experiments/126-receiver-gate-triage/README.md)

实验 127 对 112 个首轮入口全数复核。登记的 B 实现上，50 个对指定协议地址或角色有显式比较，只有 36 个能据此排除本模式；另外 25 个可通过账户、额度或受益对象的绑定排除。机制上，直接调用者即使能进入函数，也未必能对 A 所代表的对象产生同一效果。论文可将协议身份限制、对象级效果限制及各自缺失的证据分别评估。当前数字来自已知开发队列的代理复核。以此改进筛选后，还需在未参与规则开发的项目上测量实际工作量和 GT 保留率。[实验 127 的交叉统计与逐项证据](../../experiments/127-receiver-manual-audit/README.md)

实验 128 的开发回放将上述区别落实到 TaskBuilder 之前。14 个入口能通过授权地址和写权限排除，另 11 个需要证明对账户或对象的作用范围。其中 2 个入口把存储引用交给内部库；沿引用追踪后，能确认汇总账和用户分账都按真实 caller 分区。开发首轮工作量由 112 降至 87，9 个项目有收益。独立新项目上的收益仍待测量。[实验 128](../../experiments/128-receiver-exclusion-proofs/README.md)

实验 129 提供了相同开发队列上的反例。模型将 11 个已知 GT 全部送审，但在标记完整的包中建议暂缓的 27 项，只有 14 项得到逐项复核支持。其余包括依赖外部名册写权限、首次配置和实际拒绝分支的入口。评估组包后分流时，应同时报告已知 GT 的保留率与暂缓决定获得独立排除证据支持的比例。能否在新项目上复现这一差距仍待验证。[实验 129 全队列实测](../../experiments/129-post-builder-decider/online-v1/README.md)

实验 133 将上述 87 个开发队列入口全部补到打包器标记完整后，四选一 Decider 对 27 个有明确待证前提的入口给出 14 次 compliant、1 次 out_of_scope、12 次 concern，未选 insufficient。依赖实例配置和外部实现的前提仍然存在。可以分别测量材料是否完整收录、关键审计前提是否已核实、模型能否指出未知；这组开发回放尚未测量在留出项目上的表现。[完整包与冻结复核的交叉统计](../../experiments/133-receiver-evidence-sufficiency/README.md)

2026-11-24 · 以测试解释授权时，断言读取的字段决定它能约束哪些主张。相同充值用例可以核对份额记账，但未读取代币分类，不能据此撤销该分类上的报警。在 164 的相同回执上，要求断言读取相关字段保住了另外两个家族真阳性和一个家族外真阳性。Decent 的测试则说明，确认正常服务收费仍需要另证直接服务也负同一义务。168 将这两项要求用于已有开发入口，保留 9 个家族根因且没有确认误报，两个 Vader 根因仍需人工复核。仅两个有意选择的项目具备这组测试资料，其他协议及测试框架上的迁移效果待验证。[读取条件消融](../../experiments/164-receiver-asserted-state/README.md) · [义务范围与回测](../../experiments/168-receiver-test-review-eligibility/README.md)

在 RabbitHole 的同一历史分支上，缺少生产调用方会先导致零候选。补源后，默认 Decider 暂缓该入口，单独送入 Taint 却能命中。这组配对给出了一个可以核查的分阶段漏失例子。对分流器的评价可以同时测量节省的审查量与下游本来能确认的阳性。仍需在其他项目上测量此类漏失的发生率。[同提交补源](../../experiments/166-receiver-project-source-context/README.md) · [默认分流](../../experiments/167-receiver-project-source-verdict/README.md) · [单独审查](../../experiments/169-receiver-deferred-taint-control/README.md)

实验 186 在另一个家族（⑥-B）观察到分流阶段的漏失。142 个静态候选经规则排除与归并后仍保留 22 个参考 GT；同一 Decider 题目在两组分别排除 27/28 和 17/47。后一组误删 #113，输入已有同一初始化流程内建立 owner 再检查 owner 的源码。模型回执没有理由，不能把错误归因为具体推理步骤。当前只测到预筛误删，尚未观测该例的下游终审。[分组与原始回执](../../experiments/186-business-config-decider/REPORT.md)

实验 187 从同一 #113 的源码自动证明了一个独立性质：固定满足源码条件的输入与状态后，改变 caller 不影响选定字段写入和外层正常返回。写入可导致字段变化，前提也可在空存储下满足。这个源码结论可以与 186 的 compliant 回执逐项对照；本次尚未测试加入 SMT 证据是否改变模型判断。[单例证明与对照](../../experiments/187-caller-independent-write/REPORT.md)

实验 188 单独将 #113 及 187 的证明送入 Taint，模型确认同一根因并引用费用分配地址的实际使用。结合 186 的排除回执，可以定位该例在预筛阶段损失的下游真阳性；缺少同一 Taint 去除 SMT 附件的配对对照，无法归因给 SMT 附件本身。[单次终审](../../experiments/188-business-config-taint-single/REPORT.md)

实验 189 对同一批 75 个入口复测，SMT 的 8 个直送入口均为参考阳性。相对 186，仅 #113 从暂缓改为进入终审。全体 22 个参考入口均到达终审，其中 #50 的语义回答识别了问题，但引用一处空白行使整份输出无效。这一区分能将源码候选、预筛路由、模型判断和输出校验的漏失分别归因；单库结果不能推出直送在新项目上总能保住阳性。[全库回测](../../experiments/189-business-config-smt-corpus/REPORT.md)

实验 191 再次把 #113 由 SMT 直送终审。终审请求哈希与 189 完全一致，但 189 采用的 188 回执判为 confirmed，191 的新回执判为 refuted，对首次 owner 授予给出了不同解释。这一例将相同证据下的终审判断变化与前端改动区分开，也解释了 191 找回五项家族 GT、全库却只净增四项的差额。两次采样不足以估计这种变化的频率。[配对请求与裁决](../../experiments/191-business-config-transfer-corpus/REPORT.md)





2026-11-24 · 实验 175 对 33 个没有业务发起人准入的已知根因逐案复核。BendDAO 和 PoolTogether 的修复保留公开结算，把实际收款人绑定到已登记的中标人或费用受益人。Maple 的修复保留第三方代还，要求非借款人的付款不能消耗借款人的可提款余额。这三例给出可以对照修复验证的命题：对于允许代办的业务，审计可直接检验发起人能否改变已决定的收款人或消耗他人的既有权益。该特征在未知项目的区分力仍待评测。[33 项授权规格及修复依据](../../experiments/175-unguarded-effect-obligations/REPORT.md)

实验 211 的终审命中 Spartan 已登记的代存重置提款锁问题。Vader Vault 的任务包也含时间戳写入与提款读取，终审以调用者自付作出排除。Vader 的漏洞状态未确认，不作为漏报证据。可进一步研究代付资金来源与已有仓位提款条件怎样影响模型判断。[终审与源码核对](../../experiments/211-substep-decider-e2e/REPORT.md)

[实验 216](../../experiments/216-substep-effect-binding/REPORT.md) 的三个同池回执均已辨认父入口没有绑定出资人，但一个仍确认父授权绕过，两个因资金归属未知而待核。后续可检验将父路径是否建立授权与池级资金风险独立裁决，能否消除这种归因混淆。

2026-11-24 · 在 registry 237 的 167 个去重 GT 中，实验 177 用同一条件复核无发起人检查的受保护写入，99 项匹配，19 项此前未覆盖。其中 14 项的关键效果在问题入口所在存储中，5 项需追踪下游。全库重叠的 80 项中，有 58 项已由首次配置或鉴权地址写入家族命中。条件可跨多类状态复用；是否能从无标签源码识别权限归属，仍需比较正常公开写入并作留出评测。[冻结样本与判据](../../experiments/177-unguarded-critical-writes/REPORT.md)

2026-11-24 · TRACE 在同一批 19 个开发 GT 上报出 7 个。对于未报警的 12 个 GT，6 个在候选提取时因同名无函数体声明被过滤，2 个因编译失败未进入判定。其余 4 个 GT 的 5 个入口都完成判定，未识别到风险动作。该结果说明，比较以权利归属为核心的检测器与 TRACE 时，应另报共同可分析入口上的表现；仅凭端到端命中差不能将改进归因于授权语义。[实验 179](../../experiments/179-trace-sc/REPORT.md)

鉴权地址写入提供了一个可直接观察的权利归属证据：同一槽的后续身份比较表明，改写它会改变谁可以执行受限操作。registry 237 中⑥命中的 16 项均属于实验 177 的 99 个匹配项。推广到贷方分层、借款人余额等业务对象时，仍需验证对象归属能否提供同样可靠的授权证据。这个样本包含关系与规则之间的逻辑包含需分别陈述。[家族定义](../../CONTINUE.md#authority-slot-writes) · [冻结裁决](../../experiments/177-unguarded-critical-writes/review.json)

2026-11-25 · 配置地址的写读关系给出了可观察的业务影响：同一地址可以决定余额账本、价格源、结算资产或费用收款人。四个开发 GT（#9、#37、#39、#59）均已被 TRACE 的通用状态写入规则报告。专门建模写读关系能否保留这些命中并减少对合法公开配置的误报，是独立可检验的命题，当前尚无负例结果。[TRACE 回放](../../experiments/179-trace-sc/REPORT.md)

2026-11-25 · 同批四例 E2E 的授权裁决会受入口类型及角色来源影响。首轮将 EtherCartel 的普通函数误判为构造函数；统一给出 solc 声明类型后恢复该项。同一轮中，HPAY 费用 setter 的源码显示角色检查，模型仍因初始管理员归属的部署历史未知而弃权。这提示独立评估宜分别记录权限检查识别、角色来源未知以及最终弃权。每项每轮只采样一次，四例为开发集，尚不能量化编译器证据的普遍增益。[两轮逐项对照](../../experiments/182-business-config-compiler-facts/REPORT.md)

2026-11-25 · 实验 183 在 95 个开发集以外的项目中命中 17/31 个家族目标，这 17 项均已被其他 Detector 覆盖。四个开发案例贡献全部新增 GT。五项入口误报中，四项能在上游或相邻入口找出授权缺口，却把受保护入口本身报为越权。这为后续评估提供两个可区分的指标：能否从源码恢复正确授权根因，以及能否将它归给可独立触发该效果的具体入口。该结果针对 registry 237 和冻结的 182 版。[项目分组与逐项裁决](../../experiments/183-business-config-corpus/REPORT.md)

2026-11-25 · ③第三方直接扣款和权益增记可以放在同一类账本审计问题下：一笔变动涉及哪个人的哪项权益、多少数量、对应哪份授权或资格。③已经从本地余额扣减检查持有人、操作人及扣减量；增记方向需检验本次对价、既有权益或发行授权是否支持给指定受益人记入该数量。#27 发行可以只有受益人增记；#99 中池子实际从 Router 收款，另须核对 LP 接收权。账本的存储实例影响实现，扣款许可与受益资格是可独立违反的约束。此处是机制比较，增记方向的独立检测收益尚待评测。[③筛选口径](../../experiments/69-token-debit-census/REPORT.md) · [增记样本裁决](../planning/detector-families.md)

实验 215 在已知的六个增记入口上观察到，静态层找到全部效果，独立终审只确认 #65。#51 的固定数量公开 mint 被模型用作公开免费政策本身的证据，#99 中扣款方和份额收款人均识别正确，模型仍无法从入口判定共享库存的经济归属。可检验的后续问题是，引入独立的发行政策或资金归属证据，能否改善根因召回，同时保留合法免费发放和代付。该推断仅来自开发集。[实验 215 与合法对照](../../experiments/215-entitlement-credit/REPORT.md)

2026-11-26 · 按持有人处分权审查，实验 69 在 registry_version 203 冻结的六个直接扣款根因都能解释。各项对项目授权意图的支持程度有别。ShadowFi 的修复版将销毁来源固定为调用者，Reaper 的代赎可按 ERC-4626 核对实际销毁的份额。Vader 的 #142、#143 共用一项明确采用 `tx.origin` 的设计，两个账本的标准代扣都核对额度，维护方知悉并接受另一入口的风险。因此，这两项支持“第三方能决定扣减持有人余额”的审计判断。若进一步主张某入口绕过项目承诺的政策，还需独立证据证明该政策也适用于该入口。[六项扣款根因](../../experiments/69-token-debit-census/oracle.md) · [ShadowFi 修复版](../../datasets/test_cases/dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report/fixed/ShadowFi.sol#L1001) · [ERC-4626 代赎](https://eips.ethereum.org/EIPS/eip-4626#redeem) · [Vader 的准入依据与维护方立场](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json#L1876)

2026-11-26 · ④代扣指令授权中的 Connext #8 提供了一组可核实的正反对照。审计版从指定 Router 的钱包付款，入池流动性也归该 Router，第三方却能决定它何时入池。修复版保留公开的 `addLiquidityFor`，任何人都可为合格的 Router 出资，ERC-20 付款账户固定为调用者。两个版本说明，付款人与受益人相同可以伴随指令越权，二者不同也可以体现付款人主动代付。实验 86 因流动性记回付款人而排除 #8，实验 89 在同一源码包上确认该根因。这个对照支持在裁决中分别记录谁能下令、谁付款、权益归谁，跨项目的判别收益仍待验证。[原版入金](../../datasets/test_cases/connext-h1/buggy/TransactionManager.sol#L1531) · [修复版扣款与入账](../../datasets/test_cases/connext-h1/fixed/TransactionManager.sol#L627) · [项目方对公开代付的说明](https://github.com/code-423n4/2021-07-connext-findings/issues/48#issuecomment-879189733) · [两次冻结裁决](../../experiments/89-delegated-payer-trust/REPORT.md#改变的三项)

2026-12-02 · Secured Finance 的事故复盘提供了一例账户身份校验有效、单笔提款仍然越权的历史证据。只有账户本人可以提款，但系统把未实际成交的订单记成了该账户的可用权益。项目确认真实资产因此从金库转出，且三个网络归于同一根因。这个例子说明，判断提款授权还须核对金额所依据的权益如何产生。现有 Detector 对该根因的实际检出效果待测。[项目复盘第 3、5 节](https://medium.com/secured-finance/postmortem-the-september-2026-lending-protocol-incident-and-our-recovery-28bd48e68f22) · [历史样本](../../datasets/test_cases/secured-finance-2026-09-orderbook/description/index.html)

2026-11-26 · 三项 Detector 可共用“资产权益变动超出授权范围”这一判据。在给定状态和本次指令的有效依据下，成功路径产生的每项扣减、增记或授额，都应落在至少一种适用业务模式允许的效果范围内。效果同时记录账本、业务用途、涉及的账户、数量或资产标识，以及政策限定的执行时机。审计可沿两个维度定位缺口。按变动方向区分处分既有权益和授予权益，按授权义务区分账本认可谁操作和业务合约凭什么接受这条指令。③与④分别检验扣减方向的两层义务。增记方向也有两层，#65 的初始分配受执行阶段限制，#46 的兑换路径将协议授予的支出额度绑定到特定代币、Registry 和兑换金额。各项政策需从适用规范、独立业务路径或其他可核对的证据建立。此为对已有案例的共同解释，合并检测的收益待测。[③扣款](../../experiments/69-token-debit-census/REPORT.md#筛选口径) · [④指令](../../experiments/70-delegated-payer-census/REPORT.md#detector-筛什么) · [#65 初始分配](../../datasets/test_cases/dc-eth-0x9ef0eb9d97e4e7c8612d4e5aaf9201e35bd3670b-01-report/buggy/MainContractFlattened.sol#L28) · [#46 兑换与授额](../../datasets/test_cases/dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/buggy/MainContractFlattened.sol#L2669)

可检验的研究命题是，把同一笔授权的授予、使用和据此发生的账本变化表示为可组合的事实，再用同一判据核对其适用范围，可以减少为每个漏洞家族单写风险规则的需要。#51 显示，识别发行效果后仍需独立证据区分合法公开发行和越权发行。比较共享同一证据包的统一裁决与分家族裁决，才能检验显式风险规则的增益。候选提取的增益另在完整入口上比较。[研发对照方案](../planning/detector-families.md#简短判据的备选方向) · [#51 的冻结裁决](../../experiments/215-entitlement-credit/REPORT.md#端到端结果)

2026-11-26 · 判据能否迁移，可先在③上定稿通用授权问题，随后冻结模型、提示和预算，用同一问题复核④和权益增记。在各家族内以相同源码证据包与家族专用问题做配对，分别统计根因命中、合法对照误报和弃权，并按协议及实现家族留出。③已有开发集基线：加入逐效果静态初判并扩展证据后，15 个入口的裁决与先前回测一致，6/6 个目标机制命中，1 项合法清算待核。这个观察只覆盖③；跨家族结果将检验授权判据的可迁移性，静态候选召回仍单独评价。[实验 221](../../experiments/221-debit-taint/REPORT.md) · [实验 222](../../experiments/222-debit-taint-handoff/REPORT.md)

2026-11-26 · 同一证据和固定输出预算下，共用支付授权问题在③和④分别命中 3/6、0/7 个开发机制，专用问题分别为 6/6、5/7。共用提示的 33 份请求有 20 份截断，④仅有的 4 份有效裁决都待核。其中 #4、#95 将代币额度的执行作为关键信息缺口，业务指令本身的授权则已有独立证据可审。这个结果支持区分共用资产效果表示与具体待核授权义务；提示长度、任务宽度与模型抽样各自的影响尚未分离。两组都受同一静态前端遗漏约束。[实验 223 配对回测](../../experiments/223-order-ir-shared-taint/REPORT.md)

2026-11-26 · 可将每条静态规则定义为触发条件和一条待证授权关系。规则通过 IR 绑定决定者、权利人、执行者和权益效果，共用裁决器检查该关系在具体路径上的适用性和授权证据。实验 223 要求模型从候选自行选择授权关系；实验 225 固定模板并显式交付该关系。本次 35 份回执都有效，保住③的 6/6、④的 7/7；原 RFQ 误报排除，但两项原已排除的合法动作改判待核。这支持在已知两家族上共用裁决器，独立样本及第三家族的迁移仍待验证。[配对实验](../../experiments/225-bound-authorization-taint/REPORT.md)

实验 227 将上述提示和问题逐字应用于权益增记，六个开发目标命中五个、四个合法对照零报警。政策证据的尺度仍未稳定：#51 的同一源码在旧版被解释为允许免费发行，在新版被解释为缺少授权；#65 明写创建者和初始分配，模型引用该行仍弃权。增记规则能迁移到共用裁决器；独立政策与主体、阶段之间的绑定能否提高可靠性，可用有意开放发行和仅限初始分配的配对样本验证。[第三家族回放](../../experiments/227-credit-obligation-taint/REPORT.md)

实验 248 在同一批归档合约上观察到两类对授权范围的误判。三个 INIT 入口共用对固定 CORE 的协议授权，五个 PoolTogether 入口共用项目方明确允许的余额归集；同一政策经不同入口触发，产生八个报警、两个独立误报。就这两个根因而言，识别谁能决定 spender 或余额归属，比仅确认写入额度和存款数量更有判别力。补充独立政策证据能否降低误报，仍需对相同请求做受控对照。[差分终审和原审计依据](../../experiments/248-economic-credit-corpus/alarm-evidence.md)


实验 230 对 #65 仅替换完整源码，模型引用新增的创建者分配注释，判为合法部署期分配；实际编译器 AST 和 ABI 将入口识别为运行期公开函数。这次观察提示，源码注释可以支持政策意图，函数可调用阶段则可独立用编译事实核对。本轮单次采样不足以证明注释造成误判。[单案对照](../../experiments/230-credit-full-source-replay/REPORT.md)

实验 232 提供了显式声明与语义判词冲突的单次配对观察。加入编译器的普通 public 函数声明后，#65 全文终审仍将发起人当作部署者。后续可独立评估“提供事实”和“在裁决中正确使用事实”；现有回执无法区分未注意、绑定错误或其他原因。[配对记录](../../experiments/232-credit-declaration-retest/REPORT.md)

实验 233 固定 232 的源码与所有结构化事实，系统提示只新增按位置绑定并优先采信编译器声明的通用规则。一次裁决从错误排除变为同根因确认，并明确引用 public 普通函数语义。这一单案对照支持区分“提供编译事实”和“告诉模型如何采用事实”，跨项目及重复采样的收益仍待检验。[配对终审](../../experiments/233-compiler-authoritative-taint/REPORT.md)

实验 234 的标准片段和全文新回执均恢复 #65，支持此单例的函数身份识别可以用编译声明约束。三家族开发队列命中 18/19；#99 的回执耗尽输出预算。该回执只能说明当前预算下没有最终判断。两轮共有 18 个命中，逐根因配对揭示了总数中看不出的目标替换。[全队列回测](../../experiments/234-economic-taint-regression/REPORT.md)

实验 243 在两个已知开发例上分别定位了提供证据之后的漏失。MIMO 终审引用两个依赖登记身份的下游授权函数，仍未确认直接创建的代理无法被该流程识别这一业务后果。Gondi 的完整任务包带出名单写入和同地址的角色区分，在分流阶段被暂缓。两案提示评估时应分别记录证据送达哪一阶段、裁决针对哪一项业务效果；现有结果无法估计这一差异在其他项目中的发生频率。[配对回执与阶段结果](../../experiments/243-receiver-registry-role-evidence/REPORT.md)

2026-12-07 · 在 Munchables 的同一账户记录中，提现的成功路径读取 unlockTime，旁边的 lastLockTime 没有同样的用途。按行权条件识别写入后，Scanner 命中了 #110。只移植官方角色约束后，角色查询已出现在路径上，却仍未作为覆盖该决定的依据。识别状态的用途和识别谁有权改变它可用两个单独的源码对照检验。[实验 343](../../experiments/343-account-field-use/REPORT.md)

2026-12-07 · Maia DAO 的两个宿主把“已经领取了多少”存成递增计数。成功路径要求本次申请量加同一人的已领计数不超过该人余额，随后增加同一计数并付给本人。因此同一笔消费既能解释写入的方向，也能授权这次付款。dev10 的 208 条报警中有 26 条误判这类写入、26 条漏掉这类付款依据，含多个继承入口。该数衡量本项目的人工复核结果。跨项目的自动识别收益尚待验证。[逐条复核与源码](../../experiments/345-maia-dev10-fp-review/REPORT.md)

2026-12-08 · 在结算起点的语义抽取中，Backd 上的五条消警来自同一条源码写入。冻结规则后，HPAY 将累计权益经函数返回值写回，TrustPad 则将账户已计入的收益作为下次计算的抵扣项。两处写入的 15 条增记误报在规则开关两组均保留。跨入口复用验证了抽取的一致性，跨实现留出才揭示该规则依赖的写入形状。样本按机制选取，不能外推全库比例。[实验 355](../../experiments/355-checkpoint-holdout/REPORT.md)

2026-12-08 · 固定可领额算式中旧基准的作用，再检查实际入账和账户一致性，能跨越直接加法与函数返回赋值的语法差异。三个开发项目少报 6 条基准增记 FP，两个独立留出项目直接转账或铸币，8 条均保留。已付款统计无法充当可领余额的入账见证，仍需识别实际交付及其受领人。47 个已知 GT 在回归内均保留。[实验 356](../../experiments/356-account-claim-checkpoint/REPORT.md)

**2026-12-08 · 业务语义和授权覆盖可以分别测量。** 在实验 363 的三组旧图碰撞里，前置语义提议区分了收款地址配置和账户增记；在 HERMES，模型同时认出余额增记和 Yul 身份条件，具体发行仍缺少已绑定的授权证书。两个异源留出位置暴露了账户索引和债务份额的解释边界。该结果只支持分阶段诊断，跨项目整体降误报仍待测。[冻结图与回执](../../experiments/363-semantic-first/REPORT.md)

实验 364 在相同 20 个入口中把已提名的 Yul 身份条件连到了本地发行，也把原生币付款连到了具体受益人。两个模式各消掉十条 FP；撤去按收款顺序推断的宽泛依据后，默认与语义先行分别引入六条和三条 FP。授权边需要同时评估它能解释哪些合法决定、此前又掩盖了哪些尚未解释的决定。[逐条变化和边界](../../experiments/364-owner-and-payment/REPORT.md)

2026-12-11 · **显式授权与偿付条件的识别成本。** 实验 377 的首次留出评测中，仓位应收领取、账户管理人和最大额度三例有可逐项追踪的授予与检查；Morpho 的两个可行清算分支仍报警，另两个回调分支在旧角色模型下不可达。机制解释是，证明还款者付款与借款人减债，仍缺“借款人已同意在此时失去抵押品”的前提；这还依赖建仓、价格来源及违约条件的业务含义。最小图保留该误报，区分了规则的适用边界和路径不可达问题。隐式条件在其他协议上是否系统性需要更多领域证据，尚待独立留出实验，不能由一个协议外推。[冻结评测](../../experiments/377-q1-mainstream-lowfp-eval/REPORT.md) 同四个入口的定向复验中，12 项独立核验的用途回执覆盖了三类显式委托，三个入口恢复预期。清算入口的八条路径全部可达，八条仍在抵押扣减处报警。这组重抽复验衡量已知边界上的变化，新协议泛化率仍待独立验证。[R2 源码回执与结果](../../experiments/377-q1-mainstream-lowfp-eval/R2.md#冻结验收结果)

## P-005 · 用源码中的权限参照发现授权实现偏差

2026-12-02 · 实验 280 在 registry 403 冻结的 124 条 Code4rena 已确认根因对应标题中，`access control` 只匹配 NOYA H-08 和 Virtuals H-01。Karak H-04 和 Intuition M-01 的标题分别写的是运营者注销后仍会被罚没和签名没有覆盖有效期，原始披露进一步说明了权限的终止时点和授权有效期。DeFiHackLabs 的 358 个可定位详情标题中，41 个匹配该词组，其中 3 条已入库、37 条缺证、1 条在范围外。用这一词组检索 Code4rena 标题会遗漏这批已确认对应标题中的 122 条。可在同一冻结目录另测多个关键词和同义表达的样本选取差异。[来源标题与复算口径](../../experiments/280-public-overgrant-expansion/progress.json) · [独立根因清单](../../experiments/280-public-overgrant-expansion/admitted-roots.json)

2026-12-02 · 实验 280 按 registry 403 冻结的 147 个新增窗内根因中，59 个直接对应至少一个现有 Detector 家族，88 个尚无直接映射。E1 的定义复核区分了从公共池多领与直接扣减第三方账户。两者都可能扩大可处分的权益，E1 的有限范围要求直接扣账所需的授权失效。可在冻结目标上分别评估目标家族检出、家族外检出和误报。当前分布来自定义复核，工具尚未运行。[家族定义复核](../../experiments/280-public-overgrant-expansion/reviews/family-primary-r398.json) · [冻结根因与家族目标](../../experiments/280-public-overgrant-expansion/expansion-cohort.json)

**2026-12-01 · 确定论文目标与样本边界。** 论文聚焦操作级越权，业务决定权包括有权主体可使用的对象、用途、金额、次数和时点。同一根因伴随误拒时，若其登记的核心问题包含可独立证实的越权，按一个越权根因计。按此定义，registry 256 保留 156 个已登记根因。Bean 的签名权益已用尽却可再次兑现，经用户确认在 registry 257 恢复，论文越权样本增至 157 个。LaunchZone 的事件证据足以确立越权，但缺检测所需的事件版实现。两者说明漏洞成立与源码数据可用性需要分别裁决。[论文范围与筛选理由](../../experiments/276-overgrant-cohort-audit/REPORT.md) · [Bean 准入记录](../dataset-workbench/case-imports/20261201-bean-readmission/applied.json)

**2026-12-01 · 每项 GT 的主要授权错误与业务后果分开标注。** 实验 273 的“双向”记录一个 finding 同时出现两种效果。作为论文主类，可按登记范围问：即使忽略合法请求随后失败，能否独立指出未经授权的主体取得了哪项协议业务决定权？若能，且这是本条 finding 登记的权限缺陷，则主类记越权；若登记只证实有权主体无法行权，则记误拒。严重性另按受影响资产和权限、持续时间、恢复途径等证据评估。原列双向的 TSURUWrapper #11 是来源判断颠倒，同一错误会让无权来源触发发行，也让合法存入人拿不到包装币；TrustPad 的补录明确以未经授权取得首任管理权为 GT，嵌套初始化回滚只作上下文。Vader #134、#135、#137、#138、#141 的登记均以正式实例的首次配置权为对象。Unlock #131 原报告着重描述模板登记受阻，冻结 GT 同时明确认可第三方决定待登记模板首次配置；主类只在这一对象范围内记越权。按此主类口径，registry 256 原 164 个确认根因可归为 156 个越权、8 个误拒；该解释不自动重计各工具的有效报警或推断两类漏洞的危害分布。[实验 273 裁决](../../experiments/273-authorization-definition-review/included.md) · [TrustPad 归档准入说明](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/description/assets/evaluation-reference.json#L485) · [Unlock 两种准入表述](../../datasets/test_cases/unlock-m8/description/assets/evaluation-reference.json#L6)

**2026-12-01 · 首设样本在补录中集中。** registry 256 的 148 个纯过授根因中，业务首设占 29 个。首次纳入的 101 项只有 3 个首设，补录的 47 项中有 26 个首设。Scanner 在首设上命中 29/29，在去掉首设、未锁定的共享实现和其他顺序依赖后命中 84/110。论文宜并列报告上述分层；该比较反映当前基准的组成与工具表现，不能据此外推链上抢跑频率。[实验 275](../../experiments/275-overgrant-distribution/REPORT.md)

**2026-12-01 · 将操作级越权作为论文主问题的备选范围。** registry_version 256 的 164 个确认根因中，148 个仅有过授，8 个仅有误拒，8 个兼具两种后果。对给定状态和具体操作，过授要证明某主体能决定一项超出其协议授权的操作；误拒要证明协议赋予主体的行权方式被错误的授权处理阻断。两种命题可独立检验，同一根因也可能同时违反两者。若聚焦越权，156 个具有过授后果的根因可作为目标集。8 个双向项仍须逐工具核实报警是否指出越权后果。现有分类反映本数据集的构成，链上发生率尚无测量。Biswap #26 可用来解释代扣额度与发起迁移之间的权限边界，MIMO #109 可用来说明纯误拒的研究边界。[定义复核](../../experiments/273-authorization-definition-review/REPORT.md) · [分方向计数](../../experiments/274-authorization-scope-rescore/REPORT.md)

**2026-12-01 · 定义的正反例复核。** registry_version 256 的 173 个独立根因中，有 164 个可解释为已登记场景中的过授、误拒或两者兼具，6 个仍需明确业务权利归属，3 个主要涉及计量或时序。53 个排除案例中，Stader M-01 的后续角色误拒、Bean 已兑现签名权益再次被接受、LaunchZone 由第三方处分已有代扣额度都符合操作级定义；后者欠缺事件版 Solidity。建议按主体对某对象的具体权利及其范围表述，并要求授权关系的建立、维护或执行错误引起相应业务效果。证据来源只用于裁决。该结果属于知悉既有材料的回顾性语义复核，保留现有数据集成员和 Scanner 成绩。[实验 273 及逐项表](../../experiments/273-authorization-definition-review/REPORT.md)

**2026-12-01 · 论文目标问题草案：智能合约中的操作级授权不一致。** 在威胁模型内可达、其他业务前提满足的情形下，若合约实现使某个主体能够决定一项超出其协议授权范围的业务操作，或因授权关系处理错误而阻断主体按协议允许的方式行使已有权利，则存在操作级授权不一致。业务操作的范围包括它作用于哪个对象、使谁受益、涉及多少资产等。一次调用可由第三方提交，执行者与有权决定该操作的主体可以不同。这里的授权策略是协议赋予各方的权利，漏洞的成立与检测器能获得多少材料无关。

**检测问题。** 给定合约源码及约定的中性上下文，Scanner 尝试从角色、所有权、委托、权益记录等恢复局部授权策略，再检查实际执行是否偏离。材料不足限制的是确认能力。评估中独立确立的 GT 即使无法仅凭检测输入确认，仍保留在既定端到端评测分母中；可以另行研究其中多少具有源码可辨识的授权参照。

判定以同一项业务决定为单位。授权参照须能独立说明该决定的权限及适用范围，执行证据须说明缺陷如何改变实际控制能力。二者可以来自同一函数。若只能推知资金受损、某个入口公开，或两条路径写入不同状态，判断保留为证据不足。Biswap #26 的既有额度授给迁移器，第三方却取得发起本次 LP 迁移的决定权；MIMO #109 中，部署交权与下游读取的代理登记不一致，影响的是用户本人直接设置代理所持金库的管理参数。相对地，SOFA H-01 的份额定价可在各方按授权操作自己的资产时出错。三个案例分别说明越权、路径级误拒和一般经济错误的边界。registry_version 256 的 Scanner 得分仍沿用实验 272，新定义是否适用于各个 GT 仍待按根因核对。[Biswap 登记](../../datasets/test_cases/dc-bsc-0x839b0afd0a0528ea184448e890cbaaffd99c1dbf-01-report/description/case.json) · [MIMO 路径复核](../../experiments/249-receiver-followup-availability/REPORT.md) · [排除案例校验](authorization-definition-excluded-review.md) · [冻结评分](../../experiments/272-e2-gt-rescore/REPORT.md)

**2026-11-30 · 导师讨论后的待验证命题。** 对可达的业务操作，先独立确定主体、对象、效果和授权参照，再比较实现放行与政策允许的范围。两者在其他业务前提相同且政策明确时有两个偏差方向，即无权者获准、有权者被拒。方向穷尽这种比较的结果；十二个 Detector 能枚举哪些源码证据，以及模型能否正确判断参照的适用性，仍是两个待测问题。建议在未参与开发的项目上冻结范围标注，分别测证据覆盖、静态候选保留和最终根因命中；用同一模型、相同项目预算比较源码直审与 Scanner，另在固定候选上检验证据切片的贡献。实验 01 已有历史直审输出，实验 256 已有固定任务包和分流的终审对照，两者的冻结分母均应保留。[既有问题定义](authorization-definition-excluded-review.md) · [实验 01](../../experiments/01-baseline/README.md) · [实验 256](../../experiments/256-receiver-paired-corpus/REPORT.md)

本条历史评审使用 2026-11-26 的 Detector 编号。2026-11-27 的分组将跨路径对照归入 A1–A3，受信状态归入 B1–B3，跨合约授权行使范围归入 C1–C2，显式鉴权的执行归入 D1。直接扣款、代扣指令、权益增记共用经济操作框架，单列为 E1–E3。E 组逐案成立的参照可支持对授权范围一致性的讨论。[当前分组与旧编号对照](../planning/detector-families.md#当前大类与子类) · [经济操作框架](../../experiments/238-economic-taint-budget-replay/v1/RELEASE.md)

2026-11-26 · 可用于方法定义和效果评估。对同一个受保护效果，源码的一处证据给出必要的资格、授权或业务前提，另一处证据表明该效果在相同适用条件下可以绕过它。两处证据可以来自两条入口路径，也可以是同一入口的身份谓词和它实际控制的执行行为。两条路径可以使用不同的等效授权。审查时须说明参照保护谁、约束哪一项效果，以及其适用条件为何也涵盖待查路径。

| 论文位置 | 现有 Detector | 参照与适用边界 |
|---|---|---|
| 主线一，跨入口授权一致性 | A1 同合约子步骤、A2 跨合约子步骤、X1 跨入口对照 | A1/A2 对照经生产调用链和独立进入同一子步骤的效果。X1 对照可独立调用且业务记录、主体和操作理由可对齐的两个入口。合法公开子步骤与职责不同的记录操作均可有意采用不同的门槛。 |
| 主线二，鉴权表达与执行一致性 | A3 无效鉴权检查 | 角色谓词、配置或受限职责提供授权依据，拒绝分支和效果可达性说明是否落实。纯数值断言恒真也可被筛出，仍须确认它承担鉴权职责。 |
| 条件扩展，受信状态的建立与使用 | C2 鉴权地址写入、C3 业务调用目标配置 | 下游使用明确了该值可以授予什么能力。任命权或配置权归谁还要独立举证；可由用户决定的自有业务配置提供反例。宜逐项核对授权依据后计入扩展。 |
| 补充审计 | C1 首次配置、B1 受托调用、B2 外部合约身份、D1 直接扣款、D2 代扣指令、D3 权益增记 | 这些规则可以从生命周期、外部信任、财产或业务权利提出审计问题。个别报警具有独立可比的源码参照，可另标证据。 |

**冻结结果。** 按 Scanner 的 registry_version 247 对矩阵中标为家族目标命中的根因取并集。A1/A2/X1 分别命中 9、10、6 个，三者去重为 25 个；A3 命中另外 4 个。合计 29/171，其中 24 个没有被其余八个 Detector 以目标或非目标身份命中。按整个 Scanner 的覆盖口径，四列还命中 5 个家族外根因，共 34 个；其余八列独立覆盖 99 个，十二列联合覆盖 127 个。X1 自身的六个命中均为新增。该统计是按冻结 Detector 家族归因的回顾性覆盖，各家族采用过不同的开发与评估队列。[Scanner 矩阵汇总逻辑](../dataset-workbench/coverage_matrix.py) · [子步骤](../../experiments/211-substep-decider-e2e/REPORT.md) · [跨合约子步骤](../../experiments/142-receiver-taint-output-budget/registry-237.md) · [无效鉴权](../../experiments/138-always-passing-auth-v2/REPORT.md) · [权限参照函数对](../../experiments/240-pair-corpus-evaluation/v2/RELEASE.md)

**待验证的命题。** 在留出项目上，以相同候选、主体与效果上下文、模型及预算，对照提供和遮去参照证据时的终审裁决，并按根因统计检出、误报与待核。对候选筛选的贡献另测，在相同送审预算下比较有无参照筛选时的目标召回。当前矩阵度量的是既有规则的观测覆盖，以上两项增益仍待实验。

在 registry 254 的 171 个 GT 根因上复核当前 12 个选版，38 条已裁误报记录在各 Detector 内归为 27 组，跨 Detector 仅有 B2 与 B3 对 NFTX 同一工厂初始化时序的误判重复。该观察说明在这批已输出的报警中，同一 Detector 内的重复更常见。各家族评测范围不同，跨家族误报在新项目上是否也很少，仍需同范围的留出评测验证。[实验 270 归并明细](../../experiments/270-comparison-precision/REPORT.md)

### 2026-11-26 · 沿实际取证流程扩展参照的范围

上面的初分遗漏了源码中通过使用方式表达的授权约定。C2 的静态候选必须将同一实例的角色槽写入与用该槽鉴权的操作配对。C3 的家族目标要求将调用者可选的配置值连到同一实例、相容业务键下的后续合约调用。使用点说明被写入的值控制什么；其他受限的写入点还可能说明协议如何约束这种选择。应在结果中分别标注回执用到了哪层证据。例如 #111 的受限交接入口与公开写入口修改同一 owner，#88 的正常 setter 有 onlyAdmin，init 同时开放了业务目标选择和管理员首设。#37 的回执追到了预言机配置的实际定价用途，但保留了谁有权配置这一点的推断。把六个 Detector 的全部命中称为“在另一处找到了明确的权限约束”会超出证据。[角色槽候选](../../experiments/75-authority-slot-writes/REPORT.md) · [#111 终审](../../experiments/86-full-detector-e2e/receipts/40e88a4817fc08491443.json) · [C3 逐项回执](../../experiments/206-business-config-full-e2e/taint/evaluated.json)

可按参照的内容组织论文。第一类比较产生同一受保护效果的不同入口和路径（A1/A2/X1）。第二类比较持久配置的建立、改变或阶段转换，与协议对同一配置的受信用途（C2/C3，C1 按具体回执纳入）。第三类比较某一处真正认可的主体、对象和权限范围，与本次操作实际赋予请求人的决定权（B1/B2、D1/D2/D3 按具体回执区分）。A3 检查显式谓词和拒绝行为相符，有的只需局部证据，有的需要调用方和角色查询实现。Task Builder 带入的声明、调用链或账本 getter 可以证明对象和效果；还要看终审是否以此建立授权范围，以及是否引用了另一项检查。单凭协议惯例或预设的审计命题成立的报警单列。

| 家族 | 冻结材料反映的实际判断 |
|---|---|
| C1 | 112 为 118 包中的 64 包补入按声明关联的阶段读写。113 中 Behodler 的 endConfiguration 必须结合 setDAO 的两个分支，PoolTogether 的初设 drawManager 明确对照受 onlyDrawManager 保护的入口。NFTX 子金库的同交易创建及初始化则构成排除证据。[组包](../../experiments/112-init-opportunity-review/REPORT.md) · [终审与逐项解释](../../experiments/113-init-opportunity-replay/REPORT.md) |
| B1、B2 | Yield 回执对照上游指令选择和下游实际读取的 Router 额度；该任务用了模拟绑定的 Pool 实现，额度有条件。B2 的 v28 在 SafeMoon 追到 tier 参与计费，在 NOVO 则确认该值仅用于缓存。Astrid 的回执区分白名单底层资产和以它为标的的凭证，并追到后者换算出的可领额度。[Yield 回执](../../experiments/108-forward-recall-retest/receipts/d786e044647a8ae926a3.json) · [v28 原答摘录与归因](../../experiments/97-generic-taint-replay/vader-registry212-finding-rescore.json) |
| D1、D2、D3 | D1 用宿主的余额 getter 确认账本，按持有人、操作者与数量对齐额度；getter 自身只提供账本身份。D2 的 #77 回执对照卖方签名、买方给 Exchange 的额度与本次付款指令。D3 的 #91 回执引用下游对 Minter 的 miner 检查，明确实例资格未知；#51 虽计 TP，回执也明说允许开放铸造与源码相容。[D1 授权取证](../../experiments/220-direct-debit/REPORT.md) · [#77](../../experiments/234-economic-taint-regression/receipts/b4dc3c6429c7c805c659.json) · [#91](../../experiments/234-economic-taint-regression/receipts/03304ffcb97019b8c3dc.json) · [#51](../../experiments/234-economic-taint-regression/receipts/96c6839526a4c1fc3217.json) |

**覆盖口径。** 对 Scanner 的 registry_version 247，按目标命中单元格取根因并集。原 A1/A2/X1/A3 为 29 项；C2 与 C3 各 16、25 项，彼此重合 #74，联合 40 项，与原四列目标命中无重叠。因此按六个 Detector 的取证方法归组得到 69/171。另在这六列的目标命中以外，确认下列十个根因的冻结回执实际用到可定位的业务参照。C1 为 Behodler 的 AC-INIT-CONFIG-CLOSE-01、#30、#116、#125、#134；B1 为 #173；B2 为 #43、#66；D2 为 #77；D3 为 #91。六列家族目标加这十项例证合计 79/171。#125 也有 C3 非目标命中。此数混合家族规则归组与逐例归因，仅描述已有结果，不能作为 79 个均已取得独立权限参照的逐项计数或因果增益。十项的取证依据见上表及 [C1 原始裁决](../../experiments/113-init-opportunity-replay/matrix.json)。对所有目标按“还原效果、推断授权、另有明确约束”逐项标注，才能报告各证据强度的最终覆盖。

**2026-11-27 · 权限参照的充分性取决于所声称的操作范围。** 鉴权误拒要分别建立项目在什么条件下授予什么操作，以及该条件与实际拒绝能否同时成立。#100 的全部内部调用都传入同一常量，代码能证明时间分支失效；“到期后任何人可续押”来自注释。#129 的授权写入和 burn 读取可以独立确定同一 NFT 的授权主体，基金前置检查却读取另一主体的授权。局部 burn 许可是否同时授予带付款的 nuke 是另一项命题。#128 的必经回调和登记绑定可以推出换代路径的条件性中断，升级为入口可达的误拒仍需路径见证。三例支持按源码证据的作用域表述裁决；纯可执行证据的全库覆盖待测。[开发样本与注释消融](../../experiments/241-authorization-false-rejection/REPORT.md) · [换代前缀](../../experiments/244-modifier-candidate-continuation/REPORT.md)

同一例的后续静态验证将两个量词分开。在铸满这一业务阶段，只需一个公开入口到达错误 guard。要证明任何入口都不能换代，则可穷尽目标字段的写入并证明写入必回滚。在三个开发根因中这一组合确认了 #128，尚未测得跨项目推广效果。阶段前提和从部署到该阶段的历史可达性须分开报告。[终审复核](../../experiments/255-call-identity-final-review/REPORT.md)

在 #130，给定合法身份反事实执行能成功写入 DAO 开关；对持权合约全部已解析调用点的枚举又表明它发不出该选择器。这两项证据把操作本身可执行与调用身份不可达区分开。前序业务阶段的外部调用条件应单列，尤其不能将一次相容的 token 正常返回视为实际部署已成功转账。[开发样本与转发对照](../../experiments/258-holder-forwarding-proof/REPORT.md)

同项目的 `setTraitToken` 揭示了阶段证据的另一面。两个输入的 Taint 都确认交权后无法再设置 token，部署脚本却已经在交权前完成该配置。这一观察支持把“在该阶段仍需执行”作为独立的业务义务。setter 本身无阶段检查只能说明代码允许在多个阶段写入。能否据此降低其他项目中一次性配置的误报，仍待留出集验证。[候选及回执](../../experiments/263-call-identity-taint/REPORT.md) · [配置时序](../../datasets/test_cases/traitforge-h6/description/assets/deployment/deployTasks.ts#L50)

原始 M-08 在同一段落比较了这两个缺少转发的 setter。token 可在部署阶段设置，DAO 开关则要求空投已经开始。冻结全库评测中，这一对照分别对应唯一的独立误报和一个真阳性。98 个项目级留出项目没有产生确认，跨项目效果仍未建立。[原始 finding](../../datasets/test_cases/traitforge-m8/description/assets/evaluation-reference/r2/original-finding-body.md#L18) · [全库评测](../../experiments/265-call-identity-corpus/REPORT.md)

**2026-11-27 · 函数片段补全可能改变权限参照本身。** TRACE 在 Lybra H3 选中了受影响的 setter。生成的独立合约把原来忽略角色查询结果的修饰器补成了带实际拒绝条件的实现。静态阶段对同案例 16 个带修饰器的候选均在“存在修饰器”分支返回已鉴权。这说明评估跨合约权限参照时，函数体保真和权限上下文保真需要分别核查。单个案例无法计量两种因素各自对总体召回的影响。[实验 266 与冻结输出](../../experiments/266-trace-benchmark/REPORT.md)

**2026-11-27 · 替换模型时，输出格式也会改变基线覆盖。** 在 TRACE 的 registry 254 同案对照中，Luna 为 163 份文件输入返回合法裸 JSON，原提取器因缺少 Markdown 围栏全部跳过。离线读取原答复能绑定 3,767 个符合范围的候选片段，最终能检出多少仍需单测。跨模型论文表应同时列出有效模型答复、成功解析和最终报警三个阶段，才能解释零覆盖。GPT-4o 组按文件和函数名提出的 18 个 GT 命中中，逐条复核确认 16 个；该样本中两次误配都源于报警实际指向的动作或实现与 GT 不同。[实验 268](../../experiments/268-trace-repo-corpus/REPORT.md)

后续用同一批识别回执，只扩展裸 JSON 解析。3,699 个去重候选产生 101 条案例报警，复核后命中 30/171 个根因。原始 Luna 为 0/171。原始 GPT-4o 的 16 项中有 13 项与兼容 Luna 重叠，说明换模型后的命中集合并非简单扩张。兼容组中，单按文件名和函数名提出的 57 条案例 GT 有 26 条误配，另漏 1 条。已观察到的原因包括补全改变了作用对象，以及冻结参考把位置标在代理文件。这些数字来自同一语料的一次运行，跨数据集或重复采样的差异仍需测量。[实验 269 三组比较](../../experiments/269-trace-luna-json/REPORT.md)
