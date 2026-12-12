# Scanner

Scanner 检查可提交路径上的权限过授，即调用者能改变他人或协议的资产、权益或控制权限，却没有相应权利人或治理主体的有效依据覆盖这项决定。[权限过授定义](AUTHORIZATION-RULES.md#权限过授定义) · [显式排除边界](AUTHORIZATION-RULES.md#显式排除边界)

问题定义、设计原则、四阶段流程、授权图和逐环节支持范围统一维护在[Scanner 形式化定义、设计原则与授权规则总表](AUTHORIZATION-RULES.md)。源码中持有、委托、付款与调用的逐例映射见[Solidity 映射附录](AUTHORIZATION-GRAPH.md#solidity-语义如何映射到图)。

当前包版本为 `1.0.0.dev28`。默认扫描 11 个授权 Detector。C1、C2、E1、E2、E3 共用授权–操作图和一条求解规则，其余六族沿用各自的候选与裁决流程。输出可以追到源文件、入口行号、实际编译器和模型请求指纹。[包版本](pyproject.toml) · [选版及逐项验收](MIGRATION.md)

显式选择 `--detectors T4` 可检查协议控制面写入。`DeclarationIndex.contexts` 按宿主提供声明的局部源码，`review` 返回用途分类或未完成原因。肯定回执、写入及 caller 影响证据共同支持构图，再逐决定求解。已有 15 份历史配置的离线诊断，T4 尚未纳入默认 11 项。[控制面规则](AUTHORIZATION-RULES.md#控制面声明的局部语义) · [端到端测试](tests/test_t4_control_plane.py)

`owner_admission` 按具体宿主核验标量身份根的初始化、所有可达写入和必经身份守卫，仅对 S 域决定提供 owner 依据。`authorization-graphs.json` 的 `owner_rejections` 可回查拒发原因和位置；按失信凭据自动合并连带报警仍属报告层设计。[证书与边界](AUTHORIZATION-RULES.md#业务操作证书与受托角色)

dev27 在 `authorization-graphs.json` 的决定旁记录 `operation_certificates`，可逐项追到本金、消耗的仓位或当笔退款。非 S 账户的角色候选保留原主体，守卫及操作级回执见 `policy_guards`。[规则与取证范围](AUTHORIZATION-RULES.md#业务操作证书与受托角色) · [迁移验收](MIGRATION.md)

dev26 增加动态域 permit、后置额度消费、单边销毁和锁内先入账后拉款的取证。角色候选报告逐决定记录静态过滤原因和操作级回执。[规则总表](AUTHORIZATION-RULES.md) · [验收记录](MIGRATION.md)

dev25 从源码恢复角色维护者和支配操作的检查，再由 Decider 判断该角色是否有权作出本次选择。九个定向入口的报警从 10 条降到 9 条，#31、#72、#133 的原始位置均保留。[规则总表](AUTHORIZATION-RULES.md#统一图规则) · [定向复测](../experiments/369-role-operation-authority/REPORT.md)

dev19 的五类授权图检查在 100 份配置中报出 2,578 条。修正前为 2,580 条，原有 47 个同根因 GT 全部保留。7 条已裁 FP 在同一效果处消警，16 条原报增记的 FP 改报额度更新。[全库配对与适用范围](../experiments/362-principal-and-operation-scope/REPORT.md)

dev18 在具体的 D 上绑定完整入口身份检查、原生币入账和本人仓位兑付依据。三个开发项目的 41 条已裁 FP 降到 23 条，10 个对照 GT 保留。[专项结果及适用范围](../experiments/360-scoped-authorization-bases/REPORT.md)

## 第一次运行

需要 Python 3.12 或更新版本、uv、Node.js 18 或更新版本、npm，以及可从 PATH 调用的 Z3。安装前端后可将整个目录放在研究仓库以外使用。

```sh
cd Scanner
npm ci --ignore-scripts
uv run --offline python -m scanner list
uv run --offline python -m scanner scan /path/to/project --static-only --output /tmp/scanner-first
```

可以用单个 Solidity 文件代替项目目录。默认检查目录中的 11 项，指定子集用 `--detectors A2,E1`。每次选择新的输出目录。打开其中的 `report.md` 阅读结果，或用 `report.json` 查看各候选的证据、过滤理由、裁决和未完成阶段。

## v1 授权–操作图

五族的普通扫描默认启用语义前端，显式 `--semantic-first` 选择相同的前端。在 `authorization-graphs.json` 的 `semantic_front` 中，账户写入分别记录肯定、否定与未完成，以及请求指纹或缺上下文的原因。只有肯定回执能支持相应方向的权益决定。控制条件单独记录身份守卫提议，形成 B 还需绑定角色、资源和成功路径。可用 `--cache` 离线重放或以 `--live` 取新回执。[规则与边界](AUTHORIZATION-RULES.md#语义怎样进入图)

Scanner 的检测目标是识别调用方能够作出、且缺少对应授权依据的受保护决定。金额计算只用于辅助绑定具体操作与依据。研发和回归共用同一份[检测目标、报警门槛与改动原则](AUTHORIZATION-RULES.md#检测目标与报警门槛)。

`scan --detectors C1,C2,E1,E2,E3` 从类型编译后的生产入口、内部调用和成功路径提取操作与依据。静态层向五族提供同一份操作、调用帧、守卫和字段用途。在 `authorization-graphs.json` 中，`source_facts` 和 `source_context` 可独立于图决定读取。Decider 单独回答有歧义的写入是否增加可兑现权益。缺少有效回执时，报告保留该位置和完成状态。取证需绑定实际部署时，可以通过 `--instance-state` 传入带来源指纹的实例事实。

E1 从成功付款追溯被消费的账户字段及阻止同账户提款的时钟条件。可从同一账户、字段和数量来源确定用途时直接构图，换算关系有歧义时由 Decider 判别局部消费语义。实例条件明确的外部结算会把下游账户重新绑定到外层实参。[字段用途与实例对照](../experiments/343-account-field-use/REPORT.md)

在同一余额账本的一扣一增中，来源账户可以指示将款项记给收方；代理路径可以用本次通过检查的来源账户对 caller 的额度作为依据。授权检查可位于转账之后，只要调用成功必须经过相应的检查或授权分支。[成功退出路径的回归](../experiments/353-committed-transfer-authority/REPORT.md)

图的 `instruction_evidence` 记录来源、收方、两次写入和对应授权检查。[Backd 转账与 #55 对照](../experiments/351-ledger-transfer-instruction/REPORT.md)

对于从账户读出余额、经局部变量或纯辅助函数运算再写回的赋值，默认抽取器在决定旁记录读数、减法上界及写回位置。`writeback_evidence.current_value` 表示写回前是否能证明该读数仍有效。相邻收方决定的 `writeback_pair` 记录同路径、同账本、同数量的写入关联；授权依据可在 `basis_sources` 中核对。[Backd 逐行回归](../experiments/350-snapshot-debit-writeback/REPORT.md)

E2、E3 共同使用同次额度消费的证据。成功路径检查本人额度、扣减剩余量或累计已用量、再由合约向本人支付同一数量时，E2 将该依据绑定到具体收款人决定，E3 将该写入识别为消费。付款决定的 `quota_evidence` 记录守卫、写入和兑付的源码位置。[适用范围与回归结果](../experiments/346-account-quota-settlement/REPORT.md)

登记资格、结算记录与最终操作在同一图接口上产生决定和授权依据。登记受领人有明确等式时直接采信，语义仍有歧义时询问局部 Decider。代理转发所依赖的实例条件保存在交付证据和对应报告项中。[登记关系与 57 项同版回归](../experiments/336-authority-source-and-use/REPORT.md)

默认管线按生产宿主汇总独立提款用途和储备资产身份，保留 ABI 付款意图及空集合的成功路径。相应决定的 `semantic_evidence` 给出实际源码位置、路径或跨入口使用证据。[统一抽取及 57 项实测](../experiments/335-unified-extraction/REPORT.md)

E1 可以把正常支付路径上的同一账户读取、额度消费和实际付款连起来，用作识别应收权益账本的源码证据。对应决定的 `redemption_evidence` 可追到创建实例、读取和消费的入口以及付款位置。[源码及回归](../experiments/327-redeemable-account-use/REPORT.md)

每个决定 D 标明哪项选择受保护、涉及哪项资源、由谁选择以及实际对象。每条依据 B 标明覆盖的选择、资源、绑定的角色和生效条件。Z3 在匿名图上寻找一条成功路径，使 D 缺少生效且匹配的 B。C1 等标签用于选择扫描范围及定位结果。求解器读取 `schema`、`nodes`、`edges`、`terms` 和 `path`。一个入口的相同调用展开与路径可以共享一次求解。

`authorization-graphs.json` 中的 `entries[].graphs[]` 存放匿名图及按边编号索引的源码出处。每项决定通过 `graph` 和 `edge` 指向对应路径和决定边。`report.json` 的 `risk_decisions` 统计图上缺少授权依据的决定，`findings` 统计经终审确认的结果。`--static-only` 使用静态证据并记录未定性写入。`--replay-frozen` 是独立的历史回放入口。[图格式与重放](../experiments/367-typed-authorization-graph/REPORT.md)

五族图前端在短路与取反条件中保留参与运算的内部调用帧。返回相同布尔字面值的不同方法可以由不同的源条件决定。[返回分支与可行性回归](../experiments/329-cross-frame-account-decision/REPORT.md)

## 选择源码与编译器

正式审计从固定版本的项目根目录启动。用 `--audit-scope` 传入审计前确定的文件清单，每行一个相对项目根的 Solidity 文件或生产目录，例如 `src/Pool.sol` 或 `contracts/vaults/`。支持空行和以 `#` 起头的备注。Scanner 从这些源码生成各 Detector 的候选，递归读取其导入的本地依赖。公开入口无需逐个登记。

```sh
uv run --offline python -m scanner scan /path/to/project \
  --audit-scope /path/to/project/scope.txt --static-only --output /tmp/scanner-audit
```

可同时用 `--config build.json` 给出编译设置、remappings、额外依赖和带指纹的展平依赖段。审计清单与 `production`、`contracts` 两项互斥。自动展开目录时跳过测试、mock、脚本、构建产物和根目录下的常用依赖目录；属于原审范围的独立库文件可以按路径列明。报告记录清单指纹、生产文件和实际读入的依赖。展平源码中的辅助合约需要按原始文件段划界。

研究数据集中，含多个 Foundry 子模块的 Code4rena 项目可从[项目索引按原审范围导出](../datasets/scanner_inputs/README.md#按原审范围导出-foundry-项目)。导出的 `build.json` 保存各导入在其原构建内实际使用的源码路径，直接配合 `scope.txt` 扫描。

本地探索也可以直接扫描目录或单个文件。单文件模式以其所在目录为源码根。复现以登记组件为输入的历史评测时，可以沿用下面的合约声明清单，配置中的路径相对项目根。

```json
{
  "production": ["src/FeeBook.sol"],
  "dependencies": ["lib/math/Bounds.sol"],
  "remappings": ["@math/=lib/math/"],
  "contracts": {"src/FeeBook.sol": ["FeeBook"]},
  "compiler_settings": {"optimizer": {"enabled": true, "runs": 200}}
}
```

单独使用历史配置时应列全所需依赖。对拼接源码，可在 `dependency_only_sections` 下按文件提供含 `start_line`、`end_line`、`sha256` 的记录。行号从 1 起且包含两端，指纹取整份文件。默认 solc-js 为 0.8.25，其他版本通过 `--solc-js /path/to/solc-module` 指定。A1、A2、A3、D1 支持重复传入 `--fallback-solc-js`。复现同一中性项目标识可用 `--scope-id`。C1 可通过 `--audit-fixture` 接受与源码指纹相符的本地实例绑定。

0.3.2 的 B2 在类型编译成功时，按每个生产合约实际暴露的函数查找鉴权地址写入。继承入口的报告标出生产合约并链接到声明行；重载按签名区分，已被覆盖的父实现不作为该子合约的外部入口。`--replay-frozen` 沿用旧版 B2 的入口筛选。

0.3.3 支持从历史部署的验证构建准备项目范围。先运行下面的第一条命令，再把同一份范围交给各个工具。编译器把构造函数和状态变量初始值中的直接 `new` 表达式绑定到具体的合约声明，也追踪子合约自身的构造过程。`provenance.json` 记录创建语句的位置、子合约声明范围及源码指纹。接口类型转换和外部配置地址仍需单独的实例证据。Code4rena 比赛沿用公开的审计范围。

```sh
uv run --offline python -m scanner deployment-scope ./project --audit-scope ./verified-scope.txt --config ./verified-build.json --solc-js ./compiler --output ./prepared
```

若这份构建已涵盖项目的生产范围，可以直接将 `./prepared/scope.txt` 和 `./prepared/build.json` 交给 `scan`。

A1、A3、B2、B3 和 C1 在需要枚举公开入口时，共用生产合约实际暴露的继承声明。报告保留函数实现的文件和行号。跨文件的结构体、常量和存储字段由编译器声明关联。整个项目编译失败时，普通扫描会尝试恢复导入依赖完整的生产文件，并在报告中保留其余文件的诊断。

0.3.9 的 B3 在初始化子步骤归并后、SMT 分流前核对首次配置守卫。已类型化的源码须能证明，正常初始化会锁定同一实例的布尔标志或版本字段，后续调用无法再次写入。报告以 `filtered_first_initialization` 记录排除项，`initialization_proof` 给出字段、守卫及锁定位置的源码指纹。可重复配置、可重置标志、锁定前经过外部调用或涉及代理转发的入口继续原有审查流程。`--replay-frozen` 沿用原版 B3 的分流方式。[项目重测](../experiments/308-b3-initialization-filter/REPORT.md)

0.3.10 的 B3 可使用已审阅的工厂创建证明。完整编译源码清单、编译器、审计配置与候选写入均匹配时，报告附加 `atomic_initialization_proof`。覆盖该候选全部业务实例的证明可触发 `filtered_atomic_initialization`。只覆盖一条创建路径时，候选继续审查。证明约束所列源码创建路径，历史部署实例的实际指向由部署证据确认。[实验 309](../experiments/309-b3-atomic-initialization/REPORT.md)

### 按项目组织多份部署源码

审计范围取同一项目、同一场景的生产组件。若有多份独立验证的部署源码，先对各自的原始构建运行上一节的 `deployment-scope`，得到带源码指纹的 `member.json`。在项目清单中登记属于本次审计的组件，路径相对清单所在目录。下面以一套 Bank 和 Pool、一个只作依赖的外部适配器为例。

```json
{
  "schema": "scanner-project-scope/v1",
  "project": "bank-pool",
  "builds": [
    {"id": "bank", "member": "verified-bank/member.json"},
    {"id": "pool", "member": "verified-pool/member.json"},
    {"id": "adapter", "member": "verified-adapter/member.json", "role": "dependency"}
  ]
}
```

```sh
uv run --offline python -m scanner project-scope ./snapshot.json --output ./audit
uv run --offline python -m scanner scan ./audit/project --audit-scope ./audit/scope.txt \
  --config ./audit/build.json --solc-js ./compiler --static-only --output ./result
```

`audit/provenance.json` 列出每份原始文件的指纹、角色及其导出路径，`analysis_profiles` 列出各配置对应的编译器。存在多份配置时，分别使用对应编译器和配置扫描同一份 `scope.txt`。同路径异版依赖使用区分构建的路径，并逐条核对导入仍解析到原字节。测试代码和原展平文件中的依赖段继续遵守各自的范围。不同链或不同生效版本分别准备清单。需要确证调用接收实例时，再提供该场景的 `--instance-state`。

研究仓库的已登记项目从[项目输入索引](../datasets/scanner_inputs/r405/projects/index.json)选择范围和编译器。在研究仓库根目录运行下面的命令。包含多个历史构建的项目会输出各自的扫描回执，`project-coverage.json` 列出每份生产源码在自身编译配置下的解析结果。[项目范围及取证](../experiments/295-project-input-recovery/REPORT.md)

```sh
uv run --offline python misc/dataset-workbench/project_inputs.py scan novo-historical \
  --detectors B2,B3 --static-only --output /tmp/scanner-novo
```

其余已归档部署场景可从实验 291 的 `projects.py scan` 运行。[历史部署清单](../experiments/291-project-audit-scope/REPORT.md)

## 给审计提供部分实例状态

0.3.4 增加 `--instance-state`。一个 JSON 描述同一场景的一个部署阶段。可以先用 `state` 读取几个字段，确认实例和源码版本，再把同一文件交给 `scan`。以下命令从 Scanner 目录执行。

```sh
uv run --offline python -m scanner state ./project --instance-state ./state.json --queries ./queries.json
uv run --offline python -m scanner scan ./project --instance-state ./state.json --audit-scope ./scope.txt --static-only --output ./result
```

查询文件可以只含一项，如 `[{"instance":"bank_proxy","kind":"storage","member":"singlePoolAddress"}]`。只读函数用 `"kind":"getter"`、完整 ABI 签名和 `arguments`。未提供的值返回 `unknown`，显式登记的零地址返回 `known`。同一场景内，每个实例可以指定地址，或按场景名与实例名分配稳定的本地地址；切换阶段不会改变分配。一次实例读取不会增补生产审计范围。

| `scanner-instance-state/v1` 字段 | 如何填写 |
| --- | --- |
| `schema`、`scenario`、`phase` | schema 固定为 `scanner-instance-state/v1`。场景和阶段使用简短标识。用不同文件保存交权前后两个阶段。 |
| `sources` | 从项目根相对路径到原始源码 SHA-256 的映射。实例的代码单元以及已登记字段或 getter 的声明单元须有指纹。编译设置用扫描时的 `--config` 提供。 |
| `instances` | 名称映射到 `{"source":"Bank.sol","contract":"Bank"}`。`{"code":"bank_code","evidence":"upgrade"}` 描述某阶段下代理使用另一实例代码的执行上下文。普通 storage 取代理值，immutable 取代码实例值。外部账户用 `{"account":true}`，已知身份但代码不可得用 `{"opaque":true}`。 |
| `evidence` | 每项含 `kind`、相对项目根的 `path` 及 `sha256`。`binding_graph` 可直接导入登记的 v1 实例图；`lookup_fixture` 可导入已有的模拟查询 fixture。物理快照用 `historical_state` 并固定 `chain_id`、`block_hash`、`position`，位置支持 `block_end`、`pre_tx:N` 或附带 `transaction_hash` 的 `before_tx`。 |
| `facts` | 字段示例为 `{"instance":"bank_proxy","kind":"storage","member":"singlePoolAddress","target":"pool","evidence":"setup"}`。immutable 登记到代码实例。getter 接受有确定值的地址、整数、布尔、字符串及字节串参数，返回值限地址。归档实例图或查询 fixture 自带的事实自动导入。 |

部署脚本、部署记录、普通测试、源码推导和本地假设分别可用 `deployment_script`、`deployment_record`、`normal_test`、`source_derivation`、`local_fixture`。这五类由录入者声明具体关系，Scanner 核验材料指纹及 Solidity 声明，不执行脚本。物理快照还会按归档的字段偏移解码槽字，并比较实际指向；模拟查询 fixture 有 CREATE2 推导参数时会复核结果地址。原始材料留在本地，任务包保留匹配的关系、来源种类和指纹。

静态前端以已解析的入口和字段声明提取相关读取，覆盖直接引用、确定绑定的内部函数与 modifier。存在多个同类型实例时分别列出。动态实参、缺失字段或未取得的目标代码保留未知。报告中 `instance_state` 记录场景，任务和适用的 Decider 输入记录本次相关读取。候选生成仍沿用各家族选版规则。历史 C1 回放继续使用原有 `--audit-fixture`。

### A1 与 C1 怎样使用下游源码

A1 从父入口传入的 `msg.sender` 追到子步骤的地址形参，再找接收该地址的可写外部调用。C1 从 SMT 已放行的路径定位低级调用，沿实参、局部别名、结构体成员和地址查询追踪该调用的接收方。两者按编译器声明和实例配置选择具体实现，并收集实际继承的方法、修饰符和内部读写。可直接确定的 `new` 也能提供实现身份。普通接口声明单独出现时，实际接收方仍待确认。

在候选的 `downstream.sites` 可查到调用位置、对应的场景事实、源码指纹和取到的方法。通过 getter 按动态参数选取的地址只在列出的参数元组下成立。C1 的动态指令列出接收方可选的可写入口，实际选择由输入决定。若接收方本身就是调用者提供的地址，任务会标明这一点，权限与资产依据仍需从已给出的源码判断。

一条必要调用缺少实例绑定、具体代码或可验证的实现时，该候选进入 `incomplete_task_context`。查看 `stages` 中的调用点和原因，补齐同一审计场景的材料后重新组包。A1 的分流与终审都能读到已证实的下游代码。多文件终审使用唯一的显示行号，`document_line_map` 可还原原始文件和行号。[两个原审计项目的离线对照](../experiments/300-scanner-downstream-context/REPORT.md)

[真实登记格式、逐项结果及可直接生成的 GYM 示例](../experiments/288-scanner-instance-state/REPORT.md)

## 离线裁决与报告

从 0.3.1 起，A2 在 Decider 之前检查证据包。若组包上限遗漏了已识别的生产调用边或上游调用，且关系数量仍在现有片段数量预算内，Task Builder 会用同一份源码重新组包，保持 48,000 字符上限。仍缺源码位置或摘录依然截断的入口记为 `incomplete_task_context`，报告列出补证原因。补齐源码或修订取证规则后可重新扫描，完整输入由 Decider 正常分流。`--replay-frozen` 保留历史组包和分流行为。[真实截断输入回测](validation/receiver-preflight.md)

新扫描中所有 Detector 的 Taint 终审每次最多输出 **20,000 tokens**，覆盖 A3 的两个分支。默认离线扫描与 `--live` 使用同一份[预算配置](scanner/config/taint-budget.json)。`report.json` 的 `run_config` 记录预算策略，各 Taint 阶段记录实际的 `max_output_tokens` 和请求指纹。

复核定稿实验时，`--replay-frozen` 从对应 Detector 的请求模板读取原始上限，并按请求指纹查找本地回执。以下命令演示如何回放 B2。

```sh
uv run --offline python -m scanner import-receipt --request /path/to/raw-request.json --receipt /path/to/receipt.json --cache /path/to/cache
uv run --offline python -m scanner scan /path/to/project --detectors B2 --replay-frozen --cache /path/to/cache --output /tmp/scanner-replay
```

默认从源码重新构造请求，只有请求字节和原回执登记的 SHA-256 一致才复用。要向选版模型提交缺失的请求，显式使用 `--live`。Taint 使用 `OPENAI_API_KEY`，需要 Decisions 分流的 Detector 还使用 `OPENROUTER_DECISION_MODEL_API_KEY`。在线运行默认在输出目录的 `receipts/` 保存回执。可以用 `--cache` 在多次运行间复用它们。服务端接收情况不明时会保留 `.pending` 标记；使用同一缓存再次运行会显示 `awaiting_receipt`，可在取得原回执后导入。

| 报告字段 | 含义 |
|---|---|
| `counts.source_locations` | 按源码相对路径和入口起始行去重。同一文件内同一行声明的多个入口共用一个位置。C1 的已知副本按实际位置纳入 |
| `counts.unique_review_tasks` | 已构造的独立审查任务。以 Detector、分支、终审证据包、专用指令及分流输入识别，同一任务可涉及多个位置。静态阶段已排除且未组包的记录只计位置 |
| `counts.confirmed_tasks`、`counts.unfinished_review_tasks` | 已有确认的独立任务数，以及仍待回执或仍有未决项的独立任务数。一次审查可以同时满足两项。只执行静态检查时，未启动的模型任务计入任务总数 |
| `frontend_status`、`analysis_status`、`review_status` | 分别描述可用源码视图、静态检查和模型审查的完成情况。语法降级、缺文件和未决分支会反映在总状态中 |
| `citation_gaps` | 无法唯一定位的裁决引用数。每条引用保留原始标识，并为可定位的出处提供路径、源码 SHA-256 及起止行。多文件行号歧义列出所有匹配位置 |
| `candidates`、`adjudicated`、`findings` | 0.1/0.2 兼容字段，沿用按报告行计数的旧口径。0.3 的 Markdown 与 JSON 的 `counts` 均使用上面的去重口径 |
| `static_only` | 本次只运行候选与本地证据阶段 |
| `incomplete` | 有编译、上下文、求解、回执、截断或未决问题，详见条目与诊断 |
| `complete` | 本次选定范围的所有阶段均有终态，此时零报警才可解释为本次完整运行未报警 |

退出码 0 表示所选模式完成，2 表示有未完成阶段或输入错误。部分完成时仍会输出已得到的候选和确认结果。编译诊断、每份生产源码的指纹和模型阶段的请求指纹均保存在 JSON。历史开发样本的离线对照见[移植验收](MIGRATION.md)。

`scanner-run/v2` 在每个 Detector 和整次运行中分别统计上述位置与任务。跨 Detector 的相同源码位置在整次运行中只计一次，各 Detector 的审查任务分别计数。论文的独立根因数需要再与 GT 匹配。逐项查看 `entry_locations`、`review_completion.remaining` 和 `citations` 可以查到入口位置、未裁对象和裁决依据。

新扫描的 Taint 模型和推理强度从[模型设置](scanner/config/models.json)读取。B3、C1、D1 的查询与进程时限在[SMT 设置](scanner/config/solver-limits.json)中声明，`run_config` 记录此次所选 Detector 的有效设置。冻结回放沿用选版模型模板。

## 独立测试

```sh
uv run --offline python -m unittest discover -s tests
```

`validation/` 下的历史对照工具另需提供研究仓库及各实验登记的编译器、冻结清单和回执。日常扫描和独立测试只读取本目录、指定的本地源码和运行参数。
