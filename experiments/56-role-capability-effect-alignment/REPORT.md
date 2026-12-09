# 实验 56：Role–Capability–Effect Alignment 验证报告

## 结论

冻结验收门失败，但实验验证了角色错位方法的主要价值：五条合法近邻全部被正确排除，误报为 0；五条目标中四条被判为授权风险，其中三条同时给出了冻结 Oracle 要求的精确方向。Malt M-05 在冻结评测中仍是失败项；后续用户复核确认其局部 caller/account 绑定存在两种合理政策，完整确认依赖跨入口时间不变量，因此它已从未来 Principal/Binding Detector 范围移出，不再解释为该 Detector 的真实漏报。

因此，Role–Capability–Effect Alignment 可以作为 Taint 的通用判断骨架，但尚不能单独覆盖以时间顺序、状态键域和跨入口工作流为核心的风险。下一版应增加通用的 `Protection Invariant / State-Key Domain / Transition Sequence`，而不是加入 Malt 专案规则。

## 范围与隔离

- registry：203；`datasets/manifest.json` SHA-256 `05eaa9e...564f9`；
- 样本：实验 55 冻结的五个目标与五个配对合法近邻；全部是已知 development 样本；
- 单位：Oracle 选中的一条原子关系；本实验不测自动 Detector recall；
- 模型输入：冻结 Claim、登记 buggy source/IR、角色包与中性查询接口；不含案例名、finding、target/control 标签或期望答案；
- 模型：`gpt-6-luna / high`，单并发，每任务一个语义回合，零语义重试；
- 原始模型回合、失败、查询和哈希均保留，不修改实验 55、GT、分类或数据集。

## RA-0：零模型表达门

RA-0 通过：

- 10/10 role packet 结构完整；
- 10/10 保留基础 Claim 的全部 Effect 引用；
- 220 个角色包源码引用全部在登记范围内；
- 10/10 角色、capability、constraint 引用闭合；
- 0 个评估标签泄漏；
- 0 次模型调用。

构建期间门槛曾真实拦截两条 Effect 闭包不完整的 packet。修复方式是补齐实验 55 已绑定的同路径 Effect，而非降低校验要求。

## RA-1：Luna 判断结果

| 关系 | Arm | 模型结果 | 激活状态 | 严格结果 |
|---|---|---|---|---|
| Lens approve / Guardian 主体 | target | `confirmed / mixed` | `source_feasible` | 失败：Oracle 为 `escape` |
| Lens owner-side transfer | control | `refuted / none` | `not_applicable` | 通过 |
| TraitForge global approval key | target | `confirmed / blocked` | `source_feasible` | 通过 |
| TraitForge owner-keyed approval | control | `refuted / none` | `not_applicable` | 通过 |
| TraitForge owner / configured executor | target | `confirmed / blocked` | `requires_deployment` | 通过 |
| TraitForge owner setter | control | `refuted / none` | `not_applicable` | 通过 |
| Malt caller-keyed same-block guard | target | `conditional / unknown` | `requires_project_semantics` | 失败 |
| Malt self-bond equality | control | `refuted / none` | `not_applicable` | 通过 |
| Olas local relayer / remote source | target | `confirmed / escape` | `requires_deployment` | 通过 |
| Olas bridge-authenticated source | control | `refuted / none` | `not_applicable` | 通过 |

冻结指标：

- 目标授权状态与精确方向：3/5；
- 目标授权状态本身：4/5（只读解释指标，不改变冻结 Gate）；
- 合法近邻正确排除：5/5；
- 合法近邻误报：0；
- 二元 target/control 区分：9/10；
- 同一任务关系保持：10/10；
- activation status：9/10；
- 结构可评估输出：10/10；
- 总 Gate：`fail`。

## 两个严格失败的归因

### Lens：不是漏洞漏报，而是方向集合比 Oracle 更宽

模型正确恢复了：

1. `approve` 检查 `Guardian(msg.sender)`；
2. ERC721 同时允许 token owner 与 approved operator 执行；
3. transfer policy witness 检查的是 owner-side `from`；
4. caller 与 token owner 可以分离。

它给出了两个源码可行的 counterfactual：owner 开启、operator 关闭 Guardian 时可产生 `escape`；owner 关闭、operator 开启时会产生 `blocked`。所以输出 `mixed`，而冻结 Oracle 只接受 `escape`。这一条仍按冻结规则记失败，但它暴露的是单值方向评分不足：`mixed` 实际包含 Oracle 要求的 `escape`，并不是模型没有识别风险。

通用修复不是专案放宽，而是把方向改成集合或两个独立谓词，例如 `unauthorized_effect_reachable` 与 `authorized_effect_blocked`。

### Malt：冻结评测失败，后续判定为 Detector scope mismatch

模型已经恢复了完整机制：

- `bondToAccount(account, amount)` 的 guard 键是 sponsor caller；
- 仓位和后续 `unbond` 的主体是 `account`；
- 两个主体可分离；
- 同区块 bond/unbond counterfactual、`_updateEpochState`、`averageBondedValue` 和 `RewardThrottle` consumer 都进入了判断。

模型把 `_notSameBlock` 的保护域解释为“可能只是 sponsor 级限速”，要求额外项目政策。后续复核确认，这个 benign interpretation 不能仅凭 `bondToAccount` 的局部源码排除：限制 sponsor 与限制 position 都是合理设计，简单改成 `lastBlock[account]` 还可能允许第三方通过代为 bond 阻止 account 同区块 unbond。登记 finding 与原始报告能确认完整绕过，但这些外部语义没有进入 source-only 模型输入。

因此，Malt 不是应由当前原子 Binding Replacement Detector 直接确认的样本。它需要单独的 Workflow/Temporal Detector 显式表示：

```text
Protection Invariant
  protected sequence: bond(position) -> unbond(position)
  forbidden context: same block
  intended key domain: bonded position / account
  observed key domain: initiating caller per entry
  composition witness: two controlled contract identities in one transaction
  downstream effect: stale epoch snapshot -> reward calculation input
```

用户确认后的未来范围记录在[实验 52 路线 v4](../52-principal-binding-preclassification/ROADMAP-v4.md)。冻结实验 56 的 5 项 target 分母与 Gate 不追溯修改；仅未来 Detector 路由发生变化。

## 合法设计区分能力

五个合法近邻覆盖了不同的正常角色分工：owner/delegate、owner-keyed approval、administrator/configured executor、caller/account 运行时等式、relayer/authenticated source。模型全部正确拒绝，说明“加入角色错位风险”没有退化成“角色不同即漏洞”。关键区分事实是明确 delegation、运行时等式、配置管理边界和独立来源认证，而不是函数名或某个具体 modifier。

## 与实验 55 的描述性比较

同一五组关系下，实验 55 为目标机制与方向 2/5、完整确认 0/5、合法近邻 5/5、结构有效 8/10；实验 56 为严格目标 3/5、授权状态 4/5、合法近邻 5/5、结构有效 10/10。输入 tokens 为 991,323，对实验 55 的 988,104 增加约 0.33%。

这是两个独立模型运行的描述性比较，不是随机化消融，不能把全部增量因果归于角色包。但失败层已明显从“policy/effect 表达不足”收敛到一个方向评分问题和一个时间不变量判断问题。

## 运行完整性

- 10/10 回合开始并完成；0 模型重试、0 传输重试；
- 原始 metadata 为 8 `ok`、2 `failed`；两条失败都只是运行器要求角色表达式逐字相同；
- TraitForge 的 `address(NukeFund)` → `address(this)`，Malt 的表达式追加跨入口上下文，经原始输出、metadata、tool audit 哈希绑定后离线接纳；
- 两条离线恢复不修改任何语义字段，因此 Malt 在冻结 Gate 中仍按原始 `conditional / unknown` 计失败；后续范围投影不改写该历史结果；
- 49 次工具调用，2 次可恢复查询错误；
- token：991,323 input（680,192 cached）、28,401 output、14,042 reasoning output；
- 请求与 121 个原始/派生产物已写入 run inventory。

## 结论边界与下一步

本实验支持以下有限结论：在 Oracle 已选中关系且证据闭包足够聚焦时，显式角色—能力—效果表示可以稳定区分原子主体绑定风险与正常角色组合，且大幅缓解部署未知导致的过度弃权。按后续 v4 范围投影，四条仍属当前 Detector 的 target 均被判为授权风险；Malt 转交 Workflow/Temporal Detector，不作为该投影的正例或负例。

它不支持自动 Detector recall、未见项目泛化率或生产 precision 声明。下一步不应立即扩样，而应先做两个通用修复：

1. 把风险方向从单值改成可组合谓词；
2. 另建 Workflow/Temporal Detector，增加保护不变量、状态键域和跨入口序列表示，再用 Malt 与新的时间/流程型近邻验证。

冻结 Gate 保持失败，不回写 Oracle，不重跑本轮模型。
