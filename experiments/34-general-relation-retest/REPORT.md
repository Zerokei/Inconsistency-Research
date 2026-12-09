# 实验 34 报告：扩展代表集上的通用关系重测

## 结论

本轮在实验 33 的六案快速循环上严格恢复 **5/6**。RabbitHole H-01、Basin H-01、Ethena M-01、BendDAO H-07、MIMO H-04 命中，Vader M-01 漏报。

这个结果比“2/4”更能说明当前系统的完成度，但两组数字不能直接相减：实验 32 的四案和本轮六案不同，而且本轮增加了四类通用关系族。公平的迁移审计显示，冻结的实验 32 调度器在新六案中只会为 BendDAO 与 MIMO 生成任务，覆盖上限是 `2/6`；RabbitHole、Basin、Ethena、Vader 根本不会进入 Luna。扩展关系族后，六案所需证据均完整落入单 atom 与单 packet，最终语义层为 `5/6`。

因此当前系统已从“只处理 caller-context / payload 特例”进展到能够处理五类典型授权关系，但还不能称为完成：公开工作流子步骤的角色边界仍未成为一等关系，且本轮没有冻结干净对照，不能报告 precision。

## 实验完整性

- 模型：`gpt-6-luna / high`；
- 13/13 packet、29/29 atom 完成；
- 0 failed、0 unknown、0 工具事件、0 语义重试；
- 19 条候选；
- 118,148 input、23,704 output、8,389 reasoning output tokens；
- 14,848 cached input tokens；
- 累计模型延迟 487.595 秒；
- 每个 strict hit 为 23,629.6 input tokens，平均每个 hit 2.60 个任务。

这些成本指标只适用于已暴露 development cohort。由于目标集合、关系族和任务数均与实验 32 不同，不能据此声称成本效率已经优于 ACTaint。

## 冻结系统迁移基线

| 案例 | 实验 32 调度协议 | 是否会进入模型 | 已有严格结果 |
|---|---|---:|---|
| RabbitHole H-01 | 无 | 否 | 未测 |
| Basin H-01 | 无 | 否 | 未测 |
| Ethena M-01 | 无 | 否 | 未测 |
| Vader M-01 | 无 | 否 | 未测 |
| BendDAO H-07 | `trailing_identity` | 是 | Hit |
| MIMO H-04 | `bounded_payload` | 是 | Hit |

这说明旧系统的主要问题首先是**候选关系覆盖面不足**，不是“Luna 对四个新案例全都推理失败”。

## 通用扩展与证据门槛

本轮加入五个中性关系族：

1. `modifier_enforcement`：比较式是否真正阻断失败；
2. `privileged_transition`：调用者授权与代理来源、部署登记、目标兼容性等完整性检查分离；
3. `shared_effect_routes`：多个公开入口进入同一效果时的主体绑定与流程差异；
4. `stored_principal_effect`：已记录主体与后续资产效果主体的绑定；
5. `payload_boundary`：鉴权 bytes 与实际 dispatch bytes 的边界一致性。

第一次零模型物化只达到 `4/6`。冻结模型运行前做了两项一般化修正：

- 共享效果排序增加不同 caller 来源（例如 `msg.sender`、`tx.origin`、effective-sender helper）的关系强度；
- 持久主体候选不再要求后续效果已经读取该字段，因为“应读取却未读取”正是缺失绑定的典型表现。

修正后，六案达到单 atom `6/6`、单 packet `6/6`，输入隔离违规为 0。两项规则均未使用案例名或 finding 名，但它们是在已暴露 development 案上形成的，仍需 checkpoint 验证泛化性。

## 严格逐案结果

| 案例 | 关系族 | 结果 | 判断 |
|---|---|---|---|
| RabbitHole H-01 | modifier enforcement | **Hit** | 分别识别 Receipt 与 Tickets 的 `onlyMinter` 只比较、不回滚，以及对应铸币效果 |
| Basin H-01 | privileged transition | **Hit** | 明确区分 proxy/Aquifer/实现兼容性检查与调用者升级授权，覆盖两个升级入口 |
| Ethena M-01 | shared effect routes | **Hit** | 区分 caller、receiver、share owner，指出遗漏受限 owner 及 allowance 前提 |
| Vader M-01 | shared effect routes | **Miss** | 证据完整，但候选落到 Router 中间调用时 `tx.origin/msg.sender` 不一致，没有识别直接调用 Pools 子步骤绕过 Router 后续流程 |
| BendDAO H-07 | stored principal effect | **Hit** | 配对 `lastBidder` 与 liquidation 的 NFT recipient `params.msgSender`，指出缺失相等约束 |
| MIMO H-04 | payload boundary | **Hit** | 识别短 `data` 的 padded selector 鉴权与原样短 bytes delegatecall/fallback 效果不一致 |

快速循环内，ACTaint 已命中的 RabbitHole 控制案没有退化；四个绑定 ACTaint FN 中命中 Basin、Ethena、BendDAO，漏掉 Vader，即 `3/4`。MIMO 不据当前绑定基线断言 ACTaint 状态。

## Vader 为什么仍漏报

Vader 不是静态证据缺失。单一目标 atom 已包含：

```text
Router.removeLiquidity
  -> Pools.removeLiquidity                // 应是 Router 子步骤，但 external
      -> Pools._removeLiquidity           // 实际提款和资产转出

Pools.removeLiquidityDirectly
  -> Pools._removeLiquidity               // 明确提供的合法直接入口
```

Router 在调用子步骤后还会计算 IL protection、更新 deposit record 并支付补偿。Luna 却生成了另一个条件性假设：中间合约调用 Router 时，Pools 使用 `tx.origin`、Router 后续使用 `msg.sender`，二者可能不一致。这个候选与源码有关，但没有指出任何用户都能直接调用 `Pools.removeLiquidity` 跳过 Router 后续步骤，因此不满足目标授权差异。

这暴露出缺少一个更明确的通用关系族：

```text
wrapper entry -> publicly exposed substep -> shared effect
             \-> required post-substep effects

legal direct sibling -> shared effect
```

检测任务需要让模型比较“直接调用子步骤”与“完整 wrapper 路径”的效果差集，并利用合法 direct sibling 区分公开子步骤与有意公开接口。它不应依赖 `removeLiquidity`、Router 或 IL 等专案词汇。

## 额外诊断

Vader packet 还准确生成了 `USDV.transferTo` 与 `Vader.transferTo` 的 `tx.origin` 扣款候选，对应本案已经登记的 `AC-USDV-ORIGIN-01` 与 `AC-VADER-ORIGIN-01`。它们不属于本轮六条目标 finding，因此只作诊断，不把主指标从 `5/6` 增加到 `7/6`。

其余未匹配候选没有冻结干净负例或完整 GT 投影，不能自动记为 FP。本轮因此不报告 precision。

## 当前完成度判断

已经证明的部分：

- 静态层可以为六种不同授权关系恢复完整源码证据；
- 原子任务组织能让 Luna 稳定完成全部关系，不再出现实验 27 的结构失败和空洞零候选；
- 五类典型问题在该 development cohort 上可严格恢复；
- 每案输入量已经从实验 27 的整项目级数十万 token 降到约 12k–36k input tokens。

仍未证明的部分：

- 公开子步骤/完整工作流效果差的稳定恢复；
- 合法近邻上的误报率与最终 precision；
- Olas 可信来源一致性和 Wildcat blocked/缺失路径方向；
- fresh project 泛化；
- 与 ACTaint 在统一 GT、统一预算、统一 FP 口径下的总体优劣。

## 下一步

1. 新增 `workflow_substep_exposure`，显式编码 wrapper、公开子步骤、后续效果差和合法直连 sibling；
2. 先在 Vader 与至少两个非漏洞/其他项目近邻上做零模型关系审计，再进行小额 Luna 回归；
3. 对 BendDAO 的重复 compilation-unit witness 做源码身份去重，避免两个约 35 KB 的近重复 packet；
4. 为五个关系族各冻结至少一个合法对照，开始测 unsupported candidate，而不只看 recall；
5. 上述门槛通过后，再运行 Olas H-02 与 Wildcat H-03 checkpoint。
