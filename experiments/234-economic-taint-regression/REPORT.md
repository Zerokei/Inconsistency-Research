# 实验 234 · 三类经济效果共用 Taint 完整回测

**主评命中 18/19 个 GT 根因（94.7%），未达到 19/19 的发布门槛。本轮保留实验候选版本。** 唯一漏报为权益增记 #99。其静态候选已送审，模型用尽 4,000 个输出 token 后返回 incomplete，未给出终审裁决。#65 在标准源码片段和完整合约上均取得新的同根因确认。[冻结成绩](results.json) · [逐报警裁决](adjudications.json) · [#99 回执](receipts/71bd2f97a2f092b45ada.json)

| 家族 | 根因命中 | 目标入口命中 | FN 根因 | 已核 FP | 已核非目标 TP | 待裁报警 |
|---|---:|---:|---|---:|---:|---:|
| ③ 第三方直接扣款 | 6/6 | 7/7 | 无 | 0 | 0 | 0 |
| ④ 代扣指令授权 | 7/7 | 8/8 | 无 | 2 | 0 | 3 |
| 权益增记 | 5/6 | 5/6 | #99 | 0 | 0 | 0 |

在 registry_version 247 的冻结开发队列中，58 个主评入口有 45 个进入 Taint，10 个没有静态候选，3 个因原队列无法编译而未送审。沿用 225、227 的静态队列及标准片段、231 的编译器声明和 233 的共用提示。另对 #65 全文作一次预定配对观察，只用标准输入计分。全部 46 份请求各一次，无语义重试，43 份取得有效裁决。#76 和 #166 各有两个目标入口，均要求两个入口全中。结果只衡量这批开发样本。[回测清单](manifest.json) · [全部入口](panel.json) · [任务输入](inputs.json)

**权益增记。** #27、#46、#51、#65、#91 命中。#65 的两份新回执均识别出公开运行期入口允许调用者指定供应量并覆盖自己的余额。#99 在实验 227 的原提示下曾经得到同根因确认；本轮收到 max_output_tokens 终止原因，无法据此判断模型在完整输出时会如何裁决。与早期同类队列比较，总命中数仍为 18，但命中的根因发生了替换。[#65 标准片段](receipts/b316cd0458c0b1f14c40.json) · [#65 全文配对](receipts/8402337af87a79dca913.json) · [227 成绩](../227-credit-obligation-taint/results.json)

**17 个预设合法对照。** 3 个静态无候选，8 个由模型排除，3 个模型待核，2 个截断（Safemoon 与 USDV 的 transferFrom），1 个误报。该误报为 ExchangeV4.fillBuyOrder：买方签署了买单，支付条款与买方绑定，版税和平台费按协议配置分配。另一条误报来自非目标候选 Join.join。角色检查限制执行者，源码展示了正常授权的 Ladle 业务路径；回执仅以正常履职角色能传入 user 和 amount 为据。④其余三个报警分别涉及 LiquidXv2Zap.withdraw、ExchangeV4.fillDutchAuctionOrder 和 RewardsHypervisor.deposit 的 EOA 分支，沿用历史的独立待裁状态。相对 225，新增报警为 fillBuyOrder、Join.join 和 RewardsHypervisor.deposit。已核报警按入口计算 Precision 为 20/(20+2)，即 90.9%，另有 3 条待裁。[本轮裁决](adjudications.json) · [历史待裁依据](../89-delegated-payer-trust/adjudications.json)

## 只读核验

第一条命令绑定注册表、源码、历史输入、系统提示和主评入口。第二条核对每份新请求的线协议哈希、可见引文、回执与裁决材料，并重算发布条件。freeze 模式仅用于首次生成实验产物。

```sh
uv run --offline python experiments/234-economic-taint-regression/regression.py check
uv run --offline python experiments/234-economic-taint-regression/evaluate.py verify
```
