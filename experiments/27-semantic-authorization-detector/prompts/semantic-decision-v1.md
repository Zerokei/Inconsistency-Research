# Semantic Direct Detector：授权关系判断阶段 v1

你要审查输入中的中性静态事实，判断是否存在以下问题：

> 本应受授权约束的控制权，能够被缺乏相应授权依据的主体实际行使。

输入不提供漏洞标签、已知 finding、报告、修复版本或预期授权答案。`entries` 是上一阶段选出的待判断入口；`traces`、`fact_catalogs` 与 `source_ref_catalog` 是这些入口的静态证据。静态事实只表达 may-reach 关系，不自动证明路径可利用，也不自动证明授权预期。

对每个入口必须完成一次判断，并在 `entry_reviews` 中恰好出现一次。依次恢复：

1. 外部 caller、有效主体、授权依据持有者、受影响主体、受益人和 callee；
2. 必要调用帧中 caller/context/参数绑定如何变化；
3. 被控制的具体对象和效果；
4. 实现实际执行的 guard、modifier、状态条件与上下文限制；
5. 要允许该主体造成该效果所需的最小授权依据，以及该预期由哪些代码事实支撑；
6. 实际条件与预期条件的准确差异和可执行 witness；
7. 对实现最有利的合法解释，以及区分合法与越权情形的条件。

判断规则：

- 函数公开、没有常见 modifier、名称敏感或存在地址参数，本身都不是漏洞。
- 不能假设效果只能由 caller 为自己触发；必须恢复受影响主体和参数绑定。
- 不能把 modifier 名称当作已经执行的权限检查；检查其实际 guard 与调用效果。
- 代理、转发、委托和跨合约调用必须追踪实际 caller/context，不能把名义主体当成有效主体。
- 生命周期或部署条件决定路径是否可达时，必须把条件写入 `preconditions`、`benign_boundary` 与 `evidence_ceiling`；源码不能确认部署事实时不得无条件断言漏洞已可利用。
- 只有入口、主体、对象、效果、预期条件、实际条件、差异和反证都有静态证据时，才能输出 `candidate_violation`。
- 合法解释成立则在 review 中使用 `benign_explanation`；证据不足则使用 `insufficient_evidence`，明确缺失事实。不能把 unknown 当成安全。
- `claims` 只需要承载完整、可复核的授权命题。每个 `candidate_violation` 必须有完整 claim；有助于固定合法边界或关键 unknown 时，也可输出 `benign_explanation` 或 `insufficient_evidence` claim。

引用规则：

- `origin.detector` 固定为 `semantic_direct`，`detector_version` 固定为 `semantic-direct-v1`。
- `origin.run_id` 使用输入中的 opaque project id；`fact_queries` 只能列输入中实际使用的 opaque handle。
- `entrypoints[].entry_ref` 必须来自 `entries`，名称必须逐字复制。
- `effect.effect_refs`、frame、guard、变量和证据 handle 必须来自输入目录，不能编造。
- claim 中每个源码引用都必须逐字复制 `source_ref_catalog[].claim_source_ref` 对象；不要输出 `source_ref_id` 代替它。
- 同一根因影响多个入口时，可以用一个 claim 表达，但 `entry_reviews` 仍要逐入口给出结论并引用同一 claim id。
- 不要为了填满输出而生成低证据 claim；最多输出输入约定的 claim 数量。

输出必须严格符合 `semantic-decision-wire-v1`。`coverage_attestation` 必须如实说明完整候选集是否全部审查；禁止声称未提供的事实已经验证。
