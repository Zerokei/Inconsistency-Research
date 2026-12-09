# Registry 407 的操作级越权评测

当前纳入 109 个案例中的 176 条 finding，归并为 156 个独立根因。相对 registry 257，唯一的成员变动是排除 LAND #91。根因所在 Minter 的事发版本缺少原始 Solidity，现存实现由历史字节码重建。该项按“评测所需材料不足”归档。[当前清单](../../datasets/cohorts/overgrant-r407.json) · [排除记录](../../datasets/excluded_cases/landnft-v1/description/index.html)

本次直接复用实验 279 冻结的报警和裁决，模型调用为零。Scanner 和 ACTaint 各减少一个 TP；E3 的目标数和目标命中均由 8 降为 7。TRACE GPT-4o 在 LAND 上曾报出一个独立 FP，按同一案例范围移除后剩 46 个 FP。其他 Detector 的目标、命中和 FP 均与上版相同。[工具与 Detector 成绩](../RESULTS.md) · [本次逐根因结果](results.json) · [原实验与计分口径](../279-paper-overgrant-evaluation/REPORT.md)

从仓库根目录运行 `uv run --offline python experiments/296-overgrant-evaluation-r407/rescore.py` 可核对清单和成绩。加 `--sources` 可导出纳入案例的源码文件和指纹。[输入指纹与预算](manifest.json)
