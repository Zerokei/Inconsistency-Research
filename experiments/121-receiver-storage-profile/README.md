# 实验 121 · 跨合约接收入口的 storage 写入特征

## 167 个候选中的分布

| 对 B.g 观察到的源码特征 | 开发目标（11） | 其他候选（156） | 共排到前面 |
|---|---:|---:|---:|
| 入口体或可解析的内部函数、modifier 有写入 | 8 | 110 | 118 |
| 入口体直接出现至少两个写点 | 7 | 34 | 41 |
| 含内部函数，写到至少两个不同的 Solidity 状态变量 | 6 | 64 | 70 |
| 含内部函数，用入口的地址参数作为至少一层索引来写 | 4 | 58 | 62 |
| 向 storage 数组追加记录 | 3 | 11 | 14 |
| 将入口参数写入无索引的标量字段 | 3 | 4 | 7 |
| 在索引含地址参数的同一写点执行扣减或赋零，或满足前两行任一条件 | 8 | 30 | 38 |
| 没观察到本地写，但观察到外部调用 | 3 | 23 | 26 |
| 上述 38 和 26 份一起优先审查 | 11 | 53 | 64 |

追加捕捉 #13、#31、#33；无索引标量捕捉 #32、#115、#172；带地址参数键的扣减捕捉 #133（另 16 个候选），赋零捕捉 #34（另 8 个候选）。各列按入口去重。#172 的赋值在同一次调用内清零。#115 包含结构体成员 `_auctionResults.recipient = _rewardRecipient` 及状态变量 `_lastSequenceId = _sequenceId`。地址作键只说明索引的来源，可能是账户，也可能是资产。

仅按入口体有两个写点，7 个目标中有 4 个来自同一 GFA 合约；#13 的仓位写入藏在私有函数里。按写入内容组合，去除 GFA 后仍观察到 4/7 个目标和 30/155 个其他入口。#80、#81、#83 三项的本地写入均为空，但有对外调用，与另外 23 项组成第二组。两组合并后，7 个开发源码包优先 23/40，其他源码包优先 41/127。合计优先 64/167，余下 103 份待独立验证。

这两个组合均在观察开发目标后提出。本轮只测静态特征的出现频数，未重新运行 Taint，也未裁决其余 156 项。全部 167 个入口均已定位，其中 4/11 个目标、103/156 个其他入口带有至少一种解析限制。具体包括 86 个入口至少有一处内部调用未解析、44 个入口至少有一处存储引用或键来源未解析，两者可能重叠。已定位的写点可计数，“没观察到本地写”可能源于分析不完整。[完整计数与分母](results.json) · [逐入口结果](profiles.json)

## 逐项核对业务效果

分母为 registry 235 实验 120 保留的 167 个接收入口任务，11 个为已知开发目标，另外 156 个沿用原来的未裁决状态。人工核对分别追到本合约、内部辅助函数以及由其他合约负责的状态。源码结构可能包含多条路径，部署条件与实际交易提交情况不由 AST 计数确定。

| 开发目标 | 实际写了什么 | 观察写入时需要跨过的边界 |
|---|---|---|
| #13 GYM | 按传入的受益人累加仓位、追加存款记录，同时更新池的总量。正常 Bank 把已转入的本金和受益人传给 Pool。 | 入口调用私有 helper 才出现 Pool 的写入。[写仓位](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/MainContractFlattened.sol#L1906) |
| #31 GFA | 追加受益人的奖励记录、登记新受益人并增加总余量。 | Reward 本地，地址键来自参数。[源码](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L344) |
| #32 GFA | 写释放比例、精度等共享配置，后续奖励计算读取其中的比例。 | Reward 本地，参数作为值写入。[配置](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L338) |
| #33 GFA | 读取已存的受益人列表，用传入价格计算并更新待领金额、历史和总量。 | Reward 本地，账户键来自原有存储。[记账循环](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L355) |
| #34 GFA | 将指定账户的待领金额清零，并按之前读到的金额减记总余量。 | Reward 本地清账，付款发生在上游。[清账](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L394) |
| #80 Decent Bridge | Router 读取配置并发起带载荷桥接；使用登记的 DcntEth 实现时，余额和总供给在代币合约上扣减。 | Router 的本地存储没有对应写入。[Router 外调](../../datasets/test_cases/decent-bridge-m2/buggy/DecentEthRouter.sol#L483) · [代币余额与总供给](../../datasets/test_cases/decent-bridge-h1/buggy/DcntEth.sol#L1387) |
| #81 Decent UTB | 回调转交桥后指令；相关资产的余额和额度变化发生在代币合约，具体操作取决于指令及配置。 | UTB 及本地 helper 只读配置。[回调](../../datasets/test_cases/decent-utb-m3/buggy/UTB.sol#L534) · [执行器](../../datasets/test_cases/decent-utb-m3/buggy/src/UTBExecutor.sol#L59) |
| #83 Gondi | Distributor 在 memory 计算各份回款并发送通知，配置满足条件时，登记的贷款管理器更新费用、未偿债务或队列账。 | 主要核算写入发生在下游。[通知](../../datasets/test_cases/gondi-h3/buggy/LiquidationDistributor.sol#L1854) · [Pool 核算](../../datasets/test_cases/gondi-m10/buggy/Pool.sol#L4979) |
| #115 PoolTogether | 更新最新拍卖结果及序号，下游 PrizePool 再写开奖号码等状态。 | 接收端和下游均有持久业务效果。[拍卖结果与序号](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L10466) |
| #133 Vader | 同一份额表下，从参数指定的成员账户扣减，再加到直接调用者名下。 | Pools 本地，同一变量、两个账户键。[份额写入](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L746) |
| #172 Yield | 工厂先写入资产供构造器读取，随后将该字段清零。主要效果是占用按资产决定的部署位置，新合约还会登记角色。 | 两次本地赋值只提供暂存，保留下来的效果涉及部署和新合约。[创建与清零](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L2125) |

人工确认 8/11 在 B 本地至少执行某种写入，其中 7 项直接修改并保留业务状态，另 1 项为 #172 暂存后清零。#80、#81、#83 的主要状态效果位于下游。这里按同一部署配置、成功执行且满足该路径前提解读。

**同一合约内的对照。** 两个 Vader Pools 入口都改同一份额表两次，写点数和状态变量数完全相同。区别在于扣谁的份额。`lockUnits` 从 `[token][member]` 扣，向 `[token][msg.sender]` 加；`unlockUnits` 恰好反过来。两者都属于这 167 个候选。仅发现索引里有地址参数也区分不了它们，因为两者的第一层键都是传入的 `token`。若要靠记账方向判断，还须弄清在哪一层索引选中了承担扣款的账户，以及上游如何授权。[两个入口](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L746)

直接写入只数入口函数体；本地可达写入额外跟进能静态定位的内部调用及 modifier。源码中的两个写点可能位于不同分支，也可能先写后清同一字段。两个不同的状态变量按 Solidity 声明去重，同一 mapping 的不同账户都归入同一声明。未能解析的继承、函数或键来源另有标记。下游合约的余额、部署后的状态和实际生效权限需分别核对。

## 离线复算

inputs.json 冻结 167 个任务 ID、包摘要及入口源码位置。运行 AST 分析时只读取登记源码与中性入口标识，评分阶段才读取开发 GT 身份。可从实验 120 重建的 packets 目录运行 inputs.cjs 核对输入。结果衡量每个入口是否观察到某类源码写入；同一入口的多个命中点只算一票。

```sh
node experiments/121-receiver-storage-profile/inputs.cjs /path/to/120-packets | diff - experiments/121-receiver-storage-profile/inputs.json
node --test experiments/121-receiver-storage-profile/*.test.cjs
node experiments/121-receiver-storage-profile/profile.cjs | diff - experiments/121-receiver-storage-profile/profiles.json
node experiments/121-receiver-storage-profile/compare.cjs experiments/121-receiver-storage-profile/profiles.json | diff - experiments/121-receiver-storage-profile/results.json
```
