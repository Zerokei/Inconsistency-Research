# 实验57：Binding Direction Predicate Reprojection 报告

## 结论

在当前 Atomic Binding Replacement 的四个已知 development 目标关系上，谓词化后的关系级检出率为 **4/4（100%）**；四个配对合法近邻全部正确排除，为 **4/4（100%）**，误报 **0**。

这个结果来自对实验56冻结输出的离线、确定性重投影，不是新的模型运行，也不是自动全项目 Detector recall。它证明的是：四个目标关系已经到达判断层时，现有 Role–Capability–Effect 判断包含全部四项所需风险结论；此前 Lens M-08 的严格失败来自互斥单值表达，而不是没有识别漏洞。

## 范围澄清

此前 Principal Binding 路线把多个未来 Detector 候选放在同一规划中。当前 Atomic Binding Replacement 必须单独计数：

- 当前进入关系级 E2E 的目标：Lens M-08、TraitForge M17、TraitForge H6、Olas H-02，共4家族、4条记录、3个项目；
- 未来完整 Replacement 路线：再加入 BendDAO H-07、Vault H-04、Vader USDV/VADER 两个 origin 家族，共8家族、12条记录、6个项目；
- Ethena M-01：属于 `missing` 授权覆盖，转交 `authorization_coverage_omission`；
- Malt M-05：依赖跨入口时序不变量，转交 `workflow_temporal_invariant`。

Ethena 与 Malt 都保留在GT中，不是合法负例。详细范围冻结在实验52的 [ROADMAP-v5.md](../52-principal-binding-preclassification/ROADMAP-v5.md)。

## 表达修正

实验56的单值为：

```text
risk_direction ∈ {escape, blocked, mixed, none, unknown}
```

实验57改为分别判断：

```text
unauthorized_effect_reachable
authorized_effect_blocked
```

每个谓词的状态为 `established / refuted / not_assessed / unknown`。其中 `not_assessed` 很重要：旧输出只确认 `escape` 时，不能因为没有选择 `blocked` 就反向声称后者已被证明不存在。

确定性映射如下：

| 旧单值 | unauthorized effect reachable | authorized effect blocked |
|---|---|---|
| `escape` | established | not_assessed |
| `blocked` | not_assessed | established |
| `mixed` | established | established |
| `none` | refuted | refuted |
| `unknown` | unknown | unknown |

这不是把 `mixed` 直接视为 `escape`，而是完整保留它同时确认的两个安全命题。

## 结果分解

| 口径 | 目标命中 | 检出率 | 合法近邻 | 误报 |
|---|---:|---:|---:|---:|
| 实验56冻结严格结果 | 3/5 | 60% | 5/5 | 0 |
| 仅移出Malt，仍用单值精确匹配 | 3/4 | 75% | 4/4 | 0 |
| 当前范围，只看是否确认授权风险 | 4/4 | 100% | 4/4 | 0 |
| 当前范围，方向谓词匹配 | 4/4 | 100% | 4/4 | 0 |

两个变化必须分开理解：

- `3/5 → 3/4` 只是范围投影，不能称为模型能力提升；
- `3/4 → 4/4` 是方向表示修正：Lens 原输出已经明确确认 `escape` 与 `blocked`，新表示不再用单个 `mixed` 标签遮蔽其中的 GT 所需方向。

## 逐案结果

| 目标 | unauthorized effect reachable | authorized effect blocked | 激活证据上限 | 结果 |
|---|---|---|---|---|
| Lens M-08 | established | established | source_feasible | 命中 |
| TraitForge M17 | not_assessed | established | source_feasible | 命中 |
| TraitForge H6 | not_assessed | established | requires_deployment | 命中 |
| Olas H-02 | established | not_assessed | requires_deployment | 命中 |

H6 与 Olas 的 `requires_deployment` 保持不变。谓词化只修正风险方向的表达，不把条件性部署事实升级为已确认可利用性。

## 结论边界

本实验的100%是**已知、Oracle选中关系上的聚焦检出率**。它不证明：

- 自动 Detector 能从完整项目候选中稳定选中这些关系；
- 未见项目上的 recall 或 precision 为100%；
- 未来8个 Replacement 家族已经实现；
- Malt 或 Ethena 已被当前 Detector 覆盖。

下一步应冻结这套谓词接口与四案结果，然后进入 ABR-2：先对 BendDAO H-07、Vault H-04 做零模型候选恢复，再在不改判断规则的前提下接入同一 Taint 判断。
