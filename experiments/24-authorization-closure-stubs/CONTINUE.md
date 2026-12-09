# 实验 24 接续

实验已经完成。开发样本是公开的已知案例；结果只用于通用规则诊断，不能表述为盲测、总体召回或新项目泛化。

已完成：

1. 固定 9 条样本身份与实验 22 项目事实库；
2. 在独立生产实现中修复 alias、virtual dispatch 和 lifecycle entry；
3. 生成 relevant、uncertain、certified-filtered 三类入口；
4. 生成不含授权预期或漏洞结论的轻量 relation stubs；
5. 用独立 evaluator 读取 GT 导航，检查路径保留、过滤证书和按需恢复；
6. 保存压缩、稳定性、无专案分支和阶段结论。

最终入口：

- `REPORT.md`：阶段结论、逐案矩阵和限制；
- `results/development-v2/run-index.json`：最终生产运行；
- `evaluation/development-evaluation-v3.json`：最终 GT 隔离评估；
- `evaluation/order-stability-v2.json`：9/9 顺序稳定；
- `evaluation/production-isolation-audit-v1.json`：0 violation。

若继续，另开实验 25。优先研究 entry–relation incidence 的分组或延迟枚举，不在实验 24 中覆盖 v1/v2 结果，也不直接扩到 117 案。

