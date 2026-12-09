# 实验 16 接续

状态：GT 证据充分性审计与定向优化已经完成。

## 已完成

- 26 条固定样本、99 个源码核验必需锚点的 GT witness Oracle；
- 冻结 v1 基线审计：70/99 锚点、10/26 证据完整；
- 缺口归因：15 个索引已见但未展开，14 个缺独立编译根；
- source-only v2 扩图：全部编译根、授权比较邻居、独立根摘要及新增 callee 闭包；
- materializer v2 保留所有被事实引用的函数索引身份；
- v2 facts 与 capsule 均为 99/99 锚点、26/26 证据完整；
- 19/26 confirmed static connectivity、25/26 candidate connectivity；
- Behodler M-13 保留为证据完整但缺跨交易对象绑定边；
- 两次 26 条完整运行 facts/capsules 全部逐字节一致；
- 0 模型调用，未修改数据集、GT、分类、实验 15 或网页。

最终入口：

- `REPORT.md`：结论、边界和逐案矩阵；
- `evaluation/summary-v1.json`：机器汇总；
- `evaluation/case-matrix-v1.json`：26 条逐案结果；
- `optimized/evaluation/witness-coverage-v2.json`：99 个锚点及两档连通性；
- `optimized/evaluation/byte-stability-v2.json`：双跑稳定性；
- `tools/verify_saved_results.py`：保存结果核验。

## 不要误读

- 26/26 是源码证据完整，不是漏洞检出率；
- 25/26 candidate connectivity 中有 6 条依赖 source-compatible dispatch/deployment binding；
- Behodler M-13 的两段代码均已检索，但同一提案实例的跨交易绑定尚未结构化；
- `semantic_recovery` 为 `not_run`；
- validation 已参与缺口分析，v2 是 paired remediation，不是盲测；
- v2 capsule 中位约 0.72 MB，下一步应做 witness-preserving 压缩，而不是直接全部送入 LLM。

## 建议下一实验

新开实验，不回写本实验结果：

1. 增加条件型跨交易对象绑定表示；
2. 以本实验 99/99 为不可回退约束做关系分量化、dependency 去噪和分层按需展开；
3. 冻结后再运行第三层授权语义恢复与合法近邻评估；
4. 使用未参与规则设计的新 holdout 评估泛化。
