# 实验 29：源码优先任务的 Luna 成对测试报告

> 最终状态：6/6 个冻结回合有效完成。两组名义上均命中 2/3；事后证据校准后均为 2 hit + 1 unknown。查询增强没有增加候选或 GT 命中，却将输入 token 提高到 2.08 倍。

## 结论

这轮小规模测试支持“**源码任务可以直接交给 Luna 生成宽候选**”，但不支持当前这种“把所有通用查询结果预先塞入同一回合”的增强方式。

- `source_only`：RabbitHole H-01、Malt AC-INIT 命中；Holograph M-01 名义 miss，证据校准为 unknown；
- `query_augmented`：命中和 unknown 完全相同；
- 两组都生成 3 条候选，合法近邻 unsupported burden 都是 0；
- 查询增强输入为 63,239 tokens，源码组为 30,438 tokens，增加 32,801 tokens（2.08×），GT hit 增量为 0；
- 六次调用合计 93,677 input、6,674 output、2,413 reasoning tokens，148.515 秒；没有工具事件、语义重试或预留重试。

唯一共同未检出的 Holograph M-01 不能归因为 Luna 的语义能力不足。交付给模型的任务遗漏了漏洞成立所需的 `onlyOwner`、`msgSender()` 和正常 fallback 追加 caller 的对照路径；查询增强也没有恢复这些证据。模型在两组输出中都明确指出 hook 实现或部署绑定未知。这个结果暴露的是静态任务闭包与实验 28 evaluator 的缺口。

## 实验边界

本轮固定：

- 上游为实验 28 `task-planner-v10` / `tasks-v10`；
- 模型为 `gpt-6-luna / high`；
- 每个 task-arm 一个独立完整回合，工具关闭，单并发，零语义重试；
- 三个任务分别覆盖直接 enforcement anomaly、caller-context 边界和 multi-entry relation；
- 每个任务做 `source_only` 与 `query_augmented` 成对比较；
- GT、报告、fixed、分类和评价结果不进入模型输入。

最终三个项目和 finding 全部已参与前序实验开发，因此这是 development smoke，不是 fresh holdout，也不能用于估计总体 recall 或 precision。

## 选择与冻结轨迹

第一次 GT-neutral 调度配置机械地选出了三个项目互异任务，但在选择完成后的独立 GT 重叠审计中只有 1/3 能承载已知 finding。该版本未调用模型，选择结果保留在 `schedule-v1.json`。

随后使用不含项目名、case ID 或漏洞语义的通用特征增加了三个 lane：直接 effect/caller anomaly、caller-context transform 和 multi-entry relation。因为规则是在看过第一次重叠结果后形成的，最终 v2 必须标为 development selection，不能称为盲测。

第一次查询输入物化还发现嵌套 comparison-neighbor 中残留真实数据集路径。隔离门在模型调用前终止，失败输入完整保存在 `inputs-isolation-failed-v1/`。通用递归虚拟化修复后，最终 `inputs-v3` 的隔离违规为 0；六次模型回合只使用该版本。

## 逐案结果

| Finding | source only | query augmented | 证据校准 | 关键表现 |
|---|---:|---:|---:|---|
| RabbitHole H-01 | hit，1 candidate | hit，1 candidate | 不变 | 正确识别 `onlyMinter` 丢弃比较结果，非 minter 仍可到达 mint/balance effect；保留配置 minter 的合法边界 |
| Holograph M-01 | nominal miss，0 candidate | nominal miss，0 candidate | 两组均 unknown | 任务缺少身份解析器与 fallback 对照；模型没有无依据补全未知 hook 语义 |
| Malt AC-INIT | hit，2 candidates | hit，2 candidates | 不变 | 两个 initializer 均恢复角色/依赖配置效果，并保留“必须存在真实非原子未初始化窗口”的条件 |

冻结 oracle 口径下，两组都是 `2 hit / 1 miss / 0 unknown`。事后证据审计不改写冻结记录，而是单独给出 `2 hit / 0 miss / 1 unknown`。这里的 unknown 表示输入不足，不是把真实模型漏报改判成命中。

## 成本与增益

| 指标 | source only | query augmented | 差值 / 比率 |
|---|---:|---:|---:|
| 输入字节 | 50,400 | 161,619 | 3.21× |
| input tokens | 30,438 | 63,239 | +32,801；2.08× |
| output tokens | 3,304 | 3,370 | +66 |
| reasoning tokens | 1,321 | 1,092 | -229 |
| 聚合延迟 | 73.320 s | 75.195 s | +1.875 s |
| candidates | 3 | 3 | 0 |
| nominal GT hits | 2 | 2 | 0 |
| evidence-calibrated hits | 2 | 2 | 0 |

三条样本不足以稳定估计延迟关系，不能因为 token 翻倍而延迟只增加 2.56% 就推断大规模成本近似不变。能够确定的是：本轮查询结果没有贡献额外候选或 GT 语义，只增加了输入载荷。

## Holograph 事后证据审计

### 模型实际看到的内容

源码任务包含：

- `HolographERC721.safeTransferFrom(address,address,uint256,bytes)`；
- `beforeSafeTransfer` / `afterSafeTransfer` 两个接口声明；
- 与本 finding 无关的 `_approvedDeployers` 状态及 writer。

查询增强又补充了正常 NFT approval、transfer、receiver check、若干可能的 hook 实现和 unresolved deployment binding，但仍没有下面三项决定性证据：

1. `ERC721H.onlyOwner()`：可信 Holographer 调用时改用 `msgSender()` 做 owner 判断；
2. `ERC721H.msgSender()`：从 calldata 最后 32 字节解析有效主体；
3. `HolographERC721.fallback()`：合法转调会通过 `mstore(calldatasize(), caller())` 追加真实 caller。

没有这三段，模型只能看到“外部调用了一个未知 hook”，不能从源码证明用户可控 `data` 尾部被当作 owner 身份，也无法把显式 hook 路径与正常 fallback 进行 pair comparison。query arm 因此正确保留了部署与 hook 实现不确定性。

### 实验 28 为什么误判为证据完整

实验 28 对 Holograph M-01 的专用 requirement 只要求出现 `beforeSafeTransfer` 和 `afterSafeTransfer` 两个名称。其余 `authority_candidate`、`discarded_comparison` 等布尔检查是项目级通用信号，没有验证它们是否与该 finding 的身份解析链相关；本任务选中的 authority 实际是无关的 `_approvedDeployers`。

因此，实验 28 的“10/10 证据完整”对 Holograph M-01 构成过度声明。冻结结果不回写，但后续研究不得再把该条作为已证明完整的输入。

### 冻结 oracle 的方向错误

模型运行前冻结的 selected oracle 把 Holograph 方向写成了 `blocked`，并描述为合法 direct path 被拒绝。当前登记 GT 的直接授权后果实际是 `escape`：攻击者控制 `data` 尾部，使继承的 owner 检查把非 owner 误判为 owner。漏洞仍要求 hook 已注册、确实使用该身份保护敏感逻辑，且普通 NFT transfer approval 已通过。

这个 oracle 错误不改变本轮数值，因为两组输出都是零 candidate；无论按 blocked 还是 escape 都不构成 hit。错误仍单独冻结记录，防止未来复用错误方向。

## 对系统架构的含义

本轮给出四个直接结论：

1. **源码优先是可行的。** 对直接 modifier enforcement 和多入口 initialization relation，Luna 能从紧凑源码任务中提出具体、带条件的宽候选；不需要先把源码改写成大型图文本。
2. **查询应按需，而不是预先全量展开。** 当前 generic supplement 把输入 token 翻倍，却没有增加命中。生产架构应让模型或确定性调度器针对具体未决问题请求少量证据。
3. **静态层必须交付“身份生产者—身份消费者—路径对照”闭包。** caller-context 漏洞不能只看到外部调用点和 ABI 接口；至少要连到身份编码、解析、继承 guard 和合法 sibling path。
4. **证据不足与模型漏报必须分开。** 如果模型明确指出缺失实现或部署绑定，而任务确实没有决定性源码，应记 unknown，并先修静态层或 evidence ceiling。

合法近邻 unsupported burden 为 0，但样本只有两个冻结 control，而且 Holograph 没有候选；这个数字不能当作项目级 FP=0。RabbitHole 的候选确实区分了合法 minter，Holograph 则只体现了模型没有在证据不足时臆造结论。

## 下一步

下一轮不应立即扩大 Luna 调用量。应先对静态层和 evaluator 做一个通用修复：

- 为 caller-context task 增加身份 producer / consumer closure；
- 把 inheritance helper、assembly calldata parser、fallback/receive sibling、dynamic-dispatch candidate 纳入按需求证；
- 让 evidence requirement 校验“具体必要关系与源码 span”，不再用项目级布尔信号代替 finding 证据；
- 用 Holograph M-01 加两到三个其他 caller-context development case 做零模型和小规模模型回归；
- 通过后再冻结新版本并进入未参与规则开发的验证样本。

这一步的目标不是给 Holograph 加特例，而是建立可跨项目复用的 **caller-context authorization closure**。当前查询增强方案不进入默认配置，`source_only` 暂时作为更合理的基线。

