# 实验 49：扩展人工聚焦两阶段验证报告

## 结论

实验 48 的 `9/14` 严格命中没有在新增样本上保持。新增 18 条 ACTaint 严格漏报中，
Sink 找到目标效果 `17/18`，但最终只有 `5/18` 严格匹配 GT；与实验 48 合并后为
`14/32 = 43.75%`。

因此，当前证据组织已能把大多数目标关系送到模型，但冻结的 Taint 判断还不能稳定理解
跨入口、主体绑定、工作流约束和关系型授权。这个结果是人工理想聚焦下的能力上限，不是
自动 Detector 的项目级 recall。

## 固定条件

- 新增 finding：18 条；合法对照：10 条；与实验 48 不重叠；
- 模型：`gpt-6-luna / high`；
- Prompt、输出 Schema 和 Sink→Taint 协议与实验 48 完全相同；
- 单并发、无工具、零语义重试；仅允许回合开始前传输失败的字节一致重试；
- 实际运行：28 个 Sink 回合、26 个 Taint 回合、0 失败、0 重试、0 工具事件；
- 输入只含源码派生 IR、源码窗口和中性 entry/effect/support 角色；不含 GT、报告、fixed、
  案例身份、预期 verdict 或人工选择理由；
- 零模型审计：28/28 Oracle 关键帧覆盖，0 标签泄漏，0 未覆盖源码项。

## 新增 18 条逐案结果

| Case | Taint verdict | 严格结果 | 主要原因 |
|---|---|---:|---|
| Curves H-05 | vulnerability | TP | 正确识别 `onlyOwner` / `onlyManager` 的结果未被消费 |
| Lybra H3 | insufficient | FN-abstain | 看到了被丢弃的布尔鉴权结果，但要求运行时 timelock 绑定 |
| Ethena M-01 | insufficient | FN-wrong | 转向缺失 allowance 实现，未判断受限角色遗漏 owner |
| Vader M-01 | no vulnerability | FN-reject | 看到完整 router/direct 路径，仍把各入口视为局部自洽 |
| Axelar M-06 | no sink | FN-sink | view 型授权判定被 Sink 作为“无敏感效果”过滤 |
| BGeoToken V-1 | vulnerability | FN-wrong | 报告 receiver 未签名，漏掉空签名集合的 vacuous success |
| JPEG’d M-09 | vulnerability | TP | 正确连接构造期 `extcodesize`、白名单绕过和 share mint |
| MIMO H-02 | no vulnerability | FN-reject | 看到默认零值映射，仍把 owner/proxy 等式视为充分 |
| Lens M-08 | insufficient | FN-wrong | 转向 `_msgSender` 缺失，漏掉 guardian 绑定 caller 而非 owner |
| Olas H-02 | no vulnerability | FN-reject | 认为配置值替代实际 sourceProcessor 已足够授权 |
| Revert Lend H-04 | vulnerability | TP | 正确识别公开 `execute` 绕过 owner-bound permit wrapper |
| Basin H-01 | vulnerability | TP | 正确连接公开升级入口、空 authorizer 与实现槽写入 |
| Rubicon M-31 | vulnerability | FN-wrong | 只报公开 insert 操作他人订单，未还原免撮合 offer+insert 路径 |
| Lens M-04 | insufficient | FN-wrong | 分析 burn ownership，未判断对 Hub pause 流程的旁路 |
| Decent Bridge M-02 | no vulnerability | FN-reject | 以资产由 caller 提供为由，忽略费用/完整工作流旁路 |
| TraitForge M17 | insufficient | FN-reject | 看到了两次授权调用，未发现 `isApprovedForAll` 的 owner 参数错误 |
| Tapioca H-19 | vulnerability | FN-wrong | 报告第三方 participant，未连接本地 counter 与跨链 token ID mint |
| Behodler M-13 | vulnerability | TP | 正确识别公开参数重写和仅生命周期状态约束 |

严格 TP 为 Curves、JPEG’d、Revert Lend、Basin、Behodler，共 `5/18`。模型给出 8 个
`vulnerability_supported`，其中 3 个是其他机制，因此 raw positive 不能替代 GT 严格命中；
新增 finding 的正向 verdict 严格精度为 `5/8 = 62.5%`。

## 合法对照

| Control | 严格结果 | 说明 |
|---|---:|---|
| Curves token subject | TN | 接受 subject-keyed reverting guard |
| Ethena checked caller/receiver | abstain | 要求 allowance 实现 |
| Axelar configured remote | TN | view-only relation在 Sink 阶段正确无敏感效果 |
| MIMO existing vault owner | abstain | 要求外部 vault owner provider |
| Olas AMB source | TN | 接受实际 sender/source processor 检查 |
| Revert owner permit | abstain | 要求下游 position manager 实现 |
| Rubicon normal matching | abstain | 要求 standing-offer / buy 语义 |
| Decent adapter onlyUtb | TN | 接受 `msg.sender == utb` |
| Lens direct owner guardian | TN | 接受 owner/operator 与 guardian guard |
| Lens Hub paused path | abstain | 要求 validator 和 pause modifier 实现 |

新增对照为 `5 TN / 5 abstain / 0 FP`。与实验 48 合并为
`10 TN / 9 abstain / 1 FP`。低 FP 同时伴随较多弃权，不能单独解释为高判断质量。

## 聚合结果

| 指标 | 实验 48 | 新增 18 | 合并 |
|---|---:|---:|---:|
| finding strict TP | 9/14 | 5/18 | 14/32 |
| strict recall | 64.29% | 27.78% | 43.75% |
| Sink target covered | 14/14 | 17/18 | 31/32 |
| complete path | 12/14 | 14/18 | 26/32 |
| control FP | 1/10 | 0/10 | 1/20 |
| input tokens | 763,810 | 829,489 | 1,593,299 |

这 32 条均按历史结果选自 ACTaint 严格漏报，因此 ACTaint 在该 cohort 中是 `0/32`；这只是
样本构造事实，不是重新运行 ACTaint 得到的总体性能对比，也不能用于比较两个系统在完整
数据集上的 precision。

## 失败归因

新增 13 条 FN 分布为：

- Sink 过滤：1 条（Axelar）；
- 正确机制但最终弃权：1 条（Lybra）；
- 看到了目标路径但拒绝漏洞：5 条；
- 输出了不同或不完整机制：6 条。

这说明主问题不是“源码没送到”：17/18 的目标 sink 被带出，14/18 还恢复了完整路径。
真正的缺口是从局部事实推导关系型授权偏差：

1. **Sink 定义过窄**：把授权判定函数仅当作 view helper，会过滤掉“错误地返回允许”的关键
   decision sink；Axelar 是直接反例。
2. **局部 guard 偏见**：只要存在 owner/proxy、operator 或 relayer 检查，就倾向于认为授权
   已成立，没有继续核对 guard 绑定的是不是正确主体。
3. **单入口自洽偏见**：对 Vader、Decent、Lens M-04 等案例，没有把完整入口与公开子步骤的
   不同约束作为核心比较对象。
4. **关系组合不足**：对 Tapioca、Rubicon 等案例，关键风险来自两个入口或两条发行路径的组合，
   模型容易改报一个局部可疑点。
5. **证据保守性过强**：即使冻结源码已经给出布尔返回值未消费，仍可能要求部署绑定或下游实现；
   这造成 Lybra 弃权以及多个合法对照弃权。

## 验收

- 新 finding Sink target ≥17/18：**通过，17/18**；
- 新 finding strict TP ≥10/18：**失败，5/18**；
- 新合法对照 FP ≤2/10：**通过，0/10**；
- 合并 strict TP ≥19/32：**失败，14/32**；
- 零模型完整性与标签隔离：**通过**。

总验收为 **fail**。实验仍给出了明确的工程结论：人工聚焦和源码闭包已经足以覆盖多数 GT，
下一轮不应继续扩充同一套 Taint Prompt，而应先修正“authorization decision 也可作为 sink”以及
“逐字段比较 expected/observed principal binding”的判断协议，再在冻结的 32 条上做新版本实验。

