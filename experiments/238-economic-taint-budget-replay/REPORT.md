# 实验 238 · 三份截断终审的统一预算复测

**3/3 份请求取得有效裁决。#99 恢复同根因命中，两项合法扣款对照均正确排除。** 将这三份回执代入 234 的原队列后，直接扣款 6/6、代扣指令 7/7、权益增记 6/6，共命中 19/19 个开发 GT 根因。这个成绩包含两次运行；原 234 单轮为 18/19。[逐入口成绩](results.json) · [根因复核](adjudications.json)

| 入口 | 原预算 4,000 | 新预算 20,000 | 实际输出 | 其中推理 |
|---|---|---|---:|---:|
| #99 UlyssesRouter.addLiquidity | 截断 | confirmed，同根因 TP | 2,878 | 2,640 |
| Safemoon.transferFrom，合法对照 | 截断 | refuted | 1,750 | 1,552 |
| USDV.transferFrom，合法对照 | 截断 | refuted | 3,158 | 2,973 |

#99 的新回执区分了出资方和份额接收人。Pool 从 Router 转入资产，把份额记给外层请求人；该入口没有证明 Router 的暂存资产归请求人所有。回复指出 Router 余额充足、存款成功的前提，符合 H-30 的已登记根因。Safemoon 和 USDV 的回复均匹配到同一持有人、调用者与数量的 allowance，额度不足使整笔交易回滚。[#99 回执](receipts/f127cf9524166d801d409267ea8aef715a4cc6e3220addfc9d77300231793ab9-taint.json) · [登记依据](../../datasets/test_cases/maia-2023-05-h30/description/assets/evaluation-reference.json)

registry_version 247。按原始回执的 incomplete_details.reason 选择实验 234 全部 46 份中的 3 份预算截断，每份独立提交一次。旧请求体按原始 SHA-256 重建，新请求仅改 max_output_tokens。模型仍为 gpt-6-luna、high、无工具；源码、授权命题、编译器声明、系统提示及输出结构均相同。三份答复的引用均落在所给源码行内。本次单次配对不能估计各预算的截断概率。[冻结清单](manifest.json)

合并统计沿用 234 的 58 个主评入口和多入口根因的验收口径。21 个目标入口命中全部 19 个根因，另有 2 个已核 FP、3 条报警待裁。17 项合法对照中 10 项由模型排除、3 项静态无候选、3 项模型待核、1 项误报。#65 全文仍属配对观察。3 份新回执以外的 43 份沿用 234，本轮没有在 20,000 上限下重跑全队列或更换正式版。[234 原始成绩](../234-economic-taint-regression/results.json)

只读核验命令如下，复核旧请求哈希、唯一变量、新回执引文及逐根因合并计数。

```sh
uv run --offline python experiments/238-economic-taint-budget-replay/replay.py verify
```
