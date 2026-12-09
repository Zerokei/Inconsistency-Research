# 实验 21 接续

状态：冻结 v1 已完成，主验收失败；不要修改或重跑 v1 来覆盖验证缺口。

最终入口：

- `REPORT.md`：结论、指标与架构含义；
- `evaluation/acceptance-v1.json`：机器可读验收；
- `evaluation/context-neutral-validation-v1.json`：82 案逐案结果；
- `evaluation/validation-gap-audit-v1.json`：137 项 adaptive 缺口拆分；
- `evaluation/boundary-gap-diagnosis-v1.json`：118 项 boundary 缺口诊断；
- `results/full-v1/run-index.json`：117 案生产索引。

关键状态：117/117 案、1,143 候选、3,429 视图全部生成并通过结构核验；开发双跑 771/771 字节一致。82 案主验证 Top-10 候选命中 71 案，adaptive 路径事实为 806/943（85.47%），低于冻结的 90%；跨边界为 594/695（85.47%），通过 85%。

若继续 v2，优先实现“候选排名与共享事实存储解耦”：从项目级完整事实索引按稳定函数 ID 续取调用边和节点，不再把 candidate capsule 当作封闭世界。不能把已经读取的 82 案继续称为盲验证；需要新 holdout 或预注册的项目隔离交叉验证。

只读复核：

```bash
uv run --offline --no-project --python /Users/chritch/.pyenv/versions/3.10.18/bin/python python experiments/21-on-demand-path-facts/tools/verify_saved_results.py
```

