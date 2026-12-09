# 数据集扩充计划与候选

registry 405 已将本轮新增材料归入[待人工复核区](../../datasets/pending_review/README.md)。窗内 147 个候选根因与旧窗单列的一项均保留原审资料，逐案人工确认后再纳入正式评测。

## 2024-10 至 2026-10 的公开漏洞

实验 280 已在 registry 403 冻结窗内结果。1,241 条来源已裁决，379 条证据不足，710 条在范围外，窗内候选清零。确认 148 个窗内独立根因，其中 147 个新增、1 个已在原库。新增根因与 registry 257 的 157 个基线根因合并后共 304 个。59 个新增根因直接映射到至少一个冻结家族，88 个尚无直接映射，工具评测待运行。[实验报告](../../experiments/280-public-overgrant-expansion/REPORT.md) · [发布清单](../../experiments/280-public-overgrant-expansion/release.json) · [合并评测集](../../experiments/280-public-overgrant-expansion/expansion-cohort.json) · [原有工具成绩](../../experiments/279-paper-overgrant-evaluation/REPORT.md)

日期窗口取 UTC 的 `[2024-10-01, 2026-11-01)`。Code4rena 用最终报告公布日，枚举最终裁决为 High 或 Medium 的 finding，按原编号及等级记账。DeFiHackLabs 用事件发生日，另记收录时间、来源快照和事件标识。多个来源提到同一事件时均保留引用。逐月清单保存按来源的条目数与枚举状态。[逐月清点](../../experiments/280-public-overgrant-expansion/catalog/months.json) · [Code4rena 报告目录](https://code4rena.com/reports) · [DeFiHackLabs 事件索引](https://github.com/SunWeb3Sec/DeFiHackLabs)

| 工作 | 可复核的交付物 |
|---|---|
| 冻结来源和判据 | 25 个月 × 2 个来源的目录状态、稳定来源 ID、来源快照、基准 registry 和 Detector 定义版本。目录总数在逐项语义筛选前确定。 |
| 小批校准 | 两个来源各抽一个小批次，以同一套问题判定。记录哪项业务操作、谁本有决定权、实现允许谁超出哪一项授权，以及对应源码证据。主代理复核边界项，并回看一部分初筛排除项。 |
| 全量归类 | 每个来源条目都有独立记录。先裁决论文范围，再标注适用的 Detector，可多选或留空。另列“材料不足”和“不符合越权范围”。同一定义在全批使用，发现口径变动时标出需回查的已有记录。 |
| 核实与入库 | 对照事发实现或审计提交，保存生产源码、文件哈希、定位、原始披露和授权缺口。用稳定 finding ID、版本、受影响操作和根因核对已有主集、排除集及两来源间的别名。按[数据维护约定](../../datasets/AGENTS.md)登记案例或追加 finding，并记录独立根因归并、GT 补录及准入来源。 |
| 冻结批次 | 分别公布来源条目数、独立根因数、新增与已收录数、按理由排除数、缺证清单、12 类的归属数及家族未覆盖数。每个来源条目能追溯到处理结论，每个纳入 finding 能回到源码，逐项清单与汇总相符，通过工作台校验。 |

**并行与接续。** 目录清点和入库由主线程负责。大规模逐案复核按来源、月份及固定条目分片，采用仓库约定的 GPT-6.2-Sol 子代理，各批只写各自的复核文件。主线程按稳定键整合、处理分歧并串行提交准入事务。每批记录已判条目 ID、待判 ID、缺失材料、下一批和当前 registry，重复领取同一条目时复用既有记录。两来源重复以及与原库重合均保留映射。

**评测边界。** 在语义裁决和家族映射冻结前，评审使用原始披露和对应源码，隐藏 Scanner 与对照工具的输出。论文范围内且源码已核实的根因全部进入扩充清单；可由现有家族解释的根因另形成家族目标子集。若用某案调整 Detector，该案标记为开发已见。实际运行工具后再计 TP 和 FN。两来源经筛选的已知正例本身不能给出全量报警的 Precision。

## 旧时间窗补录

扩充期间完成旧时间窗的单独复核与登记。窗内统计与合并评测集采用 registry 403，旧窗补录采用 registry 404。

| 案例 | 终审公布日 | 登记与评测状态 |
|---|---|---|
| Union Finance M-03 | 2021-12-08 | registry 404 已单独登记 1 个独立根因，映射 A3，尚未运行 Detector。[原审报告](https://code4rena.com/reports/2021-10-union) · [旧窗复核](../../experiments/280-public-overgrant-expansion/reviews/union-old-window-review.json) · [登记回执](../dataset-workbench/case-imports/exp280-union-finance-2021-10-m03/applied.json) |
