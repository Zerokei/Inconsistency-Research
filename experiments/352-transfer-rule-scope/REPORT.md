# 实验 352 · 上一版转账规则覆盖了多少同类误报

从实验 348 已复核、归因为账户额度的 22 条 FP 中，取签名为 `transferFrom(address,address,uint256)` 的全部 15 条，分布于 12 份配置。用 Scanner dev13 的默认管线查同一宿主、入口、文件字节位置、决定类型和操作数，**1 条已消警，14 条仍报**。已消警的是 Backd 的收方增记。实验 351 同时消掉的 Backd 来源扣账没有被抽入这 15 条。11 份配置离线重编，Backd 复用实验 351 同版输出，回执齐全。3 份配置有部分编译组诊断，15 条目标均获得可行决定。这批样本用于估计已知同类误报上的效果。[清单](manifest.json) · [逐条结果](results.json)

当前规则要求识别出执行宿主的余额账本，恰有两笔余额写入，同一调用帧和相同控制条件。现有授额度检查只查扣减时已经成立的守卫。Spartan 的 Pool 和 Synth 先写入两端余额，再检查有限额度，失败会撤销这两次写入。Centrifuge 则会先消费有限额度。NGFSToken、GFA 和 Vader 在不同分支出现多次余额写入。对账户指令权的判定需要区分成功调用的约束与单条写入之前的控制条件。[Spartan 源码与原图](../348-stratified-authorization-review/EVIDENCE.md#spartan) · [被测规则](../351-ledger-transfer-instruction/REPORT.md)

Backd 剩下的 61 条中有 40 条账本增记、12 条付款目的地、7 条扣账、1 条 spender 和 1 条发行。40 条增记中的 37 条来自三个奖励检查点。其中 15 条为按该账户持仓和积分差累计份额，15 条为把全局积分抄到该账户的上次结算位置，另外 7 条更新 boost 或余额。37 是按入口统计的报警数，涉及 10 个源码位置。这些操作属于不同语义，是否应消警需逐义务检验。[各位置的原句和入口](backd.json)

在仓库根目录运行 `uv run --offline python experiments/352-transfer-rule-scope/review.py` 可在 dev13 上复测 15 条。使用 `--rebuild` 会替换专项扫描结果。
