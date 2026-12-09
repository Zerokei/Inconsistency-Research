# Atomic Binding Replacement Detector v1

## 检测边界

Detector v1 只生成以下原子命题：同一项敏感控制关系中，本应保持一致的主体绑定被另一个主体绑定替换，并且二者在可行执行中可能分离。

形式化接口为：

```text
Candidate = <Project, Lane, ConsumerSlot, ObservedBinding,
             CompetingBinding, ControlledContinuation,
             SeparationCondition, BenignHypotheses, Evidence>
```

其中 `delta_kind = replace`。下列问题不属于本 Detector：

- `missing`：某条路径完全缺少授权覆盖；
- `extra`：额外授权或额外限制；
- `cross_entry_temporal`：需要跨入口、跨交易或时序状态不变量才能成立。

因此 Ethena M-01 仍交给 `authorization_coverage_omission`，Malt M-05 仍交给 `workflow_temporal_invariant`。二者保留在 GT 中，不能作为本 Detector 的合法负例。

## 三条 lane

### 1. `principal_binding_contrast`

比较同一 consumer slot 的两个源码绑定。它包含三种 carrier：

- `call_formal`：同一 callee 形参在不同路径收到不同主体；
- `authority_reference`：同一入口使用不同 authority holder；
- `keyed_state_subject`：guard/update 使用的状态 key 与效果主体不同。

这条 lane 宽出，只证明存在值得验证的原子对照，不判断哪一侧是正确政策。

### 2. `effect_subject_entitlement`

比较敏感效果实际选择的 beneficiary/affected subject，与同一语义域中源码导出的 entitlement subject。候选必须具备外部可达入口、敏感效果、可由 caller 或公开参数控制的效果主体，以及共享对象根或共享领域证据。

### 3. `ambient_origin_effect_subject`

检查 `tx.origin` 是否被绑定到精确、合约限定的 internal consumer 地址槽；相同槽还必须有 caller-scoped 邻近绑定，并且该槽直接控制敏感状态或外部效果。它不是“看到 `tx.origin` 就告警”。

## 统一执行

```text
Authorization IR v4 + Principal Slot Index
                    │
                    ▼
        Neutral Binding Relation Index
                    │
          ┌─────────┼─────────┐
          ▼         ▼         ▼
   principal    effect     ambient
   contrast   entitlement   origin
          └─────────┼─────────┘
                    ▼
  authorization-binding-replacement-claim-v2
                    ▼
 atomic-binding-replacement-candidate-v1
                    ▼
        downstream Task Builder / Taint
                    ▼
 atomic-binding-replacement-verdict-v1
```

三条 lane 必须对每个输入项目同时运行。Detector 不读取 GT、报告、fixed source 或案例标签，不使用 Top-K，也不截断候选。候选量告警只影响后续调度决策，不能删除静态尾部。

## 版本化接口

- Claim v2 扩充了 `carrier_kind` 和 `fact_query_id`，修复实验54的 v1 Schema 无法表达 ABR-2/ABR-3 的问题；
- Candidate v1 显式记录 lane、稳定 candidate identity、分数/信号、原始 Claim 摘要和 lane metadata；
- Verdict v1 保留两个独立方向谓词，并将含义模糊的 `effect_reachability` 改名为 `unauthorized_effect_reachability`；
- `priority_score` 只是审计信息，不是跨 lane 可比较的统一风险分数；
- Detector 的终点是 Candidate。Task Builder、证据查询和 Taint 属于下游确认层，不得把 Candidate 数量直接当作漏洞数。

## 冻结限制

v1 的统一 development 回放包含 7 个 IR 分析单元、8 个语义家族和 12 条登记记录。它没有 fresh holdout，也没有重新运行模型。历史 8/8 目标确认与 8/8 合法对照排除只是对实验57–59冻结结果的确定性归一。

当前最明显的工程缺口是候选量：通用 principal lane 在 Vader 分析单元产生 867 条候选。v1 保留全部候选以保证定义稳定；任务调度、跨 lane 去重和成本压缩应在独立验证前另行设计，不能回写本版本的语义规则。
