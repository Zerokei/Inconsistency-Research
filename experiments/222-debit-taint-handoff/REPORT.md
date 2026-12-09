# ③ 直接扣款 · 静态取证与 Taint 终审

带静态初判的 15 个入口包全部获得了 gpt-6-luna High 的一次有效终审回执。7 个报警均命中登记根因，覆盖 **6/6 个目标机制、7/7 个目标入口**。10 项合法对照中 **0 项误报、1 项待核**。本轮采用 registry_version 247 的冻结开发集。[逐项结果](results.json) · [报警裁决](adjudications.json) · [真实模型回执](receipts/)

直接扣款 IR 开发线按每个非空函数入口发起一次 Taint 复核。同一入口的全部扣款效果一起送审。静态层识别调用者、被扣账户、账本、数量和单位，并给每个效果附上初判、规则理由、对应源码位置。入口包还包含带原始行号的源码、预算截断标记和未解析原因。Taint 比对授权依据与合法解释，给出入口裁决。[实现](detector.py) · [冻结输入](inputs.json)

以 Vader.transferTo 为例，候选记录定位到 L3576 的余额扣减，持有人为 tx.origin。静态初判为 needs_review，理由是发现了可能涉及权限的调用者检查。新输入同时带入该检查所在的 L3606，Taint 可以追踪它约束的是哪一笔扣款。[候选与证据](inputs.json)

| 阶段 | 本轮输入与输出 |
|---|---|
| 静态取证 | registry_version 247 的 18 个冻结入口中，15 个产生 40 条候选，3 个入口没有本家族候选。 |
| 静态初判 | 6 条提示可能缺少授权，2 条找到授权依据，32 条需复核。三种初判的候选全部进入 Taint 输入。 |
| 语义终审 | 只有与本次请求内容绑定的有效 Taint 回执才写入 final_verdict。取值包括 confirmed、refuted、unresolved；回执缺失、截断或绑定核验失败时该字段为空。无候选入口单独标记 no_candidate。 |

## 真实模型结果

| 评估对象 | 结果 |
|---|---|
| 7 个目标入口 | #16 ShadowFi.burn、#28 NOVO.transferFrom、#41 Safemoon.burn、#76 ReaperVaultV2.redeem 与 withdraw、#142 USDV.transferTo、#143 Vader.transferTo 均为 confirmed。#76 两个入口归为一个机制。 |
| 8 个送审的合法对照 | 6 个 transferFrom 和 Safemoon.mint 共 7 个 refuted。RToken.seize 为 unresolved：入口用 seizeAllowed 约束扣款，包内缺少能验证调用市场、借款账户和可扣数量的完整清算政策。 |
| 2 个静态排除的合法对照 | ShadowFi.triggerBuyback、ReaperVaultV2.redeemAll 只扣调用者自身余额，没有生成终审任务。 |
| 额外业务边界 | PoolRouter.batch 没有本地扣款候选，单列于 GT 和合法对照分母之外。 |

按入口去重为 7 TP、0 Other_TP、0 FP、0 FN、0 待裁决报警，开发集入口 Precision 和 Recall 均为 7/7。所有回执的完整请求体哈希、结构化裁决和证据包内引用均通过核验。#41 引用的是同一 burn 入口的其他扣款分支，仍然对上同一持有人和越权根因。与实验 221 逐入口配对，15/15 个裁决相同。两轮使用的提示和源码证据范围也有差别，配对结果仅描述本次观测。[无静态初判的回测](../221-debit-taint/REPORT.md)

## 运行与验证

从仓库根目录执行下列命令。verify 从冻结的 220 候选、静态初判及 221 的取证范围复算请求并逐字节对照。results 读取当前队列和已有回执。两者只在本地运行。

```sh
uv run --offline --no-sync python experiments/222-debit-taint-handoff/detector.py verify
uv run --offline --no-sync python experiments/222-debit-taint-handoff/detector.py results
uv run --offline --no-sync python experiments/222-debit-taint-handoff/score.py
uv run --offline --no-sync pytest -q experiments/222-debit-taint-handoff/test_handoff.py
```

正式调用入口为 `detector.py run --workers 5`，它准备并校验整批输入，调用原版 Taint 传输器，输出各入口回执状态和裁决。已有的对应回执可以重复读取。模型配置为 gpt-6-luna High、每入口一个回合，输出上限 4,000 token，零工具。[配置与输入来源](manifest.json) · [终审提示](prompt.txt)

前期离线验证覆盖所有候选的证据行、各类初判的路由、模拟模型推翻初判、证据包错配、回执缺失或截断及重复运行。本轮随后发送 15 份真实请求，每份一个模型回合。score.py 只读核验冻结输入、对应模型回执、报警裁决和计数。[评分入口](score.py)
