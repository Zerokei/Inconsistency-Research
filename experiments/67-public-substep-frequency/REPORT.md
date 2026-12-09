# 实验 67　公开非只读子步骤的候选工作量

registry 203 当前在研范围内有 94 个项目，本次取得其中 83 个项目的可编译目标源码。按项目等权，**只审目标声明时平均 0.53 个候选，连基类实现也审时平均 0.82 个**。后一口径共 68 个候选，47 个项目为零，36 个项目至少有一个。候选足以按函数组织小规模复核。旧手工子步骤类别的 12 个运行期机制中，这一范围能带出其中 3 个的登记父子路径。建议保留独立的候选来源，由后续验证判断授权约束，暂缓将它作为覆盖整个子步骤家族的独立 Detector。[冻结输入](manifest.json) · [统计与逐项目计数](results.json)

## 如何数一个候选

一个计数单位是一个子函数实现 S。另一个非只读的外部入口 P 能沿同一声明内的调用抵达 S，S 自己也有 public 或 external 入口，且 S 的声明允许改变状态。P 与 S 必须是不同声明，允许函数重载；内部辅助函数和同一声明内的 modifier 可以作为中间节点。多个 P 调用同一个 S 只计一个。计数涵盖带身份检查的 S。可变性来自编译器，排除 view、pure 和旧式 constant；能否在某一状态成功、是否真的改变了敏感对象、必要授权能否绕过，均需另外核实。

数据沿用实验 66 的选材及精确编译版本。完整冻结队列为 88 个项目的 100 份登记源码。按与在研的 120 个机制、124 条 finding 相连的案例目录和项目内源码 SHA 取交集后，主样本为 83 个项目、95 个源码单元、99 个目标合约声明。共涉及 1,488 个有实现的公开入口，其中 982 个非只读。项目名使用 registry 字段，分母含零候选项目。未入样的 11 个在研项目没有可按该选材口径计数的目标，不计为零。混合项目仍按编译代码完整统计工作量，首次配置抢占的 GT 留在既有单列范围。[选样来源](../66-shared-scalar-frequency/REPORT.md) · [在研机制范围](../../misc/planning/gt-detection-paths.md)

- **目标声明**：在每个冻结目标内部，按编译器声明 ID 追踪具名调用、显式 this 调用及 modifier。排除接口声明、构造器、编译器生成的 getter 和只有自递归的入口。
- **目标及基类**：额外审查该目标在线性化继承顺序中出现且有实现的基类。P 到 S 仍须在同一声明内连通。项目内按声明合约和函数字节去重，同一基类被多次继承只计一次。跳过登记为仅依赖的合约。这个数衡量源代码的审阅量，可能包括被派生类覆盖的实现；跨声明继承调用、动态派发、库调用、另一实例或另一合约的调用均未展开。
- 这是对冻结项目中的入样声明计数。项目有多套合约时，完整协议的工作量可能更高。其他类别的已知 GT、合法调用和待核实函数都可能出现在候选中。

## 结果

| 比较口径 | 项目数 | 候选函数 | 平均每项目 | 中位数 | P90 | P95 | 最大值 | 零候选项目 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 在研 · 目标声明 | 83 | 44 | 0.53 | 0 | 2 | 2 | 5 | 58 |
| 在研 · 目标及基类 | 83 | 68 | 0.82 | 0 | 2 | 4 | 8 | 47 |
| 原冻结队列 · 目标声明 | 88 | 50 | 0.57 | 0 | 2 | 3 | 5 | 61 |

**非只读条件削减了多少？** 固定 P 为非只读入口，只审目标声明时，有 136 个不同的公开子函数被另一个入口调用，其中 44 个非只读，候选减少 67.6%。连基类也审时是 269 → 68，减少 74.7%。若最初允许只读 P，两列分别由 172 和 323 开始，最终仍是 44 和 68。此处测到的是函数数目的下降。没有给所有被移除或保留的入口标注合法性。

**零值与规模。** 纳入基类后，有候选的 36 个项目平均 1.89 个。按项目中计入的非只读入口数分组，0–9 个入口的 22 个项目共 1 个候选，均值 0.05；10–24 个入口的 40 个项目共 24 个，均值 0.60；25 个以上（含 25）的 21 个项目共 43 个，均值 2.05、P90 为 5。把 83 个项目等权、有放回重抽 10,000 次，均值的样本内 95% 百分位区间分别为 0.31–0.77 和 0.54–1.14。GT 项目为有目的选样，区间只描述样本内部的波动，不能外推到所有 DeFi 项目。

## 对照已登记的 GT

旧手工类别“公开子步骤绕过流程”有 12 个案例目录。当一个目录有多个 finding，只展开确属这个类别的登记项，得到 14 个机制。131 Unlock 和 172 Yield 已单列首次配置抢占，剩余 12 个运行期机制。以下是回顾性的结构匹配，要求同一登记源码版本。每项均保留在分母；一次匹配只说明枚举带出了所查关系。[手工分类](../../datasets/ac_categories.json) · [12 项的登记身份与所需关系](reference-cases.json)

| 登记关系 | 机制数 | 目标声明带出登记路径 | 连基类也审 |
|---|---:|---:|---:|
| 同一声明内的父子路径：012 LeetSwap、018 ALP、078 Phoenix | 3 | 2 | 3 |
| 跨合约：013 GYM、031/033/034 GFA、080 Decent、098 Maia、109 MIMO、144 Vader | 8 | 0 | 0 |
| 同一种合约的不同实例：017 TrustPad | 1 | 0 | 0 |
| **合计** | **12** | **2** | **3** |

ALP 的父子逻辑都实现在 `BasePortfolioV2`，而登记目标 `StableCoinVault` 继承它。MIMO 的 `Factory.deployFor` 也进了候选，但带出来的是 `Factory.deploy → Factory.deployFor`，登记 GT 所需的参照却在 Registry。于是纳入基类后**选中子函数为 4/12，带出登记父子关系为 3/12**。Maia 的正常流程与公开入口还存在并列入口共用内部步骤的情形，仅连接跨合约调用仍不能推定已覆盖。这些差异影响是否值得单设 Detector。[ALP 基类的业务入口](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/MainContractFlattened.sol#L4031) · [MIMO Factory 包装入口](../../datasets/test_cases/mimo-m6/buggy/MIMOProxyFactory.sol#L861) · [Maia 正常调用](../../datasets/test_cases/maia-2023-05-h24/buggy/CoreBranchRouter.sol#L1564)

## 12 个候选的源码抽查

从 68 个候选中，以固定盐对项目、声明名和函数字节哈希排序，取前 12 个函数，来自 9 个项目。抽样规则固定于结构计数之后、读取入样函数之前。以下裁决只针对这项公开调用关系。[抽样顺序、路径和行号](results.json)

| 项目与子函数 | 对本次结构判断的源码证据 |
|---|---|
| NFTX · setFactoryFees | 子函数自己执行 onlyOwner，独立调用保留角色门槛。该项目登记的另一入口是 assignFees。[源码](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3387) |
| Lens · safeTransferFrom（四参数） | 三参数重载委托给四参数实现，后者自己校验所有者或批准。[源码](../../datasets/test_cases/lens-m3/buggy/FollowNFT.sol#L3672) |
| Reaper · deposit | depositAll 是便利入口。直接 deposit 仍从 msg.sender 扣款，再为指定接收者铸份额。[源码](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L2265) |
| ALP · _swap | 旧子步骤类别登记正例 018。父子逻辑同在基类。[源码](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/MainContractFlattened.sol#L4335) |
| Vader · swapWithSynthsWithLimit | 其他入口为合成资产选项和滑点提供默认值；资金处理还涉及不同代币与池。独立调用对所有结算分支的约束待核。[源码](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2534) |
| Phoenix · delegateCallSwap | 旧子步骤类别登记正例 078，父流程与子步骤均位于目标声明。[源码](../../datasets/test_cases/dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report/buggy/MainContractFlattened.sol#L1177) |
| Reaper · redeem | 同时是另一既有 GT 的根因入口。redeemAll 固定 owner 和 receiver 为调用者，需另核委托赎回授权。[源码](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L2447) |
| ALP 的订单路由器 · fillOrderTo | 独立入口仍按订单哈希查剩余额，首次执行时验证 maker 签名，并检查私有订单的调用者限制。[源码](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/AggregationRouterV5.sol#L4436) |
| NOVO · excludeFromAntiWhale | 公开子函数自身带 onlyOwner，直接调用也要通过同一门槛。[源码](../../datasets/test_cases/dc-bsc-0xa0787daad6062349f63b7c228cbfd5d8a3db08f1-01-report/buggy/MainContractFlattened.sol#L3080) |
| PoolTogether Vault · deposit | depositWithPermit 可以先取得许可。直接 deposit 自身仍以 msg.sender 为付款人，需拉取的部分向该地址扣款。[源码](../../datasets/test_cases/vault-h4/buggy/Vault.sol#L12619) · [资金拉取](../../datasets/test_cases/vault-h4/buggy/Vault.sol#L13163) |
| ALP 的订单路由器 · fillOrderRFQTo | 可组合 permit，独立调用仍在同一子函数里验证 maker 对订单的签名。[源码](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/AggregationRouterV5.sol#L3659) |
| ShadowFi · burn | 同时是另一既有 GT 的根因入口，调用它的包装函数固定了账户参数。[源码](../../datasets/test_cases/dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report/buggy/MainContractFlattened.sol#L814) |

这 12 项中，7 项可从代码说明独立调用仍落实相关约束，2 项属于旧子步骤类，2 项与其他已登记 GT 的根因入口重合，1 项待核。该抽查足以展示“可独立调用”与“外层提供必要授权”之间的区别，不能作为端到端精确率。独立 Detector 的收益仍取决于能否找对父路径、说明缺失的必要约束，并在更多项目的合法对照上区分便利接口与越权接口。

## 复核

离线用各源码登记的精确版本重新编译，默认核对 100 个源码和 AST 的 SHA-256、LeetSwap 的 9/4 → 2/2 对照，以及汇总、逐项目计数和抽样名单。需要仓库实验 15–17 的现有编译器环境和实验 66 的编译适配入口。已有相同哈希的 AST 时，也可将缓存目录作为唯一位置参数。该命令只读核对冻结结果。

```sh
uv run --offline python experiments/67-public-substep-frequency/census.py
```
