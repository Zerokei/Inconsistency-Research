# 实验 20：自动授权候选生成

状态：已完成。最终结果见 [REPORT.md](REPORT.md)，协议见 [design/protocol.md](design/protocol.md)。

本实验把实验 19 的“已知漏洞位置 → lane 子图”改造成“完整登记源码 → 自动候选入口 → lane 子图”。生产侧不读取 GT、finding、报告、分类或已知 focus；GT 只在独立 evaluator 中用于测量候选入口排名与证据保留。

冻结的 `authorization-lanes-v3` 在 82 个上下文中立验证案例上达到：候选全集 82/82、Top-1 32/82、Top-5 55/82、Top-10 71/82。117 案静态提取全部成功，共得到 6,369 个源码身份去重候选；每案候选数中位 32、P95 179、最大 386。

完整静态索引总计 35,947,545 B，比实验 19 已知 focus facts 的 121,111,234 B 少约 70.3%。但若预先物化全部 Top-10 lane，1,143 个 capsule 会膨胀到 820,656,908 B。因此推荐的流水线是：先生成轻量静态索引和候选目录，再按排名按需物化 lane，最后才交给 AI；不应把 Top-10 全部预先拼成一个模型输入。

这些指标是 candidate recall、候选负担和源码证据可用性，不是漏洞检测召回率。实验没有恢复预期授权条件、没有输出漏洞结论，也没有测量误报率。

主要入口：

- `config/validation-freeze-v3.json`：验证前冻结的策略和绑定；
- `results/static-index-v2/run-index.json`：117 案无 focus 静态索引；
- `results/authorization-lanes-v3/candidate-index.json`：冻结候选队列；
- `evaluation/authorization-lanes-v3-validation.json`：82 案主验证；
- `evaluation/candidate-lanes-v3-audit.json`：Top-k 证据和数据量审计；
- `tools/verify_saved_results.py`：只读完整性核验。

