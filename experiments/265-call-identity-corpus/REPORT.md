# 调用身份不可达 Detector 的全库评测

冻结实验 263 的候选规则、Taint 提示和裁决标准，扫描 registry_version 254 的全部 117 个纳入案例。6 个案例生成 13 条候选，Taint 确认 7 条。去重后产生 4 个独立报警，其中 #128、#130、#170 为 TP，TraitForge 的 token 配置为 FP。**家族 Precision 为 75%（3/4），三个预设开发根因的 Recall 为 100%（3/3）。** 全部确认都出现在开发项目，留出项目没有产生可计分的报警。[逐根因裁决](adjudications.json) · [逐案例计分](scores.json)

| 评估单位 | 数量或结果 |
| --- | --- |
| 源码输入 | 100 个项目、117 个案例，172 个按案例去重的生产根源码单元全部取得类型信息 |
| 静态候选 | 13 条，涉及 6/117 个案例（5.1%），其余 111 个案例无候选 |
| Taint 终审 | 13 份回执。7 条确认，5 条未决，1 条引用无效 |
| 独立报警 | TP 3，Other_TP 0，FP 1；已发出的报警全部裁决 |
| 预设目标 | TP 3，FN 0。目标是开发时已知的三个根因 |
| 项目级留出 | 98 个项目、113 个案例，2 条候选，0 条确认。留出 Precision 无分母 |

### 哪一步判断过宽

在 TraitForge，两个输入都报了 `Airdrop.setTraitToken`。持权 NFT 确实缺少转发它的入口，但部署脚本先设置 token，下一条语句才把所有权交给 NFT。原始 M-08 在同一段落对比了两个 setter，指出 token 可在部署时配置，而 `allowDaoFund()` 依赖空投已经开始，届时已经交权。两份确认合为一项 FP，原因为查证后未获“交权后仍须换 token”的业务依据。DAO 开关有独立的阶段依赖，计入 #130。[部署顺序](../../datasets/test_cases/traitforge-h6/description/assets/deployment/deployTasks.ts#L50) · [登记的原文，第 18 行](../../datasets/test_cases/traitforge-m8/description/assets/evaluation-reference/r2/original-finding-body.md#L18) · [Code4rena 原始报告](https://code4rena.com/reports/2024-07-traitforge#m-08-lack-of-ability-to-make-an-some-external-function-calls-makes-the-dao-stage-unreachable)

| 独立报警 | 确认记录数 | 裁决依据 |
| --- | ---: | --- |
| #128 TraitForge，NFT 换代回调被拒 | 1 | 换代路径必须调用熵生成器初始化，拒绝使换代回滚 |
| #130 TraitForge，无法开启 DAO 收款 | 2 | 两案报告同一开关。NFT 可启动空投，启动后需要的 DAO 开关缺少持权方转发 |
| #170 Wildcat，市场配置受阻 | 2 | 关闭已部署市场、调整其供应上限，同属 H-03 所述的 Controller 缺少调用路径 |
| TraitForge，无法在交权后修改 token | 2 | 部署时已满足设置 token 的需要，交权后重复设置的业务依据不足 |

对规则最有区分力的问题是：**是否有独立证据表明该操作必须在持权身份已经改变的阶段执行？** #130 的阶段前置条件以及后续 DAO 收款分支可以提供这种证据。仅有 setter、持权合约缺少转发、假设合法地址能写入状态，这三项加在一起仍然不能推出重复配置的业务需要。这个条件可用于下一版 Taint，当前数字沿用 263 原提示。[判分规范](../../misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md#detector-家族报警裁决)

### 留出案例与证据边界

除三个开发输入外，还有一个与开发案例同项目的 TraitForge 输入和 113 个项目级留出输入。额外的 TraitForge 输入产生三条未决，登记的是 NukeFund 的 NFT 关系，本案没有确认候选所需的 Airdrop 或 EntropyGenerator 持权方。#130 输入另有一条 `setAllowedCaller` 未决。各案只用本案已有的实例绑定。[完整回执状态](outcomes.json)

| 留出候选 | 终审结果 | 证据 |
| --- | --- | --- |
| NFTX，`NFTXVaultUpgradeable.renounceOwnership` | 未决 | 工厂将自己的 `owner()` 传给新 vault，输入未给出该地址的具体身份。直接由持权账户调用的可能性仍在。[工厂源码](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3515) |
| Yield，`Pool.setParameter` | 回执无效 | 回答引用了输入中没有编号的空行，冻结校验器拒收。工厂的源码将 Pool 所有权交给 `msg.sender`，本案也未登记排除直接持权账户的实例关系。单次评测保留无效状态。[工厂源码](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L5891) |

117 个输入仅 7 个登记了实例绑定。对于依赖具体持权方的判断，这限制了可验证范围。留出项目无确认，无法估计独立项目的 Precision。数据库也未穷尽每个操作的负标签，不能用 111 个无候选的案例计算 Accuracy、特异度或误报率。75% 描述的是本轮实际发出的四个独立报警。

### 输入、运行和复核

输入仅使用各案例的 buggy 生产源码、已登记的中性实例图及编译所需的依赖。175 个登记源码条目中排除了两份事件回放脚本，再按案合并字节相同的源码。53 个排除案例和 fixed 合约均未作为负样本。GT、修复、部署顺序及原报告用于事后核对。候选与实验 263 的八份请求逐字节一致时复用回执，其余五份按同一模型和预算实际调用。模型为 gpt-6-luna High，无工具，输出预算 20,000 token。[输入清单与哈希](manifest.json) · [请求指纹](requests.json) · [预算](budget.json)

首遍有 78 个案例的根源码全部取得类型信息，20 个仅部分取得，另有 19 个遇到旧编译器接口问题。补跑复用已冻结的源码依赖树，检查入口源码和依赖树哈希，兼容旧版 solc 的 Standard JSON 接口。补跑后全部 117 案取得类型信息，候选集与首遍相同。依赖用途的源码段仅用于调用上下文。[首遍记录](unassisted/) · [补跑记录](static/) · [依赖和编译恢复](project.py)

根目录运行以下命令可离线重建请求指纹、校验回执、核对所有案例的根源码输入并复算指标。第三条校验本实验冻结产物的字节。重做静态分析会写文件，在独立副本依次运行 `corpus.py`、`project.py`，以空的 `unassisted/`、`static/` 输出目录起步，保留 manifest 所列本地编译依赖。

```sh
uv run --offline python experiments/265-call-identity-corpus/taint.py verify
uv run --offline python experiments/265-call-identity-corpus/score.py
(cd experiments/265-call-identity-corpus && shasum -a 256 -c SHA256SUMS)
```
