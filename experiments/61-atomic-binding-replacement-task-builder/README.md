# 实验61：Atomic Binding Replacement Task Builder v1

本实验为实验60冻结的 Detector v1 实现统一 Task Builder，不修改 Detector、GT、数据集或实验57–60。

结果：

- 1,120条 Candidate 全部且仅被分配一次；
- 先聚合为85个 consumer-slot 关系组；
- 再物化为565个单 decision-unit Taint Task；
- 4条 ambient-origin Candidate 通过精确 edge containment 合入2个已有 principal 关系组；
- 已知8/8 development语义家族、12/12登记记录仍可映射到最终任务；
- 新模型调用0。

完整规则见 [TASK-BUILDER-V1.md](TASK-BUILDER-V1.md)，逐项目结果见 [REPORT.md](REPORT.md)。

只读复核：

```bash
uv run --offline python experiments/61-atomic-binding-replacement-task-builder/tools/build_tasks.py --check
uv run --offline python experiments/61-atomic-binding-replacement-task-builder/tools/evaluate_coverage.py --check
uv run --offline pytest -q experiments/61-atomic-binding-replacement-task-builder/tests
```

这些命令不会调用模型。
