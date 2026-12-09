# 实验 20 接续说明

实验已完成。有效入口为 [REPORT.md](REPORT.md) 和 [manifest.json](manifest.json)。

冻结的默认候选策略是 `authorization-lanes-v3`。主验证口径只使用 82 个 `context_neutral_validation` 案例，结果为 Top-1 32/82、Top-5 55/82、Top-10 71/82；9 个 `context_conditioned` 案例不得混入该结论。

下一项研究应新开实验 21：保留实验 20 候选队列，按需物化 Top-1/Top-5 lane，恢复统一授权路径的第二层事实。不要用验证集 11 个 Top-10 miss 直接修改 v3；若要优化排名，先声明 v4 特征和新的验证集。

只读核验：

```sh
uv run --offline --no-project --python /Users/chritch/.pyenv/versions/3.10.18/bin/python python experiments/20-automatic-candidate-generation/tools/verify_saved_results.py
```

