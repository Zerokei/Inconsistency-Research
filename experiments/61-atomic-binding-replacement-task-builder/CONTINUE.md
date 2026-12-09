# 接续

实验61已完成 Atomic Binding Replacement Task Builder v1：

- 读取实验60冻结的1,120条 Candidate；
- 生成85个共享 consumer-slot 关系组；
- 生成565个单 decision-unit Taint Task；
- 1,120/1,120 Candidate 唯一映射，0截断、0重复、0未分配；
- 4条 ambient-origin Candidate 通过精确 edge containment 合入2个 principal 关系组；
- 8/8 development家族、12/12登记GT记录仍保留；
- 0次模型调用。

恢复时先读 `TASK-BUILDER-V1.md`、`REPORT.md` 和 `results/task-index-v1.json`。模型实际派发读取 `inputs/taint-tasks-v1/`；`inputs/task-groups-v1/` 只保存共享关系与审计上下文。

下一步不要把85个共享组直接当作85次模型回合。应使用冻结的 `prompts/taint-atomic-task-v1.md` 和 grouped verdict Schema，在分层小样本上运行单 decision-unit Task，先验证模型输出完整性、查询成本和语义结果，再决定是否全量派发565个任务。
