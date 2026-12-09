# 实验 35 接续

## 当前状态

- 实验已完成并在模型调用前按静态门槛停止；
- Detector v1 原样绑定实验 34 的生成器、Prompt 和 Schema；
- 16 条验证 finding 中 15 个项目有任务、6 条 focus 被保留、4 条完整证据；
- 两个 checkpoint 完整证据为 0/2；
- 12 条合法对照完整证据为 3/12；
- 共物化 24 项目、100 atoms、44 packets，隔离违规 0；
- 两次物化结果一致，4 项定向测试通过；
- Luna 调用 0，不能报告语义 recall 或 precision。

## 结果含义

实验 34 的五个关系族在六案开发循环中有效，但固定迁移到分层扩展集后，主要瓶颈是候选 eligibility 和关系闭包。当前不应先调 Prompt，也不应只挑 4 个证据完整案例运行后报告条件性高召回。

## 下一步入口

若继续开发 Detector v2：

1. 将实验 35 的 12 条静态失败作为已揭晓 development diagnostics；
2. 修改候选调度或关系闭包时另开新实验，保持实验 35 冻结；
3. 为 Detector v2 选择新的、未参与修补的项目级验证集；
4. 仍先过静态证据门槛，再调用 Luna；
5. 保留实验 35 的 4 条完整案例作为回归，不作为新验证分子。

入口文件：

- `config/detector-v1.json`：Detector 冻结；
- `selection/validation-v1.json`：16 条验证 finding；
- `results/task-index-v1.json`：100 atoms / 44 packets；
- `evaluation/evidence-sufficiency-v1.json`：逐案证据裁决；
- `config/model-gate-v1.json`：停止模型运行的门槛决定；
- `REPORT.md`：完整结论。
