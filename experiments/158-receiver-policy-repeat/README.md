# 实验 158 · 冻结复核规则后重新提交

复用 149 全部一阶段回执，以相同请求正文重新提交 152 的 14 份二审；本次二审有 open 的 2 个入口各重新提交一次 157 的第三审。新回执独立归档，不覆盖第一次答复。二审和三审共 16 次，有效 16 次。复测检验的是固定一阶段输出后的裁决稳定性；不能据此推断重跑整条流水线的方差。[预登记](manifest.json) · [复测回执与结果](results.json)

| 同一批 32 项、10 项家族 GT | 家族 TP | FP | Other_TP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|
| 149，冻结基线 | 9 | 3 | 3 | 1 | 75.00% | 90% |
| 152，首次保守复核 | 9 | 1 | 3 | 1 | 90.00% | 90% |
| 152，原样复测 | 8 | 3 | 2 | 2 | 72.73% | 80% |
| 157，首次在操作前复核权益 | 8 | 0 | 2 | 2 | 100.00% | 80% |
| 157，原样复测 | 8 | 2 | 2 | 2 | 80.00% | 80% |

26 个二审主张中，18 个三分类判断相同。152 复测恢复了原先撤回的 Twab.sponsor 和 Vader.sync 两项误报，同时丢失家族内 Decent M-03 和家族外 Vader H-10 的对应效果。157 两轮命中相同的 8 个家族 GT，但复测中的 Twab.sponsor 和 Vader.addLiquidity 两个 FP 仍被保留。两次三审共同触发的一条主张也给出了不同分类。本次不在两份答复之间逐案挑选。两次实测不足以估计总体误差分布。

实验 152 的 90%/90% 和 157 的 100%/80% 只代表首轮结果，均未在原样提交中复现。继续使用 149 作为默认基线，保留两种候选与配对证据。155 已核查 7 个项目外暂缓入口，对照缺少确认正例且均未触发二审。[项目外对照](../155-receiver-project-controls/README.md)

```sh
uv run --offline python experiments/158-receiver-policy-repeat/repeat.py verify
uv run --offline python experiments/158-receiver-policy-repeat/repeat.py score | diff - experiments/158-receiver-policy-repeat/results.json
```
