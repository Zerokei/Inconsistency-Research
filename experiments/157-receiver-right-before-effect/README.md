# 实验 157 · 在接收端操作前核对权益

针对 152 的 7 项 open，以状态变化前的权利归属、或者新增负债应受的既有业务条件为准复核。在 4 个入口上各进行一次新的 10k 请求，全部有效。未知实际部署值单列。规则与两种读法均在调用前冻结。[清单](manifest.json) · [逐主张回执与评分](results.json)

| 版本／规则 | 家族 TP | FP | Other_TP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|
| 152 保守复核 | 9 | 1 | 3 | 1 | 90% | 90% |
| 157 主规则：重复待证的效果退出报警 | 8 | 0 | 2 | 2 | 100% | 80% |
| 157 对照：仅撤回明确反驳的效果 | 9 | 1 | 3 | 1 | 90% | 90% |

Vader.addLiquidity 的两个余额归属主张均再次待证，该 FP 退出主规则；同入口对 Anchor 的家族外命中也退出。GYM 和 GFA 的相关效果获得支持。Decent M-03 的桥后调用来源仍待证，使主规则失去一个家族真阳性，加上始终未命中的 Decent M-02，共 2 FN。对照规则没有撤回任何主张。在同一开发集上保留两种有不同取舍的版本；单次实验不能证明 0 FP 在新项目上成立。[主规则单任务接口](apply_temporal.py)

```sh
uv run --offline python experiments/157-receiver-right-before-effect/trial157.py verify
uv run --offline python experiments/157-receiver-right-before-effect/trial157.py score | diff - experiments/157-receiver-right-before-effect/results.json
```
