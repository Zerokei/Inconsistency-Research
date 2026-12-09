# Principal Binding Detector 路线 v4：移出 Malt 时间工作流案例

状态：用户确认的 scope revision。它继承 v3 的全部历史身份与分阶段原则，只改变未来 Detector 的目标路由；不回写 GT、正式分类或实验 53–56 的冻结结果。

## 决定

`malt-m5 / M-05` 不再作为 Principal/Binding Replacement Detector 的正例候选，转交未来的 `workflow_temporal_invariant` Detector。

这不是排除漏洞，也不是把 Malt 当作合法负例。Malt 仍保留在正式 GT 中；实验 54–56 已经运行过它的事实和指标保持原样。

## 为什么移出

`bondToAccount(account, amount)` 的局部事实只能证明：

```text
guard key      = msg.sender
position owner = account
msg.sender 与 account 可以分离
```

它不能单独证明绑定错误，因为两种政策都合理：

- caller-level policy：限制出资/发起者，检查 `msg.sender`；
- position-level policy：限制仓位在同一区块反复变化，检查 `account` 或稳定的 position key。

确认漏洞需要额外组合 `bondToAccount → unbond`，证明两条入口修改同一个仓位、在同一区块使用不同 `lastBlock` 键，并继续检查 epoch snapshot 与奖励计算影响。这已经超出“同一授权槽中的一个主体表达式被替换”的原子边界。

因此，当前 Binding Replacement Detector 可以把 `caller/account` 分离记录为中性事实，但不得仅凭该事实输出 Malt 风险 Claim。

## v4 当前目标

当前目标从 v3 的 10 个语义家族、8 个项目、14 条记录调整为 **9 个语义家族、7 个项目、13 条记录**：

### PB-0：3 个家族

- Ethena M-01；
- Lens M-08；
- TraitForge M17。

### PB-1：新增 2 个家族，累计 5 个

- TraitForge H6：配置执行者与实际 owner guard 的主体关系；
- Olas H-02：实际来源 provenance 与配置期望来源的关系。

PB-1 不再包含 Malt，也不再把 `cross_entry_subject_key` 当作本 Detector 的必备能力。

### PB-2：新增 2 个家族，累计 7 个

- BendDAO H-07；
- Vault H-04。

### PB-3：新增 2 个去重家族，累计 9 个

- Vader USDV origin family；
- Vader VADER origin family。

Vader 的六条登记记录仍只对应两个语义家族，不能扩大主指标分母。

## Malt 的后续 Detector 交接条件

未来 `workflow_temporal_invariant` Detector 至少需要表达：

```text
entry 1: bondToAccount(S, A)
  guard key = S
  effect    = position[A] increases

entry 2: unbond() called by A
  guard key = A
  effect    = position[A] decreases

context:
  same block / optionally one transaction
  S and A may be separately controlled contracts

candidate invariant:
  protected transitions over the same position must share one temporal guard domain

downstream closure:
  _updateEpochState -> averageBondedValue -> RewardThrottle
```

该 Detector 必须分别给出：

- `mechanism_status`：跨入口 guard 是否可被分裂身份绕过；
- `policy_status`：保护对象究竟是 caller 还是 position；
- `activation_status`：受控合约编排、epoch 时点和部署关系；
- `impact_status`：快照与奖励计算影响是否由源码、模拟或链上事实确认。

在这些事实不足时应保留 `conditional`，不能为了命中 Malt 把“guard key 与 effect subject 不同”直接定义成漏洞。

## 历史结果解释

- 实验 54 的 5/5 candidate gate 仍是当时冻结范围下的历史结果；
- 实验 55、56 的 Malt 请求、输出、失败和 token 统计不变；
- 实验 56 中 `conditional / unknown` 的 Malt 输出，按 v4 边界视为合理的 evidence-ceiling 结果，而不是当前 Detector 的 FN；
- v4 是未来开发范围投影，不追溯缩小历史实验分母，也不把 Gate 改写为通过。
