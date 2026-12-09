# 实验 71 · 谁能决定合约转发的下一条指令

registry 203 的 **94 个在研项目共筛出 34 个入口，平均 0.36 个**。五项直接 GT 中，4 项筛到了指定业务入口、相关普通调用和正确的选择器来源，其中 3 项还保留了登记描述中的业务分支。056 Pickle 只筛到了转换器里的普通调用。这个实验测量静态候选与证据覆盖，未运行 Taint。[逐项目结果](results.json) · [逐案对齐](evaluation.json)

## 筛选条件

设外部调用者为 `C`，处理请求的合约为 `S`，下游目标为 `T`。固定同一公开可变入口后，源码中是否有一条路径，在这条路径上 `S` 对 `T` 执行普通 `CALL`，而且下游调用数据的前四字节可随入口输入改变？普通调用中，`T` 看到的直接调用者是发出调用的合约。这个结构值得核查，因为 `C` 选择的指令可能用到 `S` 的身份或既有权限。

- 目标 `T` 可以固定。向固定路由器传入用户提供的完整调用数据，也可能让用户选择下游函数。
- 用户只能选接收地址、金额或某个固定函数的实参时，该调用不满足规则。在一个有名的 ABI 入口里，原样转发 `msg.data` 并在尾部附加地址，也保留了分派至该入口时已经确定的前四字节。
- 权限检查留给后续复核。签名指令、账户本人、获批路由和已排队的治理交易都可能合理地选择下游函数。
- 枚举逐个处理登记的 Solidity 源码单元，跟踪可解析的本地和库调用。对于同一项目，同一声明的同一入口实现只计一次。独立的 `delegatecall` 和 `staticcall` 不满足普通调用条件。[冻结协议](PROTOCOL.md) · [源清单与计数口径](manifest.json)

## 候选工作量

冻结队列含 153 个按项目和源码哈希去重的单元、164 条登记路径。其中 4 个单元是复现或重建材料，149 个单元、160 条路径进入业务入口枚举。项目分母保留全部 94 个。枚举只读取源码及范围信息，完成后再读取 GT 对齐，无模型判决和链上调用。

| 单项目候选数 | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 项目数 | 81 | 6 | 1 | 3 | 0 | 1 | 2 |

13 个项目产生候选。含零中位数为 0，P90 为 1，最大值为 6。34/94 表示送入下一级前的原始工作量。登记源是研究快照，因此这些数值也受源码完整性和静态提取能力影响。[94 项明细](results.json)

抽样发现固定选择器后，又检查了全部 34 个候选的转发位置。**至少 12 个入口（35.3%）的已输出路径都能证实选择器固定**。5 个转发已分派的有名 ABI 入口的 `msg.data`，3 个使用同一写定的 ERC-721 回调，3 个使用写定的 `abi.encodeCall`，1 个从辅助函数取回含固定选择器的调用数据。一个入口若同时保留真实动态转发，仍保留该入口。事后扣除这 12 个，原队列余 22 个，平均 0.23 个/项目；这是对既有结果的源码复核数。实际运行交付 34 个，且尚有漏选。[12 个入口及逐项源码行](fixed-selector-review.json)

## 五个直接案例与 056

| 登记机制 | 入选的相关入口及选择器证据 | 登记分支 |
|---|---|---|
| 018 ALP | `BasePortfolioV2._swap`，配置的聚合器收到入口参数 `aggregatorData`。 | 已带出。[源码](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/BasePortfolioV2.sol#L530) |
| 023 Chainge | `MinterProxyV2.swap` 的 `callData` 经库函数到达普通调用。输出保留了第 709 行的原生币分支，该分支与 ERC-20 路径共用库内第 223 行。 | 部分带出。登记描述中的 ERC-20 输入路径从第 723 行进入库，输出未保留该分支。只核对入口与库内最终行会高估证据完整性。[源码](../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/buggy/MainContractFlattened.sol#L706) · [登记依据](../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/description/assets/evaluation-reference.json) |
| 036 Carrot | `token.transReward` 的 `data` 经库函数转发给已配置的池。 | 已带出。[源码](../../datasets/test_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/buggy/MainContractFlattened.sol#L1406) |
| 101 Maia | `VirtualAccount.payableCall` 先声明 `_call`，再在循环内赋值 `_call = calls[i]`。提取器漏掉了局部变量的声明类型，未能确认 `_call.target` 是发起普通调用的地址。 | 漏选。同合约受保护的 `call` 在一条语句中声明并赋值，能入选。两处结果的差异来自解析，而非权限检查。[两个入口](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1792) |
| 173 Yield | `PoolRouter.batch` 中 `data[i]` 解码出的第三个分量传给 `_route`，成为向池发出的普通调用的数据。 | 已带出。目标池由 `findPool` 查询得出，自动输出只近似表示了该目标与前两个解码分量的关系。[源码](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L5978) |

**056 Pickle 单列。** `CurveProxyLogic.add_liquidity` 把传入的 `bytes4` 放在调用数据开头，转换器末帧入选。登记业务入口在另一个源码单元，Controller 先检查已批准的转换器，再通过 `delegatecall` 进入其代码。静态结果没有从 Controller 连到末帧；直接调用转换器与在 Controller 上下文中执行，普通调用对外呈现的身份不同。计为局部 1/1、完整 0/1。[Controller](../../datasets/test_cases/dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report/buggy/MainContractFlattened.sol#L1166) · [转换器](../../datasets/test_cases/dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report/buggy/curve.sol#L44)

## 合法转发与抽样

从冻结的 34 个入口按预定哈希顺序抽 8 个。下面的结论只涉及各入口内的这一次转发关系。样本包含同项目不同入口，不能由此估计项目漏洞精确率。[逐项源码与理由](sample-review.json)

| 抽样结果 | 数量 | 核对依据 |
|---|---:|---|
| 有明确指令授权的转发 | 2 | Vader 的时间锁要求管理员执行，并校验包含目标、金额、函数签名、数据和时间的已排队交易哈希。TIME 的普通 Forwarder 要求请求签名覆盖目标和数据哈希，且 nonce 有效。 |
| 能解释正常业务用途的转发 | 2 | Revert 的兑换路径向已配置的路由器提交交换指令。ALP 的入金路径先从调用者收取资产再转发兑换指令。两处都真实保留可变选择器，仅凭这些局部条件还不能排除其他下游效果。 |
| 已知 GT 路径 | 2 | 018 的登记入口与 056 的转换器末帧各一项。ALP 入金属于另一个抽样入口，与 018 共用同一个转发位置。 |
| 选择器其实固定 | 2 | ERC-721 回调写定 `onERC721Received.selector`。Centrifuge 的 `transferFrom` 转发本入口的 `msg.data` 并追加发送者地址。两者都是静态结构误选。 |

定向对照另外核对了三个受保护的动态转发。**Vader 时间锁和 Maia 的获批调用入口入选，MIMO 的 owner-only 批量入口漏选**。MIMO 的接收端为 `targets[i]`，现有提取器没有恢复索引后元素的地址类型。其余四个指定对照是固定函数或单纯的委托调用，均未在对应位置入选。Vader 同时属于固定抽样和定向对照，不能累计两次。[MIMO](../../datasets/test_cases/mimo-m6/buggy/MIMOProxyFactory.sol#L801) · [Maia](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1792) · [Vader](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L10919) · [七项对照](evaluation.json)

## 复核范围与复算

该实现做源码级词法和局部数据流分析，路径长度上限 16，未建模完整 ABI 分派、所有编码函数和跨源码单元的运行时目标。路径归并也可能只保留共用同一末端的一个入口分支。五个直接案例是已知的研究样本，34 是候选数，整体漏洞召回率和精确率尚未测量。

工作区保存冻结清单、代码、逐项目匿名候选编号、逐案评估、抽样复核及报告。完整候选路径可从同一源码离线重建。复算两次得到相同的候选统计与完整路径输出。[静态枚举](census.py) · [事后评估](evaluate.py)

在仓库根目录执行下列命令。只读核验检查冻结的输入与交付哈希。后两条在临时目录重建路径与评估。

```sh
uv run --offline python experiments/71-forwarding-census/verify.py
uv run --offline pytest -q experiments/71-forwarding-census/test_flows.py
uv run --offline python experiments/71-forwarding-census/census.py --check --staging /tmp/exp71-paths.json
uv run --offline python experiments/71-forwarding-census/evaluate.py --staging /tmp/exp71-paths.json --output /tmp/exp71-evaluation.json
```
