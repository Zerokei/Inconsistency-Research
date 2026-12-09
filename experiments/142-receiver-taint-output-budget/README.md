# 实验 142 · 补跑跨合约公开子步骤 Taint 的 10 个截断入口

32 项全部取得有效答复。按独立根因复核，家族 Precision 为 **10/18（55.6%）**，开发 GT Recall 为 **10/11（90.9%）**。实验 136 的两个旧误报均在本轮再次出现。registry_version 235。[逐入口结果](results.json) · [补跑报警的逐项裁决](adjudications.json)

| 同一批 32 项 | 136 旧提示词，10k | 139 新提示词，10k | 142 新提示词，截断项补至 20k |
|---|---:|---:|---:|
| 有效答复 / 截断 | 23 / 9 | 22 / 10 | 32 / 0 |
| 家族 TP / FP / FN | 6 / 2 / 5 | 10 / 1 / 1 | 10 / 8 / 1 |
| Other_TP / 待裁决报警 | 1 / 0 | 0 / 0 | 1 / 0 |
| 家族 Precision | 75.0% | 90.9% | 55.6% |
| 开发 GT Recall | 54.5% | 90.9% | 90.9% |

10 个补跑入口均在开发 GT 之外。保留的 22 份答复已覆盖 10 个目标，并将 Decent M-02 判为证据不足。其余 21 个入口在完整结果中有 6 个产生 FP（8 个独立根因）、1 个命中家族外已知问题、12 个证据不足、2 个排除。家族指标沿用实验 136、139 的计分口径，Other_TP 单列。[旧版复核](../136-receiver-taint-evaluation/README.md) · [新版 10k 基线](../139-receiver-effect-verdict/README.md)

## 两项旧误报

| 入口和原主张 | 新版 20k 裁决 | 独立复核 |
|---|---|---|
| Loopring · `UniswapTokenSeller.sellToken`，他人余额的兑换所得会付给直接调用者 | 确认 | 同一 FP 再现。部署资料支持收款地址初始为零，但 Vault 同笔转入并兑换，现有记录未佐证归属他人的协议资金会留在 Seller。另报的输出币种选择即使在收款方固定时也存在，单独计一个未获佐证的 FP。 |
| Vader · `Pools.syncSynth`，只有 Router 的利息结算才可同步 | 确认 | 同一 FP 再现。模型指出了池份额记账的变化，原资料仍未建立只有利息结算能触发同步的业务义务。 |

两个入口在实验 139 均无有效答复，补跑后才能比较同一主张。对 Loopring 按收益归属与资产选择分别核对。对 Vader 保留旧复核的排他授权口径。[旧版逐项裁决](../136-receiver-taint-evaluation/adjudications.json) · [本轮逐项裁决](adjudications.json) · [Vader 同版本原审计](https://code4rena.com/reports/2021-04-vader)

## 10 项补跑的去向

| 接收入口 | 模型的入口裁决 | 对模型已确认效果的复核 |
|---|---|---|
| Spartan · `Pool.addForMember` | 确认 | 1 FP，未获佐证的剩余入金归属。 |
| `LinearVesting.vestFor` | 证据不足 | — |
| NOVO · `NOVO.transferFrom` | 确认 | 1 Other_TP，命中登记 V-1 的持有人 allowance 缺失。 |
| Loopring · `UniswapTokenSeller.sellToken` | 确认 | 2 FP，分别涉及收益归属和输出币种。 |
| Vader · `Pools.addLiquidity` | 确认 | 1 FP，未获佐证的剩余入金归属。 |
| Vader · `Pools.swap` | 证据不足 | — |
| Vader · `Pools.sync` | 证据不足 | — |
| Vader · `Pools.mintSynth` | 证据不足 | — |
| Vader · `Pools.burnSynth` | 确认 | 2 FP，分别涉及剩余 Synth 的归属和输出资产选择。 |
| Vader · `Pools.syncSynth` | 确认 | 1 FP，未获佐证的利息流程排他性。 |

这 10 项合计贡献 7 个 FP 和 1 个 Other_TP。复用的 22 项还包含实验 139 已发现的 Vader `redeemToMember` 成熟度记录 FP。依冻结的复核规范，FP 包含查过同版本原始资料仍未获佐证的独立主张。例如，`burnSynth` 的输出资产确实可选，原审计 H-11、H-13 记录的是另外两个入口的输入计价问题。该报警按未获佐证结案，保留源码所示差异供进一步评议。[评分规则](../../misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md#未匹配报警的快速裁决) · [同版本审计](https://code4rena.com/reports/2021-04-vader) · [Spartan 原审计 L-34](https://code4rena.com/reports/2021-07-spartan#l-34-attacker-can-trigger-pool-sync-leading-to-user-fund-loss)

## 运行与复算

沿用实验 139 的冻结源码包、提示词、模型 `gpt-6-luna`、推理强度 `high` 和输出校验。仅对上次因 `max_output_tokens` 截断的 10 项重新派发，每项请求只将上限从 10,000 改为 20,000，保留首次服务端裁决。其余 22 个入口读取原始回执及原复核。保留一次连接建立前的 DNS 失败记录。每个入口的请求哈希及回执来源列在结果中。这是同一开发队列的混合预算实测，未测全量 20k 或项目留出表现。[清单](manifest.json) · [新版提示词](../139-receiver-effect-verdict/prompt.txt)

从仓库根目录执行以下只读复算，可校验请求与回执、重建 32 个入口的裁决及指标，并与冻结结果逐字节比较。

```sh
set -o pipefail
UV_CACHE_DIR="$(mktemp -d)" uv run --offline python experiments/142-receiver-taint-output-budget/evaluate.py | diff - experiments/142-receiver-taint-output-budget/results.json
```
