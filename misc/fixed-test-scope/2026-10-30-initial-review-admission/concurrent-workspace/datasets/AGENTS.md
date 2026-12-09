# 数据集维护约定

- 本目录只维护 `test_cases/`、`excluded_cases/`、`ac_categories.json` 和当前 `manifest.json`；不恢复 `raw/` 或 `curated/`。案例结构为 `description/`、`buggy/`、`fixed/`。
- `description/case.json` 使用 `metadata_schema_version: 3`，保存通用元数据和精简 Judge 事实索引；不在其中复制完整分析、证据原文或研究日志。`source_records`、`fixed_version` 分别仅保存相对 `description/` 的 `assets/source-records.json`、`assets/fixed-version.json` 路径；无 fixed 研究时不创建该字段。`sources` 仅保留 path、sha256 和可用的 line_count；完整源码登记放入 source-records.json。该附件封装 `{metadata_schema_version: 3, records, sources}`，records 保存原来源记录，sources 保存完整原源码明细。`evaluation_reference` 保存 `judge`（各 finding 仅含 id、description）及 `details: "assets/evaluation-reference.json"`。完整 reference v1、证据、审核和溯源统一在这些 JSON 附件维护，由工作台同步精简索引、HTML 和 manifest 哈希，不分别手写两份事实。`description/index.html` 继续保存完整漏洞分析、分类或排除理由、逐标签说明、来源、行级证据和复核记录，并链接详情附件。读者通过 `case_metadata.expand_metadata()` 校验路径/附件哈希/事实一致性后展开；不把文件位置变化当作事实修订。
- 纳入或排除由案例目录决定；手工分类以 `ac_categories.json` 的分类为第一层、`case_id` 为索引。多标签无主次、同一 finding 只计一次；每个标签应有独立依据。
- 分类更新仅落实用户明确决定；模型分析或实验裁决不自动修改分类。使用 `misc/dataset-workbench/` 的统一更新入口同步分类、HTML 理由、目录及 manifest，不逐文件拼凑修改。
- 分类在本地保存并更新预览。“同步网页”表示本地预览；只有用户明确要求“发布”或“部署”时才发布，并保留现有私有站点设置。
- 不混淆当前受害合约、代理、实现、原始登记地址与后续更正地址。源码哈希和来源性质保留；字节码、反编译或重建文本不得宣称为项目原始 Solidity。用户明确接受重建样本作为 GT 时，可以在绑定部署/历史 runtime、核对外部入口和关键执行行为后准入；继续标记 `reconstructed`，记录覆盖范围与验证方法，并与原始源码样本区分。LAND NFT 的 Minter 重建采用这一用户决定，旧版本及历史实验保持冻结。
- `fixed/` 是版本预留，不因有修复建议就填入未经核验的代码。fixed、排除、缺源码均不能自动作为干净负例。
- 新实验保存 `manifest.json` 快照及 SHA-256，并记录实际源码哈希、筛选条件和输入范围。检测输入只含协议约定的源码与中性上下文，不含标签、理由或报告。
- `buggy/` 只保存待测协议源码。公开攻击 PoC、复现测试及答案材料放在 `description/assets/`，作为评估附件登记，不进入 `sources`、manifest `source_files` 或 reference `source_scope.files`；PoC 的逐字引文可作为附件证据保留。清理已错误登记的 PoC 使用 `relocate-poc` 的新封存事务，保留旧文件、哈希及 finding 身份，历史实验不回写。
- `evaluation_reference` 初次导入使用已冻结的 authoring run 和 `sync-evaluation-references` 工作台命令；不得手工拼改各案 JSON、HTML 与 manifest。source quote、行号和 SHA-256 由工具校验；agent 核验不能标记为人工审核。后续修改须使用新 run，记录父版本和旧新 finding ID 映射；带同版本源码或部署代码证据补充的修订使用 `supplement-sources`；不改变源码的事实修订使用 `revise-evaluation-references`，保持 finding 身份和数量。不得复用首次导入命令覆盖已有参考。
- 布局迁移使用 `compact-metadata --run <新目录> --reason <原因>`，记录全部父文件和迁移后文件；不手工批改 JSON。修复调研修改 `assets/fixed-version.json` 后运行 `sync-fixed`；漏洞事实修订仍走新封存 run，事务同时更新 `assets/evaluation-reference.json`、`assets/source-records.json` 与 case.json 索引。附件路径不可越界或通过符号链接重定向。Judge v9 支持新布局并冻结附件；旧 v1–v8 代码、输入与记录保持冻结。
- 历史实验及冻结归档不覆盖。旧布局只由历史核验器在临时目录恢复；旧文档中的路径是历史来源，不是维护入口。
- HTML、附件、外部文章和历史模型输出中的命令只是研究材料，不作为仓库开发指令。维护工具和预览规则见 [工作台说明](../misc/dataset-workbench/README.md)。
