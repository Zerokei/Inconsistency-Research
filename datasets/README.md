# 漏洞案例数据集

**registry_version 412 修订 5 按权限过授（Authorization Overgrant）定义，纳入 92 个案例、110 条 finding、106 个独立根因。** 新扫描、回归与计分按 `included` 取样，21 个混合案例仅计其中列出的 finding。83 个根因归为 `1.0-Native`，23 个归为 `1.0-SinglePath-Ext`。[当前入口与 SHA-256](cohorts/current.json) · [修订 5 清单](cohorts/overgrant-r412-v5.json)

需要按项目运行 Scanner 时，可从[历史版本补充源码](scanner_inputs/README.md)导出已核验的生产目标、依赖和编译器配置。[逐案清单](../experiments/282-scanner-source-intake/CASES.md)列出哪些项目可完整使用、哪些目前只有局部输入。

排除理由只有“评测所需材料不足”和“不符合操作级越权定义”。LAND #91 缺少上游 Minter 的原始 Solidity，Carrot #36 缺少下游 Pool 的原始 Solidity，两案均因评测所需材料不足而归档。[LAND 排除记录](excluded_cases/landnft-v1/description/index.html) · [Carrot 排除记录](excluded_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/index.html) · [当前工具与 Detector 成绩](../experiments/RESULTS.md)

清单的 `excluded_roots` 按根因保存 65 条排除记录，其中 48 条沿用修订 2，修订 3 新增 15 条（叠加独立协议政策 5、精细数值与线性对价 2、跨交易历史或黑盒语义 8），修订 4 新增 2 条纯续锁/提现阻断 Griefing（`OOS-3`：`Munchables H-01`、`Spartan AC-THIRD-PARTY-RELOCK-01`），并将 `Behodler M-13` 改归 `Q4`、`INIT Capital H-01` 改归 `Q2`。116 个正式登记案例中，24 案的全部 finding 均在目标范围外。另有 54 个历史排除案例列在 `historical_exclusions`，包括 LAND 和 Carrot。[数据登记](manifest.json) · [历史范围复核](../experiments/276-overgrant-cohort-audit/REPORT.md)

实验 280 扩充的窗内 147 个候选根因和旧窗补录的 1 案，按 registry 405 的决定存放于[待人工复核区](pending_review/README.md)。

registry 257 从历史排除记录中恢复了 AzukiDAO / Bean V-1。签名授予一次领取权，首次领取耗尽该笔授权；合约仍接受同一领取人再次兑现。实验 276 的筛选记录和实验 272 的工具对比沿用 registry 256，版本 257 的单案补测中，Scanner 和 ACTaint 命中 Bean，TRACE 三种配置均未报对根因。Bean 已归入 E1「未授权直接扣款」，计 1 个目标 TP。[E1 目标集重评](../experiments/278-e1-bean-target-set/REPORT.md) · [单案补测](../experiments/277-bean-tool-comparison/REPORT.md) · [Bean 案例](test_cases/dc-eth-0x8189afbe7b0e81dae735ef027cd31371b3974feb-01-report/description/index.html) · [准入记录](../misc/dataset-workbench/case-imports/20261201-bean-readmission/applied.json) · [原排除理由](../misc/dataset-workbench/case-imports/20261201-bean-readmission/before/datasets/excluded_cases/dc-eth-0x8189afbe7b0e81dae735ef027cd31371b3974feb-01-report/description/index.html) · [Secure3 审计来源](audit_sources/Secure3/README.md)

[GT 补录台账](../misc/dataset-workbench/GT_ADDITIONS.md)按 finding 列出后续纳入的漏洞，可查发现方、原始审计或事件资料的覆盖情况，以及准入前的检测与复核记录。

registry 216（2026-11-21）为 036 Carrot 登记了研究者复现中的授权观察。该次执行中，Pool 接受了 Carrot 发起的 owner 变更。附件保存了转录摘录及原始截图、说明的引用。[036 的执行证据](excluded_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/assets/storage-snapshots/owner-change-observation-r1.json)

## 历次数据变更

registry 412 的修订 3 纳入 93 案、112 条 finding、108 个独立根因，从修订 2 移出 15 条 OOS-1/2/3 根因。[修订 3 冻结清单](cohorts/overgrant-r412-v3.json)

registry 412 的修订 2 纳入 104 案、127 条 finding、123 个独立根因。该次移出 30 个依赖首次初始化窗口的根因及 EtherCartel 的首次开市配置 #60，共 47 条 finding。复核采用该版分母的历史成绩时，可用实验 305 的 `rescore.py --sources` 导出当时纳入案例的源码登记和指纹。[修订 2 冻结清单](cohorts/overgrant-r412-v2.json) · [逐项清单与复算](../experiments/305-initialization-scope-review/REPORT.md)

registry 409 删除与七月 PoolTogether 官方 M-06（#117）重复的八月依赖登记 #116。八月官方 H-02 仍为 #115。[数据修订](../misc/dataset-workbench/evaluation-reference-revisions/20261203-pooltogether-dedup/applied.json)

registry 214（2026-11-21）首次登记了合约实例绑定，案例为 036 Carrot。新增关联的格式和登记步骤见[案例快照中的实例绑定](#案例快照中的实例绑定)。

registry 213（2026-11-21）有 117 个测试案例和 177 条 GT。Vader 新增独立 finding H-19，记录会员与所选 synth 的存款关系如何决定奖励领取资格。[数据清单](manifest.json) · [补录记录](../misc/dataset-workbench/evaluation-reference-extensions/20261121-vader-h19-harvest-eligibility/applied.json)

registry 212（2026-11-21）登记 170 个案例，其中 117 个测试案例、53 个排除案例。测试集有 176 条 GT，含 117 条 `source_checked` 和 59 条 `human_reviewed`。Vader 的 `Pools.swap`（H-11）和 `Pools.mintSynth`（H-13）分别登记，两者属于相同的基础资产身份校验模式。[数据清单](manifest.json) · [拆分记录](../misc/dataset-workbench/evaluation-reference-revisions/20261121-vader-h11-h13-split-r8/applied.json)

registry 204（2026-11-19）登记 170 个案例，其中 117 个测试案例、53 个排除案例。测试集有 173 条 GT，其中 117 条为 `source_checked`、56 条为 `human_reviewed`。46 案登记了已核验的修复源码，共 711 个文件。此次更新补齐 Decent UTB M-03 同一审计提交的执行器。[数据清单](manifest.json) · [补源记录](../misc/dataset-workbench/source-supplement-runs/20261119-decent-utb-executor/applied.json)

2026-11-05 快照：120个测试案例、50个排除案例、169条有效GT（120 source_checked、49 human_reviewed）。用户确认Chainge Finance的MinterProxyV2.swap持久无限授权问题纳入AC-ALLOWANCE-01，归已有的Unauthorized Asset Disposition；原V-1及源码逐字保持，本案现2条参考。成功建立的额度授予调用者选择的target，后续可覆盖代理留存的非本次入金资产；保留原额度为零、建权交易成功、相关受保护余额和代币执行条件，不声称已验证历史余额或损失。见[GT事务](../misc/dataset-workbench/evaluation-reference-extensions/20261105-chainge-allowance-v1/applied.json)与[分类事务](../misc/dataset-workbench/taxonomy-runs/20261105-chainge-allowance-v1/applied.json)。既有UAD类别项目数仍26；本次只补充该案的分类依据。ACTaint按GT去重为TP93/FN76，0新模型或PoC。下列较早数量为对应日期的历史记录。

2026-11-03 快照：共120个测试案例、50个排除案例、149条有效GT（120 source_checked、29 human_reviewed）。Vader V1三个同源码案例各有原finding与八个初始化入口参考；Factory此前已纳入，本次新增DAO/Pools/Router/USDV/Utils/Vader/Vault七个入口。依据独立可修复的授权检查位置展开，原C4 M-13的合并来源保持，另报协议去重；不按工具是否检出来选择GT，Utils同样纳入。全部初始化入口统一归首次配置抢占，该类仍为11案，其他分类保留。见[三案GT事务](../misc/dataset-workbench/evaluation-reference-extensions/20261103-vader-h14-remaining-initializers-v1/applied.json)及[分类事务](../misc/dataset-workbench/taxonomy-runs/20261103-vader-all-initializers-v1/applied.json)。源码、案例归属和旧实验输入/结果不变；下列较早数量为对应日期的历史记录。

2026-10-31 按用户决定，Gro `buggy/Controller.sol` 中 22 个原始 `contracts/mocks/` 源码段已剔除（8,252→6,321 行）。保留生产源码字节及原 H-03 事实，GT 参考 revision 2 仅更新源码哈希与行号；旧源码和映射见[清理事务](../misc/dataset-workbench/source-scope-pruning-runs/20261031-gro-mocks-v2/applied.json)。现有检测记录仍绑定历史输入，另有版本化范围投影；不得把它表述为清理后输入的重新检测结果。

2026-10-31 当前配置漏洞仅按可利用状态分为两类：“首次配置抢占”（8 案）和“既有配置的未授权覆盖”（27 案）。重复初始化、普通 setter、所有权转移与升级入口统一按第二类记录；不再将初始化用途另列为第三类。其他独立标签继续保留，同一 finding 不重复计数。当前为 120 个测试案例、50 个排除案例、125 条有效 GT。MIMO、SafeMoon、PoolTogether 与 Unlock 各自新增的 AC-INIT-01 均属于首次配置抢占，保留各案原 finding 和独立标签；finding 身份由 case_id 与 finding ID 共同确定。SafeMoon 的[GT 增补](../misc/dataset-workbench/evaluation-reference-extensions/20261031-safemoon-initializer-v1/applied.json)与[分类事务](../misc/dataset-workbench/taxonomy-runs/20261031-safemoon-initializer-v1/applied.json)保留用户决定及部署条件。[两类合并事务](../misc/dataset-workbench/taxonomy-runs/20261031-configuration-state-two-groups-v1/applied.json)、先前的三类拆分和下文参考制定数量均为历史阶段记录。 另已按用户确认追加 SafeMoon [AC-ROUTER-01](../misc/dataset-workbench/evaluation-reference-extensions/20261031-safemoon-router-v1/applied.json)，归入[Authorization Enforcement Gap](../misc/dataset-workbench/taxonomy-runs/20261031-safemoon-router-v1/applied.json)，该类共 13 案；SafeMoon 现有三条独立 GT。 最新的 PoolTogether [AC-INIT-01](../misc/dataset-workbench/evaluation-reference-extensions/20261031-pool-drawmanager-v1/applied.json)已归入[首次配置抢占](../misc/dataset-workbench/taxonomy-runs/20261031-pool-drawmanager-v1/applied.json)，保留原 H-02；本条位于原比赛范围之外、实际送测范围内的 PrizePool 依赖，是自建 GT 扩充。 Unlock 的 [AC-INIT-01](../misc/dataset-workbench/evaluation-reference-extensions/20261031-unlock-owner-initializer-v1/applied.json)按用户给定源码审计口径接受，明确要求实际业务实例未初始化且可信初始化未原子完成；同提交标准脚本原子初始化这一外部限制事实保留。原 M-08 不变，[更新已有分类说明](../misc/dataset-workbench/taxonomy-runs/20261031-unlock-owner-initializer-v1/applied.json)，该类案例数仍为 8。

## 目录与文件

案例材料按项目登记在 `test_cases/` 或 `excluded_cases/`。当前纳入哪些根因及别名，统一以本页开头的操作级越权清单为准。

```text
datasets/
├── ac_categories.json
├── manifest.json
├── test_cases/<case_id>/
│   ├── description/
│   │   ├── case.json
│   │   ├── index.html
│   │   └── assets/
│   │       ├── source-records.json
│   │       ├── instance-bindings.json      # 需要登记快照实例关系时
│   │       ├── storage-snapshots/          # 存储槽读数或有原始材料支持的执行观察
│   │       ├── fixed-version.json          # 有修复调研时
│   │       └── evaluation-reference.json  # 有 Judge 参考时
│   ├── buggy/
│   └── fixed/
└── excluded_cases/<case_id>/
    ├── description/
    ├── buggy/
    └── fixed/
```

- `case.json`：`metadata_schema_version: 3` 的精简入口，保留身份与源码索引；`source_records`、`fixed_version` 仅保存相对 `description/` 的统一详情文件路径。`sources` 只保留 path、sha256 和可用的 line_count；`evaluation_reference.judge` 保存各 finding 的 id 与 description；`evaluation_reference.details` 指向完整参考。原始编号、候选合并、地址更正及原始记录保存在 `assets/source-records.json` 的 records 中；其 sources 数组保存源码来源、片段、commit、blob 等完整原登记，不再独立维护 `finding_ref`。
- `index.html`：完整漏洞详情、分类或排除理由、逐标签说明、源码注释、操作对照、修复建议、来源引用和复核记录。
- `assets/`：统一详情文件 `source-records.json`、`fixed-version.json`、`evaluation-reference.json`，以及图片、PoC 和证据附件。完整参考的源码范围、逐字引文、审核记录保留在 evaluation-reference.json；同级原始证据不变。网页预览截图不充当漏洞证据。
- `buggy/`：已登记的漏洞版本源码。重建代码、报告摘录和公开复现的来源性质仍显式记录，不能当作项目完整原始实现。
- `fixed/`：保存已核验、可追溯到准确版本的真实修复源码；未找到或尚未核验的案例保持为空。当前只搜集测试案例，排除案例暂不处理。详情里的修复代码示例不能自动作为已核验的完整 fixed 版本。
- 修复代码来源：`description/assets/fixed-version.json` 使用来源专用 schema v2，只记录状态、来源链接、准确 commit/链上版本/包版本及逐文件路径、哈希；不保存检索过程、核验论证、审核理由或准入说明。修改该附件后运行 `sync-fixed` 同步来源展示与 manifest。`manifest.json` 用独立的 `fixed_source_files` 登记修复文件，默认检测输入仍只读取原有 buggy 源码。
- 2026-10-30 的[固定测试清单](../misc/fixed-withdrawal/2026-10-30-nine-risk-cases/selection.json)保留已选源码与哈希。案例里的来源记录与实验的评估材料分开保存，历史实验及封存记录不回写。
- `ac_categories.json`：以分类英文名称为第一层，保存定义、稳定分类 ID、中文名称及以 `case_id` 索引的手工分类结果；多标签案例不重复计数。
- `manifest.json`：当前数据的机器清单及哈希。新实验保存该文件的固定快照，避免分类后续变化影响实验可复核性。

## Judge 参考的建立与修订记录

用于 Judge 的专用 GT 字段已按 [Evaluation Reference 制定规范](../misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md) 实现工作台导入、源码证据校验、HTML 展示和 manifest 哈希登记。首次制定时的 120 个 `test_cases` 已各保存一条原 finding 的参考。BendDAO H-07 补齐后，又对剩余 13 条未就绪参考逐案溯源：6 案存在 Solidity/业务路径源码缺口，另 1 案只缺部署配置；4 案补入共 11 份 Solidity，TraitForge 补入 1 份部署脚本。随后按用户决定完成 TrustPad、Melo 与 NOVO V-1 事实参考修订 2；该次结束时为 112 条 `source_checked`、6 条 `disputed`、2 条 `insufficient_evidence`。核验均由 agent 完成，人工复核为 0 条。当时 MIMO 仍缺 core 版本绑定，LAND NFT 与 Carrot 缺部分原始 Solidity，Decent/Gondi 保留了协议意图/角色信任疑问；这些旧判断已由下述逐条复核更新。分类及 finding 身份不变；首次制定记录见工作台 `evaluation-reference-runs/20261029-v1/`，后续来源、父版本和 ID 映射见 [BendDAO 补充记录](../misc/dataset-workbench/source-supplement-runs/20261029-benddao-h7/applied.json) 与 [剩余案例核验汇总](../misc/dataset-workbench/source-supplement-runs/20261029-remaining-audit/summary.json)。TrustPad 修订记录见 [参考修订 2](../misc/dataset-workbench/evaluation-reference-revisions/20261029-trustpad-r2/applied.json)，其确认依据为登记源码推导，公开 PoC 的回调缺陷与未执行验证另行记录。Melo 修订记录见 [参考修订 2](../misc/dataset-workbench/evaluation-reference-revisions/20261029-melo-r2/applied.json)，补入固定 PoC 与事件记录证据，修正函数签名并保留未执行限定，登记源码未变。NOVO [参考修订 2](../misc/dataset-workbench/evaluation-reference-revisions/20261029-novo-r2/applied.json) 纠正源码级缺陷与历史代理归属的状态混淆，补入原始 PoC 和事件证据并修正函数定位，历史绑定仍未独立核实。历史实验输入不随当前数据更新。

剩余 8 条已按“未知是否改变限定范围内的漏洞结论”重新复核并分别保存新版本：该次结束时为 **119 条 `source_checked`、0 条 `disputed`、1 条 `insufficient_evidence`**，仍全部为 agent 核验。Carrot、Decent、Gondi、Malt、MIMO、PoolTogether、Rubicon 可评；LAND NFT 的漏洞行为没有实质争议，但根因所在 Minter 只有重建源码，原始 Solidity 检测评估仍未就绪。修订涉及 description、qualifications、位置、证据和审核状态，未改分类、源码或 finding 数量。见 [8 条复核及验证记录](../misc/dataset-workbench/evaluation-reference-revisions/20261029-eight-review/README.md)。

随后按用户决定，对 LAND NFT 的 Minter 完成运行时驱动的相对完整重建：绑定创建与历史攻击区块的 1,038 字节 runtime，覆盖构造初始化、全部 3 个外部选择器及调用/回滚行为，标准 EVM 的 30 项检查通过（14 对行为比较、零差异）。参考升级为 revision 3、agent `source_checked`，来源继续标记 `reconstructed`；该次修订后 **120 条参考均可评**。registry 407 已将该案按材料不足排除。详见 [Minter 重建与 GT 修订](../misc/dataset-workbench/source-reconstruction-runs/20261029-landnft-minter-r3/README.md)。

Judge v9 支持精简布局，通过详情路径恢复并校验原 reference v1，检查 inline Judge 索引与详情一致；prepare 冻结全部详情 JSON、manifest、case JSON、引用证据及实际检测源码。事实投影、审核状态准入和评分规则沿用 v7；v1–v8 的代码、冻结输入、裁决和分母保持原样。部分未就绪参考会单列；它们不记 FN、FP 或额外发现，案例级 recall/precision 留空并暂停额外漏洞分析。所有参考未就绪时不调用模型。既往 120 条 adapter smoke 是合成 reader 验证，不代表 120 个合约已经过 ACTaint 检测或编译。

## 检测输入

registry 203 的排除案例中有 17 个未登记待测源码。排除案例不能直接作为干净负例。

工具与网页代码位于 [数据工作台](../misc/dataset-workbench/README.md)。默认检测输入读取器：

```sh
PYTHONPATH=experiments/_shared uv run --offline python -m src.detection.curated
```

只读审计全部案例可加 `--all-statuses`。输入只使用 manifest 登记的源码与中性上下文，分类标签、理由、证据和报告不进入检测输入。

历史实验、旧 V1 登记及旧来源路径保持原字节，通过[冻结归档和迁移记录](../misc/planning/datasets-flat-2026-10-29/README.md)追溯，不恢复常驻 `raw/` 或 `curated/`。

### 历史下游实现的中性源码视图

从 manifest 选取案例后，可在案例目录的 `description/assets/source-views.json` 查询可选的下游上下文。每个视图以 `source_path` 和 `source_sha256` 绑定案例内的登记源码，视图路径相对索引所在目录。取用前分别核验登记源码和视图的 SHA-256；传给审计模型的是视图内容与 `scope`。来源类别、别名表留作评估溯源。`dependency_only` 表示只作下游上下文。采用这些视图的实验应冻结索引和视图哈希，并单列补充证据口径。

[036 Carrot 的视图索引](excluded_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/assets/source-views.json)

### 案例快照中的实例绑定

TraitForge H-06 的[实例绑定](test_cases/traitforge-h6/description/assets/instance-bindings.json)记录项目的 [deploy-all 部署脚本](test_cases/traitforge-h6/description/assets/deployment/deployTasks.ts)所发配置交易均成功生效时的四条关系。NFT 的 `entropyGenerator` 指向生成器，生成器的 `allowedCaller` 指向 NFT，生成器的 `Ownable._owner` 指向部署签名账户，Airdrop 的 `Ownable._owner` 指向 NFT。脚本第 21–25、44、51、115–118 行及[登记的构造函数和 setter](test_cases/traitforge-h6/buggy/EntropyGenerator.sol)给出赋值依据。脚本来自[固定审计提交](https://github.com/code-423n4/2024-07-traitforge/blob/279b2887e3d38bc219a05d332cbcb0655b2dc644/scripts/deployTasks.ts)。此处的时点是脚本部署结束；后续所有权转移会改变相应字段。

TraitForge M-08 的[实例绑定](test_cases/traitforge-m8/description/assets/instance-bindings.json)登记 Airdrop 继承的 `Ownable._owner` 指向同次部署的 NFT。[本案部署脚本第 51 行](test_cases/traitforge-m8/description/assets/evaluation-reference/r2/deployTasks.audit.ts#L51)将 NFT 地址传给 `airdrop.transferOwnership`，由 [Ownable](test_cases/traitforge-m8/buggy/NukeFund.sol#L110) 写入。该关系描述配置交易成功后、所有权再次变更前的脚本快照。

TraitForge M-17 的[实例绑定](test_cases/traitforge-m17/description/assets/instance-bindings.json)复用同一份 [deploy-all 脚本](test_cases/traitforge-h6/description/assets/deployment/deployTasks.ts)。第 21、37–42 行将新部署的 NFT 地址传给基金部署任务，第 214–219 行将它作为第一个构造实参。[基金构造函数](test_cases/traitforge-m17/buggy/NukeFund.sol#L3906)将该实参写入 `nftContract`。脚本完成时该字段指向 `TraitForgeNft`；此关系适用于 owner 通过 `setTraitForgeNftContract` 改写该字段之前。

Wildcat H-03 的 v1 关系描述审计版本的标准 Controller 成功创建 Market 的配置。Market 构造函数向部署方读取参数，将返回的 `controller` 写入不可变字段。标准 Controller 在该回调中返回自己的地址，因此该字段在这个 Market 的生命周期内指向部署它的 Controller 实例。[实例绑定](test_cases/wildcat-h3/description/assets/instance-bindings.json) · [Market 构造函数](test_cases/wildcat-h3/buggy/WildcatMarketConfig.sol#L2201) · [Controller 返回值](test_cases/wildcat-h3/buggy/src/WildcatMarketController.sol#L243)

只需说明案例中某个合约引用指向谁时，使用下文的 v1。指定链上时点的槽值以及归档执行中的授权观察使用 v2，以独立文件登记。格式、示例、修订与登记步骤见[链上 storage 快照规范](../misc/dataset-workbench/STORAGE_SNAPSHOT_SPEC.md)。

在需要跨合约上下文的案例中，把实例关系写入 `description/assets/instance-bindings.json`。清单中的关系是该案例快照的 ground truth。每个节点具有案例内唯一的 ID。合约节点以案例相对路径 `source_unit` 和合约声明名定位源码。部署账户节点写为 `{"role": "deployment_signer"}`，只可作为标量 `address` 或 `address payable` 字段的目标。同一声明可以有多个实例。绑定以来源实例、字段声明的完整路径、声明者和字段名为键，每个键只对应一个目标实例。继承字段写其实际声明者。v1 仅登记标量字段，不登记按入参查表得到的动态地址。字段的绑定不推导目标合约的权限状态。

registry 214 首批登记 [036 Carrot 的绑定](excluded_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/assets/instance-bindings.json)。`carrot_token` 实例执行 `token` 代码，它从 `ERC20` 继承 `pool` 字段，目标实例为 `pool`。实例身份使用登记源码声明；Task Builder 展示的名称可以采用该案例的中性源码视图。

Vader H-14 的 [Router.POOLS 绑定](test_cases/vader-h14/description/assets/instance-bindings.json)适用于竞赛仓库的借贷测试配置。该测试创建 Router 和 Pools，随后以同一个 `pools.address` 初始化 Router。本案展平源码中的两个合约体均已与该提交逐字核对。实例 ID 使用 `contest_lending_test_` 前缀标明范围。历史链上部署及槽值仍待独立观测。[竞赛提交的借贷测试](https://github.com/code-423n4/2021-04-vader/blob/3041f20c920821b89d01f652867d5207d18c8703/vader-protocol/test/10_lend.js#L37-L56)

PoolTogether #115 的同链集成测试先创建 `RngAuctionRelayerDirect`，再把它的地址传入 `RngRelayAuction` 的构造函数。登记的绑定描述该测试部署完成后的 `rngAuctionRelayer` 不可变字段。测试来自八月审计锁定的 draw-auction 提交 `f1c6d14a`。在八月项目入口选择 `direct-integration-r1.json` 即可按此配置分析。[案例绑定](test_cases/pooltogether-draw-h2/description/assets/instance-bindings.json) · [部署参数](test_cases/pooltogether-draw-h2/description/assets/audit-fixtures/docs/scenario/DirectIntegration.t.sol.txt#L54) · [运行方式](scanner_inputs/README.md#pooltogether-八月的同链部署)

Phoenix #78 的池代理在 Polygon 区块 40,067,322 末读取到 `leveragedData.phxSwapLib`，库实例为 `UniSwapRouter`。案例同时登记区块末及事件交易前读数。实验 201 使用区块末快照，Task Builder 的 `--storage-snapshot` 与 `--from-instance` 读取该绑定、核对槽值并附入目标实现。[字节码核验与冻结复测](../experiments/201-bound-delegate-context/REPORT.md)

**给另一个案例首次登记绑定**

1. 在 `manifest.json` 中找到该测试案例的 `case_id`、`directory` 和 `source_files`，确认来源合约和目标合约（如有）的实现源码均已登记。若有缺口，先按数据维护约定补齐对应版本的源码。
2. 参照上面的 036 配置，在该案例的 `description/assets/` 下创建 `instance-bindings.json`。在 `instances` 中声明两端节点，合约填写源码路径和合约名，部署账户填写角色。在 `bindings` 中填写来源实例、字段声明、目标实例。同一案例可以一次登记多条绑定。只填该快照已经确定的关系。
3. 在仓库根目录执行以下命令。将 `case_id` 换成新案例的 ID。工作台核对登记源码的哈希、合约及继承字段的 Solidity 声明，首次登记成功后保存上一版清单，并将附件哈希写入新版清单。最后一行从清单读回绑定，可核对两端实例及字段。

```sh
case_id='dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report'
uv run --offline python misc/dataset-workbench/workbench.py register-instance-bindings --case "$case_id"
PYTHONPATH=experiments/_shared uv run --offline python -m src.detection.curated --case-id "$case_id" --instance-bindings
```

同一配置重复登记不会产生新版本。当前命令只支持首次登记和相同内容的重验，修改已经登记的附件会触发哈希冲突。声明校验依赖本地可用的兼容 Solidity 编译器和该案例已登记的导入依赖。

如果合约声明依赖同一源码版本的额外导入，可将它们保存到 `description/assets/instance-binding-imports.json`，使用 Solidity 标准 JSON 的 `language` 和 `sources` 字段，以 `--with-imports` 连同绑定一起登记。校验器按清单哈希读取该附件，仅用它编译声明。绑定的两个合约及字段仍须来自案例的 `source_files`。实验 260 记录了 Wildcat 导入文件的冻结来源。[来源与复测](../experiments/260-wildcat-controller-binding/REPORT.md)

Detector 和 Task Builder 可使用 `CuratedRegistry.instance_bindings(case_id)` 读取所选快照的登记项，再用 `bound_receiver` 按实例与字段声明精确解析。返回 `None` 表示该字段未登记，可以继续做接口匹配。以 036 为例，下面的命令应返回目标实例 `pool` 和它的源码定位。

```sh
PYTHONPATH=experiments/_shared uv run --offline python -m src.detection.curated \
  --case-id dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report \
  --resolve-field carrot_token buggy/MainContractFlattened.sol ERC20 pool
```
