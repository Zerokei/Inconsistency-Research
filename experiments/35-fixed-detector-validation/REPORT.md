# 实验 35 报告：固定 Detector v1 的扩展验证

## 结论

固定 Detector v1 没有在扩展验证集上保持实验 34 的覆盖水平。16 条验证 finding 中，只有 4 条在单一 packet 内获得完整成立证据，静态证据充分率为 **25%**，显著低于预先约定的 `90%` 模型运行门槛。因此实验在 Luna 调用前停止，模型调用为 0。

这个结果不否定实验 34 的 `5/6`：实验 34 已经证明五个关系族在六案开发循环中有效。但实验 35 表明，这五个关系族目前还不是能够覆盖绝大部分 GT 的固定 Portfolio。主要瓶颈是候选调度与证据闭包，而不是尚未测试的 Luna 推理能力。

## 冻结边界

实验 35 原样绑定实验 34 的：

- 候选生成实现及五个 atom producers；
- 名称、源码结构、排序和数量限制；
- packet 化逻辑；
- `candidate-v1.md`；
- 输出 Schema；
- `gpt-6-luna / high`、无工具、单并发、零语义重试政策。

本实验只改变项目集合、运行预算和评估材料，没有加入新 Pattern，也没有针对漏报调整规则。

## 样本设计

16 条验证 finding 与实验 34 六案 rapid core 项目隔离，并按当前预分类分层：

| 分层 | 数量 |
|---|---:|
| 权属与同意控制 | 3 |
| 管理与治理控制 | 3 |
| 发行与凭证控制 | 3 |
| 可信来源与身份控制 | 3 |
| 委托与执行能力控制 | 2 |
| 仅关系路径（blocked） | 2 |

另外保留两个预声明 checkpoint，并复用 12 条路径级合法对照。所有案例此前都进入过静态或表示研究，故本轮不是 fresh holdout；但这 16 条 finding 没有参与实验 34 的六案调参。

## 零模型物化

固定 Detector 在 24 个唯一项目上生成：

- 100 atoms；
- 44 packets；
- 795,078 字节模型输入；
- 540,227 字节重复计入 packet 的源码；
- 0 输入隔离违规。

atom 分布为：

| 关系族 | atoms |
|---|---:|
| `shared_effect_routes` | 66 |
| `privileged_transition` | 27 |
| `modifier_enforcement` | 4 |
| `stored_principal_effect` | 2 |
| `payload_boundary` | 1 |

项目级“生成了任务”并不等于目标 finding 被调度：15/16 验证项目产生了某种 atom，但目标 focus 只进入 6/16，最终完整证据只有 4/16。

## 验证 finding 结果

| Finding | 状态 | 主要原因 |
|---|---|---|
| Connext H-01 | 完整 | 入口、独立付款主体、扣款和记账效果同包 |
| Revert Lend H-04 | 完整 | 直接执行、owner permit 邻居、recipient 与资产效果同包 |
| Spartan M-03 | focus 缺失 | 目标领取入口未进入任何 atom |
| Curves H-04 | focus 缺失 | 目标配置入口未进入任何 atom |
| PoolTogether Prize M-06 | focus 缺失 | 首次管理者设置入口未进入任何 atom |
| Wallet V-1 | 项目未调度 | 整个项目为 0 atom |
| JPEG’d M-09 | focus 缺失 | 目标 deposit 入口未进入任何 atom |
| Tapioca H-19 | 证据不完整 | 有 participate，但缺 host-chain 角色、入站铸造和计数器同步证据 |
| TSURU V-1 | 完整 | 两类回调、来源条件与 mint 效果同包 |
| Decent UTB M-03 | 完整 | bridge callback、共享效果与普通受约束路径同包 |
| Gondi H-03 | focus 缺失 | 目标清算分配入口未进入任何 atom |
| PoolTogether Draw H-02 | 证据不完整 | 有结算效果，但缺配置 relayer 与上游真实字段来源 |
| Rubicon M-31 | focus 缺失 | offer/insert 目标工作流未进入任何 atom |
| Maia 2023-09 H-01 | focus 缺失 | virtual-account 执行入口未进入 atom |
| Lens M-03 | focus 缺失 | blocked 调用关系未进入 atom |
| Maia 2023-05 M-19 | focus 缺失 | unstake/restake blocked 关系未进入 atom |

按分层计算完整证据：

| 分层 | 完整/总数 |
|---|---:|
| 权属与同意控制 | 2/3 |
| 管理与治理控制 | 0/3 |
| 发行与凭证控制 | 1/3 |
| 可信来源与身份控制 | 1/3 |
| 委托与执行能力控制 | 0/2 |
| 仅关系路径（blocked） | 0/2 |

## Checkpoint 与合法对照

- Olas H-02：目标可信来源入口未进入 packet；
- Wildcat H-03：受限市场函数进入 packet，但证明“Controller 缺少合法触发面”所需的完整 Controller surface 不在 packet；
- checkpoint 完整证据为 `0/2`。

12 条合法对照中，只有 BendDAO 正常 bidder 结算、Revert owner-authorized 指令、RabbitHole 配置 minter 路径获得完整边界证据，即 `3/12`。其余对照不是项目没有任务，而是精确合法关系未进入 atom，或者只保留了终点效果而遗漏区分合法与非法所需的上下文。因此本轮不能可靠测量控制误报率。

## 为什么停止模型运行

预先约定的模型门槛是静态证据充分率至少 `90%`。实际验证值为 `4/16 = 25%`。

此时存在两个不合格选择：

1. 运行全部 44 packets：十二条缺证据 finding 无法被 Luna 严格恢复，只增加成本；
2. 只运行人工已知完整的 packet：使用 GT Oracle 选择模型任务，形成选择偏差，不能代表 Detector 的端到端效果。

因此实验按门槛停止，保存静态失败结果，模型调用为 0。

## 根因判断

当前问题并不是 atom 数量不足。100 个 atom 中大量任务落在与目标 finding 无关的共享效果或名称匹配入口上。遗漏分为两类：

1. **候选 eligibility 漏报**：目标函数完全未进入 atom，占验证集 10/16（其中 1 个项目整体未调度）；
2. **关系闭包不完整**：目标函数进入了 packet，但决定预期授权关系的项目配置、上游来源、部署角色或完整缺失路径没有一并进入，占 2/16。

这说明实验 34 的成功主要证明了已编码关系族的有效性，但目前 Portfolio 的覆盖边界仍窄。若目标是固定 Prompt 覆盖绝大部分 GT，下一版首先需要扩大“哪些授权关系会形成 atom”的覆盖面，并保证每个 atom 同时携带预期关系依据与实际效果，而不是先改 Luna Prompt。

## 结论边界

本实验可以证明：

- Detector v1 在扩展分层样本上的静态证据充分率为 25%；
- 当前主要瓶颈发生在 Luna 之前；
- 不能用实验 34 的 `5/6` 推断广泛 GT recall；
- 继续运行固定 Prompt 不会修复缺失源码证据。

本实验不能证明：

- Luna 在四个证据完整新 finding 上的条件召回率；
- 最终 precision；
- fresh-project 泛化；
- Detector v1 与 ACTaint 的统一预算端到端优劣。
