# 实验 34：扩展代表集上的通用关系重测

## 研究问题

实验 32 在四个 caller-context / payload development finding 上严格命中 `2/4`。实验 33 已将首轮代表集调整为六案快速循环。本实验区分两件事：

1. 冻结的实验 32 静态调度器能否为新六案形成任务；
2. 在不加入案例名、finding 或预期结论的前提下，增加通用关系族后，`gpt-6-luna / high` 能否从源码优先的原子任务中恢复六条已暴露 finding。

六案均为 development data，不是 fresh holdout。结果只用于判断当前系统完成度与下一步缺口，不支持总体 recall、precision 或泛化性主张。

## 执行边界

- 快速循环：RabbitHole H-01、Basin H-01、Ethena M-01、Vader M-01、BendDAO H-07、MIMO H-04；
- Olas H-02 与 Wildcat H-03 仍为 checkpoint，本轮不运行；
- 历史实验 30–33 保持冻结；
- 先做单原子/单 packet 证据充分性审计，再冻结 prompt、schema、输入和预算；
- 模型工具关闭、单并发、零语义重试；已开始回合的失败记 unknown。

## 最终结果

- 冻结实验 32 调度器在新六案中仅能调度 2/6；
- 通用关系任务达到单 atom 与单 packet 证据完整 6/6；
- 13/13 Luna High 任务、29/29 atom 有效，严格命中 5/6；
- 唯一漏报为 Vader M-01，属于关系命题选择错误而非源码证据缺失；
- 本轮没有冻结干净对照，因此不报告 precision。

完整结果见 [REPORT.md](REPORT.md)，接续入口见 [CONTINUE.md](CONTINUE.md)。
