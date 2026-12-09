# 漏洞案例数据集

这里只维护一套案例。`test_cases/` 保存实验案例，`excluded_cases/` 保存排除案例；目录成员关系表示纳入或排除，不另设状态文件。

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
- 修复来源与核验：`description/assets/fixed-version.json` 记录来源、准确 commit 或链上版本、文件哈希、核验依据及限制，详情 HTML 展示相应说明；修改该附件后运行 `sync-fixed` 同步。`manifest.json` 用独立的 `fixed_source_files` 登记修复文件，默认检测输入仍只读取原有 buggy 源码。修复本 finding 不代表合约整体安全。
- fixed 测试准入：按用户认可的源码级标准，原漏洞修复已确认、初审在登记源码及相关授权路径内未发现额外权限问题，即可纳入 fixed TN；不统一要求完整编译闭包、全协议无漏洞证明或链上部署复原。在 `assets/fixed-version.json` 的 `test_admission` 登记用户决定，并保留 `authorization_review` 的适用前提与范围。当前[46案固定测试清单](../misc/fixed-withdrawal/2026-10-30-nine-risk-cases/selection.json)锁定源码与哈希；已有权限风险记录的 fixed 版本已撤下，当前只保留这46案。默认 buggy 输入规则保持不变。
- `ac_categories.json`：以分类英文名称为第一层，保存定义、稳定分类 ID、中文名称及以 `case_id` 索引的手工分类结果；多标签案例不重复计数。
- `manifest.json`：当前数据的机器清单及哈希。新实验保存该文件的固定快照，避免分类后续变化影响实验可复核性。

用于 Judge 的专用 GT 字段已按 [Evaluation Reference 制定规范](../misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md) 实现工作台导入、源码证据校验、HTML 展示和 manifest 哈希登记。全部 120 个 `test_cases` 已各保存一条原 finding 的参考。BendDAO H-07 补齐后，又对剩余 13 条未就绪参考逐案溯源：6 案存在 Solidity/业务路径源码缺口，另 1 案只缺部署配置；4 案补入共 11 份 Solidity，TraitForge 补入 1 份部署脚本。随后按用户决定完成 TrustPad、Melo 与 NOVO V-1 事实参考修订 2；该次结束时为 112 条 `source_checked`、6 条 `disputed`、2 条 `insufficient_evidence`。核验均由 agent 完成，人工复核为 0 条。当时 MIMO 仍缺 core 版本绑定，LAND NFT 与 Carrot 缺部分原始 Solidity，Decent/Gondi 保留了协议意图/角色信任疑问；这些旧判断已由下述逐条复核更新。分类及 finding 身份不变；首次制定记录见工作台 `evaluation-reference-runs/20261029-v1/`，后续来源、父版本和 ID 映射见 [BendDAO 补充记录](../misc/dataset-workbench/source-supplement-runs/20261029-benddao-h7/applied.json) 与 [剩余案例核验汇总](../misc/dataset-workbench/source-supplement-runs/20261029-remaining-audit/summary.json)。TrustPad 修订记录见 [参考修订 2](../misc/dataset-workbench/evaluation-reference-revisions/20261029-trustpad-r2/applied.json)，其确认依据为登记源码推导，公开 PoC 的回调缺陷与未执行验证另行记录。Melo 修订记录见 [参考修订 2](../misc/dataset-workbench/evaluation-reference-revisions/20261029-melo-r2/applied.json)，补入固定 PoC 与事件记录证据，修正函数签名并保留未执行限定，登记源码未变。NOVO [参考修订 2](../misc/dataset-workbench/evaluation-reference-revisions/20261029-novo-r2/applied.json) 纠正源码级缺陷与历史代理归属的状态混淆，补入原始 PoC 和事件证据并修正函数定位，历史绑定仍未独立核实。历史实验输入不随当前数据更新。

剩余 8 条已按“未知是否改变限定范围内的漏洞结论”重新复核并分别保存新版本：该次结束时为 **119 条 `source_checked`、0 条 `disputed`、1 条 `insufficient_evidence`**，仍全部为 agent 核验。Carrot、Decent、Gondi、Malt、MIMO、PoolTogether、Rubicon 可评；LAND NFT 的漏洞行为没有实质争议，但根因所在 Minter 只有重建源码，原始 Solidity 检测评估仍未就绪。修订涉及 description、qualifications、位置、证据和审核状态，未改分类、源码或 finding 数量。见 [8 条复核及验证记录](../misc/dataset-workbench/evaluation-reference-revisions/20261029-eight-review/README.md)。

随后按用户决定，对 LAND NFT 的 Minter 完成运行时驱动的相对完整重建：绑定创建与历史攻击区块的 1,038 字节 runtime，覆盖构造初始化、全部 3 个外部选择器及调用/回滚行为，标准 EVM 的 30 项检查通过（14 对行为比较、零差异）。参考升级为 revision 3、agent `source_checked`，来源继续标记 `reconstructed`；当前 **120 条参考均可评**。该重建样本的纳入依据及范围须在新实验中披露，不能表述为原始项目源码。详见 [Minter 重建与 GT 修订](../misc/dataset-workbench/source-reconstruction-runs/20261029-landnft-minter-r3/README.md)。

Judge v9 支持精简布局，通过详情路径恢复并校验原 reference v1，检查 inline Judge 索引与详情一致；prepare 冻结全部详情 JSON、manifest、case JSON、引用证据及实际检测源码。事实投影、审核状态准入和评分规则沿用 v7；v1–v8 的代码、冻结输入、裁决和分母保持原样。部分未就绪参考会单列；它们不记 FN、FP 或额外发现，案例级 recall/precision 留空并暂停额外漏洞分析。所有参考未就绪时不调用模型。既往 120 条 adapter smoke 是合成 reader 验证，不代表 120 个合约已经过 ACTaint 检测或编译。

当前共 170 个案例：120 个测试案例、50 个排除案例。排除案例中 17 个缺少漏洞实现的原始 Solidity；排除不等于源码安全，也不能直接用作干净负例。

工具与网页代码位于 [数据工作台](../misc/dataset-workbench/README.md)。默认检测输入读取器：

```sh
PYTHONPATH=experiments/_shared uv run --offline python -m src.detection.curated
```

只读审计全部案例可加 `--all-statuses`。输入只使用 manifest 登记的源码与中性上下文，分类标签、理由、证据和报告不进入检测输入。

历史实验、旧 V1 登记及旧来源路径保持原字节，通过[冻结归档和迁移记录](../misc/planning/datasets-flat-2026-10-29/README.md)追溯，不恢复常驻 `raw/` 或 `curated/`。
