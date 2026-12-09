# ⑥-B 修复后全库 E2E 回测

在 registry_version 237 的 117 个案例、99 个项目、161 份源码上，实验 206 的家族召回由实验 191 的 **21/25（84.0%）升至 25/25（100%）**，独立误报两次均为 **2**。191 漏报的 #15、#50、#88、#113 全部在指定入口获得有效终审报警，逐项匹配登记根因。[206 评分](scores.json) · [191 同口径评分](../195-business-callee-gt-scope/scores.json) · [四例终审回执](taint/evaluated.json)

## 同口径对照

主表采用实验 195 冻结的“未经授权配置外部业务合约地址”定义。家族 TP、FN、FP、Other_TP 均按独立根因计数。Other_TP 为命中其他已登记问题，原审已知但未登记的 finding 单列。Precision 为 TP/(TP+FP)。[评估定义](../195-business-callee-gt-scope/DEFINITION.md) · [原始逐条裁决](adjudications.json)

| 指标 | 实验 191 | 实验 206 |
|---|---:|---:|
| 家族 TP / FN | 21 / 4 | 25 / 0 |
| 家族召回率 | 84.0% | 100.0% |
| 独立 FP | 2 | 2 |
| 家族 Precision | 21/23（91.3%） | 25/27（92.6%） |
| Other_TP | 6 | 7 |
| 原审库外 / 待裁决 | 1 / 0 | 1 / 0 |

两项独立误报仍是 NFTX 子金库初始化，以及 Behodler 的配置期 setDAO。NFTX 工厂同交易创建并初始化其业务子金库；Behodler 的两个继承入口对应同一开放配置行为。新增 Other_TP 为 RabbitHole #119，在代理首次配置时设置 renderer，影响 tokenURI 返回的元数据。仍有一项 Gondi Low 16 按历史口径单列。[逐入口裁决及回执哈希](adjudications.json)

以 191 原报告的 **31 项宽口径**另算，召回从 25/31（80.6%）升至 29/31（93.5%）。该口径下是 29 TP、2 FN、2 FP、3 Other_TP、1 项原审库外。两项 FN 为 Rubicon #122 和 TIME 的管理员首设，均在 195 的主表范围外。[宽、窄两套结果](scores.json) · [191 原报告](../191-business-config-transfer-corpus/REPORT.md)

## 逐环节候选数量

表内单位是去重入口，首行的字段证据数及末行的独立根因另行标明。SMT 将入口分为直送和预筛两路。Decider 放行者和 SMT 直送者合并进入终审。[两版逐阶段计数](funnel.json) · [206 逐入口分流](routes.json)

| 阶段 | 191 | 206 |
|---|---:|---:|
| 静态 Detector 输出 | 154 个入口，201 条字段证据 | 172 个入口，225 条字段证据 |
| owner 证明排除 → 剩余 | 排除 65 → 89 | 排除 69 → 103 |
| 初始化子步骤归并 → 进入 SMT | 归并 8 → 81 | 归并 8 → 95 |
| SMT 直送终审 / 转 Decider | 9 / 72 | 9 / 86 |
| Decider 放行 | 28 concern，0 insufficient | 32 concern，0 insufficient |
| Decider 排除 | 43 compliant + 1 out_of_scope = 44 | 53 compliant + 1 out_of_scope = 54 |
| 两路汇合 → 送 Taint | 9 + 28 = 37 | 9 + 32 = 41 |
| Taint confirmed → 输出报警 | 32 | 39 |
| Taint 其余输出 | 3 refuted、1 unresolved、1 仅 started | 1 refuted、1 unresolved、0 执行缺失 |
| 报警逐入口复核 | 21 家族 TP、7 Other_TP、3 FP、1 原审库外 | 27 家族 TP、8 Other_TP、3 FP、1 原审库外 |
| 最终独立家族 TP / 独立 FP | 21 / 2 | 25 / 2 |

206 保留了 191 的全部 154 个静态候选，新增 18 个。86 个 Decider 请求中有 72 个与历史请求逐字节相同，复用经版本与内容校验的回执（191 有 70 份，194 有 2 份）。另 14 个在本轮实际调用，5 个放行、9 个排除。本轮 41 个 Taint 请求全部使用 197 提示词和 200 恢复逻辑，均在首次尝试收到响应。InvestmentManager.file 被否定，NOVO.initialize 为未决。25 个目标根因中，16 个由 Decider 放行，另外 9 个由 SMT 直送。[历史回执复用清单](reused-decisions.json) · [预筛回执](receipts) · [终审尝试记录](taint/journals)

## 四个旧漏报

| GT 与指定入口 | 191 最后到达的阶段 | 206 分流 / 终审 | 本次命中依据 |
|---|---|---|---|
| #15 · GymVaultsBank.initialize | 缺少类型化 AST，未生成候选 | Decider 放行 / confirmed | 初始化写入的 rewardToken 成为领取路径上 IERC20.approve 的调用目标。 |
| #50 · XBridge.initialize | Taint 仅留下 started | Decider 放行 / confirmed | 本次收到有效答复，指出 router 用于税额兑换，且区分了费用收款人的作用。 |
| #88 · HolographOperator.init | 静态规则未生成所需入口 | Decider 放行 / confirmed | 解码的 utilityToken 写入固定槽，读回后用于质押及代币转账；回执引用两处 transferFrom。 |
| #113 · NFTXVaultFactoryUpgradeable.__NFTXVaultFactory_init | SMT 直送，Taint refuted | SMT 直送 / confirmed | 回执追溯了入口内授予的 owner 身份，确认 createVault 会调用所设 feeDistributor 的 initializeVaultReceivers。 |

Holograph 的 Operator、Bridge、LayerZeroModule 三个初始化入口均确认，三个报警按已登记的项目级 #88 合并为一项。对首次配置问题，召回计量采用约定的源码级条件，危害兑现仍取决于实际业务实例是否曾暴露未初始化窗口。Holograph 的标准 Genesis/Factory 同交易初始化。[#88 的冻结定义及源码证据](../195-business-callee-gt-scope/scope.json) · [206 逐入口复核](adjudications.json)

## 范围与复算

本次沿用 191 的 registry_version 237 输入与 195 的评估分母，包括仍缺 AST 的主源码。单文件前端 115 份取得类型化 AST、7 份仅依赖、39 份缺 AST。GymVaultsBank 和 TokenERC20 使用项目编译输入分别恢复 14 和 38 个文件，主源码最终有 117 份取得类型化 AST，37 份仍缺 AST。另核对 registry_version 247，纳入的 117 个案例相同，新增的 Phoenix 源码仅作依赖。新版的 100% 召回限于这批 25 个冻结目标。[协议](manifest.json) · [编译清单](projects.json) · [在线运行前的快照](preflight.json)

在仓库根目录运行以下命令可从已保存结果离线核对终审、两套评分和逐阶段候选数。批次入口的 decide 和 taint 子命令会调用外部服务。

```sh
uv run --offline python experiments/206-business-config-full-e2e/batch206.py verify
uv run --offline python experiments/206-business-config-full-e2e/score206.py score
uv run --offline python experiments/206-business-config-full-e2e/funnel206.py
```
