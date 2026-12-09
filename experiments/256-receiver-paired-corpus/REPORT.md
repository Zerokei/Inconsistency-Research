# 实验 256 · 跨合约终审配对回测

取实验 243 的全部 91 个静态候选。两版共用同一份 Decider 请求和正常路由，只有完整有效的正常放行回执才进入终审。旧臂采用 243 的终审请求构造器，新臂采用 249 的构造器。两臂使用一致的模型、源码和 20,000 输出预算。仅复用请求 SHA-256 相同且有效的历史回执，未取得回执单列运行状态。

两臂共用 13 个预先指定的目标根因。沿用 142 定版的 11 项（已经含 #80 Decent M-02），加入 #109 MIMO M-06、#144 Vader M-01。#84 留作边界案例。根据实际报警与 GT 的业务效果逐根因去重；正常分流暂缓或有效终审未确认均为未命中，计 FN。两臂分别保留家族外真实报警与误报，以及尚未完成的请求。分别比较同批旧臂和 142 定版历史结果。#109 的命中限于特定调用路径；不得据此认定用户完全无法操作。此处是开发回测。

## 正常分流与结果

99 个项目的 383 个原始入口产生 91 个静态候选。81 份分流回执精确复用，补跑 10 份。57 项暂缓，34 项按正常流程送两版终审。68 份终审回执中复用 13 份，实跑 55 份。旧版 34 份完整，新版 32 份完整、2 份达到输出上限。统计只采用完整回执中的确认效果。[冻结清单](manifest.json) · [分流与终审回执索引](outcomes.json)

| 终审 | 目标 TP | FP | FN | 家族 Precision | 目标 Recall |
|---|---:|---:|---:|---:|---:|
| 243 | 10 | 8 | 3 | 55.6% | 76.9% |
| 249 | 11 | 8 | 2 | 57.9% | 84.6% |

13 个预设根因中，旧版命中的 10 个全部保留，与实验 142 定版的 10 个一致。唯一新增的是 **#109 MIMO M-06**。绕过上游创建会漏写 Registry，合法用户之后直接调用 `setManagement` 或 `setAutomation` 时可能失败。**#80 Decent M-02** 已进终审，旧版排除收费绕过主张，新版认为证据不足。**#144 Vader M-01** 在共用的 Decider 层被暂缓。二者在两版都记 FN。Precision 按目标 TP / (目标 TP + FP) 计算，另有依据的目标外报警单列。[冻结目标与原始参考，registry 252](evaluation-sources.json) · [逐根因结果](results.json)

### 目标之外的新增命中

| 审计发现 | 新版确认的效果 | 统计归属 |
|---|---|---|
| Vader 2021-04 H-13 | `Pools.mintSynth` 把非基准资产计作基准资产，据此铸造 Synth。 | 已登记 GT，家族外命中。[登记参考](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) |
| Vader 2021-04 H-12 | `Pools.sync` 经 `getAddedAmount` 读取一种代币的余额、使用另一池的储备，算错增量。 | 家族外命中，原审另有记录。[原审 H-12](https://code4rena.com/reports/2021-04-vader#h-12-getaddedamount-can-return-wrong-results) |
| Vader 2021-11 H-27 | 第三方直接调用 `LinearVesting.vestFor` 占用用户记录，导致用户后续的 `Converter.convert` 失败。 | 同家族额外发现，原审另有记录。[原审 H-27](https://code4rena.com/reports/2021-11-vader#h-27-unrestricted-vestfor) |

### FP 的变化

5 个 FP 两版都有，3 个仅见于新版，3 个仅见于旧版。新版新增三项分别为 Gondi 的 `Pool.loanLiquidation`（未证实无权主体能触发受名单限制的回调）、Unlock 的 `recordConsumedDiscount`（未证实无权主体能通过已登记的锁虚记折扣）、Vader 的 `Pools.sync` 基准资产分支（未证实未入账余额专属于某个池）。最后一项与 H-12 涉及不同分支和不同根因。[逐效果裁决](judgments.tsv)

旧版独有三项分别涉及 Loopring 对卖出资产的限制、Spartan 的余额归属以及 Vader 的待赎回余额归属。Spartan `Pool.addForMember` 在新版因输出截断而缺少可用裁决，另一份截断发生在 Vader `Pools.swap`。全批可观察到的 FP 总数为 8 → 8。若仅看双臂均有完整回执的 32 个入口，FP 为 7 → 8（新增 3、消失 2），目标 TP 的变化相同。[完整配对子集](results.json)

## 核验

在仓库根目录运行 `uv run --offline python experiments/256-receiver-paired-corpus/trial.py status` 可核对请求、分流与回执状态。运行 `uv run --offline python experiments/256-receiver-paired-corpus/score.py` 可只读核对评估参考、逐效果裁决和配对计分。
