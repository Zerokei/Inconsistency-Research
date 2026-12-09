# 实验 50：Taint 按需证据查询与闭包增强报告

## 结论

实现目标通过，检测效果只达到部分改善。

实验完成了可复现的只读证据查询层，并把此前 17 条 evidence-insufficient 关系所需的 23 项事实全部变成可查询、可引用或明确受 evidence ceiling 限制的结果。v1.5 的 6/6 development 回合均有效，正式运行 27 条 pipeline：1 条 Sink 过滤，26 个 Taint 回合中 24 个有效、2 个按冻结协议记 unknown。

但在 8 条 finding 上，严格结果只有 `1/8` TP；正确源码机制正式恢复 `3/8`。另有 1 条原始输出准确恢复机制，但因输出自相矛盾未通过冻结校验，不能计入正式结果。相同 8 条在实验 48/49 的冻结两阶段结果为 `0/8` strict TP，因此本轮严格增加 1 条，而不是把 evidence-insufficient 整体解决。

结论很明确：静态层已经可以按需提供缺失事实，当前主瓶颈是 Taint 的风险判断和任务边界，而不再主要是“查不到源码”。

## 固定条件

- 数据：17 条此前 evidence-insufficient 关系（8 finding、9 合法关系）+ 10 条稳定合法关系；
- 规模：27 pipeline、26 Taint 任务、24 项目；
- 模型：`gpt-6-luna / high`；
- 单并发、零语义重试、已开始失败不重采样；
- 输入：中性 focused relation、冻结 Sink 输出、确定性 baseline closure；
- 可查询范围：完整登记 buggy 源码与 `authorization-program-ir-v4`；
- 禁止 GT、报告、fixed、案例身份、期望 verdict、shell、网络和任意路径读取；
- 零模型门槛：27/27 输入审计通过；17/17 证据任务、23/23 obligations 通过；17 项定向测试通过。

## 8 条 finding 结果

| Case | 最终 verdict | 源码机制 | 严格结果 | 归因 |
|---|---|---|---|---|
| Gondi H-03 | insufficient | supported / escape | FN-abstain | 正确恢复未绑定真实贷款的公开清算通知；缺 LoanManager callback 与项目政策，保留 ceiling |
| Malt M-05 | insufficient | unresolved | FN-reject | 找到 A 为 B bond、B 同 block unbond 及共享 writer，却明确反驳会计逃逸 |
| P404/BSC V-1 | invalid output | raw supported / escape | FN-invalid | 原始输出准确恢复 `transfer → transform → burn` 绕过；一个 `ambiguous + source_confirmable` 义务违反 Schema |
| Lybra H3 | insufficient | supported / escape | FN-abstain | 正确恢复被丢弃的两个布尔鉴权结果；部署 timelock 绑定仍未决 |
| Ethena M-01 | vulnerability | supported / escape | **TP** | 正确区分 caller/owner/receiver、allowance capability 与遗漏的 restricted owner |
| Lens M-08 | no vulnerability | refuted | FN-reject | 把 guardian 视为合法附加限制，仍未比较 guardian 所绑定的 caller 与 token owner |
| Lens M-04 | execution failed | unknown | FN-unknown | started 后 TLS 中断，随后 provider Schema 错误；按协议不重跑 |
| TraitForge M17 | insufficient | supported / escape | FN-wrong | 报告 approved spender 领取 payout，漏掉 `msg.sender` 被错误复用为 global-approval owner 的 blocked 机制 |

聚合：

- strict TP / FN：`1 / 7`，recall `12.5%`；
- 有效输出中的正确机制：Gondi、Lybra、Ethena，共 `3/8 = 37.5%`；
- 若只作诊断、把无效 P404 原始输出也列入，则看到正确机制 `4/8`，但正式指标仍是 `3/8`；
- finding 中只有 Ethena 输出最终 positive，且严格匹配，因此 selected-finding positive precision 为 `1/1`。样本太小，不能解释为总体 precision。

## 合法关系

### 10 条稳定对照

- 6 条明确 TN；
- Axelar 1 条在 Sink 阶段正确 `no_sink`；
- Centrifuge、TraitForge M8、Yaxis 共 3 条 abstain；
- 最终 FP：`0/10`。

Centrifuge 虽未给 positive verdict，但提出了一个依赖部署政策的 blocked 候选。这说明只看最终 FP 会掩盖宽出候选的噪声，后续应同时评估 candidate-level precision。

### 9 条此前 insufficient 的合法关系

- 2 条转为明确 TN：Maia port strategy、Rubicon normal matching；
- 5 条仍为 abstain；
- 2 条转向项目内已登记 sibling GT：Ethena control task 找到同项目 Ethena M-01，Revert owner-permit task 找到公开 `execute` 的 Revert Lend H-04。

后两条不是干净负例上的误报。完整源码查询允许模型离开局部合法关系，而这些项目本身包含登记漏洞。因此它们记为 `off_target_registered_gt`：不算控制 FP，也不重复增加所选 8 条 finding 的 TP。

把这 2 条非互斥关系剔除后，17 条可评分合法关系为 9 TN、8 abstain、0 FP。若仅按 task 顶层 verdict 机械统计，会看到 1 个“control positive”；语义复核表明它实际匹配 Ethena 的登记 GT。

## 执行与成本

正式运行：

- 26/26 回合 started，25/26 completed；
- 24 个有效输出、2 个失败、1 条 Sink-filtered pipeline；
- 169 次证据调用；
- 1 次可恢复参数错误，模型修正后继续；
- 6 条可选引用被归一化，原始输出全部保留；
- 0 次语义重试、0 次 started-turn 重采样。

Token 记录：

| 指标 | 数量 |
|---|---:|
| input | 7,174,995 |
| cached input | 5,805,824 |
| 非缓存差值 | 1,369,171 |
| output | 84,621 |
| reasoning output | 46,814 |

平均每个已派发 Taint 回合约 275,961 input tokens、6.5 次查询。该数值包含工具回合反复携带的上下文，远高于未来面向 ACTaint 成本对标的可接受形态。本实验按既定目标先测能力上限，不能把当前输入组织直接当作生产方案。

## v1.5 实际解决了什么

1. **证据可达性**：17 条历史 evidence-insufficient 任务的 23 项预定义事实全部可查询；缺依赖时能返回准确 ceiling。
2. **主体绑定**：Ethena 从实验 49 的 wrong mechanism 提升为 strict TP。
3. **布尔鉴权消费**：Lybra 稳定恢复“返回 false 但调用方不消费结果”的源码机制。
4. **角色可分离**：TraitForge development smoke 能准确恢复 owner/spender 错位，说明接口有能力表达该关系。
5. **跨入口顺序**：Malt 的 A→B 同边界符号序列和 6 个共享状态 writer 已送到模型。
6. **审计稳定性**：工具错误、引用归一化、原始响应和最终 parsed 输出分开保存，避免格式小错覆盖语义结果。

## 仍然失败的根因

### 1. 有证据不等于会判断

Malt 是最直接的反例。模型承认：

- A 可以为 B 建立 bonded position；
- B 能在同一 block 调用 unbond；
- guard 分别按不同 caller key 查询；
- 两条路径写入同一 epoch/user accounting。

它仍把问题归为“第三方资助是否允许”，并拒绝评价非可交换更新造成的会计影响。因此继续扩充同类事实不会自动提高 recall；需要更明确的状态转换/不变量判断协议。

### 2. 角色名可见，但政策角色仍会混淆

TraitForge development smoke 一度正确恢复 blocked owner/spender 错配，正式回合却转向 approved spender 是否有权领取 payout。Lens M8 也看到了 owner/operator 与 guardian，却把 guardian 绑定 caller 当作合法附加限制。两者都不是源码缺失，而是模型没有稳定区分“谁持有能力”与“谁是被政策约束的主体”。

### 3. mechanism 与 final verdict 分层有效，但过度弃权仍存在

Gondi、Lybra 的源码机制已正确，但最终因真实依赖/部署 ceiling 而不足。这种结果比简单 unknown 更有信息，也符合证据边界；然而如果最终 Detector 只报告 positive，它们仍是 FN。系统必须明确是否报告“源码机制成立但部署待确认”的条件性 finding。

### 4. 输出可靠性仍影响可测能力

P404 原始输出已经匹配 GT，却因一个 evidence obligation 自相矛盾而整轮无效；Lens M4 因网络/provider 错误无结果。两项合计占 finding 的 25%。这部分不是静态分析缺陷，但会直接压低一次性运行 recall。

### 5. 完整源码查询改变了 control 的定义

合法关系位于 buggy 项目中。允许模型查询完整项目后，它可能发现 sibling GT。若仍把 task positive 一律算 FP，会错误惩罚真实发现；若一律算 TP，又会重复计数。后续实验必须在运行前选择：

- 把任务限制为 relation-local judgment；或
- 允许项目级额外发现，并按统一 GT registry 去重评估。

两种口径不能混用。

## 与实验 48/49 的关系

本轮 8 条 finding 都来自实验 48/49 未严格解决的任务；此前为 `0/8` strict TP，本轮为 `1/8`。改善来自 Ethena 的 allowance 与 owner restriction 闭包。

这不是对实验 49 全部 18 条或两实验 32 条的新版回放，也不是 ACTaint 总体对比。不能把 `1/8` 外推为系统 recall，亦不能把 sibling GT 发现加到这 8 条分母上。

## 下一步

不建议继续为单案增加更多查询。下一实验应冻结 v1.5 事实服务，只改判断与任务协议：

1. 让静态层输出可机器验证的“guard key / effect key / role subtype / transaction sequence / shared writer”候选骨架，模型负责政策与危害判断；
2. 把源码机制是否成立与最终部署/项目 verdict 作为两个独立可报告结果；
3. 为跨入口序列加入状态更新顺序和不变量检查，而不是再堆源码窗口；
4. 对 role alias 强制比较 capability holder、asset owner、affected subject 和 beneficiary，不允许用更泛化的 claim 替换精确错配；
5. 重新设计互斥合法对照，或正式采用项目级额外 GT 去重协议；
6. 判断能力稳定后，再压缩查询数量和 token，进行 ACTaint 成本对标。

完整逐案裁决见 [evaluation/adjudication-v1.json](evaluation/adjudication-v1.json)，模型与成本汇总见 [results/model-summary-v1.json](results/model-summary-v1.json)，设计和版本轨迹见 [DESIGN.md](DESIGN.md)。
