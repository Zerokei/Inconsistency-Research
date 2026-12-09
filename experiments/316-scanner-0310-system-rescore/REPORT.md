# Scanner 0.3.10 全系统冻结复算

Registry 412 修订 2 的 123 个 GT 覆盖 91 个审计场景和 100 份编译配置。Scanner 0.3.10 的 11 个 Detector 合并去重后，**77 个 GT 命中，46 个尚未确认，92 组独立误报，19 组主张待核**。已裁 Precision 为 **45.56%（77/169）**，按全部 GT 计算的 Recall 为 **62.60%（77/123）**。[逐项报警身份与去重结果](project-results.json) · [网站成绩源](results.json)

| 完整项目复算 | GT 命中 | 全系统独立 FP | B3 独立 FP | 待核 |
|---|---:|---:|---:|---:|
| 0.3.8 基线 | 77 | 111 | 34 | 19 |
| 0.3.9 | 77 | 92 | 11 | 19 |
| 0.3.10 | 77 | 92 | 9 | 19 |

0.3.10 的 B3 保留 5 个家族目标和 4 个家族外 GT。它消除了 NFTX 子金库与 XToken 的两组 FP。冻结裁决中 B2 也报出这两组，所以两组都保留在系统的去重结果中。相比 0.3.8，25 组 B3 FP 不再由 B3 报出，其中 19 组因此移出全系统 FP。[B3 复测](../309-b3-atomic-initialization/REPORT.md) · [基线组及各 Detector 成员](../306-scanner-retire-b1/project-results.json)

核对 0.3.8 实现归档与 0.3.10 的 Git 快照。运行路径的改动限于 B3，另有版本、归档来源及报告字段更新。全系统复算以实验 306 的完整项目裁决为基线，按场景与报警身份替换 B3 的裁决成员。实验 308 和 309 中 B3 保留的报警都已按请求身份和冻结裁决核对，其余 10 个 Detector 复用原结果。此次模型调用为 0。[实现差异与输入指纹](manifest.json)

网站上的 ACTaint 和 TRACE 采用实验 306 在同一 GT 清单上的历史成绩。它们的实际扫描范围与 Scanner 完整项目范围有差别。汇报页的 Detector 案例继续引用原开发评测。历史论文选版的 **88/123、25 FP** 保存在实验 306。[历史论文选版](../306-scanner-retire-b1/REPORT.md)

在仓库根目录运行 `uv run --offline python experiments/316-scanner-0310-system-rescore/rescore.py` 可只读复算。加 `--write` 可重建本实验两个结果文件。
