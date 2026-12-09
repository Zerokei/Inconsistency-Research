# 授权风险流水线 v1 冻结设计

冻结日期：2026-11-17。

## 1. 目标与非目标

本设计冻结系统边界，不冻结某一类别的 Detector 实现，也不宣称四种授权偏离机制已经完成全量 GT 校验。

统一流水线为：

```text
ProjectSourceBundle
  -> Static Encoder
  -> AuthorizationIR + EffectDecisionCatalog
  -> Detector Portfolio
  -> AuthorizationRiskClaim[]
  -> Task Builder
  -> TaintTask
  -> Taint + Evidence Query Service
  -> AuthorizationRiskVerdict
  -> Deterministic Validator
  -> ValidatedRiskRecord
  -> Portfolio Merge / Dedup
  -> AuthorizationFinding | ReviewItem | RejectedRecord
```

系统中语义状态依次为：

```text
源码事实 -> 风险假设 -> 语义裁决 -> 证据有效记录 -> 可报告结论
```

后续类别式迭代可以新增 `RiskClassSpec` 和对应 Detector 逻辑，但不得绕过这些接口或改变各阶段职责。

## 2. 冻结的处理边界

### 2.1 Static Encoder

输入是登记 buggy 源码、中性范围和构建上下文。输出是程序事实，不能包含 GT、报告、fixed、预分类标签或安全结论。

`AuthorizationIR` 继续以实验 44 的 v4 静态事实能力为当前上游基线。本实验不复制或改写其历史 Schema。

### 2.2 Effect / Decision Catalog

它是 IR 的宽松派生视图：

- Effect 表示状态写入、资产移动、能力调用、授权状态变化等程序效果；
- Decision 表示 allow/deny、身份选择、额度选择、来源接受等会影响下游敏感操作的决策；
- Catalog 可以记录静态敏感性信号，但不能确认对象必然受保护，也不能决定漏洞成立。

因此，Sink 是 Effect/Decision 数据对象，不再设置独立 Sink Agent 或 LLM 硬门。只有当完整 consumer closure 已证明不存在相关效果或决策时，才允许确定性地形成 no-effect 结论。

### 2.3 Detector Portfolio

语义直判 Detector 和关系一致性 Detector 独立运行，不能读取对方输出：

- 语义直判从单条入口、主体、授权依据、对象和效果关系出发；
- 关系一致性从项目内 guard、路径、状态条件、调用身份和合法近邻的差异出发。

两者都只能输出零条或多条 `authorization-risk-claim-v2`。Detector 优先保证候选召回，可以提出证据受限的预期授权假说，但不能把假说伪装为源码事实。

### 2.4 Task Builder

任务组织器把 Claim、精确源码和 IR 事实组装为 `taint-task-v1`。它必须原样冻结 Claim，并给出证据闭包的覆盖范围和未解析边界。

任务组织器不得：

- 删除不利于 Claim 的合法近邻或反证；
- 因证据缺失而把 Claim 自动判为安全；
- 修改预期授权假说、偏离机制或方向；
- 用 GT 或报告选择证据。

### 2.5 Evidence Query Service

查询服务只返回可验证的源码和 IR 事实、精确引用及完整性状态。它可以追踪调用、参数、主体、状态 reader/writer、decision consumer、合法路径和外部边界，但不得返回漏洞结论或预期授权政策。

### 2.6 Taint

Taint 对单个 Claim 作语义裁决，分别输出：

- `mechanism_state`：所声称的执行路径、主体绑定和效果机制是否成立；
- `policy_state`：所声称的预期授权关系是否有独立依据；
- `overall_status`：最终为 confirmed、refuted、conditional 或 unresolved。

Taint 不应重新自由扫描整个项目并生成新 Claim。发现旁支风险时可以记录 observation，但不能把它替换为当前 Claim 的确认结果。

### 2.7 Deterministic Validator

确定性验证器检查 Schema、源码引用、调用帧连续性、参数与主体绑定、状态一致性以及 evidence ceiling。它不能重做 Taint 的安全语义判断，也不能把 unresolved 自动提升为 confirmed。

### 2.8 Portfolio Merge / Report

Portfolio 层按语义根因而不是文本、标题或函数名去重。它保留两个 Detector 的 provenance，分别输出：

- `AuthorizationFinding`：语义成立且证据验证通过；
- `ReviewItem`：机制成立但政策、部署或外部语义仍未决；
- `RejectedRecord`：Claim 已被反证或结构验证失败。

严重性评估发生在 finding 成立之后，不参与候选筛选。

## 3. 授权风险机制的暂定枚举

本版本只冻结 Claim 可表达的四种偏离维度，不冻结它们已经构成最终 GT taxonomy：

1. `principal_binding`：权限检查主体与实际行使控制权或承受效果的主体发生偏离；
2. `authorization_basis`：实现接受的身份、角色、能力、签名、资格或来源不能为该控制权提供相应依据；
3. `scope_or_context`：授权被用于超出对象、额度、时间、次数、身份域、调用链或交易边界的效果；
4. `enforcement`：有独立依据的授权约束没有在相关入口、子步骤、状态更新或 decision consumer 中得到贯彻。

`escape`、`blocked`、`mixed` 是与机制正交的方向；`semantic_direct`、`relational_consistency` 是发现路径，也不属于风险类别。

## 4. Claim v2 与历史 Claim v1 的关系

实验 27 的 `authorization-claim-v1` 已冻结，不回写。本实验另开 `authorization-risk-claim-v2`，原因是以下变化已经改变语义：

- 明确区分 source fact、derived fact、hypothesis 和 unknown；
- 增加四种 `mismatch_dimension`；
- 允许 `mixed` 方向；
- Effect/Decision 通过 Catalog 引用而不是由 Claim 自造另一套 Sink 结论；
- 增加 `open_obligations` 和多个 `benign_hypotheses`；
- 预期授权明确标为可证伪假说，而不是 Detector 已确认政策。

`AuthorizationRiskClaim` 是 Detector 的返回值类型，不是独立 Agent、独立推理步骤或最终 Finding。

## 5. 统一认识状态

关键语义陈述使用：

```text
SemanticAssertion {
  statement
  epistemic_status: source_fact | derived_fact | hypothesis | unknown
  evidence_refs[]
  derivation?
}
```

必须遵守：

- `source_fact` 只能来自精确源码；
- `derived_fact` 必须说明确定性推导来源；
- Detector 提出的 expected relation 必须是 `hypothesis`；
- 没有证据的字段使用 `unknown`，不能用空字符串伪装事实；
- Taint 可以把假说升级为 supported，但必须保存所用证据。

## 6. 版本与变更规则

- 可选展示字段、文案澄清和不改变语义的 normalizer 修复，可以记录 revision；
- 新增必填字段、改变枚举含义、改变阶段职责或去重身份，必须另开接口版本；
- 历史实验 27、44、50 的请求、输出和哈希保持冻结；
- 后续 `RiskClassSpec` 只能引用本接口，不能把类别特判写回共享事实层；
- 当前冻结不等于四类 taxonomy 已通过全量 GT；分类审计必须另行完成并保留人工 Review。
