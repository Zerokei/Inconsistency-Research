# 实验 152 · 已确认效果的独立来源复核

复用实验 149 的 32 个入口及原始 Taint 回执。14 个入口存在 26 个模型确认的效果，各用一次独立、无工具的源码复核。18 个入口沿用初判。复核器只接收原中性任务包与初判提出的效果表述；人工标签、原审资料和初判的裁决理由均留在评估端。模型 gpt-6-luna、high，各 10k，14/14 次有效。研究对象是已知开发集，registry_version 236。[预登记](manifest.json) · [逐项结果](results.json)

| 预登记策略 | TP | FP | Other_TP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|
| 149 基线 | 9 | 3 | 3 | 1 | 75% | 90% |
| 仅撤回被反驳的主张，open 保留并标注 | 9 | 1 | 3 | 1 | 90% | 90% |
| 将 open 也降为待证 | 6 | 0 | 2 | 4 | 100% | 60% |

26 个效果中有 16 个获支持、7 个待证、3 个被反驳。保守策略撤回 Twab.sponsor、Vader Pools.sync 的旧误报。它也撤回 Gondi 自费转账这项表述，但同一入口的清算记账通知得以保留，H-03 仍命中。同一效果可能有多种解释，度量沿用冻结的逐效果标签并按根因去重。

余下的 Vader.addLiquidity 误报为既存余额差额的归属。复核器将对应效果列为 open，按保守规则保留初判；这项并无第二次确认。Decent M-02 的 149 初判无报警，因此本轮没有送它复核。此开发集的首选候选为保守策略；激进策略保留在精度和召回的权衡中。已知开发集上的提升需要独立验证。[实际应用接口](apply_review.py) · [命题生成与证据验证](review_claims.py)

从仓库根目录运行只读校验：

```sh
uv run --offline python experiments/152-receiver-claim-review/trial.py verify
uv run --offline python experiments/152-receiver-claim-review/trial.py score | diff - experiments/152-receiver-claim-review/results.json
uv run --offline pytest -q experiments/152-receiver-claim-review/test_claims.py
```

单任务接口接受相同接收入口的中性任务包和已验证的一阶段答复，`--live` 启用模型，其余情况按请求哈希离线校验。技术失败保留初判并记录状态。
