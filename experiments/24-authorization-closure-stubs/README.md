# 实验 24：授权影响闭包与轻量关系候选

本实验是一个小样本、快速迭代的开发诊断，不运行 registry 203 的全量 117 案，也不声称总体召回或新项目泛化。实验已完成，结论与逐案结果见 [REPORT.md](REPORT.md)。

目标是针对实验 23 暴露的候选量问题，依次验证三件事：

1. 通用修复跨 compilation-unit alias、virtual override dispatch 和 lifecycle entry 三类基础图缺口；
2. 只过滤能够签发机器可核验无关证书的入口，其他入口保留为 relevant 或 uncertain；
3. 将保留入口编码为轻量 principal-object-effect relation stubs，完整路径只在按需展开时恢复。

快速开发集包含 Holograph M-01、Maia M-19、Vader M-01、TraitForge H6/M17；BendDAO H-07、P404、Ethena M-01、Stader H1 只用于结构回归。详细协议见 [design/protocol.md](design/protocol.md)。

最终 v2 在 9/9 案上保留 10/10 focus、19/19 调用连通根，0 根被错误过滤；相对实验 23 同组静态候选表示，逻辑关系项减少 12.8%，候选表示字节减少 17.5%。这只是开发集结果。

