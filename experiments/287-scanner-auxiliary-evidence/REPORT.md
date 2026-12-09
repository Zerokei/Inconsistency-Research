# Scanner 历史上用过哪些源码外证据

registry_version 405。核对正式库 118 案、排除区 52 案、待人工复核区 147 案，并追溯实验 01–286 的可查记录。计数单位是原项目，同一项目的多个 finding、输入版本和重复运行只计一次。八个项目有专属的源码外材料或显式场景配置实际进入静态分析、检测请求或业务二审的记录。其中六个项目有可用模拟地址表达的实例关系。这个数字衡量已保存的历史用量，不能推断其余项目不需要部署上下文。[清单与指纹](manifest.json) · [逐案证据账](inventory.json)

## 八个项目分别用了什么

| 项目 | 原始依据和实际输入 | mock 实例能保留的部分 | 仍需独立保留的部分 |
| --- | --- | --- | --- |
| Vader | 正常借贷 JS 测试的配置。198 把 `Router.POOLS → Pools` 写成 JSON 实例图，并附 5 行目标实现。另有诊断二审直接读取普通测试节选和断言。 | 指定测试场景中，该 Router 的 POOLS 字段指向哪个 Pools。 | 测试中谁付款、谁的份额变化、断言适用哪个操作。测试配置的结论限定在该场景。[198 组包](../198-vader-bound-substep/REPORT.md) · [正常测试证据](../163-receiver-normal-tests/evidence.json) |
| TraitForge | 同版本 TypeScript 部署脚本。H-06、M-08、M-17 分别登记 4、1、1 条 `from_instance / field / to_instance`，绑定送过静态分析和 Taint。 | NFT 指向哪个熵生成器、谁是 allowed caller、谁持有 Airdrop 的 owner 权限。部署签名账户也要有独立身份。 | 脚本先设置 token，再把 owner 转交给 NFT。265 的模型只看到绑定；事后按时序核对，交权后仍需改 token 缺业务依据，剔除一项误报。[实例图](../../datasets/test_cases/traitforge-h6/description/assets/instance-bindings.json) · [部署顺序与 FP](../265-call-identity-corpus/REPORT.md) |
| Phoenix Finance | 用代理 getter、物理槽和目标字节码校验版本。201 把区块 40,067,322 末代理第 14 槽的 phxSwapLib 绑定及库源码交给模型，后来另行核对事件交易前快照。 | 区分持有 storage 的代理、解释池逻辑的实现，以及被委托调用的库。槽值可引用同一场景的本地库地址。 | 历史时点、原始读数和目标实现的字节码依据。201 同时补了绑定和源码，无法单独归因给地址。[201 输入与对照](../201-bound-delegate-context/REPORT.md) |
| Carrot | JSON 实例图将 token.pool 指向归档 Pool，另有局部重建的 Pool 实现。名为 storage-snapshots 的目录中实际放的是一次执行观察 JSON。 | 可以设置 `Token.pool = Pool`。 | 仅加绑定的两次评审均待核，补入一次特定调用获接受的观察后一次确认。该观察没有揭示实际通过的权限分支，不能反推 owner、模式或角色名单。[分组对照](../100-carrot-blinded-evidence/README.md) · [观察原件](../../datasets/test_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/assets/storage-snapshots/owner-change-observation-r1.json) |
| Wildcat | 标准 Controller 创建 Market，构造时回调取参，得到部署者自身的身份。260 将生产源码可推出的 `Market.controller → deploying_controller` 另做成 JSON，比较有图和无图。 | 每个 Market 对应它自己的创建 Controller。应记为 immutable，可从特定创建路径自动生成。 | 判断 Controller 在运行期能做什么仍需它的实现。该实验没有查询真实链上地址，加入图后两个操作仍为候选。[260 的部署依据与对照](../260-wildcat-controller-binding/REPORT.md) |
| Yield | 本地 synthetic_audit_fixture JSON，含 Router、Factory、Pool 三个实例，Router 的 immutable、特定参数的工厂查询结果，以及 CREATE2 地址推导依据。 | 与本次提议最接近。`Router.factory = Factory`，指定资产对上 `Factory.getPool(a,b) = Pool`，Pool 地址还需满足既有部署推导。 | 查询只对该组参数有效，仍需下游实现。样本未声称真实部署、真实余额、allowance 或已执行构造。[原始 fixture](../../datasets/test_cases/yield-m7/description/assets/audit-fixtures/pool-address-r1.json) · [绑定与实现的对照](../104-yield-pool-evidence/REPORT.md) |
| Decent | 同版本正常 Foundry 测试的源码与断言。独立业务二审 172 又把 UTB README 段落以带提交、行号、哈希的 JSON 条目送审。 | 收款组件是谁可以用地址表达。 | 某条桥接服务何时应收费、哪些操作承担这项义务，要看测试及文档；仅知道钱去了哪个地址不足以判定。[测试材料](../163-receiver-normal-tests/evidence.json) · [172 的文档证据](../172-receiver-service-scope/sources.json) |
| Stader | 实验 09 对三个输入版本的两组请求都前置纯文本环境说明，指定 pre-EIP-6780 的 EVM 执行语义。 | 本项没有待绑定的地址。 | 相同状态在不同 EVM 规则下可能有不同执行效果。需保留运行环境参数。[实验约定](../09-authorization-obligations/runs/20261022T143552Z-paired-pilot/protocol/context-policy-v1.md) · [实际文本](../09-authorization-obligations/runs/20261022T143552Z-paired-pilot/protocol/contexts/legacy-evm.txt) |

前六个项目中，Vader、TraitForge、Phoenix、Carrot 的关系来自测试、部署或历史材料；Wildcat 显式化了源码可推导的关系；Yield 构造了一个满足给定条件的本地场景。计数为六，表示这六项中都有实例指向可迁移。它们各自的全部判定证据仍有不同要求。

## 这些证据进过哪一版

当前独立版已有针对 immutable 与带参查询的 fixture 解析；暂未形成所有 Detector 共用的状态读取入口。CLI 曾用 Yield 重建过 108 的请求，而 Carrot 的执行观察在移植验收中只能复核旧请求。该验收与 283 的全库实跑是两次不同实验。[解析实现](../../Scanner/scanner/fixture.py) · [移植验收](../../Scanner/validation/identity-forward.md)

正式库的结构化实例材料集中在 **8 个案例目录、6 个项目**。7 份实例图覆盖 5 个项目；另有 Phoenix 的两份物理快照、Carrot 的一份执行观察，以及 Yield 的一份模拟 fixture。Yield 文件由 283 的输入适配器单独固定路径和哈希，正式 registry 的 assets 数组没有列出它。因此仅遍历 registry 附件会漏掉独立版真正用过的那一份。待复核区 147 案中没有登记或送审的此类附件。

| 运行 | 实际消费记录 |
| --- | --- |
| 265，家族评测 | 7 案的实例图交给静态分析。TraitForge 三案与 Wildcat 一案产生交给 Taint 的候选，Carrot、Phoenix、Vader 在本轮无 Taint 候选。[家族报告](../265-call-identity-corpus/REPORT.md) |
| 283，独立 Scanner 全库 | 267 份最终报告中，仅 Yield 实际带非空 fixture。C1 解析成功，终审仍为 unresolved。另 7 案共 9 个附件路径只作盘点，包括两份 Phoenix 快照；Carrot 的执行观察未入九项。[输入盘点](../283-scanner-r405-evaluation/formal-inputs.json) · [Yield 运行报告](../283-scanner-r405-evaluation/runs/test_cases/yield-m7/registry-0.8.25/report.json) |
| 284，按审计范围复扫 | 41 个正式竞赛构建、49 个待复核竞赛构建、101 个历史部署构建，**0/191** 配置该 fixture。历史部署构建对应 81 案，正式库 58 案，待复核区 23 案。共享缓存中保留了 283 的 Yield 回执，实际执行的任务没有使用该输入。[范围清单](../284-scanner-audit-scope/scope-lock.json) |
| 286，局部静态复测 | 23 份静态报告无外部实例附件。GFA 的构造关系来自生产源码；同文件的 Reward、TokenDistributor 随构造扩展进入扫描范围。[复测记录](../286-scanner-static-inputs/results/alignment.json) |

## 用于选源、编译和事后复核的材料

如果连构建用的非 Solidity 配置也计入，r405 的 Scanner 输入索引中有 **187 份 JSON 描述、172 个案例目录**，涉及 85 个去重的登记项目名称。正式库 25 案有 28 份，待复核区 147 案有 159 份。描述文件给出生产声明、编译设置、依赖和哈希；其覆盖范围远大于实际收到实例证据的六个项目。85 按登记名称去重，未做协议别名归并。[全部构建描述](../../datasets/scanner_inputs/r405/index.json)

正式库 58 个历史部署案例在旧档案中均有 Explorer JSON。27 个带非空的 ABI 编码构造实参，3 个带 Proxy/Implementation 记录，两组可重叠。27 个当中，**23 个的构造 ABI 含 address 或 address 数组**，是可以按实参追溯构造期指向的候选；其余 4 个只有整数或字符串。地址参数可能是账户、组件或配置值，尚未证明 23 案都能生成与检测有关的关系。需要先将相关参数沿构造代码映射到字段，再判断后续是否可改写。逐项原档案定位、参数类型均可追溯。[58 案索引](explorer-index.json)

| 项目或材料 | 冻结记录说明了什么 | 对模拟的意义 |
| --- | --- | --- |
| BabySwap | 用 Router 的历史槽、调用帧和代码比对识别实际 SwapMining。98 向检测器追加选中的生产源码，未把读槽或轨迹交给它。[实验 98](../98-babyswap-mining-evidence/REPORT.md) | 可重用已经证实的关系；仍需认证指向的是哪一版实现。 |
| P404Token、TIME、ALP | 282 用 P404 创建时的构造实参选择 NFT 依赖；TIME 的 proxy、implementation、trusted forwarder 信息留在编译分包溯源；ALP Router 单独建立上下文包。[选源实现](../282-scanner-source-intake/formal.py) · [逐案验收](../282-scanner-source-intake/CASES.md) | 可投影有证据的字段；两个包出现在同一项目下，不能单凭共存建立运行时关联。 |
| GYM Network | Bank 代理的历史实现区间有依据，事后也观察到正常业务调用。缺口是事发时 Bank 代理的 singlePoolAddress 指向，事后或最新读数不能确定它。[原始证据](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/description/assets/bank-flow-evidence.json) | 可以评估“按这类部署配置时”的关系。有同版本部署脚本就记录其建立配对的阶段；若要声称事发时也如此，还需该时点的依据。 |
| SIR Vault、Secured Finance | SIR 的库地址进入编译器链接设置。Secured Finance 用官方部署工件选生产代码，284 三个部署分别构建，逐市场的历史代理关系仍有缺口。[待复核编译盘点](../283-scanner-r405-evaluation/pending-input-audit.json) · [历史部署清单](../284-scanner-audit-scope/deployments/index.json) | 编译链接、源码归属和运行时绑定分别记录，不能从编译成功推出某市场使用哪一实例。 |
| Mock、重建代码、事后说明 | 11 的部分旧展平输入误带 Vader、Holograph、Yield、TraitForge 测试辅助或 Mock。Carrot 和 LANDNFT 则有重建实现。Unlock 部署脚本等材料还被用于事后裁决。[旧版源文件清单](../11-actaint-buggy-batch/plan.complete-v2.json) · [逐项去向](inventory.json) | 可从正常测试提取有来源的部署关系；测试合约不应因此列入生产审计范围。重建代码描述的逻辑以及事后业务裁决都不能转写为槽值。 |

## 对本地模拟的建议

Scanner 可以只查询“哪个场景、哪个阶段、哪个实例的哪个字段指向谁”。例如 Vader 的测试只授权回答 `Router₁.POOLS = Pools₁`。读取另一个 Router 或未登记字段时仍是未知。Phoenix 需要在代理上读状态，结合对应实现解释字段。Yield 的查询还需携带完整参数并保留派生地址的等式。

本地可给实例分配稳定地址并保留身份相等关系。未知字段保留未知，默认补零会改变鉴权判断。普通可写字段、构造期 immutable、带参只读查询可以共用解析接口，各自保留依据。部署脚本支持某个配置，表示这个配置下结论成立；要报告历史事实，还需时点和代码版本。顺序、业务义务和执行观察保留原类型，分别承担它们能证明的命题。解析到地址后仍要匹配本次审计版本的目标实现。被引用组件沿用审计范围规定的生产或依赖身份。用于评分的 GT、事后裁决和漏洞描述不作为补全字段的来源。

因此离线和链上研究有条件共用 Detector：一端用有出处的部署配置提供部分状态，一端用固定时点的历史读数提供同样的查询结果。此次核实了历史输入和可表达性，尚无统一实现后的 GT 恢复数或性能评测。

在仓库根目录运行 `uv run --offline python experiments/287-scanner-auxiliary-evidence/verify.py` 可只读核对登记范围、证据指纹及 283/284 实际使用情况。项目语义与替代性的判断来自人工复核，脚本不重新裁决。
