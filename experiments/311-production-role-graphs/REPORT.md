# 从生产源码核对角色图上的授权范围

五个原项目的 10 个公开入口形成 12 组路径或证据条件。6 组存在授权绑定缺口，对应 5 个已知开发根因。4 组有充分的绑定依据，2 组待核。另在 Anyswap 一份独立版本的代交转账源码中验证了一个正向对照。人工给出协议政策、待查入口和分支范围，程序从原始源码提取实际使用的参数、守卫及效果。样本取自 registry_version 412 修订 2。[清单](manifest.json) · [逐项结果](results.json)

## 五个 Detector 共用哪一张图

~~~mermaid
flowchart LR
    U["caller"] -->|发起或代交| S["self"]
    I["arg[i]"] -->|传入地址、操作或证明| S
    R["ref[j]"] -->|读取登记关系或协议配置| S
    S -->|守卫、验签或本笔出资| A["允许谁决定哪个对象"]
    S -->|沿成功路径追到调用或写入| E["实际由谁决定哪个对象"]
    A -.->|授权范围须覆盖实际决定| E
~~~

核对单位是成功路径上的**一个决定**。C1 取下游操作的选择权，C2 取实际用于证明资格的对象，E1 取被扣的既有账户，E2 取本笔指令的去向，E3 取被增记的账户。这些位置可以引用同一地址，也可以引用不同的地址。签名和配置都要落实到该决定的具体操作数。外部调用会产生新的调用帧，BabySwap 计奖合约看到的直接调用者是路由，入账账户仍可来自原始调用者。

令 Φ 表示所选路径的守卫，A 表示实际决定处于政策允许的范围。先验证 Φ 在角色投影中可满足。若 Φ ∧ ¬A 不可满足，记为“已绑定”。若可满足，记为“有缺口”，表示图允许一个超出范围的解释。若具体政策或决定性实例关系缺失，记为“待核”。代码调用、写入、守卫是有限种边。索引、对象、来源位置和调用帧保留为边的参数。两处相同的参数通过同一个图节点引用。[图与源码位置](graphs.json) · [政策](policies.json) · [判定器](solver.py)

## 生产源码对照

| 家族 | 有缺口的决定 | 已绑定的决定或缺失的依据 |
|---|---|---|
| C1 · Maia #101 | 单次委托调用中，`payableCall` 从同一项请求取出目标和 calldata，外层发起者可以选择以账户身份执行的操作。 | `call` 执行相同种类的下游调用。成功路径要求发起者为账户用户，或由登记的 RootPort 批准其操作这个账户。只从图中拿掉该 modifier 的守卫，判定即变为有缺口。[同版账户源码](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1792) |
| C2 · BabySwap #25 | 在单跳且产生奖励的路径上，实际成交池由参数 factory 的 `getPair` 给出。入账键中的池由计奖端自己的 factory 和同一对 token 推导，两者之间缺少相等约束。 | 计奖端确实校验了登记池等于计奖键中的池。只给路由的调用证据时，入账对象待核。加入 BSC 区块 21811979 的实例记录后，可把槽 1、计奖合约字节码、源码和实际写入串起来。[计奖端](../98-babyswap-mining-evidence/provenance/SwapMining.sol#L230) · [实例依据](../98-babyswap-mining-evidence/provenance/binding.json) |
| E1 · Reaper #76 | 在金库有足够流动资产的路径上，`withdraw` 和 `redeem` 都扣 `owner` 参数的份额，两个入口对应同一个根因。 | `redeemAll` 通过 `redeem → _withdraw → _burn` 把 `msg.sender` 传到同一处 `_balances[account]` 写入。支付给谁和从谁身上扣分别保留。[扣减源码](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L2369) |
| E2 · Anyswap AC-PERMIT-ORDER-01 | V4 Router 的 `…UnderlyingWithPermit` 中，标准 token 许可的签发人、spender、token 和本次支出相符。实际代扣指令的去向取自 `path[0]`，这项选择超出了该许可签入的字段。 | 普通 `…Underlying` 走同一个 `safeTransferFrom` 帮助函数，编码后的转出账户就是原始调用者。这组只判断本次代扣去向。[V4 Router](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/buggy/MainContractFlattened.sol#L483) |
| E3 · PoolTogether #168 | `mintYieldFee` 减少已计提费用余额，随后把同一笔份额增记给传入的 `_recipient`。政策指定的费用接收方未约束这次去向。 | `deposit` 在金库原有可用底层资产为零时，从调用者收取本笔全部资产，随后向这笔购买指定的 receiver 增记份额。若原有资产已足额且没有本笔转入，现有政策无法确定谁有权选择接收方，记为待核。[费用增记](../../datasets/test_cases/vault-h4/buggy/Vault.sol#L12606) · [设定费用接收方](../../datasets/test_cases/vault-h4/buggy/Vault.sol#L12916) |

## 代交人、付款人和收款人都不相同的对照

Anyswap 的独立 V6 代币源码在 `transferWithPermit` 中把付款人和 `to` 编进签名消息。成功执行需要恢复出的非零签名人等于付款人。同一 `to` 随后用于 `balanceOf[to] += value`。程序分别追过两种签名格式，在“代交人、付款人、收款人两两不同”的附加条件下再次检查，路径的角色约束可满足，签名仍覆盖实际接收方。把判定对象换成独立的另一个地址，这份签名不能覆盖其去向。[消息与实际写入](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/fixed/AnyswapV6ERC20.sol#L437) · [签名人校验](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/fixed/AnyswapV6ERC20.sol#L463)

这份源码来自单独登记的提交 `36d85e1`。这里只对该版本的转账去向计一个正向对照。V4 Router 的历史底层 token 指向、整份 V6 代码的安全性各需独立证据。[版本记录](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/description/assets/fixed-version.json)

## 验证边界与复核

- 五个原始构建的 168 个源码单元按各自冻结的 SHA-256、solc 版本及 settings 重编译。独立代币文件按登记提交核对原始字节，使用兼容的 solc 0.8.17 做类型分析。源码、编译设置、路径选择和项目语义映射分别留存。旧评测报告只参与事后核对。[构建输入](inputs.json) · [路径条件](slices.json) · [源码提取](lowering.py) · [效果映射](decisions.py)
- 路径选定循环次数、成功分支及需要展开的声明。其余调用按返回项抽象，数值条件保留为谓词，验签采用通常的签名与哈希语义。Z3 的可满足性针对角色投影，尚不能单独证明完整 EVM 交易可达。入口选择、项目政策和语义映射是人工给出的，五个原始根因均为开发样本。这里没有测量从全项目自动发现候选的召回率、精确率或其余六个 Detector。
- 历史 solc-js 来自实验 17 的本地环境。其余依赖是 Scanner 的锁定 Node 包和 Z3 4.15.1。干净工作区可按原依赖锁和官方精确版本登记恢复编译器。[实验 17 的依赖锁](../17-generic-expansion-validation/environment/solcjs/package-lock.json) · [solc 0.8.1 指纹](../17-generic-expansion-validation/environment/solc-0.8.1-exact-v1.json) · [Scanner 依赖锁](../../Scanner/package-lock.json)

在仓库根目录运行以下命令，只读重编译、重建角色图并逐字比较归档输出，同时检查指纹、登记身份、5 个根因、两个待核条件及反事实对照。`--output-dir` 可将新结果写入独立空目录。

~~~sh
uv run --offline python experiments/311-production-role-graphs/verify.py
~~~
