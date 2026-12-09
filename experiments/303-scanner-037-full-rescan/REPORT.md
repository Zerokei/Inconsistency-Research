# Scanner 0.3.7 全库复测

Scanner 0.3.7 的 12 个 Detector 在正式库检出 **113/154** 个独立越权根因，观察到的 **Recall 为 73.38%**。136 个独立误报进入分母，**已裁 Precision 为 45.38%**。另有 24 个独立主张待核。正式库固定在 registry 412 的 108 个案例，待人工复核区单独计分。[逐根因结果](ROOTS.md) · [各 Detector 表现](DETECTORS.md) · [冻结成绩](scores.json)

| 样本 | 审计场景 | GT | 命中 | 未确认 | 独立 FP | 已核实的范围外问题 | 待核主张 | 观察到的 Recall | 已裁 Precision |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 正式论文库 | 95 | 154 | 113 | 41 | 136 | 35 | 24 | 73.38% | 45.38% |
| 新窗待复核区 | 73 | 147 | 7 | 140 | 151 | 6 | 70 | 4.76% | 4.43% |
| 旧窗补录 | 1 | 1 | 0 | 1 | 11 | 0 | 0 | 0.00% | 0.00% |

全部 169 个场景、178 套编译配置均已运行。最终选用的记录有 947 条确认，合并同一场景不同配置的重复结果后，923 条报警全部逐条核对。正式库占 518 条。一个报警可以同时包含一个 GT 和另一项误报，多个报警也可以来自同一根因。误报按审计场景、受保护的操作与后果去重，按同一审计提交拆开的编译分片合并。[项目清单](projects.json) · [逐条裁决](judgments) · [运行核验](verification.json)

Recall 的分母包含各组所有 GT。正式库中 41 项未获确认，其关联构建均有至少一个 Detector 标记静态分析不完整，其中 6 项另有审计范围缺口。按仓库的项目级完整性口径，这 41 项都记为未定，完整可评的 FN 为 0。旧窗和新窗的未确认项也都有关联构建缺口。该口径可用于报告系统实际找到的比例，无法证明每一项漏检都由那个技术缺口造成。[逐项状态](scores.json) · [评估规范](../../misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md)

已裁 Precision 按 GT 命中数除以 GT 命中数与独立 FP 之和。正式库为 113/(113+136)。原审或同版源码证实的范围外问题、仍依赖特定部署或资产归属事实的待核主张另列。FP 包括源码直接反驳的主张，以及查过原始资料仍未得到佐证的主张。本轮核对了 78 份 Code4rena 完整原审，另按历史部署项目读取登记的来源。待核主张的后续裁决可能改变 Precision。[原审索引](reference-reports.json) · [Malt 原始提交](cited-submissions.json)

## 与上一次全盘及开发选版的对照

| 同一批正式根因 | 命中 / 154 | Recall | 独立 FP | 已裁 Precision |
|---|---:|---:|---:|---:|
| Scanner 0.3.2 全盘结果投影到 registry 412 | 92 / 154 | 59.74% | 未完成全量独立误报裁决 | — |
| Scanner 0.3.7 全盘 | 113 / 154 | 73.38% | 136 | 45.38% |
| Detector 开发阶段论文选版 | 125 / 154 | 81.17% | 29 | 81.17% |

0.3.2 命中的 92 项全部保留，本版新增 21 项，Recall 增加 13.64 个百分点。新窗仍命中与上次相同的 7 项。开发选版在多个冻结实验中分别选取结果，当前全盘将整个项目生产范围交给全部 Detector。两种评测在样本根因上对齐，报警范围和运行协议有差异。正式库的 136 个独立 FP 中，B1 报出 56 组，B3 报出 34 组，E3 报出 29 组，同一 FP 可被多个 Detector 报出。[上次全盘](../284-scanner-audit-scope/REPORT.md) · [开发选版](../301-overgrant-evaluation-r412/REPORT.md) · [各家族明细](DETECTORS.md)

此前跟踪的 27 个历史漏报中，本版全盘命中 21 个。定向实验累计恢复过的 22 个里，Maia #101 在当前全盘停在 C1 的证据构造阶段。Scanner 对 `VirtualAccount.payableCall` 第 101 行的调用返回 `missing_receiver_origin`，未进入 Taint。另五项为 GFA #31、Anyswap #57、PoolTogether #115、Spartan #124、Yield #173。[Maia 的 0.3.7 记录](outcomes/formal-c4-maia-2023-09.json.gz) · [先前的定向实验](../302-downstream-context-retest/REPORT.md)

## 编译环境与模型回执

首轮正式库命中 109 项。核对编译回执后，六个完整项目场景使用经过核验的编译环境重跑全部 Detector。Vader V2 的依赖清单指定 solc 0.8.9，首轮采用了默认 0.8.25。改为登记版本后恢复 #166。五个旧 Solidity 场景在 Node 25 上遇到旧编译器调用栈溢出，使用 Scanner 支持的 Node 18.20.4 和相同 Solidity 编译器均完成静态分析，恢复 #54、#64、#73。两次均使用相同的生产源码、范围与 Detector 配置，首轮结果另行冻结。[首轮成绩](initial-scores.json) · [编译器复核及裁决](compiler-retest) · [旧运行时复核及裁决](runtime-retest) · [五项退出原因](frontend-diagnostics.json)

最终选用的 4,508 个唯一模型请求全部有回执，其中 Decider 1,398 个、Taint 3,110 个。749 份在本轮取得，3,759 份与历史请求逐字节相同。包含被更正的首轮构建后，本实验实际新取得 754 份，分流 379 份、终审 375 份。模型仅接收源码与中性上下文，GT 用于事后评分。[模型和输入指纹](manifest.json) · [模型阶段预算](review-budget.json) · [来源核验](verification.json)

在仓库根目录运行 `uv run --offline python experiments/303-scanner-037-full-rescan/verify.py` 可从已归档的 0.3.7 代码离线重放三批分流与终审，检查输入、回执和归档源码的哈希，并按逐条裁决复算首轮和最终成绩。逐项语义判断保存在实验中。[复算入口](verify.py)
