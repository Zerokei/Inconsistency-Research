# 实验60：Atomic Binding Replacement Detector v1 冻结报告

## 结论

实验57–59的三条 lane 已统一为一个可确定性运行的 **Atomic Binding Replacement Detector v1**。统一不是简单汇总表：三条 lane 现在共享同一输入、同一 relation index、同一 Claim/Candidate 接口，并且对每个项目同时执行，不再根据已知案例预选 lane。

v1 在7个已有 IR 分析单元上生成1,120条完整候选，已知8个development语义家族全部保留，投影12/12条登记GT记录。实验57–59的冻结语义结果可离线归一为8/8目标confirmed、8/8合法对照refuted、误报0。本实验没有调用模型，因此这些数字不是一次新的统一E2E验证，也不是未见项目上的recall/precision。

## 冻结内容

Detector v1 固定了四层接口：

1. IR v4 与 principal slot index 作为静态输入；
2. 一个中性的 binding relation index；
3. 三条并行候选 lane；
4. 统一 Claim v2 与 Candidate v1 输出。

下游同时冻结 Verdict v1 的字段语义，但 Task Builder/Taint 不属于静态 Detector 本体，本轮不生成新模型任务。

三条 lane 为：

| lane | 作用 | 当前候选 |
|---|---|---:|
| `principal_binding_contrast` | 同一 consumer/authority/state-key slot 的主体绑定对照 | 1,100 |
| `effect_subject_entitlement` | 实际效果主体与源码权益主体对照 | 16 |
| `ambient_origin_effect_subject` | 环境 `tx.origin` 与 caller-scoped 效果主体对照 | 4 |

Claim v2 解决了一个真实接口缺口：实验54的 Claim v1 Schema 只枚举前三种 carrier，无法合法表达实验58/59后来新增的两种 carrier。统一版保留原 claim identity 和源码证据，只把 schema/origin 投影到完整的五种 carrier 范围。

Verdict v1 则将实验59仍有歧义的 `effect_reachability` 改名为 `unauthorized_effect_reachability`，明确它判断的是风险效果，而不是正常业务效果是否物理可达；两个方向谓词继续独立表达。

## 统一运行结果

| 分析单元 | principal | effect-subject | ambient-origin | 合计 |
|---|---:|---:|---:|---:|
| `pb53-73b6…` | 20 | 0 | 0 | 20 |
| `pb53-163d…` | 70 | 0 | 0 | 70 |
| `pb53-4757…` | 70 | 0 | 0 | 70 |
| `pb53-258d…` | 4 | 0 | 0 | 4 |
| `pb53-6de7…` | 16 | 8 | 0 | 24 |
| `pb53-9c2f…` | 53 | 8 | 0 | 61 |
| `pb53-1665…` | 867 | 0 | 4 | 871 |
| **总计** | **1,100** | **16** | **4** | **1,120** |

没有使用Top-K，也没有候选截断。Vader分析单元的principal lane超过原512条软阈值，全部867条仍被保留。这个结果揭示了统一后最主要的工程问题：窄 lane 能把特定关系压缩到4条，但宽 principal lane 仍会把同签名/同slot的组合全部交给下游。

这不妨碍冻结Detector的语义边界，但意味着不能直接把1,120条候选全部交给Luna，也不能用窄lane覆盖目标的事实来删除宽lane尾部。后续需要独立的任务调度和跨lane支配关系实验。

## Development与历史回放

统一候选集恢复：

- `principal_binding_contrast`：4/4家族；
- `effect_subject_entitlement`：2/2家族；
- `ambient_origin_effect_subject`：2/2家族；
- 合计8/8家族、12/12登记记录。

历史语义回放：

- 目标confirmed：8/8；
- 合法对照refuted：8/8；
- 合法对照误报：0；
- 新模型调用：0。

这些家族全部参与过实验54–59的规则开发。历史语义结果来自不同版本的任务和Prompt，本轮只做方向谓词与状态的确定性归一，不能把8/8称为统一Detector v1的独立E2E检出率。

## 范围

Detector v1 只处理 `replace`：同一原子授权关系的主体绑定被另一主体替换。它明确不处理：

- 完全缺失授权覆盖；
- 额外约束或额外授权；
- 依赖跨入口/跨交易时序的不变量。

因此 Ethena M-01 与 Malt M-05 仍分别路由到 Coverage Omission 和 Workflow/Temporal Detector；二者保留GT且不计合法对照。

## 下一步

Detector v1 的定义和静态输出已经可以冻结。下一步不应再改三条lane来拟合当前8案，而应建立未参与开发的独立验证cohort，并在模型调用前先解决两个任务组织问题：

1. 定义跨lane的等价/支配关系，使窄lane可以优先派发，但不能无证明删除宽lane信息；
2. 给大项目设置可继续展开的批次预算，测量candidate recall、任务数与Luna成本，而不是重新采用不可逆Top-K。

本实验未修改GT、数据集、分类、网页或实验57–59。
