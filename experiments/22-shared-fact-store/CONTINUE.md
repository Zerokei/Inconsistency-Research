# 实验 22 接续

实验已结束，状态为 `complete_with_failed_frozen_primary_and_unavailable_holdout`。最终报告见 [REPORT.md](REPORT.md)，机器可读验收见 [evaluation/acceptance-v1.json](evaluation/acceptance-v1.json)。

已完成：

- 117/117 个 focus-free 项目级共享事实库及 1,143/1,143 个冻结候选首屏视图；
- 逐函数事实分片、变量桶、reverse-call、state reader/writer 索引及确定性 continuation；
- entry caller、源码/图引用闭合和结构校验 100%；development 双跑 514/514 逐字节一致；
- 冻结主评分 819/943（86.85%），低于 95%；跨边界 634/695（91.22%），通过 90%；
- 事后 evaluator 审计确认主分母混入 55 项旧 truncation 产物及未命中兄弟 root 的义务；按实际 recovered root 条件化的敏感性结果为 699/720（97.08%），跨边界 524/545（96.15%），但不替代冻结主结果；
- 全体候选首屏载荷中位比 11.74%，82 案切片 16.54%；当前 117 案全部已在实验 20/21 暴露，fresh holdout 为 0。

下一实验应先冻结修正后的 evaluator，再优化宽图上的关系优先级和增量 continuation；在取得新登记项目之前，不报告新项目泛化率。不得回写本实验的冻结主评分，也不得把事后敏感性结果追认为预注册验收通过。
