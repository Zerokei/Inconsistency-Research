# 实验 154 · 复查初判未确认的入口

从实验 152 的保守策略出发，独立复查实验 149 从未确认效果的全部 18 个入口。每包最多提出一项独立业务义务，只提交原始中性源码及同一份通用提示词。原先 14 个含报警入口直接沿用 152。18 个复查均在 10k 上限内完成。预登记的家族范围、开发队列和 registry_version 236 标签沿用前两版。[清单与请求摘要](manifest.json) · [裁决指令](prompt.txt)

| 同一批 32 项 | 家族 TP | FP | Other_TP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|
| 152 仅撤回有反证的报警 | 9 | 1 | 3 | 1 | 90% | 90% |
| 154 补入独立筛出的义务 | 9 | 3 | 3 | 1 | 75% | 90% |

18 项中，3 项被确认为新主张，7 项待证，8 项排除。Decent M-02 被排除：答复识别 UTB 的条件性收费，但只承认直调完成底层桥接，未认定两者承接同一应收费服务。竞赛说明把收费器描述为在 UTB 合约调用中收费，亦未明确所有独立 Router 服务的业务范围。这条公开说明未送给模型。[该案回执](receipts/1f9bc08c533ffa4027ac7aa6039e957689b99bf5cff2ebb438536d59d363b718-omission.json) · [审计项目的原始功能说明](https://github.com/code-423n4/2024-01-decent#scope)

三份报警都未命中已知根因。Maia 的 detach 使用调用者作为 gauge 键，并要求调用者已经附加在该用户上；其他 gauge 无法因此删除目标 gauge 的 boost。Vader 的 mintSynth 和 burnSynth 均把同一 Router 兑换结束后发放的池储备补贴理解为池对每笔独立操作的一项应收权益。受审版本和既有原审材料不足以建立这一义务。按共用的上游补贴规则归并为一个新 FP；若两个方向分别计，154 则为 4 FP、Precision 69.23%。这两项与旧版的 addLiquidity 余额归属是不同主张。[逐项复核](adjudications.json) · [完整结果](results.json)

开发集沿用 152 保守版本作为优先候选。此实验没有测量项目外泛化。完成回执及评分可在仓库根目录只读复算。

```sh
uv run --offline python experiments/154-receiver-omitted-duty/trial154.py verify
uv run --offline python experiments/154-receiver-omitted-duty/trial154.py score | diff - experiments/154-receiver-omitted-duty/results.json
```
