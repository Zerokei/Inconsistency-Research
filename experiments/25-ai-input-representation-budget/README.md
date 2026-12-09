# 实验 25：AI 漏洞挖掘输入表示与数据预算

本实验已经完成研究设计，尚未构造输入或调用模型。它不继续压缩实验 24 的 Relation Stub，而是直接比较下游 AI 在相同候选、相同证据范围和相同 token 上限下阅读三种表示的效果：

1. 只读相关源码；
2. 只读紧凑结构化事实；
3. 读取最小关系骨架与精确源码的混合表示。

实验使用实验 24 的五个高负载 finding 作为已知 development，不声称盲测或总体 Detector recall。第一阶段只运行 Holograph M-01、Vader M-01 和 TraitForge H6，三种表示各测试 4k/8k 两档，共最多 18 个主任务；只有通过预注册门槛才扩展到 Maia M-19、TraitForge M17 和开放式发现。

完整协议见 [design/protocol.md](design/protocol.md)，样本与当前体积见 [config/development-selection-v1.json](config/development-selection-v1.json)。文献依据见 [../../misc/writing/ai-input-representation-literature-matrix.md](../../misc/writing/ai-input-representation-literature-matrix.md)。

当前决定：**实验 25 按用户决定保持延后并冻结设计；不构造 Gate 0 输入，不派发模型。** 实验 26 已另行完成静态层交付验收，但这不会自动恢复本实验；后续模型与输入预算须单独立项和授权。
