# 实验 281 · 现有案例能否作为 Scanner 的项目源码输入

registry_version 405。118 个正式案例中，23 个案例（20 个审计项目或历史事件）直接使用本案登记源码时，主前端至少有一个文件无法取得类型 AST。对于这些已登记的文件，本机有足够的历史源码、编译器和依赖可以重新编译。另一方面，Carrot、LAND NFT 等项目缺少判断特定跨合约操作所需的原始生产实现。两类情况对数据维护的要求不同。[逐项目清单](PROJECTS.md) · [逐文件结果及编译器诊断](cases.json)

## 仅提供本案源码时

每个案例单独构建。主前端先尝试整个目录，再对失败目录按 Scanner 的源码导入分组重编。本次为每组选择相容的已安装编译器，优先使用历史记录；统计反映这套本机工具链下的输入可用性。类型 AST 包含编译器解析出的声明和引用。部分文件只有语法树时，依赖类型和声明关联的分析可能无法继续。[Scanner 源码范围](../../Scanner/scanner/source.py) · [两种前端及降级逻辑](../../Scanner/scanner/engine.cjs)

| 输入范围 | 案例 | 项目或事件 | 分析文件引用 | 所有文件取得类型 AST | 部分取得 | 全部未取得 | 至少一个具名导入找不到的案例 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 正式库 test_cases | 118 | 100 | 172 | 95 | 22 | 1 | 21 |
| 其中涉及论文 r257 的案例 | 110 | 97 | 159 | 90 | 19 | 1 | 18 |
| 待人工复核 pending_review | 147 | 62 | 323 | 1 | 0 | 146 | 146 |

另用 Scanner 默认的 solc 0.8.25 跑同一组目录。正式库只有 28 案全部取得类型 AST，14 案部分取得，76 案全部未取得；待复核区 147 案全部未取得。仅切换本机兼容的历史编译器，正式库的完全通过数即从 28 升到 95。按默认编译器的失败数安排补源，会把大量版本配置问题也算进去。

论文子集与正式库重叠。项目按审计项目或链上事件去重，例如 Lens 两案算一个项目，同一协议不同审计期可分列。论文的评估单位仍是 157 个独立根因，目录中有文件编译失败只能定位输入风险，无法据此统计漏报。正式库 176 份登记源码全部通过 SHA-256 核对；生产口径排除其中两份公开复现和两份可读重建。所有来源包括排除的文件均保留在清单。待复核区的 323 份登记 Solidity 也全部匹配哈希。待复核区共 148 个候选根因，其中窗内新增 147 个，另有旧时间窗的一项 Union Finance 补录。[登记及评测范围](manifest.json) · [待复核区来源](../280-public-overgrant-expansion/REPORT.md)

“具名导入找不到”按本案文件名、可识别的扁平化文件段及路径后缀检查。它用于找补源线索。最终是否取得类型信息以实际编译为准。Centrifuge M-04 和 Decent UTB M-03 的情况体现了差异：本案存在相应文件名或扁平化声明，主前端直接构建仍找不到原始源码单元路径。

Scanner 的 A1、A2、A3、D1 使用另一套关系前端。该前端在正式库的 172 个文件上得到 132 份类型树、40 份语法树；在待复核区得到 9 份类型树、313 份语法树，另有 1 份 SiloVault 输入在本机无法取得语法树。B1、B2、C2 也有各自的语法降级路径。以上均为前端能力测量，本次没有运行候选裁决或重算 Precision、Recall。[离线测量入口](inspect.cjs)

## 正式库应补什么

**先把现有依赖接到项目输入。** 主前端完全取不到类型树的正式案例是 yAxis M-13，其余 22 案能处理一部分文件。项目包括两次 Maia 审计、两组 PoolTogether 合约、BendDAO、Lens、MIMO、Gondi、Pickle、Wildcat 等。逐一从登记文件出发重编，172 个生产或依赖文件中，47 个单文件用 solc 0.8.25 通过，79 个单文件换相容编译器后通过，46 个需引入历史依赖。最后这 46 个引用分布在 23 案。按单文件修复的 46 与按导入分组失败的 49 有不同分母，一个缺导入的同组文件会影响组内本来可以单独编译的文件。[正式库逐项来源、哈希、编译器和 AST 回执](formal-evidence.json.gz)

GYM、ALP、OpenLeverage、TIME 的适用入口可从案例附件里的历史编译输入取回依赖；审计项目还可使用实验 11 的锁定仓库和包版本。PoolTogether 要使用正确的导入前缀映射。恢复时保留登记入口的原字节，编译单元逐一核对哈希。部分历史依赖只在本机工作区或忽略目录，换机器时需按记录恢复。恢复的是登记入口的编译依赖；整套协议的生产实例和业务调用链还需另外核查。[依赖来源索引](../11-actaint-buggy-batch/provenance/context-index.ready-v1.json) · [Wildcat 已恢复的控制器依赖](../261-wildcat-controller-closure/REPORT.md)

**再看授权判断真正要读取哪一侧的实现。** 下表列出已有独立证据核实的具体缺口。意涵取决于所问的操作，不能从编译结果或文件名推出全库的语义缺口总数。

| 案例 | 本案源码能说明什么 | 仍需的材料及处理 |
|---|---|---|
| #25 BabySwap | 已登记 Router 的源码；跨合约奖励的记账由另一个合约实现。 | 历史奖励合约 SwapMining 和 BabyLibrary 已在实验 98 找回，并以事发前的 Router 配置、运行字节码核对。应把这些文件作为该版本的依赖，同时携带实例绑定。[来源与绑定](../98-babyswap-mining-evidence/REPORT.md) |
| #93 Lens M-04 | LensHub 中可以看到入口使用了继承的状态检查修饰器。 | 本案缺少暂停状态检查 `whenNotPaused` 的完整实现，实验 11 的同版源码树可取回，树中 LensHub 与现行登记主文件哈希一致。应按原继承关系交给 Scanner。[既有缺口](../42-authorization-ir-v2-check-semantics/REPORT.md) · [已归档实现](../11-actaint-buggy-batch/contexts/20261030-v1/root-d77f95cbaf253b56f595/src/contracts/base/LensProfiles.sol) |
| #36 Carrot | 原始代币合约里能看到对 Pool 的外部调用。 | 接收端相关实现只有针对历史运行字节码的局部重建。若要用纯原始 Solidity 证明接收端的身份检查和状态效果，需要取得该 Pool 的原始实现。重建和执行观察可作为独立证据保存。[案例证据](../../datasets/test_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/assets/evaluation-reference.json) |
| #91 LAND NFT | NFT 一侧有原始源码，相关 V-1 的中间授权逻辑位于另一份 Minter 合约。 | 漏洞版本的 Minter 只有可读重建。已有与历史 runtime 的 14 对行为对照，足以支持已检查的行为；纯原始源码输入仍缺这个组件。[重建边界及对照结果](../../misc/dataset-workbench/source-reconstruction-runs/20261029-landnft-minter-r3/README.md) |
| #44 P404Token | 包装合约可定位，能看到外部 NFT 的 burn 接口。 | 若要独立确认销毁他人底层 NFT 时执行何种鉴权，需核实该 NFT 的生产实现。接口签名不能回答谁有权销毁。[已核查的判断边界](../245-uncovered-economic-authorization/REPORT.md) |

BabySwap、Carrot、LAND NFT 和 P404Token 四案都属于上表的 95 个完全取得类型 AST 的案例。只修复编译错误会遗漏这四处跨合约取证需求。另一方面，#144 Vader 的相关上游记账及补偿操作已经在 Decider 收到的材料中，历史漏报发生在分流判断。#109 MIMO 虽有其他未解析调用，其已检查的两条配置操作已有足够的候选证据。给整个项目统一打“源码不足”的标签会丢失这类信息。[A2 逐候选复核](../../Scanner/validation/receiver-preflight.md) · [MIMO 操作范围](../252-authorization-operation-reachability/REPORT.md)

## 待复核区应补什么

147 个案例包括 124 个 Code4rena finding 目录和 23 个链上事件目录。当前只有 Alkemi Earn 用本案输入获得完整的类型树。另 146 案都存在本案找不到的具名导入；按主前端的实际文件结果分解为 232 个编译错误、90 个在本机未选到相容 solc、1 个编译成功。这里的 90 不能单凭失败码归因于缺源码。[按案例和项目定位](PROJECTS.md)

- **Code4rena** 应按原审计提交恢复源码树、锁定依赖和 remappings。同一提交的多项 finding 可以共享项目输入，保留各自生产目标。跨整个待复核区的路径检查发现，126 案存在缺失的相对导入，41 案能从同提交的其他登记案例找回其中一部分；只有 Next Generation H-01 和 Panoptic H-01 可以这样补齐全部缺失的相对导入，仍需核对包依赖。
- **链上事件** 中，21/23 案至少有一个合约能在本地找到历史编译源码映射，逐项匹配编译元数据中的内容指纹，递归导入在该映射中闭合。此步骤核对源码内容和引用，尚未用这些映射逐案重编。1inch Fusion、DeltaPrime 有随实验 280 保存的持久归档，分别为 24 和 89 个源码单元；其余多处来源依赖本机缓存。SIR 和 UniLend 还没有经过同等级核对的完整编译输入。某一合约的映射齐全也不能证明整个协议的部署关系齐全。[待复核区逐项来源、导入及缓存核验](pending-evidence.json.gz)

## 历史排除样本

52 个排除案例中，17 个没有登记源码，GROKD 只有公开复现，LaunchZone 登记了代理但缺漏洞版本的实现。这与回溯筛选里“缺少漏洞版本的关键源码”的 19 项一致。此处单列，均未放入正式样本的编译通过率或当作干净负例。[排除理由逐案表](../276-overgrant-cohort-audit/screening.md)

## 离线复核

在仓库根运行以下命令。第一条只从登记源码重建前端结果，输出到临时文件。第二条逐一用已核验的本地文件和设置重编正式库 172 个入口，需本机已恢复实验 11 的依赖以及实验 16、17 的编译器。第三条重建项目索引供比对。两份 evidence 压缩包记录本次审计时核实的来源，待复核区的缓存路径可能随后失效。

```sh
uv run --offline python experiments/281-scanner-source-readiness/audit.py --output /tmp/scanner-281-cases.json
cmp /tmp/scanner-281-cases.json experiments/281-scanner-source-readiness/cases.json
node --max-old-space-size=4000 experiments/281-scanner-source-readiness/verify-closures.cjs
uv run --offline python experiments/281-scanner-source-readiness/projects.py > /tmp/scanner-281-projects.md
cmp /tmp/scanner-281-projects.md experiments/281-scanner-source-readiness/PROJECTS.md
```
