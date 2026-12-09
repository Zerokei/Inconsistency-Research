# B1 的 56 个误报从哪里来

Scanner 0.3.7 正式库的 56 个 B1 独立误报中，**50 个来自开发评测没有审到的具体合约实现**。余下 6 个入口在开发阶段已有静态候选并送过 Taint。其中 5 个当时已经报警，1 个当时由工厂创建证据排除。50 个扩围告警在 0.3.2 的全项目扫描中都已出现，两版的请求与响应归档逐字节相同。[56 项逐项对照](MATRIX.md) · [源码、请求和裁决明细](comparison.json)

本次取 registry 412 正式论文库的 154 个 GT，按实验 303 的独立 FP 组取样。开发对照采用实验 301 为这批 GT 选定的 B1 版本，即实验 99 的静态输入、112 的证据构造、113 的终审和 registry 235 的家族复评。系统的 29 和 136 是所有 Detector 去重后的 FP，B1 自身两次分别为 3 和 56。0.3.2 仅用于确认过去是否报过相同主张，该轮尚未完成全量独立 FP 裁决。[开发选版](../301-overgrant-evaluation-r412/results.json) · [开发家族复评](../113-init-opportunity-replay/family-results-r235.json) · [0.3.7 全盘](../303-scanner-037-full-rescan/REPORT.md)

| 和开发选版的关系 | 本次 B1 FP | 最早能核实的差异 |
|---|---:|---|
| 扩大审计范围后有了目标实现 | 50 | 11 个项目。旧范围里没有该合约的函数体，旧候选和旧终审均无该入口。 |
| 同一入口、同一主张，开发时也计 FP | 2 | Phoenix 的固定容差写入、Unlock 的固定 ProxyAdmin 部署。 |
| 同一入口、同一主张，开发时合并为重复 | 2 | Holograph 的两个抽象基类当时并入项目的首次配置主张。本次分别按独立基类告警计 FP。 |
| 同一入口以前报过，附带效果曾归入 GT | 1 | Wallet 的每日限额曾按另一条初始化路径归入 V-1。本次回执只说明单设限额的效果，单独计 FP。 |
| 同一实现曾由 Taint 排除，本次确认 | 1 | NFTX 子金库的工厂创建、初始化反证在新包中缺失。 |
| 开发时已有该实现、因静态候选筛选变化才送审 | 0 | 旧范围中存在的 6 个入口都已送过终审。 |
| Decider 改判后放行 | 0 | B1 从静态候选经 Task Builder 直接进入 Taint。 |

## 扩围带进了哪些误报

Stader 占 **18/50**。开发时该项目的 B1 输入只有 `VaultProxy.sol`，全项目扫描还审查了 Auction、StaderOracle、VaultFactory 等 18 个组件的初始化入口。冻结 GT 支持 VaultProxy 的首设问题。其他生产组件即使有同名的 `initialize`，每个组件的实际代理是否也有相同的开放窗口，仍需分别举证。其余新增项为 INIT Capital 8、NFTX 7、BendDAO 6、Olas 3、JPEG’d 2、Rubicon 2，Backd、Maia 2023-05、RabbitHole、Unlock 各 1。前四个项目合计 39/50。[旧源码清单](../99-initialization-audit/syntax-fix/scope.json) · [Stader 逐项裁决](../303-scanner-037-full-rescan/judgments/formal-c4-stader.json) · [全部项目与入口](MATRIX.md)

“为什么会送审”和“为什么被计为 FP”可以分别查证。按实验 303 对这 50 个主张给出的主要裁决依据，**42 个缺少正式实例存在相应首设窗口或越权后果的佐证**，**6 个有创建与初始化在同一次操作内完成的源码反证**，**2 个只消耗空初始化或固定配置，未建立调用者能够左右的受保护决定**。6 个有创建反证的入口分别是 BendDAO 的 YieldAccount、NFTX 的奖励代币实现和 XToken、Olas 的两种质押合约，以及 Rubicon 的 BathToken。2 个缺少受保护选择的入口是 INIT Capital 的 MoneyMarketHook 和 InitOracle。42 个未获佐证的 FP 体现了本次评测的裁决口径，对这些生产实例实际是否安全，现有记录不能逐一给出肯定结论。[逐项裁决和主张](MATRIX.md) · [实验 303 的 FP 口径](../303-scanner-037-full-rescan/REPORT.md)

这 50 个入口的 Taint 均给出 `source=established`，但其中 **46 个**同时把 `creation_window` 填为 `unknown`，其余 **4 个**填为 `open_under_source_conditions`。B1 将“假定该实例尚可初始化，普通调用者能否决定配置”与“实际创建路径会不会留下这样的实例”分别作答。只要源码判断成立、创建路径未被判为关闭，就能形成告警。这一规则在开发选版中也存在。当项目范围从少数归档文件扩展到大量可升级组件时，同一规则面对的公开初始化入口增多。[开发阶段计分规则](../113-init-opportunity-replay/score.cjs#L19) · [Scanner 的 B1 裁决](../../Scanner/scanner/init_review.py#L36) · [告警状态转换](../../Scanner/scanner/review.py#L193)

## 原范围中已有的六个入口

这 6 个入口的新旧源码文件散列均不同，但限定到对应合约后，函数签名、修饰符和完整函数体的词法序列均相同。以下比较的是对应入口的决定、对象和终审结论。源码包装、同包证据和模型请求可以不同。[源码指纹和各次回执](comparison.json)

| 入口 | 开发终审与计分 | 本次为何计 FP |
|---|---|---|
| `leveragedPool.initialize` | `38/0` 确认，与父声明归并为版本初设 FP | 提前写固定容差，没有证据表明调用者取得了参数选择权或造成独立损害。[本次裁决](../303-scanner-037-full-rescan/judgments/deployment-18c26b9dd85c0d41.json#L17) |
| `Unlock.initializeProxyAdmin` | `99/0` 确认，计 FP | 调用者触发固定的 ProxyAdmin 部署，主初始化仍可部署和更换管理员合约。[本次裁决](../303-scanner-037-full-rescan/judgments/formal-c4-unlock.json#L15) |
| `ERC20H.init` | `49/0` 确认，按项目级首次配置主张合并 | 本次告警只落在抽象基类，已归档的具体实现覆盖该声明。[本次裁决](../303-scanner-037-full-rescan/judgments/formal-c4-holograph.json#L41) |
| `ERC721H.init` | `50/0` 确认，按相同理由合并 | 同一类抽象基类问题，0.3.7 的裁决另计一组。[本次裁决](../303-scanner-037-full-rescan/judgments/formal-c4-holograph.json#L54) |
| `WalletLibrary.initDaylimit` | `116/2` 确认。单走 `initMultiowned` 完成 owner 配置时，之前写入的每日限额可以保留，旧复评把这一条件性后果并入 V-1 | 当前包将 5 个关联入口缩到 1 个，13 个声明缩到 3 个，缺少 `initWallet` 和 `initMultiowned`。当前回执只证明能预写限额，通常的 `initWallet` 会覆盖它。本次单独主张缺乏持续效果，钱包管理权 GT 仍有其他告警命中。[开发复评及两条路径](../113-init-opportunity-replay/REPORT.md) · [本次裁决](../303-scanner-037-full-rescan/judgments/deployment-b58927eebeefc872.json#L35) |
| `NFTXVaultUpgradeable.__NFTXVault_init` | `83/0` 为 `refuted / closed_by_creation`。更早的开发版本 110 v2 曾误报这一项 | 当前回执为 `established / open_under_source_conditions`。工厂在同一执行内创建并初始化子金库，关键反证没有进终审包。[110 的旧误报](../110-init-review-principles/unmatched-alert-review-r226.md#L35) · [本次裁决](../303-scanner-037-full-rescan/judgments/formal-c4-nftx.json#L87) |

NFTX 的开发包有 13 个声明和 4 个附加源码片段，覆盖 `createVault`、`deployVault`、`BeaconProxy.constructor` 和工厂自身的初始化函数。旧 Task Builder 从实验 101 为 6 个归档入口准备的中性源码片段中，按入口和源码指纹取回证据。0.3.7 的独立版在这条附证通道里读取一张未填充的表。当前 NFTX 包只有 5 个声明、0 个附加片段，整个请求中都没有 `deployVault`。同轮生产范围里却有工厂代码，第 211 行创建代理，第 212 行立即初始化同一地址。终审也在回答中明确说没有获得创建路径。**这里能定位到 Task Builder 丢失了已有反证。** 两次均使用 `gpt-6-luna / high`，证据和输出预算均有变化，现有对照不能单独估计模型波动。Wallet 的上下文也变少了，但两版 Taint 对“能否写入限额”均给出肯定判断。[旧证据构造](../112-init-opportunity-review/build.cjs#L40) · [独立版证据构造](../../Scanner/scanner/rules/112-build.cjs#L5) · [工厂的两行源码](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3510) · [新旧请求证据](comparison.json)

## 从 B1 的 3 到 56，对系统的 29 到 136 意味着什么

- **B1 口径。** 开发阶段 3 项中本次保留 Phoenix、Unlock 两项。50 个扩围入口、2 项 Holograph、1 项 Wallet 和 1 项 NFTX 首次进入相对该开发选版的 B1 FP 清单，共进入 54 项。扣除旧清单中本次没有单列的 EtherCartel，净增 53 项。
- **EtherCartel 是一处可定位的计分差异。** 开发时 `seedMarket` 命中 GT，`collectDrugs` 和 `sellDrugs` 的经营期库存更新另算一个 FP。本次回执仍确认三个入口各自的效果，裁决只登记了 `seedMarket` 对应的 #60，另外两项效果没有单列。这一项退出 FP 统计应归于计分差异。[旧家族裁决](../113-init-opportunity-replay/family-results-r235.json) · [本次告警裁决](../303-scanner-037-full-rescan/judgments/deployment-a7f96e5dd7ab3cd8.json#L2)
- **全系统口径。** 本次 56 项中有 3 项已在原系统的 29 项里，包括 Phoenix、Unlock，以及当时由 B2、B3 报过的 NFTX 子金库。余下 53 项为新计入系统的独立组，其中 **20 项只有 B1 报出，33 项也由其他 Detector 报出**。若只看本次，B1 独报 22 项、与其他 Detector 重合 34 项。系统净增 107 项还涉及其他 Detector 和旧组的退出。[原系统的 29 项](../272-e2-gt-rescore/scanner.json) · [本次完整主张分组](../303-scanner-037-full-rescan/scores.json)
- **0.3.2 对照。** 56 项中，54 项的 Taint 请求与回执完全复用；Phoenix 用不同请求报过同一入口与同一效果；Wallet 在 0.3.2 对应构建中编译失败，B1 没生成候选。这一轮没有全量独立 FP 评分，因此只能说 55 个入口此前已报警。[早期全项目扫描](../284-scanner-audit-scope/REPORT.md) · [逐项回执身份](MATRIX.md)

## 只读复算

在仓库根目录执行 `uv run --offline python experiments/304-b1-fp-attribution/compare.py`。脚本对 14 个项目的 29 份旧源码逐一验散列，在展平文件内部按合约和具名函数区分声明与实现，核对具名候选和终审的全部关联入口，再比对两次 Scanner 保存的任务和响应。源码以注释外的词法序列做同实现比较，保留字符串、修饰符和函数体。50 个扩围入口只归因到实际观察到的最早差别，旧工具若取得相同完整范围时会报多少仍属反事实。每项归属、原始裁决和散列保存在[证据表](comparison.json)和[输入清单](manifest.json)。复算默认只读，`--write` 用于重建本实验的派生产物。本次模型调用为 0。
