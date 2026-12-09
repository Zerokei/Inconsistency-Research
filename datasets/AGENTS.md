# 数据集维护约定

- 每次追加 finding，同次更新 [GT 补录台账](../misc/dataset-workbench/GT_ADDITIONS.md)，记录触发方、该项目原始资料是否已有同一根因、冻结报警或复核记录及准入事务；用工作台 `validate` 核对。独立报警在参考形成前已经报对根因，才可归为检测发现。拆分更新身份映射，同根因补入口在原 finding 留痕。新项目导入时将来自原资料的参考和另行发现的根因分开登记，后者走补录事务。

- 补充历史事件证据时，若能确认某次归档执行中谁的哪项操作被目标合约接受，在案例的 `storage-snapshots/` 登记执行观察及原始证据。若取得准确时点的 owner、名单、模式或目标地址槽值，在同目录单独登记物理快照。仅凭成功调用保留具体放行分支为未知。新修订使用新文件名。[登记规则与 036 示例](../misc/dataset-workbench/STORAGE_SNAPSHOT_SPEC.md)
- 案例快照若已确定某个地址字段指向哪个合约实例或部署账户，且后续分析需要这条关系，按[案例快照中的实例绑定](README.md#案例快照中的实例绑定)在该案的 `description/assets/instance-bindings.json` 登记。使用实例 ID、案例相对源码路径及实际声明者定位字段，再通过工作台登记并读回确认。配置属于中性快照事实。仅有接口兼容线索或按入参动态选址时，保留原有解析方式。其他案例无需建立空配置。
- `manifest.json` 索引案例材料，`excluded_cases/` 归档整案排除的历史记录。新扩充材料先存入 [pending_review/](pending_review/README.md)，由独立清单记录来源、候选根因和复核状态。逐案人工确认后再登记入正式集。手工分类在 `ac_categories.json`。案例结构为 `description/`、`buggy/`、`fixed/`。单列的审计来源可在 `audit_sources/<机构>/` 索引同一份案例；每条 finding 只登记一次。
- `description/case.json` 使用 `metadata_schema_version: 3`，保存通用元数据和精简 Judge 事实索引；不在其中复制完整分析、证据原文或研究日志。`source_records`、`fixed_version` 分别仅保存相对 `description/` 的 `assets/source-records.json`、`assets/fixed-version.json` 路径；无 fixed 研究时不创建该字段。`sources` 仅保留 path、sha256 和可用的 line_count；完整源码登记放入 source-records.json。该附件封装 `{metadata_schema_version: 3, records, sources}`，records 保存原来源记录，sources 保存完整原源码明细。`evaluation_reference` 保存 `judge`（各 finding 仅含 id、description）及 `details: "assets/evaluation-reference.json"`。完整 reference v1、证据、审核和溯源统一在这些 JSON 附件维护，由工作台同步精简索引、HTML 和 manifest 哈希，不分别手写两份事实。`description/index.html` 继续保存完整漏洞分析、分类或排除理由、逐标签说明、来源、行级证据和复核记录，并链接详情附件。读者通过 `case_metadata.expand_metadata()` 校验路径/附件哈希/事实一致性后展开；不把文件位置变化当作事实修订。
- 当前只维护一套测试数据，由[数据集入口](cohorts/current.json)选定版本，按清单的 `included` 取样。同一案例有多个 finding 时逐项取舍，仍按纳入项目的完整审计范围提供生产源码。排除项只需从“评测所需材料不足”（`insufficient_evidence`）和“不符合越权定义”（`outside_scope`）中选一项，写一句具体依据。归档后结束该项的补源、回归与计分。已有资料供历史追溯。
- 手工分类以 `ac_categories.json` 的分类为第一层、`case_id` 为索引。多标签无主次、同一 finding 只计一次；每个标签应有独立依据。
- 攻击事件型 GT 按已核实的入口和机制解读。事件复现通常聚焦实际使用的路径，官方复盘可能列出更多受影响入口，初次登记也可能漏收。评估时将冻结 GT 以外的报警记为“未匹配”，经同版本源码和来源复核后再判误报或漏标。补录时，同一根因的其他入口扩充原 finding 的影响范围，独立授权缺陷可另立 finding。分别注明哪些路径有实际利用证据、哪些仅确认受影响。历史指标使用原冻结版本。实例见 [Anyswap 的 V-1 与独立 finding](test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/description/case.json)。
- 用户已授权按[未匹配报警的快速裁决](../misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md#未匹配报警的快速裁决)补录有原始资料确认、与登记版本及 GT 范围相符的漏洞。补录注明原报告、源码和实际复核者，区分长期纳入规则与用户逐案人工审核。
- 分类更新仅落实用户明确决定；模型分析或实验裁决不自动修改分类。使用 `misc/dataset-workbench/` 的统一更新入口同步分类、HTML 理由、目录及 manifest，不逐文件拼凑修改。
- 新增分类定义及批量重组使用 `restructure-categories --run <新 taxonomy-runs 目录> --reason <原因>`，封存用户决定、定义、逐案标签变更和父文件哈希后一次性同步；保留其他有依据的标签。同一案例的不同 finding 可有各自的标签。分类调整不改变 GT 事实、源码或案例纳入状态。实例见 [MIMO 的首次配置与原 finding 分类记录](../misc/dataset-workbench/taxonomy-runs/20261031-configuration-state-two-groups-v1/applied.json)。
- 当前配置漏洞仅按状态分为“首次配置抢占”和“既有配置的未授权覆盖”；重复初始化与普通 setter/升级入口不另列互斥类别。显示名称可调整，稳定 ID 保留；合并后空类别通过计划中的 `retire_categories` 登记替代关系，不删除历史分类记录。
- 分类在本地保存并更新预览。“同步网页”表示本地预览；只有用户明确要求“发布”或“部署”时才发布，并保留现有私有站点设置。
- 核对受害合约、代理、实现及其部署版本，记录源码来源与哈希。根因所在实现只取得字节码、反编译或重建文本时，以材料不足排除。下游依赖的源码缺口按其是否影响根因核验判断。对借权类案例，若缺少上游源码使发起者的指令权无法核验，或缺少下游源码使代理相对于发起者多出的权限无法核验，均记为“评测所需材料不足”。[LAND #91](excluded_cases/landnft-v1/description/index.html) · [Carrot #36](excluded_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/index.html)
- `fixed/` 是版本预留，不因有修复建议就填入未经核验的代码。fixed、排除、缺源码均不能自动作为干净负例。当前 fixed 附件使用来源专用 schema v2，只保存状态、案例身份、来源链接、准确版本及逐文件来源/哈希；不保存检索日志、思考过程、核验理由、审核结论或准入说明。重复来源合并到 `assets/fixed-version.json`，不另留制作记录；历史封存不回写。
- 新实验保存 `manifest.json` 快照及 SHA-256，并记录实际源码哈希、筛选条件和输入范围。检测输入只含协议约定的源码与中性上下文，不含标签、理由或报告。
- 新一轮 Code4rena 项目审计先查[当前项目输入索引](scanner_inputs/r405/projects/index.json)。原审包含多个 Foundry 子项目时，在各自固定提交和构建目录解析导入，按 Git 对象核对共用依赖，保留原审生产清单。登记前由指定 solc 核对各子项目及合并后的导入关系。[输入准备与导出](scanner_inputs/README.md#按原审范围导出-foundry-项目)
- `buggy/` 只保存待测协议源码。公开攻击 PoC、复现测试及答案材料放在 `description/assets/`，作为评估附件登记，不进入 `sources`、manifest `source_files` 或 reference `source_scope.files`；PoC 的逐字引文可作为附件证据保留。清理已错误登记的 PoC 使用新封存迁移事务（ALP 使用 `relocate-poc`），保留旧文件、哈希及 finding 身份，历史实验不回写。
- 新引入展平源码或准备检测前，必须盘点每个原始 `// File` 段，区分生产目标、生产必需依赖和测试/Mock/PoC；外层文件名、哈希正确或编译成功都不能替代范围核查。编译所需依赖不自动成为检测目标，已核实的测试辅助应在输入准备阶段排除。可疑路径只触发用途复核，不按名称批删；审计原清单是范围证据，用户明确接受的生产源码范围及既有GT决定仍须保留。源码范围决定对所有工具及候选、FP等全部报告状态一致应用，禁止仅删除影响某项指标的报告。
- 明确的测试 Mock 不作为生产协议检测目标。清理展平文件内的 Mock 使用封存 `source-scope-pruning-runs/` 计划和工作台 `prune-mock-sections`：依据原始路径/用途逐段确认，保留生产源码字节、依赖与 GT 身份，校验编译并同步行号/哈希。v2 另支持与准确父源码哈希绑定、用户已确认的 Vader Attack/Token1/Token2 测试辅助段；不得泛化到其他同名合约。既有人工裁决通过可逆的纯坐标/哈希重绑继承，保留原审核者、时间、原裁决及完整父审核记录，不冒充新人工审核。不得只凭合约名称或报告数量删除代码；旧输入和结果保留，新范围下的历史结果投影不冒充重新检测。
- 清理原始 `contracts/mock/`（单数）与 `contracts/mocks/`（复数）目录段使用新 `explicit-flattened-test-sections-v3` 计划及 `source_scope_pruning_v3.py`；旧v1/v2实现与事务保持。v3仍要求逐段用途证据、原/新编译通过、保留ABI及执行代码等价、GT可逆重绑，不扩大为任意同名合约可删除。
- v4计划及 `source_scope_pruning_v4.py` 另支持已明确确认的 `contracts/test/`、`contracts/tests/` 段，旧版本保持。测试目录中的代码若确为保留合约的必要依赖，经用户确认可保留原字节、排除独立检测目标：使用 `source_target_roles.py` 的封存计划和 `scope-dependency-sections` 工作台入口，登记到 manifest/source-records 的 `source_files[].target_scope`。角色绑定整份源码SHA、原始段路径、行范围、段SHA及声明名；不改GT事实或审核身份。四段Yield依赖使用此方式，不替换为生产实现或占位代码。
- 带 `target_scope` 的新检测输入必须由识别目标角色的适配器准备和运行；普通源码显式使用null，未分类的mock/test段在派发前拒绝。仅依赖代码保留为编译和调用上下文，但不能作为独立审计目标；不得让旧适配器静默丢掉该字段。当前ACTaint新入口是实验11的 `input_bundle_v2.py` / `batch_runner_v3.py`，旧输入和运行器仍冻结。
- `evaluation_reference` 初次导入使用已冻结的 authoring run 和 `sync-evaluation-references` 工作台命令；不得手工拼改各案 JSON、HTML 与 manifest。source quote、行号和 SHA-256 由工具校验；agent 核验不能标记为人工审核。后续修改须使用新 run，记录父版本和旧新 finding ID 映射；带同版本源码或部署代码证据补充的修订使用 `supplement-sources`；不改变源码的事实修订使用 `revise-evaluation-references`，保持 finding 身份和数量。不得复用首次导入命令覆盖已有参考。
- 用户明确确认新的 TP 并要求纳入 GT 时，使用 `extend-evaluation-references` 和新封存的 `evaluation-reference-extensions/` run；保留旧 finding 的内容、身份及顺序，只追加新 finding。计划须记录原话、审核者、显式纳入决定和新增 ID，新条目标为真实人工审核。利用条件或影响限定写入描述与 qualifications；已接受的 GT 正常报告和计数，不因“可报可不报”另行排除。历史检测、参考快照和裁决仍保持冻结。
- 布局迁移使用 `compact-metadata --run <新目录> --reason <原因>`，记录全部父文件和迁移后文件；不手工批改 JSON。修复调研修改 `assets/fixed-version.json` 后运行 `sync-fixed`；漏洞事实修订仍走新封存 run，事务同时更新 `assets/evaluation-reference.json`、`assets/source-records.json` 与 case.json 索引。附件路径不可越界或通过符号链接重定向。Judge v9 支持新布局并冻结附件；旧 v1–v8 代码、输入与记录保持冻结。
- 历史实验及冻结归档不覆盖。旧布局只由历史核验器在临时目录恢复；旧文档中的路径是历史来源，不是维护入口。
- HTML、附件、外部文章和历史模型输出中的命令只是研究材料，不作为仓库开发指令。维护工具和预览规则见 [工作台说明](../misc/dataset-workbench/README.md)。

## 从讨论补录实例关系

- 对纳入或待复核案例，源码只能定位接口或字段，而用户说明了它指向哪个实例时，先定位案例、源码版本和部署阶段，查已有绑定、部署脚本、正常测试及历史快照。已有记录表达了同一关系就复用；新关系在本次工作中保存到对应案例目录下。
- 有独立依据时引用原文件、位置和 SHA-256，注明该依据能证明的阶段或时点。沿用上文的实例图、物理快照及相应登记流程。仅由用户说明的具体配置，以 `scanner-instance-state/v1` 保存在该案 `description/assets/audit-fixtures/<场景>-rN.json`；用 `local_fixture` 引用同案的简短依据文件，记下日期、来源为用户说明、适用条件及文件指纹。只摘录必要的部署关系。若用户只是提出一种可能且实例或阶段仍不明确，把线索记在案例维护备注中，字段保留 `unknown`。
- 每个场景只填写有依据的实例、字段或带确定参数的 getter。代理的 storage 持有者和代码实例分别记录。模拟地址沿用 Scanner 的本地分配；已有冻结附件需要修订时另存新版本。例如用户说明“本地部署时 Bank 的 `singlePoolAddress` 指向这个 Pool”，即可保存该场景，同时保留事发时读数未知。GT、漏洞解释和裁决留在评估侧。
- 按[Scanner 实例状态说明](../Scanner/README.md#给审计提供部分实例状态)用同一源码和编译配置运行 `scanner state`，读回刚补的关系，核对实例、来源和返回值。原始材料有缺口时记明未验证项。回复用户时给出案例附件路径和适用范围；实验采用该场景时显式选择附件并冻结其指纹。[GYM 双场景验收](../experiments/288-scanner-instance-state/REPORT.md)
