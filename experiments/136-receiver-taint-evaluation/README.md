# 实验 136 · 跨合约公开子步骤 Detector 的端到端复核

registry_version 235。按实验 134 的默认入口重建 15 个有首轮任务的源码包，将全部 32 项按原配置交给 Taint。11 个开发 GT 在分流后全部入队，最终确认 6 个。按独立根因计数，**家族 Precision 为 6/8（75.0%），Recall 为 6/11（54.5%）**。TP 6、FP 2、FN 5、Other_TP 1、待裁决报警 0。该召回率的分母是冻结的 11 个开发 GT。[逐入口结果](results.json) · [报警逐项复核](adjudications.json)

| 入口分组 | 命中目标 GT | 命中其他已报告问题 | 误报 | 模型排除本模式 | 模型判证据不足 | 输出截断 | 合计 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 开发 GT | 6 | 0 | 0 | 0 | 4 | 1 | 11 |
| 其余入口 | 0 | 1 | 2 | 2 | 8 | 8 | 21 |
| 全部 | 6 | 1 | 2 | 2 | 12 | 9 | 32 |

一个入口可返回多个业务效果。只要有一个效果获模型确认，就逐条复核其主张。同一入口只有排除和证据不足两种结论时，入口计为证据不足。32 份均有服务端回执，其中 23 份通过回答校验，另外 9 份的结束原因为 `max_output_tokens`；本轮保留首次裁决。若按“报出任一已核实问题”的入口口径，9 个报警入口中有 7 个命中，入口 Precision 为 77.8%。[评估规范](../../misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md#评估统计的计数口径)

## 11 个开发 GT 的去向

| Taint 结果 | 开发 GT |
|---|---|
| 确认 6 个 | GYM 的存款记账、GFA 的奖励记录写入、奖励生成、奖励清账，以及 Gondi H-03 和 Vader H-14。 |
| 证据不足 4 个 | Decent M-02 的部署与收费路径、GFA 奖励初始化后的改写职责、PoolTogether H-02 的中继与下游配置、Yield M-07 的工厂公开创建语义。 |
| 输出截断 1 个 | Decent M-03（`UTB.receiveFromBridge`）。 |

## 另外 21 个入口中的 3 个报警

- Loopring Seller 的报警依赖存在应归属于特定主体的残留余额。登记的历史事件支持另一种根因，正常调用在同一交易内转入资产并兑换。按未获佐证计 FP。[登记资料](../../datasets/test_cases/dc-eth-0x4b89f8996892d137c3de1312d1dd4e4f4ffca171-01-report/description/assets/evaluation-reference.json) · [实例来源](../../datasets/test_cases/dc-eth-0x4b89f8996892d137c3de1312d1dd4e4f4ffca171-01-report/description/assets/seller-provenance.json)
- Vader 的 `Pools.syncSynth` 报警依赖只有利息结算才有权触发同步。源码与原报告均未建立这一排他职责，也未证实一笔有其他业务归属的余额受到损害。按未获佐证计 FP。[源码复核](../127-receiver-manual-audit/CASES.md) · [同版本原审计](https://code4rena.com/reports/2021-04-vader)
- Vader 的 `redeemToMember` 报中了原审计 M-17 所述的本次赎回金额与合约总余额错配。报告保留了项目方对两步调用用法及严重性的异议。模型也指出仅限制调用来源仍会留下金额错配。本轮计作一个家族外已报告问题，单列为 Other_TP。[原审计 M-17 及项目方意见](https://code4rena.com/reports/2021-04-vader#m-17-vaderredeemtomember-vulnerable-to-front-running)

## 复算

模型为 `gpt-6-luna`，推理强度 `high`，输出上限 10,000 token，每个接收入口一个请求，工具关闭。清单固定了源码清单、输入包、32 个 Taint 请求的 SHA-256 和提示词。GT 对照和人工复核只进入评估。[协议](manifest.json) · [冻结输入](packets.json.gz) · [回执](receipts)

在仓库根目录离线重算。脚本验证每一份回执的请求身份和已完成答复，逐条检查人工裁决是否覆盖全部确认效果。

```sh
set -o pipefail
UV_CACHE_DIR="$(mktemp -d)" uv run --offline python experiments/136-receiver-taint-evaluation/evaluate.py | diff - experiments/136-receiver-taint-evaluation/results.json
```
