# 实验 22：项目级共享事实库与按需授权路径扩图

本实验承接实验 21 的主要缺口：候选 capsule 只是一次有损投影，不能作为后续路径恢复的封闭世界。实验 22 冻结实验 20 的候选排序，改为一次构建完整项目事实库，再按 resolved call、caller-context、参数/数据关系及状态依赖从候选入口确定性取回局部证据。

当前状态：已完成，但冻结主验收失败，且没有可用的 fresh holdout。117/117 个项目事实库、1,143/1,143 个冻结候选首屏视图均成功生成；entry caller、引用闭合与结构校验为 100%，development 双跑 514/514 个产物逐字节一致。冻结主评分为 819/943（86.85%），低于 95%；跨边界为 634/695（91.22%），通过 90%。

冻结 evaluator 随后被确认混入旧 lane 的截断标记，并将未实际命中的兄弟入口义务计入第二层。保留原主评分不改后，按实际 recovered root 条件化的事后敏感性结果为 699/720（97.08%），跨边界为 524/545（96.15%）；该结果只说明共享事实库与按需扩图机制有效，不能替代预注册主结果。完整裁决见 [REPORT.md](REPORT.md)，机器可读结果见 [evaluation/acceptance-v1.json](evaluation/acceptance-v1.json)。

重要边界：当前 registry 203 的 117 个纳入案例均已用于实验 20/21，没有真正未暴露的新项目。旧 82 案只能用于工程回归，不能宣称 blind holdout 或泛化通过。全体候选首屏载荷中位数为完整项目事实库的 11.74%，但 82 案验证切片为 16.54%，说明数据量门槛对样本构成敏感。

研究协议见 [design/protocol.md](design/protocol.md)，冻结参数见 [config/retrieval-v1.json](config/retrieval-v1.json)，回归冻结记录见 [config/regression-freeze-v1.json](config/regression-freeze-v1.json)。生产层不读取 GT、报告、fixed、分类或已知 focus，不恢复 expected authorization，不输出漏洞判断，也没有调用模型。
