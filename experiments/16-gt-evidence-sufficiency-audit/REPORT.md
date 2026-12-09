# 实验 16：GT 证据充分性审计与优化报告

## 结论

当前优化后的静态子图已经满足“已知 GT 所需源码证据是否都在输入里”这一必要条件：26/26 个案例、99/99 个必需源码锚点，在完整 facts 和 materialized capsule 中均有角色相符的详细事实，且两次完整运行逐字节一致。

但这不能表述为“Detector 已能检出 26/26”或“LLM 已能恢复 26/26”：

- 19/26 个案例的全部证据无需动态分派候选即可落在同一静态关系分量；
- 另 6/26 个案例只有在加入 source-compatible dispatch candidate 后才能连通，部署绑定仍是 `unresolved`；
- Behodler M-13 的 3/3 源码证据均已进入 capsule，但 `parameterize()` 与另一交易中的 `lodgeProposal(proposal)` 之间缺少“传入的是同一个提案实例”这一跨交易对象绑定边；
- 本实验没有运行语义恢复模型，`semantic_recovery` 明确记为 `not_run`。

因此，严格答案是：**v2 子图已经完整承载这 26 条 GT 的源码证据，但尚未完整形式化所有证据之间的授权语义关系，也还不是可直接宣称检出率的 Detector 输入。**

## 审计口径

本实验将四个容易混淆的结论分开：

| 层级 | 判定内容 | 是否允许安全结论 |
|---|---|---|
| 函数索引 | 能否定位到源码函数或声明 | 否；只有位置和摘要 |
| facts 证据完整 | 每个 GT 锚点是否有 guard、effect、call、dataflow、state、lifecycle 等角色相符事实 | 否；只证明证据存在 |
| capsule 证据完整 | 交给下游的物化子图是否仍保留全部事实 | 否；只证明切片未丢证据 |
| 关系连通 | 证据是否由确定静态边或候选动态分派边连成 witness | 仍否；候选边可能需要部署事实 |
| 语义恢复 | 是否从事实恢复 expected authorization 并判断漏洞 | 本实验未运行 |
| evidence ceiling | 哪些结论仍依赖项目语义、部署、重建源码或历史状态 | 必须随结果保留 |

连通性审计不会把所有函数共享的 `msg.sender`、字面量常数或跨编译根同名状态变量当作关系边；否则会产生虚假的全图连通。动态分派也拆成两档：confirmed 图不加入 dispatch candidate，candidate 图允许加入但仍保留 deployment binding 的 `unresolved`。

## 基线结果与根因

基线是实验 15 冻结的 focus/call-graph 切片。26 个案例共 99 个必需锚点：

- facts 与 capsule 均覆盖 70/99；
- 只有 10/26 个案例做到证据完整；
- capsule 中 8/26 个案例达到 confirmed sufficient，9/26 达到 candidate sufficient；
- 缺失的 29 个锚点中，15 个已经存在于全局索引但没有展开详细事实，14 个位于未纳入的独立编译根；
- facts 与 capsule 的锚点覆盖同为 70，说明主要瓶颈在选点与扩图，不是已经选中的事实被普通物化过程大量丢弃。

这验证了此前的判断：只沿 focus 的 caller/callee 扩张，无法系统恢复“用于比较的受保护管理函数”“同状态的合法近邻”以及独立文件中的实现候选。

## v2 优化

优化没有读取 GT 标签来选择具体函数，使用的是统一、可复现的源码结构规则：

1. 纳入每案所有与当前登记源码逐字节一致的独立编译根；实验 11 中已与当前源码漂移的 Gro 冻结上下文被拒绝，继续使用当前登记源码；
2. 在原 caller/callee 闭包外，按共享状态、同一合约、同源代码邻近和共同 modifier 选择授权比较邻居；
3. 对尚未被目标函数覆盖的独立编译根保留有界摘要，不把它们直接冒充已绑定 callee；
4. 对新增的策略邻居、反向 caller 和根摘要继续展开其静态 callee；
5. effect、guard、call 和 backward dataflow 对所有被选函数统一物化；
6. materializer v2 补回被 data edge 引用的紧凑函数索引行，以保留编译单元身份，但不额外添加任何 guard、effect、call 或 data edge。

优化后：

| 集合 | 锚点覆盖 | 证据完整案例 | candidate sufficient | confirmed sufficient |
|---|---:|---:|---:|---:|
| 全部 26 条基线 | 70/99 | 10/26 | 9/26 | 8/26 |
| 全部 26 条 v2 | 99/99 | 26/26 | 25/26 | 19/26 |
| development 13 条 v2 | 44/44 | 13/13 | 13/13 | 12/13 |
| validation 13 条 v2 | 55/55 | 13/13 | 12/13 | 7/13 |

这里的 validation 在基线审计后参与了缺口分析，所以 v2 结果是 paired remediation，不是未见 holdout 泛化率。它能证明这些通用规则修复了已审计的缺口，不能单独证明对新项目的统计泛化能力。

## 逐案矩阵

“静态”表示无需 dispatch candidate 即连通；“候选绑定”表示证据完整，但跨根关系仍依赖 source-compatible implementation/deployment binding；“语义缺边”表示证据都在，但现有图没有表达所需关系。

| Sample | Case | 基线锚点 | v2 锚点 | v2 关系状态 |
|---|---|---:|---:|---|
| 27 | Chainge allowance | 9/10 | 10/10 | 静态 |
| 28 | approveToken | 2/2 | 2/2 | 静态 |
| 29 | Maia BranchPort | 2/4 | 4/4 | 静态 |
| 30 | MIMO proxy | 1/2 | 2/2 | 静态 |
| 31 | Backd minter | 2/3 | 3/3 | 静态 |
| 32 | Unlock | 3/3 | 3/3 | 候选绑定 |
| 33 | token approval | 3/3 | 3/3 | 静态 |
| 34 | delegated transfer | 5/5 | 5/5 | 静态 |
| 35 | Behodler flash governance | 1/2 | 2/2 | 静态 |
| 36 | INIT Capital | 3/3 | 3/3 | 静态 |
| 37 | Munchables | 2/2 | 2/2 | 静态 |
| 38 | Axelar | 1/1 | 1/1 | 静态 |
| 39 | Gro Controller | 3/4 | 4/4 | 静态 |
| 40 | Carrot arbitrary forwarding | 3/4 | 4/4 | 候选绑定 |
| 41 | leveragedPool | 5/5 | 5/5 | 静态 |
| 42 | Maia VirtualAccount H-01 | 2/3 | 3/3 | 静态 |
| 43 | Behodler proposal parameterization | 2/3 | 3/3 | 语义缺边 |
| 44 | DVM re-initialization | 1/3 | 3/3 | 静态 |
| 45 | Astrid fake receipt token | 3/5 | 5/5 | 静态 |
| 46 | RewardsHypervisor | 2/2 | 2/2 | 静态 |
| 47 | LAND NFT minter | 2/4 | 4/4 | 候选绑定 |
| 48 | Centrifuge deposit-for-receiver | 1/5 | 5/5 | 候选绑定 |
| 49 | Superposition NFT | 3/3 | 3/3 | 静态 |
| 50 | Pickle Controller/Jar/converter | 4/6 | 6/6 | 候选绑定 |
| 51 | Gondi validateOffer | 3/7 | 7/7 | 静态 |
| 52 | Maia cross-chain virtual account | 2/5 | 5/5 | 候选绑定 |

完整机器矩阵见 [`evaluation/case-matrix-v1.json`](evaluation/case-matrix-v1.json)，其中逐案保留 baseline gap、facts/capsule 体积、关系状态、`semantic_recovery: not_run` 和 evidence ceiling。

## 唯一尚未形式化的关系：Behodler M-13

该案例并不是缺源码：`parameterize()`、`notCurrent`、`lodgeProposal()` 及其效果全部在 capsule 中。缺的是跨交易对象身份关系：

1. 某个 `BurnFlashStakeDeposit` 实例先被公开 `parameterize()` 修改；
2. 之后另一个入口 `ProposalFactory.lodgeProposal(address proposal)` 接收地址；
3. 只有当 `proposal` 恰好绑定到前述实例时，两段行为才组成 GT witness。

把“同文件邻近”当作真实数据流会制造假边；把任意 address 参数都连接到任意合约实例也会爆炸。因此 v2 只把两段证据共同检索出来，不伪造连接。后续统一表示需要一种带条件的跨交易对象绑定边，例如 `candidate_object_binding(proposal == address(instance))`，并明确它是待验证前提，不是静态已证事实。

## Evidence ceiling

26 个案例中有 25 个至少带一条限定：22 个包含项目语义推断，10 个包含部署、历史状态、重建源码或实际影响未知，共 40 条限定。即使 99/99 源码锚点进入图中，也不能删除这些上限。

典型边界包括：

- Carrot 的 Pool 原始 Solidity 未恢复，辅助文件只是选定路径重建；
- LAND NFT 的 Minter 是历史 runtime 绑定的语义重建；
- Maia 跨链同址问题需要异链地址由不同主体控制的部署事实；
- Gondi 是否可触发依赖清算合约是否实际进入 accepted callers；
- 多个案例的“本应由谁控制”仍属于项目语义推断，而非 Solidity 自身可证明事实。

## 规模代价

证据完整性的提升明显扩大了 capsule：

| 指标 | 基线中位数 | v2 中位数 | v2 最大值 |
|---|---:|---:|---:|
| facts 字节数/案 | 275,506 | 747,062 | 1,977,111 |
| capsule 字节数/案 | 147,444 | 720,866 | 1,943,051 |
| emitted functions/案 | 7 | 59 | 153 |

27 个 capsule 中，v2 有 23 个显式标记为 truncated；这不是静默丢失，所有上限均写入 `omissions`，且本轮 99 个已知锚点仍全部保留。但约 0.72 MB 的中位 capsule 对直接送入 LLM 仍然过大。

因此本轮完成的是“先证明证据够不够”，不是“已经得到最小输入”。下一步应在 99/99 witness-preserving 约束下做压缩，而不是再盲目扩大图：优先删除与任何候选 witness 都无关的 dependency/interface 噪声、按关系分量分包，并让模型先消费摘要再按稳定 ID 请求细节。

## 稳定性与范围

- 两次 26/26 提取均成功；
- facts 26/26 逐字节一致；
- materialized capsules 26/26 逐字节一致；
- 模型调用 0；
- 未修改数据集、GT、分类、实验 15 或网页；
- 没有使用 fixed、报告文本或 Oracle 作为提取输入；Oracle 只用于事后审计。

## 最终判断

本轮可以停止继续“加证据”：对这 26 条 GT，v2 已经达到 26/26 案例、99/99 锚点的证据完整性。接下来更有价值的工作是：

1. 为跨交易对象身份增加条件型关系，而不是伪造确定边；
2. 在保持 99/99 的前提下压缩 capsule；
3. 冻结压缩版本后，另开实验运行第三层语义恢复，测量 GT recovery 与合法近邻误报；
4. 再用真正未参与规则形成的 holdout 测泛化。

在完成第 3 步前，本实验不能用于声称优于 ACTaint，也不能把 26/26 证据完整误写成 26/26 漏洞检出。
