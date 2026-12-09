# Carrot #36 排除后的操作级越权评测

Registry 412 纳入 108 个案例、174 条 finding、154 个独立根因。按用户决定将 Carrot #36（V-1）以“评测所需材料不足”整案归档。原始 Carrot 源码能证明公开转发，缺少事发版本 Pool 的原始 Solidity，使评测源码不足以独立核验经 Carrot 更改 Pool 所有者的权限。[排除记录](../../datasets/excluded_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/index.html) · [本版清单](../../datasets/cohorts/overgrant-r412.json)

沿用实验 298 的逐根因裁决。该版中 Scanner C1 和 ACTaint 命中 #36，排除后 Scanner 为 125/154，ACTaint 为 79/154。C1 的目标 Recall 从 4/5 调整为 3/4，目标 FN 仍为 1。TRACE 的各组原先均未命中 #36，各减少一个 FN。逐组核对已裁误报后，各工具计入的 FP 数量与父版相同。[逐根因与误报计数](results.json) · [父版成绩](../298-overgrant-evaluation-r409/results.json)

本次复算调用模型 0 次。C1 开发选版曾使用历史执行观察确认 #36，Scanner 0.3.7 的组包复测在该入口返回 `missing_target_code`。两次运行的证据条件可分别在原实验核对。[C1 选版](../108-forward-recall-retest/REPORT.md) · [0.3.7 复测](../300-scanner-downstream-context/REPORT.md)

在仓库根目录运行 `uv run --offline python experiments/301-overgrant-evaluation-r412/rescore.py` 可只读核对冻结输入指纹、误报归属、纳入清单和逐项成绩。加 `--sources` 导出纳入案例的登记源码与指纹，`--write` 重建本版清单和成绩。[输入指纹与预算](manifest.json)
