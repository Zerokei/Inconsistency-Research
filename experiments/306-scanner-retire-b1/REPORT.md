# Scanner 0.3.8 移出 B1 首次配置权抢占

Scanner 的默认运行、显式选项和当前成绩采用 11 个 Detector，B2、B3 沿用原编号。GT 取 registry_version 412 清单修订 2 的全部 123 个独立根因，包括原 B1 的 5 个目标。后续针对性 Detector 的规则与评测范围留待新版本确定。[本版选版](catalog.json) · [GT 清单](../../datasets/cohorts/overgrant-r412-v2.json)

| 冻结裁决来源 | GT 命中 | 独立 FP | Recall | 已裁 Precision |
|---|---:|---:|---:|---:|
| 论文中各 Detector 的选版评测 | 88/123 | 25 | 71.54% | 77.88% |
| 完整项目扫描，91 个正式库审计场景 | 77/123 | 111 | 62.60% | 40.96% |

**论文选版。** 实验 305 在同一清单上命中 94 项。NGFSToken #30、PoolTogether #117、WalletLibrary #169 和 Behodler 的配置期关闭权原先只由 B1 命中。Backd #2 和 NFTX #112 也只由 B1 作为家族外 GT 命中。移出 B1 后，这 6 项计入 Scanner 的 35 项 FN。Stader #125 仍由 B3 命中。已裁误报按剩余 Detector 的报告归并，独立 FP 从 26 项减至 25 项。ACTaint、TRACE 采用实验 305 的逐项裁决。[逐根因与工具成绩](results.json) · [父版](../305-initialization-scope-review/results.json)

**完整项目扫描。** 从实验 303 的冻结裁决中选择对应当前清单的项目。保留全部 12 个 Detector 时，这 91 个场景命中 82/123，产生 129 个独立 FP、20 个待核主张。使用 11 个 Detector 后，5 个根因失去唯一命中，18 个独立 FP 移出，19 个主张待核。46 个根因未获确认。每个命中和误报组都保留原审计场景、报警与 Detector 的身份。项目完整范围与论文选版的取证和裁决各自独立。[完整项目投影](project-results.json) · [原始项目扫描](../303-scanner-037-full-rescan/REPORT.md)

在仓库根目录运行 `uv run --offline python experiments/306-scanner-retire-b1/rescore.py` 可只读复算两组结果。加 `--write` 可重新生成本实验的结果文件。两组均复用历史裁决，模型调用为 0 次。0.3.7 的源码、依赖锁和验收材料已归档，归档中实现文件的指纹与实验 303 相同。新旧实现、归档及评估输入的 SHA-256 见实验清单。[输入与指纹](manifest.json) · [Scanner 0.3.7 归档](scanner-0.3.7.tar.gz)
