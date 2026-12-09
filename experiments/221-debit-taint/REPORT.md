# 实验 221 · IR 直接扣款候选接旧版 Taint

实验 220 的静态候选交给实验 86 的第三方直接扣款 Taint 后，6/6 个登记机制、7/7 个目标入口报警，10 项合法动作零误报。合法对照中 7 项由 Taint 判为有授权依据，1 项清算待核，2 项本人扣款在静态阶段排除。registry_version 247，本轮为已知开发集上的一次独立运行。[逐项结果](results.json) · [报警裁决](adjudications.json)

## 输入与口径

从 220 的候选文件原样取出 40 条效果，按“源码哈希、宿主、入口签名”归成 15 个任务；7 个目标入口、8 个有候选的合法入口。沿用 86 的提示词、扣款问题、源码行号裁剪、输出格式、gpt-6-luna High、4,000 输出 token 上限、零工具。每个入口发起一个新请求。变动仅在候选来源及相应的取证锚点，observations 中追加了同入口的原始候选记录，未发送 220 的授权结论、GT、对照标记或漏洞说明。同源码的 29 份历史 86 扣款材料使用旧锚点重新生成时，documents 与冻结产物相同。[冻结清单](manifest.json) · [输入](inputs.json) · [原版协议](../86-full-detector-e2e/PROTOCOL.md)

模型给出 7 个 confirmed、7 个 refuted、1 个 unresolved。全部为有效的首次请求回执，逐项核对了请求体哈希。每个报警的入口、有效主体、授权差异及经济效果均与登记根因对上，结构化 source_lines 引用都在该次证据包内。按入口统计 7 TP、0 Other_TP、0 FP、0 FN、0 待裁决报警；该开发集 Precision 7/7，Recall 7/7。按机制去重 Recall 6/6。额外的 PoolRouter.batch 业务边界没有本地扣款候选，单列于两个分母之外。[回执](receipts/) · [评分程序](score.py)

| GT | 入口 | Taint 所确认的主体与授权差异 |
|---|---|---|
| #16 ShadowFi | burn | account 持有被扣余额；开盘、黑名单与余额条件没有验证 account 的授权。 |
| #28 NOVO | transferFrom | sender 的余额实际减少；锁仓和交易开关未构成 sender 对操作人及 amount 的额度授权。 |
| #41 SafeMoon | burn | from 是被扣账户，固定桥接目的地址无法证明操作人经授权；回执直接引用历史指定扣款行 L1547。 |
| #76 Reaper | redeem、withdraw | 两个入口都扣 owner 的金库份额；数量分别来自 shares 和由 assets 换算出的份额。两个报警对应同一机制。 |
| #142 USDV | transferTo | 本代币按 tx.origin 扣款，直接调用与经合约调用时，发起人与该账户的关系不同。 |
| #143 Vader | transferTo | 同一身份差异发生在 Vader 代币的账本。按历史登记计作第二个机制；两项共享一种设计。 |

## 十项合法对照

| 结果 | 数量 | 对照 |
|---|---:|---|
| refuted | 6 | ShadowFi、SafeMoon、Reaper 的 ERC20、USDV、Vader、Yield 的 ERC20 各自的 transferFrom。核对了匹配的持有人、spender 与数量；SafeMoon、USDV、Vader 还识别出后置额度检查失败会回滚扣款。 |
| refuted | 1 | SafeMoon.mint 的扣款来源固定为桥接账户，入口受白名单约束。 |
| unresolved | 1 | RToken.seize 在改写 borrower 的份额前调用 cointroller.seizeAllowed。证据包没有完整展示这项政策如何绑定调用市场、borrower 与数量。 |
| 静态排除 | 2 | ShadowFi.triggerBuyback、Reaper.redeemAll 均从调用者自己的账本扣款，未产生 Taint 请求。 |

同一批候选上的确定性 IR 授权核对命中 3/6 个机制，当前 Taint 命中 6/6。新增确认来自 #28、#142 和 #143。这项比较测量了已知入口的终审差异，全库效果和跨项目泛化仍须独立评测。[实验 220](../220-direct-debit/REPORT.md)

## 离线复核

在仓库根目录运行以下命令。第一条从 220 的冻结队列及 86 的源码索引重建并逐字节比对输入。第二条核对请求体、回执、裁决与分数。两条均不发送模型请求。

```sh
uv run --offline --no-sync python experiments/221-debit-taint/prepare_batch.py
uv run --offline --no-sync python experiments/221-debit-taint/score.py
```
