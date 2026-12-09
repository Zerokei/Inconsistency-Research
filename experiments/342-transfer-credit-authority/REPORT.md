# 实验 342 · 谁为这笔余额增记出资

Scanner 1.0.0.dev9 在目标 179 条转账增记报警中消掉 **32 条（17.9%）**。按同一入口和同一次写入核对，32 处均已消警。选入的 25 份配置还少了 17 条其他报警，全部五族合计 **1343 → 1294，净少 49 条，新增 0 条**。面板内原有 **20/20 个同根因 GT** 全部保留，34 个原见证的完整决定指纹逐一相同。[逐笔证据与分配置计数](results.json)

## 哪些写入可以解释

| 原 179 条中消警的原因 | 报警行数 | 源码要求 |
|---|---:|---|
| 给收方计入本次转账本金或扣费后的净额 | 17 | 本次授权扣款来自同一余额账本，实际写入引用该扣款或由它扣费得到的净额 |
| 给手续费收款方计入本次转账扣出的费用 | 4 | 该笔入账对应计算净额时扣去的一项，有唯一的手续费写入与之对应 |
| 写入实际在减少余额 | 5 | 在本次写入前观察到该账户的余额，从中有界扣减；对扣方的权限检查通过 |
| 写入实际在更新授权额度 | 6 | 源码把写入绑定到该所有者和 spender 的 allowance，caller 可以调整自己的授权或减少授给自己的额度 |
| **合计** | **32** | |

另外 17 条包括 9 条扣账、7 条增记和 1 条转账目的地报警，来自同一提取器在其他操作或入口上的效果。全部 49 条涉及 21 个不同的场景内源码位置。报警按执行入口、操作和决定计数，同一源码行可以执行多次。消警计数反映原报告与当前源码授权证据的逐行比较。正式 GT 清单与全库 FP 裁决沿用原数据。[固定样本与口径](manifest.json)

例如，NGFSToken 第 403 行从付款人余额扣款，第 481 行的内部函数在不同调用中分别给收方和手续费账户入账；经 transferFrom 进入时，第 509 行还会从付款人授予本次 caller 的 allowance 中扣减。本轮在它的两种转账入口里合计消掉 9 条目标增记和 2 条扣账报警。同一文件第 481 行在其他路径上仍有 12 条目标报警。冻结的证据记录了本次调用内扣款、净额和每次入账各自的效果编号，可以区分重复执行的同一条写入。[源码扫描图](after-runs.json.gz) · [每次消警的依据](results.json)

## 识别和验证

静态层从编译宿主的余额及授权查询恢复底层账本，用存储读取版本区分同一账户的当前余额与过期余额。只对能连接到本次扣款的操作提供依据。扣款人是另一地址时，证明还需绑定所有者、实际 spender 及成功路径的授权。数据流比较用来辨认本金、净额或手续费，图上仍使用离散的授权依据。汇率公允性或兑换价值未纳入本实验。匿名图规则和 Decider 提示词沿用原版本，选样用的两个 ABI 不参与风险判定。[账本与读取版本](../../Scanner/scanner/authorization/transfer_units.cjs) · [依据与效果绑定](../../Scanner/scanner/authorization/funded_transfer.py)

基于 registry_version 412 修订 2 的纯源码配置。从实验 340 冻结的 100 份实际报告出发，以实验 341 的 8 份报告更新对应配置，选出 transfer 和 transferFrom 中全部 179 条无依据增记，分布于 23 份配置。另纳入 #13、#31、#34 的真实对照，其中两份配置已在选样内。先用 NGFSToken 和 Gro 迭代，再用正常 Scanner 入口分别编译并验证新旧版的 25 份配置。计分逐项核对源码、编译配置、诊断、报告状态、原操作与匿名图。对新增出资依据后消警且操作定义相同的决定，移除新依据并重解会恢复原报警。重新分类的减记与额度更新另按原效果和同一源码位置核对。复用 242 份不同的 Decider 回执，新增模型请求 0 次。[计分程序](evaluate.py)

#13、#31、#34 的原根因见证均保留。上轮减少的 66 条 NFT 转记报警中，本面板覆盖的 48 条也全部保持消警。真实配置之外的源码对照验证了重复支付、重复手续费、可跳过的扣款、错误 spender、扣款和入账不在同一账本、读取过期余额、未绑定调用、刚创建的授权，以及转账旁的独立增记。[源码对照](../../Scanner/tests/test_funded_transfer.py)

Scanner 测试通过 50 项与 48 个子测试，仓库默认测试通过 389 项与 35 个子测试。只跑本轮源码正反对照用时 2.06 秒。

## 尚余 147 条

147 条原目标仍报警，分布于 58 个不同的场景内源码位置。146 条仍无依据。ShadowFi 的 1 条已有出资依据，但图上仍有未覆盖路径。两个反射型代币 Safemoon 和 ROIToken 分别占 36 条和 31 条，其中 62 条写入两套余额记录，5 条写入 allowance。两项目的 67 条集中在 19 个源码位置。后续可先检查能否用余额查询的分支条件，将实际写入绑定到当前角色使用的那套账本，再独立验证对应单位下的转出与入账。67 是待核报警量。

本实验验收范围为上述 25 份配置。最近一次 100 份配置的全库实测仍为实验 340 的 2847 条报警、45/123 个同根因 GT。[全库基线](../340-claim-funded-payout/REPORT.md)

## 复核与重跑

前三条命令分别只读复算冻结结果、跑源码对照、重跑快速面板。第四条扩大到 25 份配置，并复用同一输出目录中指纹匹配的结果。

```sh
uv run --offline python experiments/342-transfer-credit-authority/evaluate.py
PYTHONPATH=Scanner uv run --offline pytest -q Scanner/tests/test_funded_transfer.py
uv run --offline python experiments/342-transfer-credit-authority/run.py /tmp/scanner-transfer-credit
uv run --offline python experiments/342-transfer-credit-authority/run.py /tmp/scanner-transfer-credit --panel
```

在独立副本恢复 dev8 时，将本实验 original/compiler.cjs 放回 Scanner/scanner，其余 original 文件放回 Scanner/scanner/authorization，移出 dev9 新增的 funded_transfer.py、transfer_units.cjs。恢复后的 Scanner 实现指纹与 manifest 的 baseline_implementation 一致。run.py 的 --baseline-root 指向包含恢复版 Scanner 目录的根；evaluate.py --freeze BEFORE AFTER 会从两份配置目录重建归档。实验 340、341 的输入与回执保持冻结。[归档指纹](artifacts.json)
