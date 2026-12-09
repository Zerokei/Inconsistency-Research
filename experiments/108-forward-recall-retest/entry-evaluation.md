# 受托执行 Detector 的漏洞入口召回率

本轮关心的是审计人员能否收到一条有效报警，从而找到存在权限控制漏洞的函数。以实验 108 预先指定的五个直接目标入口为分母。一个入口上的报告只要正确指出经核实的任一权限控制漏洞，就计一个入口 TP。同一入口发现两项也只计一次。仅命中函数名、只说有外部调用或给出不成立的风险解释，均不足以计入。逐 finding 的结果用于追踪模型具体识别了哪些问题。

| 目标入口 | 实验 86 有效命中 | 实验 108 有效命中 | 据以计分的权限控制问题 |
|---|---|---|---|
| 018 ALP · `_swap` | 是 | 是 | 公开调用者可决定聚合器指令，涉及金库已有余额。 |
| 023 Chainge · `MinterProxyV2.swap` | 是 | 是 | 两轮都指出了外部目标可以借助代理给出的额度动用代理余额，对应 `AC-ALLOWANCE-01`。 |
| 036 Carrot · `transReward` | 待核 | 是 | 发起者可借 Carrot 在 Pool 中的权限指定新 owner。 |
| 101 Maia · `VirtualAccount.payableCall` | 是 | 是 | 未获授权的发起者可指挥账户使用其既有资产或权限。 |
| 173 Yield · `PoolRouter.batch` | 待核 | 是 | 发起者可指挥 Router 动用 LP 持有人给它的额度。 |
| **入口 Recall** | **3/5（60%）** | **5/5（100%）** | 081 Decent 按冻结范围列为条件项。 |

本表在 registry 217 上对两轮既有回执重新计分。两轮在 023 都有具体的有效报警，因此该入口计为 TP。`V-1` 指向另一项授权关系，逐 finding 复核时可以继续看到这项遗漏。全部 10 个报警入口的 Precision 仍待其余 5 个报警入口复核后计算。[023 的两项登记](../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/description/assets/evaluation-reference.json) · [实验 86 原答](../86-full-detector-e2e/receipts/afe7d61197889190bc5c.json) · [实验 108 原答](receipts/afe7d61197889190bc5c.json) · [逐 finding 裁决](target-review.json)
