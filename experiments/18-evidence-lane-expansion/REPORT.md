# 实验 18：授权证据分通道扩张

## 结论

把扁平 top-k 改成通用的授权证据分通道选择，确实提高了相同函数上限下的证据密度，但无法单独保证零回退。

冻结规则后的第一次 91 案完整回放（v1）得到：

| 模式 | 有效锚点 | 成功提取案例内 | 完整案例 | 相对基线 |
|---|---:|---:|---:|---:|
| 冻结 v2 基线 | 291/320（90.94%） | 291/303（96.04%） | 78/91 | — |
| v1 lane-only | 301/320（94.06%） | 301/303（99.34%） | 86/91 | 净增 10 锚点、8 案完整 |
| v1 portfolio | 303/320（94.69%） | 303/303（100%） | 87/91 | 净增 12 锚点、9 案完整 |

v1 lane-only 恢复了实验 17 的 12/12 个必要缺口，但在一个原本完整的案例中回退 2 个锚点。回退根因不是关系排序，而是字节相同源码副本的归一化把登记 focus 换成另一个 target 副本。

保留 v1 后，另存一个不改排序与预算的通用修复 v3：精确 navigation focus 的源码身份不得折叠，其他字节等价副本仍可去重。v3 的确认性全量重放为：

| 模式 | 有效锚点 | 成功提取案例内 | 完整案例 |
|---|---:|---:|---:|
| v3 lane-only | 302/320（94.38%） | 302/303（99.67%） | 86/91 |
| v3 portfolio | 303/320（94.69%） | 303/303（100%） | 87/91 |

v3 lane-only 仍漏掉该案例的一个外部 router 效果锚点。继续为它调整排序会开始追逐全量回归中的单案，因此本实验在此停止调参。portfolio 通过保留 v2 capsule 并增加 lane capsule 消除回退，但付出累计数据量约翻倍的代价。

## 调整内容

所有案例使用同一配置。提取器不读取 case ID、finding、GT、分类、报告或 Oracle，只使用编译后恢复的通用关系：

1. `comparison`：共同状态、效果目标、callee、参数形状和配对入口；
2. `authorization`：modifier、guard 及其依赖；
3. `effect`：状态写、外部调用和效果闭包；
4. `principal_boundary`：caller 上下文、assembly、fallback/receive、delegate/external-call 边界；
5. `cross_root`：跨编译根的结构关联。

每条通道有独立配额，并在合约间做多样化选择；第一跳后补齐 modifier/callee，再做第二跳关系扩张。单个 lane capsule 的 `max_functions` 仍为 96，没有通过提高函数总上限获得结果。

字节相同的 dependency 副本可以映射回登记 target。v1 的全量回放表明 focus 自身不能参与这种折叠，v3 仅修正这一通用身份不变量。

## 九案开发结果

九个实验 17 必要缺口案例明确作为 development，不是验证集。基线覆盖 29/41 个有效锚点、0/9 完整；v3 lane-only 覆盖 41/41、9/9 完整，恢复全部 12 个原缺口：

- BendDAO 的 `lastBidder` 主体绑定；
- ERC2771/Multicall 的 `burn` 与 `_msgSender`；
- Fantom ERC20 `transferFrom` allowance 对照；
- Holograph 的 `onlyOwner`、`msgSender` 和 proxy fallback；
- Lens Hub 的普通 `unfollow` 授权边界；
- Spartan 的 `countVotes` 效果；
- Tapioca 的 `lzReceive` 可信来源与 `_creditTo` 效果；
- TraitForge 的 ETH 分配分支；
- Vader 的 direct liquidity removal 主体绑定。

这些结果只能说明五通道能表达并恢复已知缺口，不能单独证明泛化。

## 数据量比较

下表使用最终 v3 回放的 87 个成功案例。`capsule 总量`是每案所有 focus capsule 的合计；`最大单 capsule`更接近一次送入下游模型的最大输入。

| 指标 | v2 基线 | lane-only | v2+lane portfolio |
|---|---:|---:|---:|
| capsule 总量中位数 | 689,045 B | 770,954 B（+11.89%） | 1,383,483 B（+100.78%） |
| capsule 总字节 | 66,635,563 B | 73,436,357 B（+10.21%） | 140,071,920 B（+110.21%） |
| 最大单 capsule 中位数 | 657,646 B | 742,765 B（+12.94%） | 742,765 B（+12.94%） |
| 最大单 capsule 最大值 | 1,505,212 B | 1,408,866 B | 1,505,212 B |
| facts union 中位数 | 717,138 B | 未单独序列化 | 971,627 B（+35.49%） |
| facts union 总字节 | 68,404,603 B | 未单独序列化 | 89,675,376 B（+31.10%） |

因此有两个可选工作点：

- **lane-only**：约 12% 的中位输入增量，换取净增 11 个有效锚点和 8 个完整案例，但存在 1 个既有锚点回退；
- **portfolio**：87 个成功案例全部完整且无回退，最大单次 capsule 只增加约 13%，但需要两次/多次 capsule，总传输量约翻倍。

更合理的下一步不是永久发送完整 portfolio，而是研究确定性的按需 fallback：先发送 lane capsule，仅当证据义务未闭合时再取 v2/frontier capsule。这个触发策略本实验没有实现或测量。

## 通用性与证据等级

通用性审计通过：

- 提取器源码没有 91 案的 case ID、完整源码路径或开发案例专名；
- 不加载 development 清单、Oracle、gap 裁决或分类文件；
- 91 案只有一个 lane limit profile；
- 9 个 development 案例在 development 与 full replay 中 facts/capsule 逐字节一致；
- v1、v3 和配置均有独立 SHA-256 绑定。

但证据等级必须区分：

- **v1** 是规则冻结后的第一次完整 91 案回放，是本实验最可信的扩张效果数据；
- **v3** 是看到 v1 唯一回退后的通用身份修复，只能作为确认性重放；
- 91 案在整个研究项目中并非 epistemically unseen；
- 本实验验证已知 focus 后的证据保留，不验证自动候选发现、授权判断或漏洞结论。

## 失败与边界

两次全量运行均为 87 success / 4 failed，和实验 17 相同：2 个精确 `0.8.1` 编译器包问题、1 个冻结上下文缺 import、1 个 Solidity 0.4.10 standard-JSON 不兼容。失败继续留在 91 案和 320 锚点分母中，没有用相近编译器冒充成功。

本实验 0 模型调用，未运行语义恢复；没有修改数据集、GT、分类、实验 17 或网页。303/303 不能表述为 Detector recall。

## 结果入口

- `evaluation/summary-v1.json`：最终汇总；
- `evaluation/full-comparison-v1.json`：冻结 v1 完整回放；
- `evaluation/full-comparison-v3.json`：focus 身份修正版确认回放；
- `evaluation/development-comparison-v3.json`：九案开发结果；
- `evaluation/generality-audit-v1.json`：通用性和字节稳定性审计；
- `results/full-replay-v1/run-index.json`、`results/full-replay-v3/run-index.json`：逐案事实与 capsule 哈希索引。
