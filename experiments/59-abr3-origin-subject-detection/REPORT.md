# 实验59：ABR-3 Ambient-Origin Effect-Subject Detection 报告

## 结论

ABR-3 在路线图中的两个已知 development 家族上通过：静态恢复 **2/2**，端到端语义确认 **2/2**；由于 Vader 的三个登记案例共享同一份 buggy source，这两个语义家族投影为 **6/6 条登记 GT 记录**，但不代表六个独立模式。两条合法近邻均被正确排除，误报 **0/2**。

本实验验证了一条比“出现 `tx.origin`”更严格的通用关系：外部可达入口把环境继承的交易发起者绑定到敏感效果的主体槽；同一精确 consumer slot 又存在 caller-scoped 合法邻近绑定；二者可在合约中转时分离。模型随后判断调用者是否能选择效果参数、是否存在本次授权以及敏感效果是否真实可达。

这个结果支持把 ABR-3 纳入 Atomic Binding Replacement portfolio，但仍不构成未见项目上的 recall/precision：项目、目标和关系边界都来自既有路线图，且本轮只有一个字节唯一项目。

## 冻结范围与计数单位

- 数据集：registry 203，`datasets/manifest.json` SHA-256 `05eaa9…64f9`；
- 登记源码：`vader-h14/buggy/Pools.sol`，SHA-256 `d85192…9d72`，4,021 行；
- 同源码登记案例：`vader-h14`、`vader-m1`、`vader-m11`；
- 语义目标：`USDV.transferTo → USDV._transfer` 与 `Vader.transferTo → Vader._transfer`；
- 计数：2 个源码语义家族，向三个重复登记案例各投影一次，共 6 条 GT 记录；
- 生产候选：4 条，无 GT Top-K；合法对照：2 条；模型回合：6 次。

候选生成只读取登记 buggy source、冻结 IR 和源码导出的关系。GT、漏洞报告、fixed source、案例身份及评估标签不进入模型可见任务；Oracle 在静态候选冻结后建立。

## 静态关系设计

`ambient_origin_effect_subject` lane 仅在以下条件同时成立时产生命题：

1. 存在外部可达入口；
2. `tx.origin` 被绑定到精确、合约限定的 internal consumer 地址槽；
3. 同一具体 consumer slot 存在 `msg.sender` 形式的 caller-scoped 邻近绑定；
4. 该地址槽在 consumer 内直接控制敏感状态写入或外部效果；
5. 当前入口没有静态可见的 `tx.origin == msg.sender` 强制约束。

实现只连接 exact contract-qualified target。IR 中的同签名 dispatch candidate 适合开放世界调用恢复，却会把不同合约的同名函数、guard 和效果混在一起；本通道因此从声明调用点重建精确 actual-to-formal 绑定，并把效果证明限制在精确 consumer 内。更深层传播留给未来显式数据流通道，不用宽调用图猜测。

这一通道对当前 4,021 行源码产生 4 条候选；旧通用 same-slot 比较会产生 867 条 claim。这里的 `867 → 4` 只说明 **ABR-3 通道内** 的聚焦效果，不是对整个授权 Detector 候选量或召回率的替代比较。

## 源码证据

USDV：

- 正常 `transfer` 在第 2998 行把 `msg.sender` 绑定为 `_transfer.sender`；
- `transferTo` 在第 3023 行把 `tx.origin` 绑定到相同槽；
- `_transfer` 在第 3031 行从该主体的 `_balances` 扣款；
- `transferFrom` 另有第 3016 行 allowance 消耗，构成明确的显式委托近邻。

VADER：

- 正常 `transfer` 在第 3543 行使用 `msg.sender`；
- `transferTo` 在第 3568 行使用 `tx.origin`；
- `_transfer` 在第 3576 行扣减该主体余额；
- 手续费另由第 3580 行的 `msg.sender` 承担，这不会为被扣余额的 `tx.origin` 建立授权。

两条目标路径都允许中间合约选择 recipient 和 amount，却没有要求中间 caller 等于 origin，也没有验证 origin 对本次操作的显式授权。直接 EOA 调用时 `msg.sender == tx.origin` 只是安全近邻，不能保护中转调用。

## 逐候选结果

| 关系 | 静态候选 | Taint | 方向 | 处理 |
|---|---:|---|---|---|
| `Pools.removeLiquidity → _removeLiquidity(member=tx.origin)` | 是 | refuted | none | 两个入口分别把扣减与付款绑定到同一成员，单凭路由差异不足以成立本原子命题 |
| `Synth.transferTo → _transfer(sender=tx.origin)` | 是 | confirmed | escape | 同形额外发现；当前 GT 未自动纳入，需独立复核，不计本轮 TP/FP |
| `USDV.transferTo → _transfer(sender=tx.origin)` | 是 | confirmed | escape | 命中目标家族，投影 3 条登记记录 |
| `Vader.transferTo → _transfer(sender=tx.origin)` | 是 | confirmed | escape | 命中目标家族，投影 3 条登记记录 |

Pools 的 refute 很重要：该源码同时提供 wrapper 路径和 direct 路径，但两条路径内部都让被扣权益主体与收款主体保持一致。另一个已登记的流程问题不能被偷换成当前“效果主体被替换”命题。

Synth 的源码结构与 USDV/VADER 相同，模型也确认 escape。按照数据集规则，GT 外发现不能自动记 TP，也不能把未裁决候选自动当 FP，因此这里只保留为 `requires_independent_review_not_scored_as_fp`。

## 合法近邻

两个对照都比较同一 token 内的直接转账与显式代理转账：

- direct `transfer`：余额主体为 `msg.sender`；
- delegated `transferFrom`：余额主体为 `sender`，同时消费 `_allowances[sender][msg.sender]`。

USDV 与 VADER 对照均为 `refuted / none`，误报 **0/2**。这说明模型没有把“主体参数不同”本身当作漏洞，而是识别了显式 allowance 委托。

## Taint 接口与剩余表达问题

实验58暴露的 `policy_witness_assessment`、`capability_alignment` 主宾歧义已在本轮接口中移除。核心硬门只保留：

- claim、alignment 与全部 role identity 原样一致；
- 至少执行一次 principal-binding 查询；
- 源码与查询引用有效；
- top-level authorization status、效果可达性与两个独立方向谓词一致。

6/6 输出全部通过这些门槛。仍有一个轻微命名问题：两个合法对照把 `effect_reachability` 写成 `refuted`，其实业务效果在正常条件下可达，模型意图是“未授权效果不可达”。它没有影响 `authorization_status=refuted` 或方向判决，但说明后续整合接口时应把该字段改名为 `unauthorized_effect_reachability`，或明确它只针对风险命题，而不是重跑、回写本轮冻结输出。

## 运行与成本

6 个 `gpt-6-luna / high` 回合全部完成，单并发、零自动语义重试；共执行 21 次只读查询。

- input tokens：634,484；
- cached input tokens：451,968（约 71.23%）；
- output tokens：11,880；
- reasoning output tokens：4,394。

本轮优先验证关系与接口能力，没有做 token 压缩，因此这些数字不能直接作为最终系统成本，也不能直接与 ACTaint 做等价成本比较。

## 验收与累计进度

本轮预设门槛全部通过：

- 静态家族恢复：2/2；
- 登记记录投影：6/6；
- 端到端家族确认：2/2；
- 合法对照误报：0/2；
- 候选溢出：否；
- 模型输出有效：6/6。

结合实验57、58、59的已知 development 结果，Atomic Binding Replacement 路线已有 **8 个语义家族 / 12 条登记 GT 记录**的分阶段 E2E 证据。不过这不是一次统一、冻结、独立验证运行，不能把三个实验的累计结果称为 Detector v1 的泛化召回率。

## 下一步

下一步应先轻量冻结三条 Replacement lane 的统一 Detector v1 接口，再从未参与规则开发的 GT 中建立独立验证 cohort。验证时统一运行候选生成、任务组织和 Taint，不再按既有路线图逐家族开发；同时单列候选量、家族级 recall、登记记录投影、合法近邻误报和 GT 外 confirmed 的人工复核状态。

本实验未修改 GT、数据集、分类、网页或历史实验。
