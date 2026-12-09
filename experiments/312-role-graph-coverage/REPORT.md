# 四类角色图在当前 GT 上能表达哪些授权缺陷

registry_version 412、清单修订 2 纳入 104 个案例、127 条 finding，去重后有 123 个根因。以具体根因计，四类地址来源和 C1、C2、E1、E2、E3 的五种受保护决定能直接表达 **57 项**。另有 25 项可定位相关操作，但解释登记缺陷还缺一项语义。41 项的核心决定在五类范围外。前一轮开发使用了 5 项，本轮增加的 118 项中有 **52 项**可以直接表达。[逐根因表及源码](MATRIX.md) · [输入清单](manifest.json)

## 哪些样本支持这个结论

| 样本范围 | 根因 | 可直接表达 | 部分可表达 | 范围外 |
|---|---:|---:|---:|---:|
| 当前全部 GT | 123 | 57 | 25 | 41 |
| 实验 311 已用的根因 | 5 | 5 | 0 | 0 |
| 除去这 5 项 | 118 | 52 | 25 | 41 |
| 进一步排除与 311 共用审计场景的根因 | 115 | 52 | 23 | 40 |
| 历史清单指定给这五个 Detector 的目标 | 34 | 30 | 3 | 1 |
| 其中此次新增核对的目标 | 29 | 25 | 3 | 1 |
| 其余历史目标和未指派项 | 89 | 27 | 22 | 40 |

这些行是同一份清单的不同切法。52 个新增直接项均在此前五个开发场景之外。复核依据为冻结的登记主张和同版代码，覆盖 91 个审计场景，核对了 153 份登记源码的指纹，逐根因引用其中 127 份的 586 处代码位置。该数字衡量给定根因与政策后的**表达能力**。从整个项目自动找到入口、选定政策和提取完备路径的召回率仍待实测。[计数与场景](results.json) · [源码及评估材料指纹](source-lock.json) · [判定协议](PROTOCOL.md)

57 个直接项按主要决定分为 C1 下游操作 9、C2 可信实例 7、E1 直接扣减 12、E2 第三方处分指令 19、E3 权益增记 10。举例来说，Connext #8 从参数 `router` 扣款，也将入池份额记在同一个 `router` 名下。调用者能决定是否动用该持有人的资产，即使付款人与记账受益人完全一致，E2 仍能指出缺少本笔入池授权。相反，TSURU 的正常 ERC-721 回调允许 `from` 来自参数，因为回调来自合约指定的 NFT 实例。这两例说明，图需要保留**谁能决定操作发生**以及**谁为实际操作数作证**。[Connext 入池](../../datasets/test_cases/connext-h1/buggy/TransactionManager.sol#L1522) · [TSURU 两种回调](../../datasets/test_cases/dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/buggy/MainContractFlattened.sol#L1821)

历史五家族的 34 项中，TrustPad #17 还缺迁入与奖励债务的状态顺序，Anyswap #57 还缺底层实际执行的 permit 语义，AzukiDAO / Bean 的 V-1 还缺签名或资格的消费历史。EAI #65 的核心是可反复改写发行初值和元数据。30 个直接项中有两项在本轮对应另一种决定。LEVUSDC #46 是授予哪个 spender 代扣能力，原列 E3，本轮归 C2。Pickle #56 是由谁决定受托执行的实际操作，原列 C2，本轮归 C1。[历史目标](../285-target-gt-alignment/alignment.json) · [本轮逐项依据](MATRIX.md)

## 在真实源码上做二值对照

选取七个未参与实验 311 的审计场景，使用七份原版本源码和一份登记已验证的修复版本。给出待查路径、影响授权的函数和预期保护的决定。程序编译原 Solidity，提取实际操作数和路径守卫，交给同一个求解器。编译和求解输入与期望答案分开保存。**7 条 GT 路径均输出有风险，7 条合法对照均输出无风险。**[源码输入和政策](panel-inputs.json) · [逐路径证据与判定](panel-results.json) · [事后对照](panel-reference.json)

| 决定 | 输出有风险的 GT 路径 | 输出无风险的对照路径 |
|---|---|---|
| C1 下游调用 | Chainge #23 的 `swap`。固定调用者、所付款项和其余参数，实际调用仍可换成另一组目标和数据。 | 本批仅核对了这条 C1 路径。 |
| C2 获托对端 | LEVUSDC #46 的公开 `approveToken` 把协议额度授予参数选择的 spender。 | 同版本的内部换汇路径从配置的 AddressProvider 读取指定 Registry，再调用同一 `approveToken`。 |
| E1 扣减主体 | ShadowFi #16 的 `burn`、NOVO #28 的 `transferFrom`、SafeMoon #41 的 `burn` 均允许选择另一个被扣主体。 | ShadowFi 普通转账及修复版 `burn` 都扣 caller。NOVO 普通转账的所选分支扣 caller。SafeMoon 的 `transferFrom` 在交易成功前扣减同一 holder 给实际 operator 的额度。 |
| E2 处分指令 | Connext #8 的 ERC-20 入池分支可以动用另一人的资产。 | 同一入口的原生资产分支要求本次 `msg.value` 覆盖入池额，调用者可以给自己选择的 router 入账。 |
| E3 权益增记 | TSURU #11 的 ERC-1155 铸币分支缺少真实入金合约作为凭据。 | 同版本 ERC-721 回调先验证指定的代币合约，再按回调中的 `from` 铸币。 |

这 14 组按单个决定计分。一个函数可以同时包括有风险和无风险的路径，如 Connext 的两个分支。合并到该函数时判有风险。合法对照含一个内部业务路径和一个已验证的配对修复。项目、路径与政策是根据已知材料选取的，因此本组不能估计全项目误报率。合约源码的数量运算、余额和外部调用成功条件只做角色投影，未重演链上交易。[路径选择与求解边界](PROTOCOL.md)

## 当前规则缺少哪些语义

66 个未能直接表达的根因各按一个首要缺口计数。同一根因可能还依赖其他条件。

| 首要缺口 | 部分 | 范围外 | 源码中的区别 |
|---|---:|---:|---|
| 角色或配置的写权限 | 0 | 31 | Rikkei #37 改写某资产的价格源。caller、资产和新 oracle 都可表示，五种决定里缺少“谁有权修改这项配置”。[配置写入](../../datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/buggy/MainContractFlattened.sol#L2868) |
| 状态历史或生命周期 | 13 | 5 | Superposition #126 使用真实的 NFT 批准。要判断这份批准是否仍有效，必须知道所有权在授予后发生过转移。Chainge #24 的持续额度与同入口的 #23 下游调用也是两个根因。[NFT 批准与转移](../../datasets/test_cases/superposition-h2/buggy/OwnershipNFTs.sol#L778) · [兑换额度](../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/buggy/MainContractFlattened.sol#L720) |
| 对象、命名空间或操作范围 | 6 | 2 | Maia #102 的远端账户身份包含链与地址。INIT #89 的仓位合法，但更新订单时还应核验订单所属仓位。MIMO #107 的实际调用内容还须区分外层读取范围与传给下游的字节边界。[Maia](../../datasets/test_cases/maia-2023-09-h2/buggy/RootPort.sol#L2837) · [INIT](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3394) · [MIMO 复核修订](review/adjudication.json) |
| 跨入口或必要业务阶段 | 2 | 2 | Curves #9 的信任地址在一个入口被改写，另一个入口才使用它作为持仓证明。单查领取入口无法定位配置写权。[证据源 setter](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1307) |
| 有效调用身份的来源 | 2 | 0 | TIME #68 的扣账确实使用 `_msgSender()`。判断其可信度，还须区分外层已验签的身份和内层调用帧中重新取得的身份。Olas #114 则须保留跨链发送者。[TIME 的调用帧](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/buggy/MulticallUpgradeable.sol#L26) · [Olas](../../datasets/test_cases/olas-h2/buggy/GnosisTargetDispenserL2.sol#L250) |
| 外部实现语义 | 1 | 0 | Anyswap #57 依赖底层实例如何处理 `permit`。同一入口的“额度许可未绑定本笔去向”已另有 GT，命中后者只能计一次。[两条独立登记](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/description/assets/evaluation-reference.json) |
| 数量与本笔出资差额 | 1 | 0 | TIME Forwarder 的独立 GT 需要比较已签指令的转发金额与该笔实际支付，才能识别差额的来源。本轮固定金额，未纳入数值公平性。[登记及条件](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/description/assets/evaluation-reference.json) |
| 其他受保护效果 | 0 | 1 | Gondi #85 争议的是谁有权重组已有贷款分层。贷款人地址可以保持相同，合同记录已经更换。[贷款重组](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L393) |

其中 31 项配置写权与 18 项状态历史合计 **49/66**。可分别检验两种扩展。第一种将受信配置的改写列为受保护的动作，第二种为已有授权附上所属对象、有效期和撤销条件。引入这些语义后仍需逐项重测，49 只描述这两类缺口的规模。

PoolTogether 的闲置资产 `deposit` 保持二值静态层的有风险信号，按本轮采用的项目口径交给后续模块。本实验使用原 GT 清单，#168 计给 `mintYieldFee` 的手续费份额受益人绑定。三种表达性评语仅用于给设计打分。[同版源码](../../datasets/test_cases/vault-h4/buggy/Vault.sol#L12606) · [登记根因](../../datasets/test_cases/vault-h4/description/assets/evaluation-reference.json)

在仓库根目录运行 `uv run --offline python experiments/312-role-graph-coverage/verify.py`，可只读重算两组表，编译全部 8 份对照输入，核对源码指纹和逐项结果。
