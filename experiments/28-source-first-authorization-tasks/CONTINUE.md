# 实验 28 续接说明

## 当前状态

- 最终版本：`task-planner-v10`；
- 结果：零模型证据门槛通过；
- 项目 / 任务：6 / 214；
- 冻结入口：113/113 被任务覆盖；
- 已暴露 GT：10/10 必要源码证据完整；
- 合法近邻：4/4 源码保留；
- 源码完整性：601/601；
- 信息隔离违规：0；
- 模型调用：0。

第一次 evaluator 运行及其 v9 任务保持冻结。该次 8/10 失败暴露一个真实的 caller-context 路由缺口，并发现 Holograph initializer 证据要求与源码不符。最终 v10 只做通用路由修复；requirements v2 更正 evaluator oracle，不覆盖 v1。

## 有效入口

- 设计与边界：[README.md](README.md)
- 完整报告：[REPORT.md](REPORT.md)
- 冻结协议：[design/protocol.md](design/protocol.md)
- 最终配置：[config/task-planner-v10.json](config/task-planner-v10.json)
- 最终结果索引：[results/tasks-v10/index.json](results/tasks-v10/index.json)
- 最终评价：[evaluation/evidence-sufficiency-v2.json](evaluation/evidence-sufficiency-v2.json)
- 只读核验：[tools/verify_saved_results.py](tools/verify_saved_results.py)

## 下一步

新实验使用下一个未占用编号。冻结实验 28 v10，不再根据已暴露 GT 修改其任务内容。下一轮先实现 GT-neutral 调度和有界 Luna/Decision API smoke，比较源码直读与源码加程序化查询；不得一次性执行全部 214 个任务，也不得把 10/10 证据完整误报为 Detector recall。

