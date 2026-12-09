# 接续

实验 47 已完成，不应重复运行冻结的 96 个模型回合。

主要结果：SOURCE 与 CLOSURE 均严格命中 8/14 条 ACTaint 漏报；CLOSURE 没有新增
finding TP，只增加 1 条完整目标路径，并把 1 个合法对照从弃权修正为 TN。合法对照
分别为 SOURCE 6 TN/3 abstain/1 FP、CLOSURE 7/2/1。CLOSURE 输入 tokens 是
SOURCE 的 2.43 倍。

完整入口：

- `REPORT.md`：结论、限制和下一步；
- `evaluation/adjudication-v1.json`：48 条逐案严格裁决；
- `results/model-summary-v1.json`：有效 pipeline、verdict 和 token 聚合；
- `results/citation-recovery-v1.json`：4 个连续区间引用的无重采样恢复；
- `results/raw/run-v1*`：全部原始事件流、响应和元数据。

下一实验若继续，不应扩大完整 closure。应另开编号，以源码为主、以角色 subtype、
正常/绕过路径对照和 producer/consumer 为小型结构化补充，并按单个 effect/consumer
生成原子 Taint 任务。实验 47 不修改 GT、数据集、分类、网页或实验 46。
