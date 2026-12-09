# 实验 170 · 要求 Decider 有更高把握才暂缓，审查量会增加多少

固定 134 的 87 项队列和其中 55 份实际暂缓决定，重读与请求摘要匹配的原始回执。仅当模型返回的 confidence 达到给定下限才采纳该次暂缓。confidence 是服务返回的独立字段，与某选项的概率不同。历史队列为 registry_version 235。项目外 RabbitHole 使用 167 的 registry_version 236 补源回执，单独投影，不混入队列。回放前已见该入口的漏失，五个预设点用于描述审查量变化。[冻结清单及哈希](manifest.json) · [逐入口明细](results.json)

| 暂缓所需最低 confidence | 送 Taint | 比默认新增 | 新增中人工可排除 | 人工有条件排除 | 人工应保留 | RabbitHole 会送审 |
|---:|---:|---:|---:|---:|---:|---|
| 0（原默认分流） | 32 | 0 | 0 | 0 | 0 | 否 |
| 0.25 | 35 | 3 | 1 | 0 | 2 | 否 |
| 0.50 | 46 | 14 | 5 | 3 | 6 | 是 |
| 0.75 | 65 | 33 | 18 | 8 | 7 | 是 |
| 1.00 | 87 | 55 | 33 | 15 | 7 | 是 |

在 0.50 这一点，原 55 项里人工评为应保留的 7 项有 6 项会重新送审，但同时多送 5 项有明确排除依据的入口。新增 14 项相当于原 Taint 队列增加 43.75%。人工标签描述当时是否有排除证据，并不说明是否存在漏洞。[127 的人工评审定义](../127-receiver-manual-audit/README.md)

独立送审实验已验证 RabbitHole 在补源后的 Taint 阶段能命中。历史队列中新增的 14 项在本轮仅回放分流，新的端到端 Precision、Recall 与误报量尚未测量。保留现有默认配置。[RabbitHole 单阶段实测](../169-receiver-deferred-taint-control/README.md)

```sh
uv run --offline python experiments/170-receiver-decider-confidence/replay.py verify
```
