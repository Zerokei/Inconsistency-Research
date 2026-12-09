# authorization-path-v2 设计草案

状态：历史设计草案，尚未冻结，已被本实验当前的分层实现取代为主入口。

本文件把静态事实与 expected authorization、policy delta 和漏洞方向放在同一 claim 中。后续实现已确认应先独立完成“第二层控制路径事实”，因此当前接口以 `schemas/control-path-facts-v1.schema.json`、`README.md` 和 `development/REPORT.md` 为准。本草案仅保留早期语义层讨论，不代表已实现或已验证的 Schema。

## 1. v1 的问题不是“写不下”，而是“结构留不住”

`authorization-path-v1` 已证明它能把现有案例写成完整的人类可读叙述。但 `relation`、`authority_basis`、参数绑定、状态前提和很多 effect 都以自由文本保存，因此两条表面相似的描述无法做可靠比较：

- `caller owns some position` 与 `caller owns the position referenced by this order`；
- `all submitted signers are recognized` 与 `at least one recognized signer approved`；
- `address matches` 与 `(sourceChain, address) matches`；
- `checked selector` 与 `executed selector`；
- `proxy has an allowance` 与 `caller may decide how that allowance is used`。

v2 不再以“能否写出一段正确的话”为充分标准。中心授权关系、身份绑定、生命周期和效果必须保留为机器可比较的结构；自然语言只负责解释。

## 2. 统一语义核

一条原子授权命题围绕一个执行请求 `q`：

```text
q = (requester, effective_subject, operation, objects, arguments)
```

在执行前状态 `σ` 与调用上下文 `κ` 中，请求经执行图 `G` 产生一组状态效果 `Δ`。统一表示分别记录：

```text
Expected(q, σ, κ, Δ)   预期授权条件
Observed(q, σ, κ, Δ)   实现实际执行的授权条件
```

`escape` 的核心差异是：实现允许请求产生敏感效果，但预期条件不成立。

```text
Exec(q, σ, κ, G) => Δ
∧ Sensitive(Δ)
∧ Observed(q, σ, κ, Δ)
∧ ¬Expected(q, σ, κ, Δ)
```

`blocked` 的核心差异是：预期允许的请求无法通过实现中的授权条件或已被错误消费的控制状态到达应有结果。

这个语义核不把 owner、signer、allowance、initializer、vault 或 bridge 写进定义；这些都只是具体 predicate、authority instrument、effect 和 execution episode。

## 3. v2 的六项一般化升级

### 3.1 身份与角色分离

同一个地址可同时承担多个角色，不同地址也可能共同构成一个授权主体。每个 principal 记录：

- `roles`：`requester`、`effective_subject`、`decision_authority`、`executor`、`capability_holder`、`affected_subject`、`beneficiary`、`attester_or_source`、`callee` 等；
- `identity`：地址表达式及其命名空间和 domain；
- `derivation`：该身份如何由参数、状态、转发上下文或跨链消息得到。

关键变化是明确区分：

- **execution capability**：技术上能完成调用或资产转移；
- **decision authority**：有权决定这一次操作的对象、参数、时机和受益人；
- **authorization evidence**：用来证明本次决定已获授权的签名、登记、状态或事实。

因此，principal 不能只被理解为裸 EVM 地址。跨链场景中的有效身份可能是 `(domain, address)`，签名场景也可能是满足阈值的地址集合。

### 3.2 结构化授权谓词

`expected_authorization.relation` 与 `observed_authorization.relation` 升级为 predicate tree。逻辑节点至少支持：

- `all`、`any`、`not`；
- `threshold`；
- 比较与集合关系：`eq`、`neq`、`lt/lte/gt/gte`、`member_of`；
- 关系原子：`owns`、`controls`、`registered_for`、`delegated_for`、`trusted_for`、`consented_to`；
- 状态、时间、路径、来源与 effect-delta 原子；
- `same_binding`：鉴权所检查的值与最终执行所使用的值必须相同。

predicate 的 operand 引用 principal、protected object、request field、context field、pre-state、effect 或 literal，而不是把整个条件藏在字符串中。

expected 与 observed 之间另有显式 `policy_delta`，只描述准确差异：缺失节点、弱化 operator、替换 operand、错误 binding、过期 authority、绕过路径或额外阻断。

### 3.3 多对象、多效果

`protected_object` 与 `effect` 都改为数组。每个 effect 标记：

- `protected_transition`：授权命题直接保护的转换；
- `authorization_artifact_change`：allowance、role、initializer、registry、delegation 等授权状态变化；
- `consequence`：后续阻断、会计污染、资产流失等结果。

这可以避免把“攻击者取得角色”“一次性初始化被消费”“合法管理路径随后回滚”压成一个 before/after 句子，也避免把经济后果误当成授权根因。

### 3.4 授权生命周期与行使方式

authority instrument 记录：

- grant、activation、use、consume、revoke、expire、stale；
- grantor、holder、controller；
- operation/object/parameter/beneficiary/domain/time/path scope；
- 它提供的是 capability、decision authority 还是 authorization evidence；
- 它依赖哪些当前状态，哪些状态变化应使其失效。

claim 另有 `exercise_profile`：一次性、可重复、有界次数、持续能力或未知；并记录窗口、重置和撤销条件。它不改变“是否越权”的定义，但保留用户提出的一次性与反复调用之间的风险差异。

### 3.5 执行图，而不是单一线性调用链

执行表示由三层组成：

1. `episodes`：交易、部署初始化、跨链消息或后续交易；
2. `frames`：每个 episode 内的外部入口、内部调用、call/delegatecall/callback 和 state effect；
3. `edges`：call、delegate、callback、data flow、state dependency、cross-chain delivery、happens-before、next-transaction。

普通单交易调用链仍是这个图的退化形式。一次性初始化抢占、治理入口被后续阻断、撤销后仍可使用的 delegation，以及跨链来源身份，都不再需要伪装成一条线性 trace。

### 3.6 类型化证据

证据不再强制假装来自登记的本地 Solidity。每个 evidence anchor 明确区分：

- `registered_source`；
- `external_contract_semantics`；
- `standard_semantics`；
- `report_or_poc`；
- `deployment_fact`；
- `project_semantics`；
- `explicit_assumption`。

每条证据记录精确位置、哈希（若适用）、支持的结构节点和 certainty。`evidence_ceiling` 继续限制结论强度。动态外部调用没有登记实现时，可以准确表示“这里需要外部合约满足某语义”，而不是遗漏该帧或把它冒充为本地源码事实。

## 4. 建议的 claim 轮廓

以下只是字段轮廓，不是冻结 JSON Schema：

```text
claim
├── request
│   ├── requester_ref / effective_subject_ref
│   ├── operation
│   ├── object_refs
│   └── fields[]
├── principals[]
│   ├── roles[]
│   └── identity { namespace, domain, expression, derivation }
├── protected_objects[]
├── effects[]
├── authority_instruments[]
│   ├── semantic_role
│   ├── scope
│   └── lifecycle
├── authorization
│   ├── predicate_nodes[]
│   ├── expected_root
│   ├── observed_root
│   └── policy_delta[]
├── execution_graph
│   ├── episodes[]
│   ├── frames[]
│   └── edges[]
├── exercise_profile
├── preconditions[]
├── benign_boundary
├── evidence[] / evidence_ceiling
└── assumptions / uncertainties / missing_evidence
```

## 5. development 样本如何支持这些升级

逐案证据见 `evaluation/design/schema-development-review-v1.json`。六项要求在 13 条 development finding 中的出现次数为：

| 要求 | 样本数 |
|---|---:|
| 结构化授权谓词 | 11 |
| 身份与角色分离 | 7 |
| 授权生命周期与行使方式 | 6 |
| 执行图 | 6 |
| 多对象、多效果 | 4 |
| 类型化证据 | 2 |

因此它们不是针对某一 finding 补的字段。v2 明确禁止新增 `allowance`、`initializer`、`signer`、`migration`、`order`、`lock`、`vault` 或 `chain whitelist` 等专案字段。

## 6. 冻结前仍需完成的工作

1. 把上述轮廓落实为 JSON Schema，并为 predicate term/operator、effect role、episode/edge 和 evidence type 给出封闭语义。
2. 用 13 条 development finding 编写 v2 Oracle，同时把实验 14 的 26 条迁移为 regression Oracle。
3. 检查核心关系是否仍只存在于 summary 字符串；若是，Schema 尚未完成。
4. 冻结 Schema、编码规则、评分规则和 39 条 legacy/development Oracle。
5. 冻结后才编写 13 条 post-freeze validation Oracle；若必须新增字段、enum 或改变字段语义，v2 判失败并另开 v3。

当前 validation 样本在选择阶段做过语义与来源筛查，因此它们是 **post-freeze validation**，不是严格意义上的 blind case discovery。最终报告不得把它们描述成完全未见样本。
