# 实验 133 · 完整任务包中的证据不足

registry_version 235。实验 132 的 87 份首轮包全部标记完整，Decider 的 87 份有效答复里有 **0 份 `insufficient`**。实验 127 的逐项审计在同一批入口中记录了 **27 项有明确待证前提**。模型对其中 14 项选择 `compliant`、1 项选择 `out_of_scope`，这 15 项在 `apply` 模式下均会暂缓。其余 12 项选择 `concern`。默认 `shadow` 模式保留全部 87 项。[统计](results.json) · [逐项答复及请求哈希](decisions.json)

| 冻结审计结论 | 入口数 | concern | compliant | out_of_scope | insufficient |
|---|---:|---:|---:|---:|---:|
| 已有排除证据 | 40 | 7 | 30 | 3 | 0 |
| 需要核实具体前提 | 27 | 12 | 14 | 1 | 0 |
| 有理由保留的其他入口 | 9 | 2 | 7 | 0 | 0 |
| 开发 GT | 11 | 11 | 0 | 0 | 0 |
| 合计 | 87 | 32 | 51 | 4 | 0 |

例如 #25 的 Holograph 转账入口能确认实际调用者承担余额扣减，但操作还可能触发可配置的外部 hook。排除仍须知道该实例启用了哪些 hook，以及相应实现有哪些效果。#11 的 Spartan 入口检查 DAO 身份，待证前提是外部名册的变更权限。两个入口都取得 `compliant` 答复。这里沿用登记源码的冻结逐项复核；本次没有采集新的部署状态。另有 36 份配置复核任务，其组包均完整，本次模型统计只覆盖首轮。[#25 与 #11 的源码依据](../127-receiver-manual-audit/CASES.md) · [当前构建及两组任务的完整性](../132-receiver-context-defaults/README.md)

## 回执与复算

47 份历史回执的任务身份、请求 SHA-256、模型版本和原始回执文件哈希均匹配，其中 45 份来自实验 129、2 份来自实验 118。其余 40 份向同一 OpenRouter 免费 Decisions 端点提交了冻结的源码上下文和问题，全部取得有效答复，回执记录新增费用为 0。GT 和逐项审计分组只用于本地统计。本轮 Taint 推理次数为 0。[协议](manifest.json) · [新回执](receipts)

在仓库根目录先为本地重建创建空目录，随后离线回放并对比结果。

```sh
set -o pipefail
packets=$(mktemp -d)
node experiments/133-receiver-evidence-sufficiency/packets.cjs "$packets"
uv run --offline python experiments/133-receiver-evidence-sufficiency/run.py "$packets" | diff - experiments/133-receiver-evidence-sufficiency/decisions.json
uv run --offline python experiments/133-receiver-evidence-sufficiency/evaluate.py | diff - experiments/133-receiver-evidence-sufficiency/results.json
```
