# 实验 35：固定 Detector v1 的扩展验证

## 研究问题

实验 34 在六条已暴露开发 finding 上严格命中 `5/6`。本实验不再修改 Detector，而是原样冻结其实验 34 候选生成器、排序、五个关系族、Prompt、输出 Schema 和 `gpt-6-luna / high` 配置，检验它能否把更广泛 GT 的完整授权证据交付给语义层。

## 固定集合

- 扩展验证：16 个项目、16 条 canonical target finding；
- checkpoint：Olas H-02、Wildcat H-03；
- 合法对照：复用 12 条已经人工定义并映射到源码的路径级对照；
- 实验 34 的六个 rapid-core 项目不进入 16 条验证 finding；
- 所有项目都曾出现在更早的静态或表示研究中，因此本实验是冻结迁移验证，不宣称 fresh-project generalization。

## 结果

- 24 个唯一项目物化为 100 atoms、44 packets；
- 模型输入隔离违规为 0，零模型物化双跑稳定；
- 验证集 15/16 项目产生了某种任务，但目标函数仅进入 6/16，完整成立证据仅 4/16；
- checkpoint 目标完整证据为 0/2；
- 12 条合法对照中仅 3 条被完整保留；
- 预先约定的静态证据门槛为 90%，实际为 25%，因此按门槛在模型调用前停止；
- 本实验模型调用为 0，不报告语义层 recall、precision 或 token 成本。

完整分析见 [REPORT.md](REPORT.md)，后续入口见 [CONTINUE.md](CONTINUE.md)。
