# 实验 32：原子关系任务的 Luna 检出验证

## 目标

实验 31 已证明四条已暴露 development relation 能分别完整落入单个 relation atom 和 packet。本实验固定全部 10 个 packet，调用 `gpt-6-luna / high`，验证关系原子化是否能把实验 30 的严格命中从 `1/4` 提高。

主要指标是四条冻结 oracle 的 strict hit，不把泛泛提及风险、同机制不同 effect 或额外候选算作目标命中。次要指标包括逐 atom 输出完整率、候选量、输入/输出 token、延迟和结构有效性。

## 边界

- 四个项目均是已暴露 development data，不是 fresh holdout；
- 模型输入只有实验 31 的中性 packet、冻结 prompt 和输出 schema；
- GT、实验 30 adjudication、实验 31 evidence evaluator 和本实验 oracle 不进入请求；
- 工具关闭、单并发、零语义重试；已开始的失败记 unknown。

运行与结果状态见 [CONTINUE.md](CONTINUE.md)。
