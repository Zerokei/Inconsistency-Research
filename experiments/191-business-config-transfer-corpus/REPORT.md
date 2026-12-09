# 190 版业务配置地址 Detector 全库回测

实验 191 使用 registry_version 237 的冻结范围对比实验 189。99 个项目、161 份源码已全部处理。154 个静态入口包含原有 142 个与新增的 12 个，65 个可证明有入口 owner 门槛，8 个初始化子步骤归并到外层。其余 81 个入口经过本地 SMT，9 个直送终审，72 个进入 Decider。两级模型均按 189 的问题、模型与输出校验重新取样。

## 全库结果

两个实验均覆盖 117 个纳入案例。家族召回以同一批 31 个登记根因为分母，含缺少类型化 AST 的两项。误报按独立根因去重，Other_TP 单列。[冻结协议](manifest.json) · [189 评分](../189-business-config-smt-corpus/scores.json) · [191 评分](scores.json)

| 全库指标 | 实验 189 | 实验 191（190 版 Detector） |
|---|---:|---:|
| 家族召回率 | 21/31（67.7%） | 25/31（80.6%） |
| 独立 FP | 2 | 2 |
| 家族 Precision | 21/23（91.3%） | 25/27（92.6%） |
| 家族 FN | 10 | 6 |
| Other_TP | 3 | 2 |
| 进入终审的入口 | 32 | 37 |

191 的 37 个终审入口中，32 个 confirmed、3 个 refuted、1 个 unresolved。另 1 个 XBridge #50 仅留下 started 记录。核对时终审进程已退出，批次锁已释放；记录中没有服务端响应或可验证的重试条件，保留原件并按无有效报警计入 FN。189 的 #50 也未计为命中，当时原因是终审引用校验失败。[#50 原始记录](taint/receipts/f9e53980b08f635ed26a8ccec5b68b2aed2775d093323ff2e92ef4ec04e3a6a6-taint.json) · [严格终审结果](taint/evaluated.json)

32 个有效报警经逐入口复核为 26 个家族 TP 入口、3 个 FP 入口、2 个 Other_TP 入口及 1 个原审已知的库外入口。两个独立 FP 与 189 相同，分别是 NFTX 子金库初始化和 Behodler 配置期的 `setDAO`。后者涉及两个继承入口。[逐条裁决与原审依据](adjudications.json)

## 五个开发回归案例

| GT | 项目与问题入口 | 189 终审命中 | 191 终审命中 |
|---|---|---:|---:|
| #59 | EtherCartel · `DrugDealer` | 0 | 1 |
| #61 | Cryptbond · `ToOwner`、`Mining24` | 0 | 2 |
| #73 | XBORNID · `XBornID` | 0 | 1 |
| #74 | LinearVesting · `init` | 0 | 1 |
| #111 | NewIntelTechMedia · `NETM` | 0 | 1 |

五个根因全部检出。#74 由 SMT 直送终审，其余五个入口均经 Decider 放行。三个 `transferOwnership` 对照入口均在终审前通过 owner 鉴权证明排除。[逐入口分流](routes.json) · [静态分组](cohort.json) · [五例入口参考](../190-business-config-transfers/reference.json)

相对 189，新增五项，失去 NFTX 工厂初始化 #113，全库净增四项，召回率提高 12.9 个百分点。#113 两次均由 SMT 直送，两次终审请求的 SHA-256 相同。189 采用 188 的 confirmed 回执；191 重新取样得到 refuted，终审把初始 owner 授予视为合法，并指出缺少实际部署时未初始化的证据。两个实验均将未经预授权的首次配置纳入家族评估。[189 终审请求](../189-business-config-smt-corpus/taint/requests.json) · [191 终审请求](taint/requests.json) · [#113 新回执](taint/receipts/b7973650152eb82a909d4b46a0753235aee89b5abd64d50eba1608742b7dfabf-taint.json)

## 离线核验

在仓库根目录依次运行，可核对 72 份预筛回执、37 个终审请求的身份与落盘状态，再按冻结裁决复算全库和五例结果。

```sh
uv run --offline python experiments/191-business-config-transfer-corpus/evaluate.py check-decisions
uv run --offline python experiments/191-business-config-transfer-corpus/evaluate.py verify
uv run --offline python experiments/191-business-config-transfer-corpus/score.py
```
