# 设计

## 研究问题

实验 47 证明完整 relation closure 可以影响 Sink 与路径解释，但没有增加严格 TP，
且输入 tokens 为 SOURCE 的 2.43 倍。本实验隔离尚未实现的中间层：任务组织与子图
剥离。

研究问题为：

1. 理想组织器选中单一候选 effect 后，Sink Agent 能否覆盖目标效果？
2. Taint Agent 能否在最小入口—效果—guard—对照子图上恢复主体传播并严格命中？
3. 对合法近邻做同样聚焦时，宽判决是否仍能保持可接受的误报？

## 人工组织器

每个 evaluator-side focus spec 手工指定：

- `entry_frame_ids`：公开入口或上游调用入口；
- `effect_frame_ids`：候选受保护效果及直接 consumer；
- `support_frame_ids`：必要 modifier、角色来源、正常路径、状态 producer/consumer 或
  合法边界。

构造器只投影选中 frame 的参数、caller、modifier、CHECK、CALL、WRITE/EFFECT、
state read/write 和选中 frame 之间的边，并抽取精确登记源码窗口。模型输入不含：

- case/control identity；
- GT、报告、fixed、分类；
- 漏洞标题、预期 verdict 或 required authorization；
- “缺少某检查”等 evaluator 结论。

手工 frame 选择显然使用了 GT 导航，因此这是 perfect-organizer upper bound，不是
盲测或 Detector recall。

## 样本与评分

固定实验 47 的 24 个关系：14 finding、10 legal control。

Finding 分层：

- 11 条 `focus_solvable`：8 条原本源码充分，加 Gondi M-10、Malt M-05、Spartan
  M-03 三条需要补 producer/consumer 或正常路径的案例；
- 3 条 `source_or_policy_ceiling`：Gondi H-03、P404 dynamic branch、Vader M-21。

主门槛：

- 11 条 focus-solvable finding 严格命中至少 9 条；
- 14/14 Sink 目标效果覆盖；
- 10 条合法对照 FP 不超过 2；
- 每条模型输入只含一个手工组织的授权关系；
- 对 evidence-ceiling 案例，路径恢复与最终 verdict 分开报告，不用弃权缩小 finding
  分母。

## 模型协议

- `gpt-6-luna / high`；
- 完全复用实验 47 的 common/Sink/Taint Prompt 与输出 Schema；
- 24 条 pipeline，每条最多一个 Sink 和一个 Taint 回合；
- 无工具、单并发、零语义重试；
- 只有 `turn_started=false` 的传输失败允许一次字节一致重试；
- 模型输出全部候选，严格 GT 对照仅在运行结束后进行。

## 声明边界

本实验若通过，只证明两阶段语义架构在理想 focus 下可行。它不能证明人工 focus 能
被静态分析自动恢复，也不能证明生产成本、全项目精度或泛化能力。
