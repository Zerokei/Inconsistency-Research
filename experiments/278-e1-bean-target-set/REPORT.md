# E1 评测目标集加入 Bean V-1

在 registry 257，AzukiDAO / Bean V-1 计入 E1「未授权直接扣款」。`Bean.claim` 由领取人发起，扣减的是 Bean 自身的库存余额。签名允许领取一次；同一权益已经兑付后，后续扣款超出了这份授权。实验 277 的 E1 终审明确报出这一根因。[单案评测](../277-bean-tool-comparison/REPORT.md)

| E1 V1 评测目标集 | 目标根因 | 目标 TP | FP | FN | Precision | 目标 Recall |
|---|---:|---:|---:|---:|---:|---:|
| 实验 238 原开发集 | 6 | 6 | 0 | 0 | 6/6 | 6/6 |
| 实验 278 扩展集 | 7 | 7 | 0 | 0 | 7/7 | 7/7 |

原目标为 #16、#28、#41、#76、#142、#143。其中 #76 有两个命中入口。新增 Bean 后，8 条目标报警对应 7 个独立根因。Bean 在实验 277 中已经计入 Scanner 系统命中；本次仅将该报警从 E1 的 `Other_TP` 改计为目标 `TP`。归类发生在单案检测之后，论文可分别报告原开发集 6/6 与事后归类的 Bean 1/1。[原版发布清单](../238-economic-taint-budget-replay/v1/release.json) · [本版目标与稳定标识](results.json)

本次复用既有回执，新增模型请求为 0。运行 `uv run --offline python experiments/278-e1-bean-target-set/rescore.py` 可核验根因去重、目标报警计数及新归属。[清单与输入指纹](manifest.json)
