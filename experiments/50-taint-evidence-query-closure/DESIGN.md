# 实验 50 设计：Taint 按需证据查询与闭包增强

## 研究问题

实验 48/49 已经证明，人工把候选压缩成单一 entry/effect/support 关系后，Sink 通常能找到敏感效果；主要失败发生在 Taint 对主体绑定、跨入口顺序、外部依赖和合法边界的判断。

本实验回答一个更窄的问题：

> 当 Taint 不再受固定证据包限制，而能在完整登记 buggy 源码和 Authorization IR 上按需查询时，能否解决此前的 `insufficient_evidence`，同时保持合法关系不误报？

它不是项目级自动 Detector 实验。Sink 输出和初始 focus 继承实验 48/49，候选生成、任务剥离与 Sink recall 不在本轮重测。

## 样本

- 17 条此前 Taint 为 evidence-insufficient 的关系：8 条 finding、9 条合法关系；
- 10 条稳定合法关系，其中 Axelar 对照被冻结 Sink 判为 `no_sink`，不派发 Taint；
- 合计 27 条 pipeline、26 个 Taint 任务、24 个唯一项目；
- 6 条 development smoke，其余 21 条作为本实验 evaluation split；
- 数据集固定为 registry 203，`datasets/manifest.json` SHA-256 为 `05eaa9e5…83564f9`。

这些 finding 均已在既有实验中暴露，不是 fresh holdout。模型输入使用 opaque task ID，不含案例身份、GT、报告、fixed、人工裁决或期望 verdict。

## 输入与接口

每个 Taint 任务收到：

1. 实验 48/49 的中性 focused relation；
2. 冻结 Sink Agent 输出；
3. 由静态 IR 自动构造的 baseline evidence closure；
4. 对完整登记源码和 Authorization IR 的隔离只读查询接口。

固定查询包括：

- `list_sources`、`read_source`、`search_source`；
- `get_frame`、`expand_evidence`、`trace_authorization_path`；
- `inspect_state`、`compare_authorization_routes`、`resolve_boundary`；
- `audit_principal_bindings`。

最后一项统一返回 caller/effective subject/形式参数角色绑定、guard/effect 主体集合差异、跨入口符号序列、共享状态写入和角色可分离见证。所有结果都带确定性 `query_id` 与源码锚点。工具不分配预期授权政策，也不直接输出漏洞结论。

## 通用静态增强

开发过程中只接受以下与案例名称无关的增强：

1. 每个根入口独立遍历，避免一个入口的 visited 集吞掉另一入口的 modifier/callee 事实；
2. 实参到地址角色形式参数的逐帧传播；
3. guard 主体集合与 effect 主体集合的机械差异；
4. 同一表达式被绑定为 owner/spender/operator 等不同角色时，附带角色可分离的源码见证；
5. caller-A 对参数主体 B 产生状态、再由 B 在同一 block/time/epoch 边界调用第二入口的符号序列；
6. 两个入口共同写入的状态及精确 writer 锚点，要求 Taint 检查更新顺序、快照和可交换性；
7. 外部实现或部署绑定缺失时，显式给出 evidence ceiling，不伪造 callee 实现。

## Taint 判决协议

输出分三层：

- `evidence_obligations`：可能改变 reachability、主体绑定、guard、effect 或合法解释的事实；
- `candidate_assessments`：保留已支持、已反驳和未决候选；
- `findings`：仅在最终 `vulnerability_supported` 时出现。

源码级机制与最终 verdict 分离。机制可以已经成立，但因 `requires_deployment`、`requires_dependency_source` 或 `requires_project_semantics` 而保持最终 `insufficient_evidence`。

引用校验默认严格。v1.5 仅允许从可选 `source_refs[]` 中删除模型自行写出的、未由 packet 或成功查询提供的引用，并保存归一化审计；若该对象的引用全部被删除则仍失败。`call_path` 和 `guards` 的必需引用始终严格。

## 隔离与重试

- 模型：`gpt-6-luna / high`；
- 单并发；
- 只读临时工作区；
- 禁用 shell、网络、任意文件系统、浏览器和非证据工具；
- 零语义重试；
- 只有 `turn_started=false` 的回合前传输失败允许一次字节一致重试；
- 已开始的失败保留为 unknown，不重采样。

## 开发版本轨迹

| 版本 | 有效输出 | 主要变化/失败 |
|---|---:|---|
| smoke v1 | 0/6 | 严格响应 Schema 使用了服务端不支持的 `uniqueItems`；6 个回合均 started、均未 completed |
| v1.1 | 2/6 | 兼容 Schema；暴露 candidate/finding 混用与方向自洽问题 |
| v1.2 | 5/6 | 分离候选账本和最终 finding，修复连续引用区间 |
| v1.3 | 4/6 | 加入主体绑定审计；TraitForge 一次恢复正确机制，但查询参数与引用仍会使整轮失效 |
| v1.4 | 5/6 | 加入跨入口序列、角色别名、可恢复参数错误和空行引用桥接 |
| v1.5 | 6/6 | 加入共享状态闭包、角色可分离见证和窄范围引用归一化 |

历史版本的请求、响应、失败、元数据与哈希全部保留；v1.5 没有回写旧结果。

## 评价口径

- finding 严格 TP 必须由有效最终输出支持登记 GT 的机制与方向；`TP + FN = 8`；
- 源码机制正确但因真实 evidence ceiling 弃权，另计 mechanism recovery，不替代严格 TP；
- 已开始但无效的输出计入固定 finding 分母；原始文本可用于诊断，不能计正式命中；
- 10 条稳定合法关系单独统计 TN / abstain / FP；
- 9 条此前 evidence-insufficient 的合法关系另行报告；
- 合法关系位于 buggy 项目中。若完整源码查询发现已登记的 sibling GT，记为 `off_target_registered_gt`，不自动算控制 FP，也不重复增加所选 finding 的 TP。

该口径避免把“控制任务上出现 positive”机械等同于假阳性，也避免把项目内额外发现重复叠加到选定 GT 分母。
