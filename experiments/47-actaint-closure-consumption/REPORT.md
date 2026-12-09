# 实验 47：ACTaint 式闭包消费验证

## 结论

实验完成，但对“结构化闭包直接提高漏洞判决”的核心假设给出否定结果。

- `SOURCE` 与 `CLOSURE` 都严格命中 8/14 条 ACTaint 漏报 finding；
- 两臂的 finding verdict 分布和严格 TP/FN 完全相同，闭包带来的 finding
  严格命中增量为 0；
- `CLOSURE` 将 1 条 finding 的目标路径从 partial 提升为 complete，并将 1 个
  合法对照从弃权修正为 TN；
- `CLOSURE` 没有新增合法对照误报，但两臂都在 Wallet 一次性初始化对照上产生
  1 个 FP；
- `CLOSURE` 的输入 tokens 为 `SOURCE` 的 2.43 倍。

因此，本轮证明了两点：

1. ACTaint 式 `Sink -> Taint` 分解比实验 46 的单阶段 J 更容易给出漏洞结论；
2. 当前完整关系闭包虽然可被消费，却没有把路径信息稳定转化为额外 verdict recall，
   其体量与收益不匹配。

这不是端到端 Detector recall。24 个关系均由冻结 evaluator-side locator 选定，模型
只负责在已经聚焦的证据上识别 sink、恢复主体传播并判断授权。

## 冻结设计

样本完全复用实验 46：14 条 ACTaint 严格漏报 finding、10 条合法对照。每个关系
构造两个 arm：

| Arm | 输入 |
|---|---|
| `SOURCE` | 冻结的中性 Solidity 源码窗口 |
| `CLOSURE` | 与 SOURCE 字节一致的源码窗口，加 `frames/call_edges/states` |

模型固定为 `gpt-6-luna / high`，每个 arm 每项一次；Sink 与 Taint 各一个独立回合，
无工具、单并发、零语义重试。48 条 pipeline 共完成 96 个模型回合。

Gate 0 在运行前确认：48/48 输入可重建、24/24 对源码字节一致、SOURCE 不含
relation、CLOSURE 的 relation 与父实验一致、零 GT/报告/预期 verdict 泄漏。

输入中有 12 个跨合约关系（7 finding、5 control），但没有真正的跨文件关系：
当前登记快照已经展平为单一 source id，因此本实验不能声称验证了跨文件恢复。

## 严格结果

### Finding

| Arm | TP | FN-abstain | FN-reject | FN-wrong-mechanism | Sink 覆盖 | 完整目标路径 |
|---|---:|---:|---:|---:|---:|---:|
| SOURCE | 8/14 | 3 | 2 | 1 | 13/14 | 10/14 |
| CLOSURE | 8/14 | 3 | 2 | 1 | 13/14 | 11/14 |

命中的 8 条为 Munchables、NETM、Vader、P404 init、Rikkei oracle、LevUSDC
approve、Reaper redeem、Melo mint。

Malt 两臂虽然返回 `vulnerability_supported`，但只报告了第三方代质押对账户状态的
影响，没有形成“调用者键控的同区块保护被受益人身份分离绕过”的目标机制，因此按
冻结规则记为 `FN-wrong-mechanism`，不能用宽松的正向 verdict 冒充 TP。

其余失败分为：

- Gondi H-03、Spartan M-03、P404 dynamic branch：恢复了部分或完整危险路径，
  但因下游实现、项目语义或运行时绑定而弃权；
- Gondi M-10：没有消费 `_isLoanContract` 角色 subtype 对照；
- Stax：选择了受 `onlyMigrator` 保护的反向 `migrateWithdraw`，遗漏调用者可选
  `oldStaking` 后无条件记账的正向路径。

### 合法对照

| Arm | TN | Abstain | FP |
|---|---:|---:|---:|
| SOURCE | 6/10 | 3 | 1 |
| CLOSURE | 7/10 | 2 | 1 |

两臂唯一 FP 都是 Wallet：模型把 `m_numOwners == 0` 的一次性初始化边界解释成
任意首个调用者接管，而该合法对照只测试一次性状态门。闭包没有引入新 FP。

### 跨合约子集

7 条跨合约 finding 中，两臂都是 3 TP、2 abstain、1 reject、1 wrong-mechanism。
5 条跨合约合法对照中，SOURCE 为 3 TN/2 abstain，CLOSURE 为 4 TN/1 abstain。
因此当前闭包对跨合约 verdict recall 没有增益，只改善了一个合法边界判断。

## 闭包实际改变了什么

24 对结果中：

- 5 对的 CLOSURE Sink 数更多；
- 18 对 Sink 数相同；
- 1 对 CLOSURE Sink 数更少；
- 仅 1 对最终 verdict 变化，且是 Maple 合法对照从 abstain 变为 TN；
- 仅 P404 dynamic branch 出现明确的 finding 路径增益：CLOSURE 拼出了
  `transfer -> _update -> transform -> NFT burn`，并与带 `isAuthorized` 的包装路径
  对照；SOURCE 只枚举转换 sink，没有选中这条特殊分支。由于 burn 的运行时授权
  仍缺失，两组最终都弃权。

这说明 relation 的信息可以进入 Sink/路径解释，但 Taint 的授权判决仍受三类因素
限制：项目政策、关键对照关系未被突出、以及多路径之间的注意力竞争。

## 用量

| Arm | Input | Cached input | Output | Reasoning output |
|---|---:|---:|---:|---:|
| SOURCE | 380,801 | 60,672 | 58,798 | 31,535 |
| CLOSURE | 925,110 | 68,096 | 65,708 | 34,108 |

`CLOSURE / SOURCE` input 比为 2.43。闭包为 14 条 finding 增加 0 个严格 TP，故当前
形态不应作为默认全量输入。

与实验 46 J-only 的冻结历史比较：严格 TP 从 5/14 上升到 8/14，但合法对照由
8 TN、0 FP、2 abstain 变成 SOURCE 的 6/1/3 或 CLOSURE 的 7/1/2。由于 SOURCE
也达到 8/14，这个 recall 增益应归因于 Sink/Taint 两阶段职责分离与更宽的 Taint
姿态，不能归因于结构化闭包。

## 运行完整性

模型回合全部完成。首次 canary 暴露 v1 runner 额外施加了 Schema 中不存在的
非正向 finding-cardinality 约束，输出在不重跑模型的情况下恢复；随后 v1.1 只放宽
该本地校验。

另有 4 个完整输出把多个离散源码窗口写成一个连续引用范围。原始请求、响应和失败
元数据均保持不变；恢复器只把 `source_refs` 数组机械切为实际可见窗口交集，单值
`source_ref` 则保留并记录其可见区间并集。2 个因此未启动的 Taint 回合在 v1.2
绑定恢复后的 Sink 首次执行，不属于重采样。最终有效结果包含 5 个
`recovered_without_model_rerun` stage，96/96 计划模型回合各执行一次。

## 研究判断与下一步

可以采用“我们的证据闭包 + ACTaint Sink/Taint”的组合，但当前结果不支持把完整
closure 直接喂给模型作为默认方案。更合理的下一版是：

1. 保留源码为主输入；
2. 将结构化层收窄成少量可证伪的 authorization contrast，而非完整 frames/states；
3. 优先补三种本轮已验证缺口：角色 subtype、正常路径与绕过路径的对照、状态
   producer/consumer；
4. Sink 只产出候选 effect，第二步按单个 effect/consumer 构造原子 Taint 任务，
   避免 Stax 式方向竞争；
5. 对一次性初始化、permissionless gifting、runtime binding 提供明确的 benign
   boundary 槽位，降低宽判决带来的 FP。

逐案裁决见 `evaluation/adjudication-v1.json`，模型聚合见
`results/model-summary-v1.json`，引用恢复审计见
`results/citation-recovery-v1.json`。本实验不修改 GT、数据集、分类、网页或实验 46。
