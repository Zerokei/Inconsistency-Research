# 实验 118 · SMTChecker 和 Perplexity Decider 能再省多少份审查

registry 235 的 7 个开发项目在实验 116 产生 101 份接收入口任务。实验 117 将其中 59 份列入首轮，11 个开发 GT 的原始证据包均保留。实验 118 试验两种前置判断。SMTChecker 证明了 6 份任务中的局部性质，Decider 建议再暂缓 1 份有配置前提的任务。经本次验证可从首轮自动移除的完整任务为 **0**。未运行 Taint，未测端到端 Precision 或留出项目召回。[分流基线](../117-source-authorization-triage/README.md) · [实验清单](manifest.json)

| 方法 | 检查单位和样本 | 观察 |
|---|---|---|
| Solidity SMTChecker + Z3 | 人工从 6 份首轮任务提取 3 个断言，加 1 个合成对照。每个断言分别测试保留与移除一项关键前提 | 总计 8 次求解。4 个完整投影均得到证明，4 个弱化投影都未取得证明。源码投影覆盖扣减账户、委托额度和角色撤销，完整上游业务义务仍待核对。[逐项断言](smt.md) |
| Perplexity Decider v1.3 | 预选 8 个入口，含 7 个首轮入口和 1 个已暂缓的对照。发送不含评估标签的源码片段和固定四选一问题 | 3 份有效，第 4 份收到 HTTP 429 后按预案停止，余 4 份未发送。#81 和 #83 得到转交。模型建议暂缓的 Decent 适配器依赖可信 UTB 配置，输入也标记了依赖截断。两个已核实的局部合法对照均未取得有效答复。[逐项回执与费用](decider.md) |

两个试验刻意选择了适合各自问题的开发样本，样本没有重合。3 份有效 Decider 回执共计 13,532 输入 token 和 3 输出 token，免费路由报告费用为 0。若机械执行其选择，59 份中有 1 份会移出首轮。这一选择缺少完整配置依据，保留正式队列为 59。各方案的总人时、付费路由成本和 Taint 开销尚无配对测量。

## 何时能减少一份任务

以“只能撤销自己的角色”为例，SMTChecker 可以从源码条件证明发生撤销时账户等于调用者。若上游还负有结算、收费或验证业务数据来源的职责，需要对照同一下游效果，核实这些职责与该效果的关系。只有入口内所有相关效果及其路径都已得到解释，才能省下一份完整审查。在另一家族的实验 73 中，自动证明 26 条路径不可达后，待审入口仍是原有的 37 个。[实验 73](../73-smt-path-feasibility/REPORT.md) · [Solidity SMTChecker](https://docs.soliditylang.org/en/latest/smtchecker.html)

Decider 可先为未决入口安排审查顺序。以同一模型在另一家族的实验 79 为参照，保守分流把 126 个待审入口降到 102 个，保留静态阶段已覆盖的 8 个根因。实验 80 在相同的 10 条路径上更换问题后，5 条 GT 路径有 4 条被误剪。当前 3 份有效答复不足以确定本家族的过滤阈值。[实验 79](../79-decider-path-census/REPORT.md) · [实验 80](../80-decider-zh-pattern-smoke/REPORT.md)

下一轮可在组包前逐条记录“上游建立了什么条件、该条件对应下游哪项已提交的效果、直调路径是否有等效检查”。对同源实现共用已验证的局部断言，保留各实例的调用来源和配置差异。把 Decider 的顺序与原队列并排保存，在按项目和同源实现隔离的留出集上比较相同复核预算内命中的 GT、经独立复核可省去的整包和被延后的 GT。实验 118 的分流结果不改写实验 117 的任务队列。

## 离线复核

从仓库根目录运行。第一行重算 CHC 查询，第二行核对请求构造和失败处理，第三行用已保存的回执重算评分。产物摘要见 manifest，依赖及编译器版本见各自的试验说明。

```sh
node --test experiments/118-source-authorization-screening/smt.test.cjs
uv run --offline pytest -q experiments/118-source-authorization-screening/decider_test.py
uv run --offline python experiments/118-source-authorization-screening/decider.py score | diff - experiments/118-source-authorization-screening/decider-results.json
```
