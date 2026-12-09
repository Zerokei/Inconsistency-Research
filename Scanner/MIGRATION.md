# 定稿 Detector 与移植验收

控制面声明分类的开发验证使用独立入口。目前已有声明上下文、独立回执及编译测试。dev28 的 Detector 注册、统一图端到端验收和版本选定尚未完成。[声明用途规则](AUTHORIZATION-RULES.md#控制面声明的局部语义)

Scanner 1.0.0.dev27 把实付换份额、本人仓位提取、同账户结算和预付退款的组成效果登记为业务操作证书。非 S 域的操作级角色审查显式携带原账户和维护依据。图格式、七条边和逐决定求解公式沿用 dev26。实验 370 的七项目离线回归覆盖 1,213 个入口，CLI 报警 463 → 447 → 435。dev27 新消除 12 条已裁 FP-C，新增报警 0，8 个 GT 的 9 条见证均按冻结身份保留。新增 4 个非 S 角色候选均缺冻结回执，仍报警。实现指纹为 `bc1be5387e9118dfb5815c379a704cf477e1f1f0335e8c92ea843b784244c221`。[规则与支持边界](AUTHORIZATION-RULES.md#业务操作证书与受托角色) · [Solidity 正反例](tests/test_phase2_authorization.py) · [冻结评测基线](../experiments/370-dev25-full-backtest/REPORT.md)

Scanner 1.0.0.dev26 对动态域签名额度、合约域角色维护、后置额度消费、单边销毁和先入账后拉款分别取证。图格式为 `authorization-operation/v1`，规则求解器和操作级问题沿用 dev25。按实验 370 的七份冻结配置重编 1,213 个入口，CLI 报警 463 → 447。移除的 16 条为 13 个宿主上的同一份 permit 和 3 个单边销毁。8 个 GT 的 9 条原报警均按冻结身份保留。新开的 4 个角色候选均缺操作级回执，继续报警。实现指纹为 `65439f429a3c072a3bd5de62a96924cef9e88f7f732c015d87a03bae3186e030`。[局部支持边界](AUTHORIZATION-RULES.md#授权依据总表) · [编译与求解对照](tests/test_phase1_authorization.py) · [冻结基线](../experiments/370-dev25-full-backtest/REPORT.md)

Scanner 1.0.0.dev25 使用 `source-proposals/v3`。指定角色的授权按本次操作与决定位读取新回执，`policy_guards[].review` 给出该问题的回答和指纹。纯静态运行可报告角色候选。实现指纹为 `307b10a53ecd4558691508daf15e0fea11771651d4a1eb1a058521d1ca94ac1e`。[角色授权回归与旧版配对](../experiments/369-role-operation-authority/REPORT.md)

Scanner 1.0.0.dev24 对齐六项授权规则，保留图格式 `authorization-operation/v1`。授权边和支持事实的源码出处使用 `role: evidence`，受其约束的操作位置使用 `role: effect`。实现指纹为 `cd32d9af627b1ab8fe031b782693982a33c3ec2055667ae5efcf91b3dc6964f5`。七份配置报警 269 → 280，三个对照 GT 均保留。[逐项差异和图重放](../experiments/368-authorization-rule-alignment/REPORT.md)

Scanner 1.0.0.dev23 的五族默认运行语义前端及 `authorization-operation/v1`，实现指纹为 `38dcaa98a7fa3304d8633c06b525d11f9f5dd2b8d297918df6d9c7c4e704db36`。报告消费者从入口的 `graphs` 表读取路径图，通过决定的 `graph` 和 `edge` 定位 `DECIDES`。原先嵌在各决定中的四字段图仅能用对应冻结版本重放。九个配对入口的 17 项决定、9 条报警和三个 GT 根因均保留。[迁移验收](../experiments/367-typed-authorization-graph/REPORT.md)

Scanner 1.0.0.dev22 更新 ERC20 的额度检查与 NFT 转移授权的适用范围，实现指纹为 `034217ec4daa35126b904cb13499af62043768d06bf5c04967d2bf4705177ba9`。同回执重编七份生产配置后，九个入口的报警 14 → 9，#31、#72、#133 的五条原报警保留。两类依据共用静态数据关系和原授权图求解器。[实验 366](../experiments/366-scoped-transfer-checks/REPORT.md)

Scanner 1.0.0.dev21 将语义先行前端升级为 `source-proposals/v2`。账户写入的否定或未完成回执都会终止该方向的解释，同账本转记须对扣减和增记分别取证。实现指纹为 `d485b01faa3a45d3cbf67905788aaf28012ae2d08ba3e671c7cce4e69655e517`，前端问题组指纹为 `7b572934b95072012a59f9aef9ffd8d12286d94070a4e75c34c656875780bc3e`。删去辅助用途追问后，原有增记、扣减、鉴权问题的有效回执可直接复用。[五个入口的逐项配对](../experiments/365-semantic-write-decisions/REPORT.md)

Scanner 1.0.0.dev20 在两种图模式中共用 owner 权限域和付款依据。实现指纹为 `dbb301eb5d7fa7c1f89e134ea678868d47f7cca24bfcb1538cba4fc04d59123e`。20 个入口的默认报警 37 → 33，语义先行 31 → 24，七条同根因报警保留。新增依据只覆盖源码可绑定的决定和角色。[364 配对验收](../experiments/364-owner-and-payment/REPORT.md)

实验 363 将可选的 `--semantic-first` 前端接入五族共用管线，报告配置标识为 `source-proposals/v1`。实现指纹为 `a53839db4d065bbfb1ab1bf84435c3fd3fcb1063cf7af29dc69f2b2013ed9621`，问题指纹为 `e07f2c4fc72ec7b543a8fbd7797305d5eb0ae083ee12859f5ba7e59268798577`。20 个真实入口共 37 → 31 条，主面板 18 个入口单开 E3 与五族合开的提议一致。[配对验证、模型回执与选用范围](../experiments/363-semantic-first/REPORT.md)

Scanner 1.0.0.dev19 将协议角色、实际付款账户和签过的额度指令绑定到各自决定。五类图检查在论文全量配置上 2,580 → 2,578，47 个同根因 GT 保留。两版构建及完整求解结果随实验归档。[362 配对验收](../experiments/362-principal-and-operation-scope/REPORT.md)

Scanner 1.0.0.dev18 从编译器数据提取已配置身份的维护与检查关系，以及同一币种键上的入金、扣账和兑付。已生成的 D 继续使用同一求解规则。三项目 48 → 30，12 份配置的 10 个同根因 GT 保留。[360 验收及指纹](../experiments/360-scoped-authorization-bases/REPORT.md)

Scanner 1.0.0.dev17 对接入授权图的五族统一要求决定源码映射包含 `influence`，分别定位付款来源、收款人、指令和执行目标。固定收款的历史 GT 可以改由同位置的 `payment source` 命中。三个项目报警 56 → 48，10 个专项对照 GT 保留。[358 验收](../experiments/358-decision-influence/REPORT.md)

Scanner 1.0.0.dev16 增加同账户入账与结算基准写入的配对证据。五份专项配置总报警 188 → 182，45 份配置重编后，历史全量已检出的 47 个同根因 GT 均保留。[356 验收](../experiments/356-account-claim-checkpoint/REPORT.md)

Scanner 1.0.0.dev15 为 C1、C2、E1、E2、E3 提供相同的入口操作和条件。Backd 126 个入口的逐族和合开结果已对齐，实验 353 的 12 个 GT 和额外的 #13 均保留。[354 验收与复核](../experiments/354-shared-operation-facts/REPORT.md)

Scanner 1.0.0.dev14 在整次成功路径上采信来源账户对调用者的额度检查。15 条已裁转账 FP 累计覆盖 5 条，13 份配置少 6 条报警，12 个既有 GT 全部保留。[353 验收与恢复](../experiments/353-committed-transfer-authority/REPORT.md)

Scanner 1.0.0.dev13 将本人的转账指令和经额度检查的代理指令同时用于同一笔账内转账的两端。Backd 63 → 61，#55 原报警保留。[351 验收与旧版恢复](../experiments/351-ledger-transfer-instruction/REPORT.md)

Scanner 1.0.0.dev12 的授权图抽取器区分基于旧值的扣减写回与已证实的当前余额扣减。Backd 两处增记改判为扣减，收方增记仍报，BancorNetwork #55 保留。闭合纯函数可复用实验 349 的差值语义回执。[350 验收与旧版恢复](../experiments/350-snapshot-debit-writeback/REPORT.md)

Scanner 1.0.0.dev11 的 E2、E3 从账户键、成功路径上界、额度消费和同次付款识别本人兑付。38 份配置减少 52 条已裁 FP，保留 47 个原有 GT，统一图规则和 Decider 提示词指纹与 dev10 一致。[346 验收与旧版恢复](../experiments/346-account-quota-settlement/REPORT.md)

Scanner 1.0.0.dev10 的 E1 从兑付用途恢复账户坐标及行权条件。定向回归命中 11 个 GT，保留 9 个，新增 #7、#110。 [343 逐项验收与旧版恢复](../experiments/343-account-field-use/REPORT.md)

Scanner 1.0.0.dev9 将同账本的实际扣款、净额和手续费写入绑定到各自决定，并识别已授权的余额和额度减记。25 份配置减少 49 条报警，保留面板内 20 个原根因。[342 逐行验收与旧版恢复](../experiments/342-transfer-credit-authority/REPORT.md)

Scanner 1.0.0.dev8 将同一项 NFT 的委托、持有人和所有权写入绑定到两端余额变动。8 份配置的专项验收减少 66 条报警，6 个既有同根因 GT 保留。全量指标继续引用实验 340。[341 专项验收与旧版恢复](../experiments/341-scoped-transfer-authority/REPORT.md)

Scanner 1.0.0.dev7 为目的地决定增加一项源码依据，将账户权益的入金、扣减与同一资产的兑付绑定。最终 100 份配置仅移除 Lybra 的一条既知误报，总报警 2847，保留 45/123 个同根因 GT。开发面板可独立重放两个真实宿主。[340 逐项验收与复现入口](../experiments/340-claim-funded-payout/REPORT.md)

Scanner 1.0.0.dev6 在相同 100 份源码配置上将报告行从 3231 降至 2848，净少 383 条，原有 45 个同根因 GT 保留，开发集为 45/57，全量为 45/123。[339 移植验收与反例](../experiments/339-ledger-authority/REPORT.md)

1.0.0.dev5 在原授权图规则上加入登记资格与实际操作的关系。复核同一批 68 份默认扫描，源码同根因覆盖 45/57，保留原有 42 项并新增三项。部署路由另作证据备注。[336 移植验收](../experiments/336-authority-source-and-use/REPORT.md)

1.0.0.dev4 统一了资产选择、标量权益转记、空集合路径和储备资产身份的抽取与构图。默认 CLI 在 68 次同版扫描和对照中保留原有 37 项，新增 5 项，严格纯源码覆盖达到 42/57。[集成验收与旧版复核](../experiments/335-unified-extraction/REPORT.md)

1.0.0.dev3 将逻辑运算中的内部调用返回值绑定回实际帧和互补分支。208 张默认授权图的条件表达更新，3,906 项既有决定的可行性和风险位均保留。恢复前一选版和验证 57 项冻结口径的入口见[实验 329](../experiments/329-cross-frame-account-decision/REPORT.md)。

1.0.0.dev2 在 E1 使用确定实例上的同账户消费与付款关系识别权益清零。既有匿名规则和回执保持相同。#34 新增严格命中；此前版本可在临时目录复原并运行原验收。[实验 327](../experiments/327-redeemable-account-use/REPORT.md)

1.0.0 开发版将 C1、C2、E1、E2、E3 的默认执行路径切换为类型编译、局部语义提取和匿名图求解。当时的旧管线对照开关随 dev23 退出正式入口。35 个严格根因全部保留，36 笔合法扣账的逐笔结论相同。历史覆盖矩阵仍引用其对应的冻结评测。[迁移验收与完整指纹](../experiments/324-scanner-authorization-graph/REPORT.md)

Scanner 0.3.10 在 B3 分流前使用固定审计源码的原子初始化证明。NFTX 的子金库和 XToken 各排除一组误报。Rubicon BathToken 的工厂创建证明随报告保留，迁移登记的实例来源仍需单独核对。91 个场景保留 5/5 个家族目标和全部 4 个家族外命中。[实验 309 与 0.3.9 归档](../experiments/309-b3-atomic-initialization/REPORT.md)

Scanner 0.3.9 在 B3 分流前增加首次初始化守卫核验。91 个审计场景的家族 TP 保持 5/5，独立 FP 从 34 降至 11，原有 4 个 Other_TP 均保留。27 个入口静态结束，其余任务逐字节复用原请求回执。[实验 308 与 0.3.8 归档](../experiments/308-b3-initialization-filter/REPORT.md)

Scanner 0.3.8 移出 B1 首次配置权抢占。当前 11 个 Detector 沿用各自编号。0.3.7 的实现、原验收记录与选版复算依据已归档在[实验 306](../experiments/306-scanner-retire-b1/REPORT.md)。

Scanner 0.3.7 的 A1、C1 复用调用点与下游实现的取证流程。A1 对比原审范围内的子步骤和已绑定的业务实现，C1 将转发调用的实际目标与登记的资产对条件一起交给终审。新版本在送审前报告缺少的绑定或实现，冻结回放保留选版的请求字节。[实验 300](../experiments/300-scanner-downstream-context/REPORT.md)

0.3.6 在原编译器给出的完整文件名与展平节别名相撞时优先使用完整文件名，重复的真实文件及只有别名的歧义仍报告未解析。B1 可以读取早期 solc 的声明树，报告记为 `legacy_declarations`。依赖完整声明引用的规则保留前端缺口。WalletLibrary 用原版 solc 0.4.10 核验 32 项 ABI，B1 恢复两个登记入口。项目的生产范围、导入关系和各版本编译器有独立指纹。[实验 295 的逐项结果](../experiments/295-project-input-recovery/REPORT.md)

0.3.5 支持按项目组织多份独立核验的部署源码。所有 Detector 共用生产文件清单，原始编译配置和按来源区分的导入在项目包中登记。GYM 的 Pool 和 Bank 分开扫描时 A2 均无对应候选，合并后在两份编译配置下都定位到 Pool 的同一行。本次变更位于输入和编译阶段。[范围与回归结果](../experiments/291-project-audit-scope/REPORT.md)

选版对应研究看板的 11 个子项。下表区分从源码重建候选、重建请求和复用终审回执。分母分别按各选版的项目、输入、入口或请求计数，不能跨行相加。所有离线验收均使用已有回执。

从 Scanner 0.2.0 起，新扫描统一采用 20,000 tokens 的 Taint 终审输出上限。下表涉及原选版预算的历史回放可通过 `--replay-frozen` 复核。变更预算会改变请求指纹，统一预算下的检测成绩需要单独评测。

Scanner 0.3.0 的报告分别计数源码位置、独立任务和确认任务。冻结请求与原始裁决继续按选版重建，报告另列未决子项、语法降级和无法唯一定位的引用。下表保留各冻结实验的比较单位。[当前报告字段](README.md#离线裁决与报告)

0.3.1 将 A2 的证据检查前移到分流请求之前。实验 129 的 40 个真实不完整包全部转为待补证。实验 256 的 91 个完整包逐字节复现，57 个暂缓、34 个送审。[分流前补证与逐案回测](validation/receiver-preflight.md)

0.3.4 新增可选实例状态。六个历史项目的已登记关系通过同一读取接口验收，GYM 单独验证缺证场景与显式条件配置。提供状态时按实际相关读取生成新的请求指纹；未提供状态时继续沿用现有规则。原 C1 fixture 仍可复现 Yield 的冻结请求。[场景与兼容性验收](../experiments/288-scanner-instance-state/REPORT.md)

在研究仓库根目录运行 `uv run --offline --project Scanner python Scanner/validation/origins.py .` 可校验 103 份移植文件及 11 个选版的来源指纹。工程验收还将 Scanner 单独复制到仓库外，按包锁重新安装依赖，运行新建 Solidity 项目的 7 项测试，覆盖单文件、多文件、部分编译失败、文件范围、输出保护和回执复用。

| Detector | 定稿及实际来源 | 从源码复核的范围与结果 |
|---|---|---|
| A1 同合约子步骤绕过 | 208 静态、209 分流、211 终审 | 136/136 个子入口及其分流请求一致。40 份终审请求中 21 份逐字节匹配，19 份受旧预算、摘录或额外历史上下文影响。[明细](validation/routing.md) |
| A2 跨合约子步骤绕过 | 243 静态与分流、249 终审、256 回测 | 99/99 个项目，383 个原始入口、91 个分流候选。34 个正常放行入口全部重放，保留新臂的 2 份截断。[明细](validation/pairs.md) |
| A3 独立入口授权对照 | 234/235 按键对、236/237 持有人策略、239/240 终审与合并 | 113/113 份输入。17 个按键对和 3 个持有人任务全部匹配请求和回执。20 份输入的类型 AST 限制也在结果中保留。[明细](validation/pairs.md) |
| B2 鉴权地址越权写入 | 75 的写入与鉴权读用、86 终审 | 43 个主位置与 3 个版本别名全部匹配。43/43 份请求和回执一致。Behodler 和 MIMO 的冻结输入各包含两份修订。[明细](validation/role.md) |
| B3 业务调用目标越权配置 | 204 配置写入规则、206 SMT 与分流、197 终审 | 172/172 个静态入口，95 份 SMT 检查、86 份分流和 41 份终审均一致。[明细](validation/routing.md) |
| C1 受托调用越权 | 71 转发与可达性、86 构建、108 终审 | 82/82 条路径、56/56 条条件路径、30/30 个基础入口包一致。28 份普通终审请求及回执一致。另为 Yield 提供绑定后精确复现第 29 份请求和回执。Carrot 依赖冻结执行观察，本次只复核基础包和归档指纹。[明细](validation/identity-forward.md) |
| C2 外部合约身份校验不足 | 77、86、88、90、92 取证，94 v28 终审 | 40 个项目、44 个文件，126/126 份请求与回执一致。97 是通用提示词的对照实验。 [明细](validation/identity-forward.md) |
| D1 无效鉴权检查 | 138 v2 SMT、135 构建、138 终审 | 99 个冻结项目，15/15 个候选包和终审回执精确匹配，零额外候选。[逐项目结果](validation/guards-results.json) |
| E1 未授权直接扣款 | 218 IR、220 提取、222 构建、234 与 238 终审 | 18 个冻结入口结果一致，含 3 个空队列。15 个候选均重建了按 20,000 token 预算生成的请求。[明细](validation/economics.md) |
| E2 未授权代扣指令 | 218 IR、223 提取、250 编码调用、251 V2 | 33 个入口的候选、效果及 20,000 token 请求一致，含 6 个冻结补充入口。[明细](validation/economics.md) |
| E3 未授权权益增记 | 247 增记目标、248 V2、233 终审 | 513/513 个候选，510 个历史可组包入口中 487 份原始请求一致，22 份在对齐 AST 编号或补齐项目依赖后等价。另 1 份缺少跨编译器的实现片段，3 份原始组包失败。[明细](validation/economics.md) |

以 [MIMO 的 A2](validation/pairs.md)、[Spartan 的 A1、Centrifuge 的 B3](validation/routing.md) 为例，验收同时比较生产源码的位置、筛选结果、请求原文和最终裁决。源码变更、历史摘录不同或实例信息缺失时，逐项记录差异。论文的覆盖率与 Precision 由研究仓库的冻结评测发布；上表衡量实现迁移的一致程度。

各 Detector 的版本、检测问题和实现来源收录于[选版清单](scanner/catalog.json)。[规则来源](scanner/rule-sources.json)记录移植文件及原版指纹。按原始请求字节复核的完整输出保存在 [A1/B3](validation/routing-results.json)、[B2](validation/role-results.json)、[A2/A3](validation/pairs-results.json)、[C1/C2](validation/identity-forward-results.json) 、[D1](validation/guards-results.json) 和 [E1/E2/E3](validation/economics-full-results.json)。
