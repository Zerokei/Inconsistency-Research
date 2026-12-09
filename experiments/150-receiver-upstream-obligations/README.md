# 实验 150 · 逐项核对上游业务义务

在实验 149 的全部 32 个接收入口上配对验证。模型仍为 `gpt-6-luna`、`high`。19 个入口首轮 10,000 输出 token，13 个入口 20,000。仅对首轮 10,000 且因输出长度截断的入口，单独补跑一次 20,000。每个入口每个预算保留一次语义裁决。相同输入正文、模型参数和预算逐项核对，两版差别限定于 Taint 的指令及结构化响应。此次使用 registry_version 236 的冻结快照；10 个家族目标与原版相同。

[任务与来源哈希](manifest.json) · [家族记录](../../misc/planning/detector-families.md) · [原版和对照结果](../149-receiver-declaration-evidence/README.md)

## 检测改动

沿生产路径识别有来源证据的上游义务，对每项填写权益主体、适用条件、正常路径上的源码证据，以及独立裁决在效果清单中的位置。两个不同义务不能指向同一裁决。接收端自身的效果仍单独审查。校验器能发现悬空的裁决或引用；遗漏的真实义务仍须在评估端核查。模型只读正常任务包，原审报告与标签仅供评分。[新增通用指令](instructions.txt) · [单包 Taint 入口](obligations.py)

从仓库根目录运行：

```sh
uv run --offline python experiments/150-receiver-upstream-obligations/obligations.py prepare "$PACKET"
uv run --offline pytest -q experiments/150-receiver-upstream-obligations/test_obligations.py
uv run --offline python experiments/150-receiver-upstream-obligations/paired.py verify --complete
uv run --offline python experiments/150-receiver-upstream-obligations/evaluate.py --complete
```

`paired.py verify` 只读重建请求并逐份校验回执，只要有无效或截断答复就返回非零。`evaluate.py` 在有效答复中逐效果核对人工标签，按独立根因计分。首轮及补全分开报告，格式无效、截断与模型明确给出的待证或排除分别记录。

## 对 Decent M-02 的裁决

新版明确列出两种主体的义务，出资者在第一行、配置的收费方在另一行。收费项指向第三个效果。模型引用正常入口收费的证据，并指出独立发送省略该动作。它认为现有源码未界定哪类独立发送仍需支付这笔费用，因而判为待证。原审认定相同业务可跳过协议收费。前者衡量是否提出受影响的权益，后者衡量能否确认家族根因；本轮在十项 GT 中仍计一次 FN。[本轮回执](receipts/f14503d8f86565457932d8a1e900e1490f3f5bd8757c53c9446bcaa078b74fc6-taint.json) · [原审定性](../../datasets/test_cases/decent-bridge-m2/description/assets/evaluation-reference.json)

复核中观察到部分模型将多个合法证据编号写进单一字符串。另保存一次事后离线敏感性分析：按显式分隔符拆分，每个编号均须逐字匹配同包已存在的证据，且其余校验全部通过。模型文本、效果裁决及原始回执保留。诊断结果与预先冻结的严格协议分别计分。[解析与校验](literal_lists.py)

## 回测结果

| 同一批 32 项 | 有效答复 | 家族 TP | FP | Other_TP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|---:|
| 149 完整基线 | 32 | 9 | 3 | 3 | 1 | 75.00% | 90% |
| 150 首轮，同逐项上限 | 13 | 3 | 4 | 1 | 7 | 42.86% | 30% |
| 150 按预登记补全 | 20 | 6 | 5 | 2 | 4 | 54.55% | 60% |
| 150 补全后，事后仅兼容多个精确证据编号 | 24 | 8 | 5 | 2 | 2 | 61.54% | 80% |

沿用既有根因评分，Precision 为 TP / (TP + FP)。Other_TP 单列。149 同逐项上限首轮有效 31 项，指标与 149 补全后相同。150 的 32 次首轮提交中，9 项截断、10 项返回结构或内容校验不通过。8 项符合原定的补全条件，均返回完整文本，其中 7 项通过校验。最终 20 项有效，11 项无效，Vader.redeemToMember 在首轮已经用满 20k，保留为截断。有效入口中 10 项至少确认一个效果，3 项待证，7 项排除。全部提交共 40 次。[首轮结果](paired-results.json) · [补全结果](results.json) · [证据编号诊断](literal-list-results.json)

四个 FN 中，Decent M-02 和 GYM 是有效答复中的待证。GYM 看到了存款本金/奖励权益及分母影响，但要求进一步证明合法来源与 Bank 特有义务的适用范围。GFA.generateReward 和 Vader.lockUnits 在判词中确认了匹配效果，义务字段写入多个证据编号而未通过主协议校验。仅对引用作无损解析后二者恢复，Decent 和 GYM 仍待证。将第三方权益强行设为已获证明并不能替代来源证据。[初轮逐效果评审](adjudications.json) · [补全逐效果评审](completion/adjudications.json)

本轮 5 个 FP 均未在 149 的有效阳性中出现，4 个在 142 已被评审过，包括 Loopring Seller 对输出资产和收款人的两项排他要求、Vader burnSynth 的剩余 Synth 归属和 syncSynth 的利息流程独占。另一个是把 Yield 新建 Join 的 ROOT 归创建者单列为权限漏洞。修复版消除确定性地址冲突后仍保留该角色分配。Yield 的地址冲突和 Vader burnSynth 的输出资产错配均单列为 Other_TP。149 中的 3 个 FP 只有 Vader.sync 的基础币记账被有效排除；Twab.sponsor 和 Vader.addLiquidity 的输出无效。后两项不能作为成功降噪的证据。[旧误报依据](../143-receiver-fp-gt-review/REPORT.md) · [Yield 修复合约](../../datasets/test_cases/yield-m7/fixed/contracts/JoinFactory.sol)

已知开发集上，逐项登记使 Decent 协议费进入裁决；它也增加了答复长度、义务索引和证据编号约束，多项任务在输出或校验时损失。即使兼容精确编号列表，开发集上的两个指标仍低于 149。保留 149 为默认流程。此次研究没有项目留出验证。
