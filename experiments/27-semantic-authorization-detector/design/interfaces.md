# Portfolio 三接口冻结协议

冻结日期：2026-11-12。三项接口只约束系统边界，不规定 Detector 内部使用单轮提示、分阶段提示、Decision API 或其他执行方式。

## 共同原则

- 生产输入只能来自登记 buggy 源码和实验 26 的中性静态事实服务。
- `case_id`、finding ID、严重性、GT、报告、fixed、预分类、历史 Detector 输出和合法/漏洞标签不得进入模型可见请求。
- 源码引用使用不含数据集目录和 finding 身份的虚拟项目相对路径；真实路径只保留在模型不可见的 evaluator 绑定中。
- 两个 Detector 独立运行，不读取对方的请求、候选或拒绝结论。
- 静态队列只是软排序；完整尾部仍可查询。固定 Top-k 不得成为“安全”结论。
- Detector 可以输出 `candidate_violation`、`benign_explanation` 或 `insufficient_evidence`；未知不得静默变成无漏洞。
- 验证层可以核对事实和反证，但不能用验证过程替 Detector 生成全新候选。

## I1：`semantic-detector-request-v1`

用途：把实验 26 的实际执行事实交给语义直判 Detector。

必需语义：

- opaque 项目与请求身份；
- 登记源码快照和虚拟源码目录；
- `static-to-llm-handoff-v1` 服务快照、四类可用查询和初始队列句柄；
- 通用任务：判断谁能在何种状态和上下文中，对什么对象造成什么效果，以及这种实际控制关系是否缺少足以支持该效果的授权依据；
- 查询、字节、轮次和输出预算；
- 输出必须符合 `authorization-claim-v1`。

明确禁止：GT focus、目标 finding、预期漏洞函数、五种预分类标签、报告/修复信息，以及 Relational Detector 的任何输出。

JSON Schema：[semantic-detector-request-v1.schema.json](../schema/semantic-detector-request-v1.schema.json)。

## I2：`relational-detector-request-v1`

用途：把同一中性事实服务交给关系一致性 Detector。该 Detector 从项目内已观察到的 guard、调用者、状态条件和调用链恢复局部政策，再检查相似作用路径是否出现无法解释的差异。

它与 I1 的关键区别不在数据权限，而在推理起点：I1 从单条控制关系本身判断，I2 从项目内对照关系恢复约束。I2 不得接收 I1 产生的 expected authorization 或候选，以免两个 Detector 退化为串行确认器。

JSON Schema：[relational-detector-request-v1.schema.json](../schema/relational-detector-request-v1.schema.json)。当前只冻结接口，不实现或运行第二个 Detector。

## I3：`authorization-claim-v1`

用途：统一两个 Detector 的输出，使后续验证、去重和报告不依赖 Detector 内部格式。

每条记录必须包含：

- Detector 来源、版本和所用事实查询；
- disposition 与 `escape`/`blocked`/未知方向；
- 外部入口、必要调用帧和精确源码证据；
- caller、有效主体、授权依据持有者、受影响主体、受益人、callee 等地址主体绑定；
- 受保护对象与具体效果；
- 预期授权条件、实际授权条件及两者差异；
- 前置状态、交易/调用上下文和可利用 witness；
- 最强合法解释、区分条件和未解决事实；
- 证据上限与不确定性；
- 供统一层生成去重键的语义分量。

Claim 不携带最终 `confirmed/rejected` 结论。那是后续 Validator 的独立产物，避免 Detector 自报的置信度替代验证。

JSON Schema：[authorization-claim-v1.schema.json](../schema/authorization-claim-v1.schema.json)。

## 去重边界

统一层不能按文本、函数名或报告标题去重。首版语义键由以下分量规范化后组成：

```text
(实际入口/效果，受保护对象，受影响主体绑定，违反条件)
```

同一 GT 被两个 Detector 命中时保留两条 provenance，但最终只计一个 TP。若两个 Claim 在效果或受影响主体上实质不同，即使来自同一函数，也不得自动合并。

## 版本规则

- 可选字段增加、枚举解释澄清和不改变语义的 normalizer 修复，可保持 v1 并记录 revision；
- 新增必填字段、改变字段语义、让两个 Detector 互相读取，或改变去重身份，必须另开 v2；
- 历史请求、Claim、验证和哈希不得回写。

