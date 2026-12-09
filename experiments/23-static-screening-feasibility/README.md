# 实验 23：静态候选筛选可行性审计

本实验不继续优化实验 20 的 Top-k，而是先回答更基础的问题：静态分析是否适合承担授权漏洞候选筛选，以及它应当作为硬过滤器、高召回排序器，还是仅作为事实索引与查询基础设施。

实验复用实验 22 已冻结的 focus-free 项目事实库，生产侧不读取 GT、报告、分类、fixed、已知 focus 或既有评估答案。GT 只在独立 evaluator 中用于测量理论上限、正确入口覆盖和候选负担。当前 registry 203 的 117 案均已被历史实验暴露，因此本实验是回顾性架构审计，不声称 blind holdout 或新项目泛化。

详细协议见 [design/protocol.md](design/protocol.md)，候选范式与预算见 [config/candidate-paradigms-v1.json](config/candidate-paradigms-v1.json)。

