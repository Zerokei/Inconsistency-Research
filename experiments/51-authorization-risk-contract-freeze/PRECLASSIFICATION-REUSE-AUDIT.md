# GT 预分类复用审计

## 1. 结论

此前的分类成果足以作为新一轮形式化预分类的底稿，不需要重新从零理解全部 GT。

最有价值的入口是 `misc/writing/semantic-preclassification.json`：它以 `(case_id, finding_id)` 为单位覆盖 173 条记录、153 个去重 finding、117 个 classified case。虽然该文件绑定 registry 202，但与当前 registry 203 的 finding 身份逐项比较为：

```text
current = 173
prior   = 173
missing_from_prior = 0
stale_in_prior     = 0
```

因此可以继承身份和人工语义分析；但由于 manifest SHA 已从 `4a254c…bb2a` 变为 `05eaa9…64f9`，旧文件不能替代当前源码哈希、范围和引用核验。

## 2. 可以直接复用的字段

旧预分类每条 finding 已提供：

| 旧字段 | 新体系中的用途 |
|---|---|
| `case_id + finding_id` | 稳定 GT 身份 |
| `control_direction` | `direction` 的初始人工 Oracle |
| `protected_state_or_effect` | protected object/effect 候选 |
| `rightful_controller` | authority holder / expected principal 候选 |
| `authorization_basis` | expected authorization hypothesis 的人工底稿 |
| `effective_actor` | caller/effective subject 候选 |
| `concrete_effect` | Effect/Decision 与影响描述 |
| `rationale` | 分类依据与合法边界线索 |
| `confidence` | 旧人工判断成熟度，仅用于复核排程 |
| `old_categories` | 业务场景和 witness pattern 标签 |

这些字段已经覆盖 `AuthorizationRiskClaim` 的大部分语义槽位。下一轮工作应当是关系机制映射和证据重绑，不是重新阅读 173 条 finding 后重写摘要。

## 3. 不能直接继承为新主类的字段

### 3.1 `primary`

旧 `primary` 的六个主要取值描述的是受保护控制对象或 DeFi 业务关系：

| 旧主类 | 记录数 | 新体系中的推荐用途 |
|---|---:|---|
| `ownership_consent` | 41 | 业务/保护对象分层标签 |
| `governance_control` | 83 | 业务/保护对象分层标签 |
| `issuance_credential` | 15 | 业务/保护对象分层标签 |
| `trusted_source` | 14 | 业务/保护对象分层标签 |
| `delegated_execution` | 10 | 业务/保护对象分层标签 |
| `relation_only` | 10 | 发现路径和证据形态标签 |

它们不能直接替代 `principal_binding / authorization_basis / scope_or_context / enforcement`，因为前者回答“保护什么控制关系”，后者回答“授权关系的哪个组成部分发生偏离”。

### 3.2 `relation_only`

`relation_only` 不是风险机制。它说明五种语义对象分类无法自然表达，必须通过跨函数、跨合约或跨路径关系恢复约束。下一轮应迁移为：

```text
discovery_path = relational_consistency 或 both
```

并为每条记录另外确定真正的 `primary_risk_class`。

### 3.3 `secondary`

旧 secondary 表示同一 finding 中另一项可独立定位的控制对象缺口。它可以保留为业务语义标签，但不能自动当作第二个形式化风险机制。

### 3.4 `confidence`

它是旧人工预分类的置信度，不是 Detector 置信度、Taint verdict 或 evidence ceiling。

## 4. 其他既有成果的复用方式

### `datasets/ac_categories.json`

当前包含 17 个活跃的用户确认分类。它们适合：

- 作为 surface pattern / witness family；
- 对每个新风险类别做业务多样性抽样；
- 检查一个类别是否只拟合某一种函数形态。

它们不适合直接作为新的互斥风险机制主类。分类是 case-level 上下文，多 finding case 会把标签带到该案全部 finding，必须回到 finding 级映射。

### `authorization-essence-sampling.md`

可复用为总定义的正向压力测试，尤其是：

- escape 与 blocked 的双方向；
- 状态转换不能只理解为成功写入；
- 授权政策不能等同于任意业务正确性。

### `authorization-definition-excluded-review.md`

可复用为边界负例和准入门：

- 授权相关性；
- 独立政策证据；
- finding 级因果性；
- 可达性；
- 威胁模型。

排除集不能整体作为 clean negatives；缺源码和项目方不认可的案例只用于边界分析。

### 实验 12

Quick-5 的 8 条 canonical GT 和负控可复用为关系 witness 与合法近邻素材，但全部属于已暴露 development，不得作为新 taxonomy 或 Detector 的独立验证集。

### 实验 14

`authorization-path-v1` 已证明可以表达 26/26 个 canonical GT。它的调用帧、主体、对象、效果、预期/实际关系、前置条件、合法边界和 evidence ceiling 应继续作为 Claim/TaintTask 的结构基础；失败的是 source-only recovery，不是表示能力。

### 实验 27

它已冻结语义直判与关系一致性两个独立 Detector 及 `authorization-claim-v1`。本实验的 Claim v2 是其明确后继，不能把 v1 原地改写。

### 实验 44 与 50

- 实验 44 的 Authorization IR v4 是当前共享静态事实基线；
- 实验 50 的查询服务表明主体绑定、writer/reader、跨入口序列和角色分离证据可以程序化恢复；
- 实验 50 的低判断效果说明下一轮应按风险类别逐类定义 Taint 规则，而不是继续扩张同一通用 Prompt。

## 5. 推荐的下一轮转换，而非重新分类

下一轮应为旧 173 条记录增加一个并列的研究映射，不修改正式 GT：

```text
FormalRiskMapping {
    case_id
    finding_id

    legacy_semantic_class
    legacy_surface_categories[]

    primary_risk_class
    secondary_risk_classes[]
    discovery_path
    direction

    evidence_ceiling
    cross_contract
    cross_transaction
    dynamic_payload
    deployment_dependency

    mapping_rationale
    review_status
}
```

具体步骤：

1. 自动继承稳定身份、旧类、方向和六个语义角色字段；
2. 人工只裁决四种新 `risk_class`、发现路径和边界标签；
3. 对 `relation_only`、medium confidence、候选 `eligibility_policy` 和 excluded 边界优先复核；
4. 冻结分类后再选择第一个类别的开发集、冻结验证集、合法近邻和跨类别哨兵集；
5. 不在分类尚未完成时修改 Detector 或 Taint Prompt。

## 6. 当前最值得保留的争议集合

旧审计已经标出了不应被静默消解的边界：

- `eligibility_policy` 候选：它可能是授权依据/贯彻偏离，也可能只是业务资格；
- 10 条 `relation_only`：需要从发现路径重新落到具体风险机制；
- medium confidence 记录：政策依据或业务身份仍有推断；
- excluded 中的授权生命周期、额度和可信管理员边界：只能作为反例压力测试，不能自动重新纳入。

这些集合应当成为新预分类 Review 的优先队列，而不是立即创建新的顶层类别。
