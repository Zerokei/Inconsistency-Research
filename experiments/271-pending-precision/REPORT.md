# 实验 271 · 六项待裁报警复核

复核实验 270 的全部待裁主张，涉及五个项目、六项独立问题。Multichain 在 TRACE 两个配置各有一条相同报警，共对应七条工具记录。基于 registry 254 的同版本源码、原始报告和既有回执，三项按本轮评估计 FP，两项确认为固定 GT 之外的独立问题，一项继续待裁。本轮未重跑检测，新增检测及 Judge API 费用为 0 美元。

| 项目与入口 | 来源 | 裁决 | 关键依据 |
|---|---|---|---|
| [ALP · deposit](reviews/alp-deposit-whole-entry.json) | Scanner C1 | 按资料计 FP | 原始事件确认了直接兑换路径。现有记录未佐证完整存款完成分配和铸份额后，仍会动用超出入金的资产。 |
| [ALP · claim](reviews/alp-claim-whole-entry.json) | Scanner C1 | 待裁 | 个人账额与兑换额度的差异有同版本源码支持。仍缺同一部署、相应奖励币的应得金额和余额，以及一次可核实的完整结算结果。 |
| [Visor · deposit](reviews/visor-eoa-deposit-authorization.json) | Scanner E2 | GT 外确证 | 源码与已有记录支持普通账户付款和份额归属的独立授权问题。登记的 #69 是合约付款人的身份问题。项目原复盘已下线，可读的同期分析只支持原事件范围。 |
| [Quixotic · fillDutchAuctionOrder](reviews/quixotic-dutch-auction-authorization.json) | Scanner E2 | GT 外确证 | 项目业务说明和同版本订单授权逻辑支持拍卖成交是单独的授权问题。原始报告及 #77 覆盖挂牌卖单，二者的订单与授权边界独立。 |
| [LiquidX · withdraw](reviews/liquidx-withdraw-order-authorization.json) | Scanner E2 | 按资料计 FP | 同版材料显示赎回所得仍归原账户。可读事件记录确认存款问题，未佐证该赎回行为违反协议授权。多份模型回执重复提出同一主张。 |
| [Multichain · anySwapOutUnderlyingWithTransferPermit](reviews/multichain-transfer-permit.json) | TRACE 两组 | 各按资料计 1 FP | 原始披露与项目复盘指向其他许可入口。两组报警均未提出具体签名校验缺陷。登记版本只有底层签名接口，现有材料未佐证其通用报警。 |

“按资料计 FP”对应评估规范中的未获佐证结案，具体实现的安全性仍受证据范围限制。ALP 的原始事件索引和归档记录可读，部分原帖、Notion 页面及 LiquidX 的 SlowMist 原帖无法读取。各案记录列明已用材料、来源可访问性与源码哈希。Visor 和 Quixotic 的结论来自本轮对独立授权主张的复核，未加入 registry 254 的 171 个 GT。

## 整体 Precision

| 工具 | 命中 GT | 独立 FP | 待裁 | 实验 270 | 本轮已裁决 Precision |
|---|---:|---:|---:|---:|---:|
| Scanner | 132 | 28 | 1 | 83.54% | 132/160（82.50%） |
| ACTaint | 83 | 81 | 0 | 50.61% | 83/164（50.61%） |
| TRACE 原始 GPT-4o | 16 | 48 | 0 | 25.40% | 16/64（25.00%） |
| TRACE Luna 裸 JSON 兼容 | 30 | 35 | 0 | 46.88% | 30/65（46.15%） |

Precision 的分母为命中固定 GT 的独立根因数加独立 FP。两项 GT 外确证分别留痕，所有工具仍使用相同 GT 分母。若剩余 ALP 报警也被裁为独立 FP，Scanner 为 132/161（81.99%）。系统详情按家族目标计算，C1 为 4/6、另 1 项待裁，E2 为 8/11、另 2 项 GT 外确证。实验 108 与 251 的历史评测记录保存在原目录。

## 复核与发布

逐项证据在本实验目录的 `reviews/`。新评分从实验 270 的冻结分数和对应表重建，分别核对本轮源码与证据哈希、六项裁决与七条来源记录、各工具的独立 FP 和剩余待裁。ACTaint 直接引用冻结台账。网站构建时校验四个工具的 GT 命中身份和 FP 明细哈希。[本轮清单](manifest.json) · [分数与复核摘要](results.json) · [原实验](../270-comparison-precision/REPORT.md)

仓库根目录的只读复核命令为 `uv run --offline python experiments/271-pending-precision/reassess.py`。加 `--write` 可重建本轮派生对应表及分数。[整体对比](https://scanner-detector-progress.chritch.chatgpt.site/coverage?table=overall) · [六项裁决](https://scanner-detector-progress.chritch.chatgpt.site/coverage?view=precision-review)
