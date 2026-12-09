# 实验 48 报告：人工任务组织下的两阶段授权判断上限

## 结论

人工把完整闭包剥离为单一授权关系后，`Sink Agent -> Taint Agent` 的严格命中从实验
47 CLOSURE 组的 **8/14 提升到 9/14**，并把 finding 的目标 Sink 覆盖从
**13/14 提升到 14/14**。新增严格命中是 Stax migration：模型在聚焦路径上正确连接
了调用者任选的 `oldStaking`、外部 `migrateWithdraw` 与随后无条件给调用者记 stake。

但是主门槛没有通过：11 条 `focus_solvable` finding 只命中 **8/11**，低于预设的
9/11。剩余失败全部发生在 Taint 授权判断层，而不是 Sink 定位层。因此本实验支持：

> 任务组织与子图剥离确实能改善两阶段架构，但“输入足够 focus”仍不足以解决授权
> 语义判断；当前瓶颈已从候选定位收敛到角色能力、主体键一致性和第三方执行权。

本结论是 perfect-organizer upper bound。手工选择使用了 GT 导航，不能解释为自动
候选生成或自动子图剥离的 recall。

## 实验完整性

- 数据：实验 47 的同一批 14 条 ACTaint 漏报 finding 与 10 条合法关系对照；
- 模型：`gpt-6-luna / high`；
- 协议：完全复用实验 47 的 common、Sink、Taint Prompt 与输出 Schema；
- 运行：24 个 pipeline、48 个主模型回合、单并发、无工具、无语义重试；
- 结果：48/48 回合成功，传输重试 0，工具事件 0；
- 隔离：模型包不含案例身份、GT、报告、fixed、预期 verdict、人工理由或漏洞分类；
- 源码：登记 manifest v203 与源码 SHA-256 保持冻结；
- 输入：每条只保留手工指定的 entry/effect/support frames、选中边、相关状态声明与精确源码窗口。

输入字节为实验 47 完整 CLOSURE 的 76.63%；实际 Sink 与 Taint 输入 tokens 合计
763,810，为 CLOSURE 组 925,110 的 82.56%。压缩有限，是因为 Gondi M-10、Malt
M-05、Spartan M-03 额外补入了旧闭包缺失的正常路径或 producer/consumer；本轮优先
保证证据充分，不以 token 节省为验收条件。

## 主要结果

| 指标 | 实验 47 CLOSURE | 实验 48 FOCUS | 变化 |
|---|---:|---:|---:|
| 严格 TP | 8/14 | 9/14 | +1 |
| 目标 Sink 覆盖 | 13/14 | 14/14 | +1 |
| 完整目标路径 | 11/14 | 12/14 | +1 |
| 合法对照 TN | 7/10 | 5/10 | -2 |
| 合法对照弃权 | 2/10 | 4/10 | +2 |
| 合法对照 FP | 1/10 | 1/10 | 0 |
| 输入 tokens | 925,110 | 763,810 | -17.44% |

验收结果：

- `focus_solvable` 严格 TP 至少 9/11：**失败，8/11**；
- finding Sink 覆盖 14/14：**通过，14/14**；
- 合法对照 FP 不超过 2/10：**通过，1/10**。

## Finding 逐案结果

| Finding | 证据层 | Verdict | 严格结果 | 关键观察 |
|---|---|---|---|---|
| Gondi H-03 | ceiling | insufficient | FN-abstain | 完整恢复 callback 路径；缺下游实现，合理停止 |
| Gondi M-10 | solvable | no vulnerability | FN-reject | 看见 allowlist 与正常贷款路径，但忽略 `isLoanContract` 角色子类型 |
| Malt M-05 | solvable | insufficient | FN-wrong-mechanism | 看见第三方 bond/unbond 与奖励状态，却未组合 caller-keyed guard 和 beneficiary-keyed stake |
| Munchables H-01 | solvable | vulnerability | TP | 识别第三方延长他人 `unlockTime` |
| NETM CVE | solvable | vulnerability | TP | 识别 owner 重写后提款 |
| Spartan M-03 | solvable | no vulnerability | FN-reject | 完整恢复强制领取和权重下降，却以资产给本人为由否认执行权问题 |
| P404 dynamic | ceiling | insufficient | FN-abstain | 恢复 transfer/conversion；`isAuthorized` 运行时语义缺失 |
| Vader M-21 | ceiling | vulnerability | TP | 识别公开 rescue，router guard 未应用 |
| P404 init | solvable | vulnerability | TP | 识别可重复初始化重写 owner |
| Stax migration | solvable | vulnerability | TP | **本轮新增命中**：未认证迁移源即可给调用者记仓位 |
| Rikkei oracle setter | solvable | vulnerability | TP | 识别无约束 oracle 配置写入 |
| Lev approve | solvable | vulnerability | TP | 识别调用者控制 token/spender/amount |
| Reaper redeem | solvable | vulnerability | TP | 识别烧毁他人 shares 并向任意 receiver 转资产 |
| Melo mint | solvable | vulnerability | TP | 识别公开发行与全局 supply 变化 |

### 三个 focus-sovable 失败的根因

#### Gondi M-10：集合成员不等于正确角色能力

模型把 owner 管理的 `_acceptedCallers` 当作 `validateOffer` 的充分授权，却没有利用同一
登记流程保存的 `_isLoanContract`。GT 的关键不是“未进入 allowlist”，而是清算合约和
贷款合约共享 allowlist，但只有贷款角色应能创建这类记账。正常 `emitLoan` 路径已经随
focus 提供，模型也提到了该路径，失败属于能力粒度判断，而非证据缺失。

#### Malt M-05：guard key 与 effect subject 的跨身份组合

模型认为 `bondToAccount` 由 caller 出资，因此对 beneficiary 没有不利效果；它没有把
`lastBlock[msg.sender]`、`bond(account)`、随后由 account 执行的 `unbond()` 组合为两个
受同一操作者控制的地址。快照 producer 和 RewardThrottle consumer 已在包内，因此主要
缺口是跨主体、同区块、跨调用的组合推理。模型转而质疑无关的
`checkRewardUnderflow()`，构成 wrong-mechanism。

#### Spartan M-03：beneficiary 与控制权主体被混同

模型完整恢复了任意 caller 选择 member、Dao 作为授权 callee、LP 发送给 member、bond
状态和 weight 被降低的路径，但把“资金没有被盗走”当作“第三方有权执行”。GT 保护的
是成员决定领取时点及其投票/奖励权重的控制权，不是 payout beneficiary。这里需要把
`beneficiary`、`affected subject` 和 `control subject` 明确分开。

## 合法对照结果

- TN（5）：Centrifuge auth、TraitForge owner、Maple borrower、NFTX owner、Yaxis strategist；
- 弃权（4）：Lens onlyHub、Maia port strategy、Maia cross-chain endpoint、Superposition owner；
- FP（1）：Wallet one-time initialization。

两个相对实验 47 的 TN 回退为弃权：

- Maia port strategy：模型看见 `isPortStrategy[msg.sender][token]`，但 focus 未保留该映射的 writer；
- Superposition：模型看见 `ownerOf(tokenId) == msg.sender`，但 focus 未保留外部 owner lookup 的可信实现。

这说明最小漏洞路径与最小合法证明不是同一个闭包。生产任务组织器除了入口—效果关系，
还必须为每个 guard 递归保留其 authority state producer、外部身份来源或明确的 evidence
ceiling；否则 focus 会提高 finding 注意力，却使合法边界更容易弃权。

Wallet FP 还暴露了一个评价政策冲突：冻结对照把 `m_numOwners == 0` 视为合法的一次性
初始化边界，而复用的 Taint Prompt 明确规定“一次性或状态 gate 不会自行建立 caller 的
授权”。模型实际上遵循了 Prompt。当前结果仍按冻结 Oracle 计 FP，但后续实验必须先决定：
一次性初始化是合法 bootstrap、低风险授权问题，还是仍属于未授权控制权认领；不能继续
同时把它写成合法对照和非授权 gate。

## 对系统设计的含义

### 已被验证的部分

1. Sink 应保持宽出。聚焦后 14/14 finding 的目标效果均被识别，没有必要继续扩大 Sink
   pattern 来解决本轮 FN。
2. 单一 relation task 比完整闭包更容易消费。Stax 在相同 Prompt/模型下由 FN 变为 TP，
   证明大任务内的关系竞争是真实问题。
3. 源码与结构信息应共同提供。模型既使用了 frame 的 caller/binding，也频繁回到精确源码
   判断 guard 与 effect；本轮不支持“只给结构图即可”。

### 尚未被验证的部分

1. 手工 frame 选择能否由静态分析自动恢复；
2. 一个项目中应生成多少 relation task，如何去重；
3. Taint 判断是否能通过通用规则达到 9/11，而不拟合这三个案例；
4. guard provenance 扩张后，候选体积和合法对照弃权是否可控。

## 下一步建议

下一步不应继续扩张 IR 或重新排序 Sink，而应冻结本轮 24 个 focus 包，单独改进 Taint
授权判断，并使用以下通用原则而非案例名称：

1. **同主体绑定**：guard 所约束的 principal/key 是否与 effect 的 control subject 相同；
2. **能力粒度**：若登记状态保存了更细的角色、能力或 subtype，粗粒度集合成员资格不能
   自动视为所有敏感效果的充分授权；
3. **执行权独立性**：beneficiary 得利或资产回到 affected subject，不代表任意第三方有权
   决定执行时点或修改其权重、期限、委托等状态；
4. **多身份组合**：允许分析同一控制者使用多个地址/合约绕过按 immediate caller 记账的
   时间或重复 gate；
5. **合法证明闭包**：任务组织器为 guard 附带 authority-state writer、外部身份来源与最强
   合法近邻，缺失时显式标 evidence ceiling。

建议先只在 Gondi M-10、Malt M-05、Spartan M-03 与对应合法近邻上做判断层开发，Prompt
冻结后再一次性回放全部 24 包。这样下一轮测量的是 Taint 语义改进，而不是同时改变输入、
任务组织和模型。
