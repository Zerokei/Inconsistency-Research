# 公开子步骤的父路径授权复核

registry_version 247。沿用实验 211 的 136 个静态候选、Decider 路由及 40 份 Taint 源码包。仅在 Taint 提示词末尾加入同一效果的父路径授权核对，模型、推理强度、逐任务输出上限相同。先检查三个来自同一 Spartan Pool 的旧误报；均有明确源码依据排除后，复用三份新版回执并审查其余 37 项。试点已结束。目标集合为原 9 个冻结 GT。[协议](manifest.json) · [终审提示词](prompt.txt)

## 三项回放结果

| 同一 Pool 的子入口 | 实验 211 | 实验 216 | 源码与本轮答复核对 |
|---|---|---|---|
| addForMember | confirmed | confirmed | 答复明确指出父入口只绑定收款人，仍以池内差额未绑定出资人为由确认授权绕过。 |
| removeForMember | confirmed | unresolved | 答复识别两条路径都烧 Pool 自己的 LP，又因其历史归属未知而保留待核。 |
| swapTo | confirmed | unresolved | 答复识别两条路径都按相同差额结算，又因差额归属未知而保留待核。 |

实际发送 3 份请求，各得到一份完整回执，引用行号均存在于对应任务包。在这三个既有误报中，报警从 3 个降到 1 个，另有 2 个待核，明确排除 0 个。按原计划，试点在此暂停。随后用户决定继续完成全盘评估，结果见下。

这三个同项目样本中，模型已经读到父路径也不绑定出资人。结果表明，单加父路径追问仍可能把“池内资金归属待证”当作确认或暂缓“子入口绕过父授权”的依据。[原始结果索引](pilot.json) · [逐项复核](pilot-review.json) · [原版裁决](../211-substep-decider-e2e/adjudications.json)

在仓库根目录运行 `uv run --offline python experiments/216-substep-effect-binding/replay.py pilot`，按请求与回执哈希、模型、提示词及行号复算试点输出。该命令只读，不发送请求。

## 全盘评估续测

试点结果公布后，用户决定按现有版本完成全盘评估。保留三份试点回执，续测余下 37 项。沿用原提示词、同一模型、原逐任务预算与 9 项冻结目标，以最终报警的具体根因评分。

| 指标 | 实验 211 | 实验 216 |
|---|---:|---:|
| 确认报警 / 排除 / 模型待核 / 截断 | 14 / 24 / 2 / 0 | 12 / 16 / 8 / 4 |
| TP / Other_TP / FP / FN | 9 / 2 / 3 / 0 | 8 / 1 / 2 / 1 |
| 已报警、漏洞身份仍待确认 | 0 | 1 |
| 家族 Precision | 9/12，75.0% | 暂定 8/10，80.0% |
| 家族 Recall | 9/9，100% | 8/9，88.9% |

全部 40 项取得终态回执，其中 36 项输出完整。Revert Lend #120 `V3Utils.execute` 在 4,000 输出 token 上限处截断，成为唯一目标 FN。另三个截断为 Pickle `ControllerV4.earn`、HPAY `compundForAccount`、Bancor `convertByPath`，均使用各自原有的 4,000 上限。四项均保留原回执。Maia 的非报警项 `updateBribeDepot` 有一个引用行 10180 不在任务包内，12 个报警的引用行均在包内。本次为开发集单轮对照，无法分离提示词效应与采样波动。[终审结果](full.json) · [评分](scores.json)

- 三个旧误报中仅 Spartan Pool.addForMember 继续报警，另两个均转为模型待核。家族外已登记命中中，Spartan DAO #98 保留，Vader M-17 从报警转为模型待核。
- 新增报警 PoolTogether `contributePrizeTokens` 按 FP 计。源码声明允许按预转入余额为指定 vault 记账。原审对该结算方式的通用主张有项目方的明确说明及裁判驳回记录。H-08 确认的是独立的储备注资记账错误，本次答复没有指出这项根因。[源码](../../datasets/test_cases/pooltogether-prize-m6/buggy/PrizePool.sol#L8048) · [项目方与裁判说明](https://github.com/code-423n4/2023-07-pooltogether-findings/issues/295) · [原审 H-08](https://code4rena.com/reports/2023-07-pooltogether#h-08-increasing-reserves-breaks-prizepool-accounting)
- 新增报警 Vader Vault.depositForMember 指出了既有仓位的提款计时可能被刷新，依用户裁决单列为未确认观察。若最终判为 FP，本轮 Precision 为 8/11（72.7%）。两个版本的已登记目标分母均为 9。[逐项裁决](adjudications.json)

在仓库根目录运行 `uv run --offline python experiments/216-substep-effect-binding/replay.py full`，可仅从本地记录核对全部请求和输出，并验证三份试点回执的复用。
