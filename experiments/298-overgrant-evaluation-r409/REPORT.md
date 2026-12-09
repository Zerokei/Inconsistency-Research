# Registry 409 的操作级越权评测

七月 PoolTogether 官方 M-06（#117）已经报告 `PrizePool.setDrawManager` 的首次设置缺少调用者鉴权。八月版展平依赖中另行登记的 #116 指向同一根因。经用户确认，当前库删除 #116，七月条目保留原编号。八月案例继续收录官方 H-02（#115）。[数据修订](../../misc/dataset-workbench/evaluation-reference-revisions/20261203-pooltogether-dedup/applied.json) · [七月 M-06](../../datasets/test_cases/pooltogether-prize-m6/description/index.html)

此次计分使用 109 个案例、175 条 finding、155 个独立根因。实验 296 中 Scanner 和 ACTaint 对 #116、#117 均有命中，各减少一个 TP。TRACE GPT-4o 命中 #117，移除的是一个 FN。两个 Luna 组各减少一个 FN。B1 的目标命中由 37/37 变为 36/36。案例范围和各工具独立 FP 的归属均相同。[逐根因成绩](results.json) · [前版冻结结果](../296-overgrant-evaluation-r407/results.json)

从仓库根目录运行 `uv run --offline python experiments/298-overgrant-evaluation-r409/rescore.py` 可核验冻结输入及重算结果。加 `--sources` 可导出所选案例的源码登记，`--write` 可重建本版清单与成绩。本次模型调用为零。[清单与输入指纹](manifest.json)
