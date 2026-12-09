# 实验 70 · 既有代扣额度下，谁能替付款人发起业务

在 registry 203 的 100 个登记项目中，3,175 个有实现的公开可变入口有 213 个可达源码写定的代扣操作，其中 26 个可把付款人追溯到入口参数。七个指定 GT 全部进入候选，对应八个入口。94 个在研项目中，平均每项目 0.28 个候选，最大值为 4。这是已知 GT 的候选保留率，尚未测量 Taint 的漏洞确认率。[冻结规则](PROTOCOL.md) · [范围与源码哈希](manifest.json)

## Detector 筛什么

设 `U` 为付款人，`S` 为向代币发起扣款的业务合约，`C` 为调用业务入口的人。代币接受 `allowance[U][S]`，只能说明 `S` 有代扣额度。这里要检查的是，谁有权让 `S` 在**这笔业务**里使用该额度。

一个入口满足以下三个条件即进入候选。

1. 入口公开可达、有实现、可改变状态。沿同一登记源码单元内可解析的内部函数、基类或静态库调用，能找到固定的同质化代币代扣操作。具名调用及在源码中写定并执行的等价选择器编码均可计入。任意目标和任意调用数据本身无法确定存在代扣。
2. 该笔扣款的付款人可追溯到入口的形参或其成员。例如，订单中的 maker 和池子的 from 参数都可能成为付款人。付款人仅来自当前调用者或合约自身，或者来源未解析时，该笔扣款不产生候选。
3. 可识别的无条件调用者等式没有把该付款人限定为当前调用者。验签、Router 身份、其他角色及业务条件保留给复核。扫描不读取实际额度，也不要求业务合约显式调用 allowance。

每个项目按声明合约和入口实现内容去重，同一入口的多笔扣款计一次。扫描只读登记的 buggy 源码及目标区间。评估阶段才连接 GT 并核对入口、付款人和扣款位置。模型与链上调用均为零。

## 全量工作量

均值包含零候选项目。在研范围沿用实验 69，实验 67 可比范围额外限制到当时的目标声明及其基类。[逐项目计数与分布](results.json)

| 范围 | 项目 | 源码单元 | 公开可变入口 | 可达固定代扣 | 最终候选入口 | 每项目平均 | 有候选的项目 | 中位数 / P90 / 最大值 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 全部登记项目 | 100 | 161 | 3,175 | 213 | 26 | 0.26 | 14 | 0 / 1 / 4 |
| 在研项目 | 94 | 153 | 3,046 | 209 | 26 | 0.28 | 14 | 0 / 1 / 4 |
| 实验 67 同项目、同声明范围 | 83 | 95 | 1,488 | 139 | 19 | 0.23 | 10 | 0 / 1 / 4 |

在同一组 83 个项目及相同声明范围上，公开子步骤筛出 68 个入口，平均 0.82 个，本规则筛出 19 个入口，平均 0.23 个。两组数字衡量各自交给下游复核的工作量。[公开子步骤实验](../67-public-substep-frequency/REPORT.md)

## 七个 GT 的逐项核对

匹配要求源码哈希、声明、入口位置一致，且该付款人能追到登记要求的每一个付款位置。经库调用时，表列位置可以是调用固定代扣库的业务语句。166 两个入口都通过才算机制命中。[评估标准及源码引用](oracle.json) · [逐付款位置匹配结果](evaluation.json)

| GT 机制 | 被选中的业务入口 | 付款人来自 | 对上的付款位置（登记文件行号） |
|---|---|---|---|
| 004 Behodler | `FlashGovernanceArbiter.assertGovernanceApproved` | `sender` | 1861 |
| 008 Connext | `TransactionManager.addLiquidity` | `router` | 1531 |
| 026 Biswap | `V3Migrator.migrate` | `params.recipient` | 1082 |
| 055 BancorNetwork | 继承的 `TokenHandler.safeTransferFrom` | `_from` | 538 |
| 077 Quixotic | `ExchangeV4.fillSellOrder` | `buyer` | 1949、1956、1957 |
| 095 LiquidXv2Zap | `LiquidXv2Zap.deposit` | `account` | 412 |
| 166 Vader V2 | `VaderPoolV2.mintSynth`、`mintFungible` | 各自的 `from` | 5976；6140、6141 |

026 的付款人是结构体字段，055 采用固定选择器编码，077 的付款人与付款点隔着内部函数。8/8 表示这些已知入口连同付款证据皆有保留。其余 18 个候选入口缺少统一的漏洞裁决，不能用 8/26 估算精确率。023 Chainge 与 173 Yield 的指定通用执行路径均未作为该机制命中。Yield 的其他入口也产生了候选，项目名相同并不足以匹配 GT。

## 固定抽查的 12 个候选

抽样在查看 GT 匹配结果前按协议规定的哈希顺序确定，表中序号对应抽样文件的顺序，从 1 开始。同一底层代码可以通过多个公开入口出现。[样本、源码位置和付款人传播记录](sample.json)

| 样本序号 | 候选入口 | 付款授权复核 |
|---|---|---|
| 1、9、10 | ALP / StableCoinVault 登记源码中的三个 RFQ 成交入口 | 三个入口都能从 `order.maker` 扣款。正常 RFQ 路径验证 maker 对订单的签名，订单哈希绑定交易资产和数量，执行时按订单比例成交。未经授权者与合法代交订单者都可能和付款人地址不同。三个入口复用同一套结算逻辑。[订单哈希](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/AggregationRouterV5.sol#L3247) · [验签与结算](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/AggregationRouterV5.sol#L3654) |
| 2 | Gondi `refinanceFull` | lender 付款可由 lender 本人发起，也可由 borrower 提交经 lender 签名的 offer。反方向还有 borrower 付款分支。lender 发起时，该分支依赖已有贷款关系和 strictly-better 条件，未见 borrower 对差额扣款的新签名。单列为条件项，整入口无法作干净负例。[参与者、分支及扣款](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L162) |
| 3 | Centrifuge `InvestmentManager.requestRedeem` | manager 按参数 `user` 扣份额并为该用户记赎回单，入口有 `wards` 授权。正常 Pool 路径的 `withApproval(owner)` 实际检查 `msg.sender == owner`，再把同一 owner 转交给 manager。该解释以 Pool 属于已授权 wards 为前提。登记源码不足以验证实际部署与底层 share 的完整扣款实现。[Pool 身份检查](../../datasets/test_cases/centrifuge-m4/buggy/centrifuge-LiquidityPool.sol#L96) · [转交 owner](../../datasets/test_cases/centrifuge-m4/buggy/centrifuge-LiquidityPool.sol#L231) · [赎回扣款](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L414) |
| 4 | Gondi `addNewTranche` | 从 offer 中的 lender 扣本金和费用前，入口验证该 lender 对再协商 offer 的签名。源码支持签名者与付款人相同，签名字段的完整覆盖需结合哈希实现复核。[签名与扣款](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L349) |
| 5、6、7、8、11 | Vader V2 两个铸造入口、Biswap `migrate`、Bancor `safeTransferFrom`、Behodler `assertGovernanceApproved` | 5 个入口对上 4 个目标 GT，逐付款位置见上表。 |
| 12 | Vader V2 `BasePoolV2.mint` | 池子按参数 `from` 扣款，同时要求 `onlyRouter`。可见 Router 的正常加流动性路径把自身的 `msg.sender` 传为付款人。外层调用者支付自己的资产，池子这一层看到的 caller 却是 Router。[池子扣款](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L5295) · [Router 身份检查](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L5702) · [外层付款人绑定](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L6498) |

12 个样本中，5 个入口匹配目标 GT，4 个入口有付款方签名证据，2 个可沿受信合约解释正常代扣，1 个需分支及项目语义复核。后 7 个入口的判断只针对所列扣款路径。

## 三条预设合法对照揭示的边界

| 对照 | 入选 | 原因 |
|---|---|---|
| Vader 的 Router 代调用 `BasePoolV2.mint` | 是 | 池子入口的付款人确实来自参数。这是下游应保留并解释的合法路径，与抽样第 12 项重合。 |
| Bancor `convertByPath` 的正常付款 | 否 | 程序追到了固定代扣，并把付款人追溯为当前调用者，符合排除条件。[入口与付款传递](../../datasets/test_cases/dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report/buggy/MainContractFlattened.sol#L943) |
| Quixotic 经买家签名的 `fillBuyOrder` | 否，付款人追踪中断 | 固定付款步骤可达。入口将 `buyer` 填入本地新建的 `BuyOrder` 后，扫描器未恢复 `buyOrder.buyer` 的来源。人工复核能看到买方验签。按候选定义，该入口应当入选并交给下游解释。[构造订单](../../datasets/test_cases/dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report/buggy/MainContractFlattened.sol#L1683) · [买方验签](../../datasets/test_cases/dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report/buggy/MainContractFlattened.sol#L1695) |

**结论。** 以固定付款步骤和参数来源筛候选，在本库的复核工作量有限。签名订单和受信 Router 都说明，进入候选后应继续追问付款人在哪个环节同意了这笔具体业务。静态计数会漏掉已知的本地结构体构造，也受限于单源码单元的调用解析。七个已知 GT 全部保留，无法据此推断新项目的泛化召回率。

## 只读核验

在仓库根目录运行以下命令。第一条从登记源码重新计算清单、逐项目统计、固定样本与 GT 匹配结果，并逐字节比对。第二条核查合成样例中的付款形参、本人付款、内部转交与固定调用形式。

```sh
uv run --offline python experiments/70-delegated-payer-census/census.py
uv run --offline pytest -q experiments/70-delegated-payer-census/test_flow.py
```
