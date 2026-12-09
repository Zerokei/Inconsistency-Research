# 重审前能修复的漏报

实验 285 对齐了 30 个开发时命中、正式项目复扫时未确认的 GT。实验 289 在其中 18 个找到了原 Detector 的问题入口，实验 291 按项目合并 GYM 的 Bank 与 Pool 后又找到 #13。本次从余下 11 个入手，**3 个在原审范围上只补编译依赖就恢复了候选**。因此这 30 个里，跨轮已有 22 个能在原审生产范围或经核实的项目范围内生成对应入口。这个合计包含三个使用兼容依赖的对照，不能直接换算为端到端 Recall。[30 项的原裁决](../285-target-gt-alignment/REPORT.md) · [18 项静态复测](../289-target-static-recovery/REPORT.md) · [GYM 项目对照](../291-project-audit-scope/REPORT.md)

## 三个可重复的输入修复

每个项目跑三次 Scanner 0.3.5，首次使用原归档，另外两次分别补入一个开源依赖发行版。三次都使用同一编译器、同一生产清单和同一份生产源码。Scanner 只把沿导入关系找到的库文件作为编译依赖，未加入测试合约。表中“入口”指原 Detector 在问题合约上枚举到的登记函数。“类型解析”按该 Detector 能取得编译器类型信息的生产文件计数。[九次运行的源码指纹与逐入口结果](results.json)

| GT | Detector 和问题入口 | 补入的依赖，两版分别验证 | 对应入口数 | 生产文件类型解析 |
|---|---|---|---:|---:|
| Connext #8 | E2 · `TransactionManager.addLiquidity` | OpenZeppelin Contracts 4.3.2、4.9.6 | 0 → 1 | 3/6 → 6/6 |
| Vader V1 · AC-LP-COLLATERAL-CONSENT-01 | A1 · `Router.borrowForMember` | Hardhat 2.8.3、2.22.6 的 `console.sol` | 0 → 1 | 18/20 → 20/20 |
| Vader V2 #166 | E2 · `VaderPoolV2.mintSynth`、`mintFungible` | OpenZeppelin Contracts 4.3.2、4.9.6 | 0 → 2，同一 GT | 32/75 → 68/75 |

Connext 的原审提交只有 README、合约树和 Git 忽略清单，缺 npm 版本记录。Vader V1 声明 Hardhat `^2.2.0`，生产源码中 Router 和 Utils 都导入了 `console.sol`。Vader V2 声明 OpenZeppelin `^4.3.2`，Truffle 指定 solc 0.8.9。两份 Vader 提交都没有依赖锁文件。V2 的三次对照全部使用 0.8.9，单换编译器时对应入口仍为零。**两种依赖都能恢复候选，可以定位漏报环节；精确的历史依赖版本仍待取证。** 正式构建应分别记录原项目锁定的版本和仅在复现实验中验证的兼容版本。[Connext 原审提交](../284-scanner-audit-scope/formal-c4/evidence/connext/provenance.json) · [Vader V1 原审提交](../284-scanner-audit-scope/formal-c4/evidence/vader-2021-04-production-v2/provenance.json) · [Vader V2 原审提交](../284-scanner-audit-scope/formal-c4/evidence/vader-2021-11/provenance.json)

## Scanner 可以前置修复的三处问题

| GT 与原阶段 | 离线对照观察到什么 | 修复位置与验收标准 |
|---|---|---|
| PoolTogether 八月 #115 · A2 未产生目标候选 | 对登记的 38 份组件源码，展平文件中的别名与单独提供的源码路径重名。当前解析器把两者视为歧义，调用方和基类只能做语法解析。在临时副本中优先匹配唯一的完整源码路径，三个生产文件均可做类型解析，`RngRelayAuction.rngComplete` 的候选由 0 变 1。两个真实路径重复、两个展平别名重复的对照仍报告歧义。 | 修共享导入解析器。组件里的调用方和基类与原审文件的 SHA-256 相同。八月原审范围仍缺 30 处导入、18 个不同的导入名，要在该范围独立复验。此项未计入前述 22 个。 |
| Yield #173 · C1 已送 Taint，裁决未决 | 原审范围内已有 Router、Pool 和 ERC20 的类型信息，送审包却只有 Router 的 47 行。实例解析又漏用了项目导入映射。单补映射、单给完整 Router 都无法解析。在同一本地模拟场景中，沿已交付入口的直接调用补入同合约函数，并沿用项目映射，Router 摘录从 47 行变为 88 行，能定位第 91 行的查询并交付含 Pool、ERC20 在内的 6 份源码。给完整 Router 的对照同样定位到 Pool。 | 让实例解析继承项目编译配置，让 Task Builder 按已识别的调用边取证。验收时检查查询点、接收方和相关源码是否都进包。本次实例绑定来自标明为本地模拟的 fixture，历史部署仍需独立材料。 |
| Unlock #131 · B1 终审回执校验失败 | 回执使用 11 个不同的引用，1 个是合法声明编号，另外 10 个是请求中确实出现的源码文件 SHA-256。仅凭文件指纹无法定位同一文件的具体语句，校验器据此拒收。旧回执对部署初始化窗口的结论也是 `unknown`。 | 在组包时给每段可引用证据分配能定位到文件和行号的编号，同时明确允许引用的集合，保留文件指纹用于完整性核对。正式重审应对新证据包取得有效裁决。 |

#173 和 #131 已在实验 289 的 18 个有候选 GT 中。它们的修复影响送审证据和回执有效性，不额外增加静态候选的 GT 数。[四组逐阶段对照](stage-results.json) · [#115 登记组件](../../datasets/scanner_inputs/r405/test_cases/pooltogether-draw-h2/project.json) · [八月原审清单和导入缺口](../284-scanner-audit-scope/formal-c4/evidence/pooltogether-august/provenance.json) · [Yield 模拟场景](../../datasets/test_cases/yield-m7/description/assets/audit-fixtures/pool-address-r1.json) · [B1 校验入口](../../Scanner/scanner/init_review.py)

## 余下七个仍缺静态候选的目标

| GT | 已核实的障碍 | 下一步所需材料或改动 |
|---|---|---|
| PoolTogether 七月 #168 · E3 | `vault/src/Vault.sol` 确实在范围内，七月项目缺 41 处导入、19 个不同的导入名。Vault 直接引用的依赖中有 ERC4626 和 Ownable。 | 原审锁定了 `pt-v5-vault@b1deb5d`，该版本的 Git 子模块进一步锁定了 OpenZeppelin（`d26025b`）和 owner-manager（`3eba990`）等库。按子模块提交补齐使用到的生产导入，再测 E3。 |
| WalletLibrary #169 · B1 | 对原验证源码运行归档的 solc 0.4.10，可以取得 32 项 ABI 和旧版 AST，两个登记函数都带精确源码区间。当前 Scanner 的 0.4.17 兼容路径无法解析原始汇编。 | 将旧版编译器的声明、继承和源码位置接入 B1。拿到旧 AST 只证明数据可取，本次尚未生成 B1 候选。 |
| NOVO #29、ALP 的 AC-INIT-APOLLO-VAULT-01、DODO 的 AC-INIT-FEE-MODEL-OWNER-01 | 文件内已有相关类型或实现。现有归档分别只能建立 setter、初始化参数、接口转换等源码关系。 | 核对相应合约是否属于该历史项目的审计范围，以及当时使用的实现版本。部署记录可用于补录实例绑定，源码中的类型名不足以确定历史实例。 |
| landNFT #91 | 已有历史运行字节码和重建的 Minter 文本，缺与该部署相符的原始 Solidity。 | 待取得并核验对应版本的源码。 |
| PoolTogether 八月 #116 | B1 的目标 `PrizePool.setDrawManager` 所在文件列在七月原审清单，八月原审清单未列它。 | 维持两次审计各自的范围。若评估七月构建，单独登记对应版本和根因映射。 |

这七项加上目前只在登记组件复现的 #115，构成 30 项中尚未在项目级对照拿到静态候选的八项。[七月 Vault 的源码及依赖登记](../284-scanner-audit-scope/formal-c4/evidence/pooltogether-july/provenance.json) · [八月清单](../284-scanner-audit-scope/formal-c4/evidence/pooltogether-august/scope.solidity.txt) · [历史部署证据和缺项](../284-scanner-audit-scope/deployments/index.json)

已有候选的另四个历史分歧也有原阶段记录。Carrot #36 缺当时 Pool 的源码及管理权证据，Spartan #124 的终审否认了登记效果，Vader 的 AC-REDEEM-COOLDOWN-01 达到统一的 20,000 输出上限，Anyswap #57 的同入口报警被复核为另一根因。四项都保留原裁决。[逐项回执和根因比对](../285-target-gt-alignment/REPORT.md)

## 复核

在仓库根目录执行以下两项离线检查。第一项用随实验保存的依赖源码重建九个临时构建，并核验原审范围、生产文件字节、编译器指纹和逐入口结果。第二项读取原回执，对上述四个案例复算引用、证据交付、组件解析和旧 AST。实验固定 registry_version 405 和 Scanner 0.3.5，使用实验 17 已安装的归档编译器及实验 284 的冻结材料，模型、RPC 和交易请求均为零。[实验清单及产物指纹](manifest.json)

```sh
uv run --offline python experiments/292-preaudit-miss-triage/dependencies.py
uv run --offline python experiments/292-preaudit-miss-triage/evidence.py
```
