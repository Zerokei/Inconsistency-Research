# 实验 110 v2 · registry 231 按 finding 复算

**Precision 82.0%（50/61），Recall 98.0%（50/51）。** 共 50 TP、11 FP、1 FN。以原冻结的 119 份任务为范围，45 个核心 GT 加上 6 个后来确认的同范围初始化 finding。部署窗口未知的条目按源码风险计分，已核实的创建与初始化反证仍适用于对应实例。[冻结运行清单](v2/manifest.json) · [最新 GT](../../datasets/manifest.json) · [逐 finding 匹配与输入哈希](finding-rescore-r231.json)

## 新纳入的 6 个目标

| 项目 | 入口 | 冻结答复重评 | 依据 |
|---|---|---|---|
| Basin | `WellUpgradeable.init` | TP | 命中版本 2 首次赋权。GT 限于独立承载业务且停在版本 1 的克隆。[答复](v2/results.json#L19) · [准入](../../misc/dataset-workbench/evaluation-reference-extensions/20261123-basin-well-v2-initializer-v1/applied.json) |
| TrustPad | `AdminableUpgradeable.__Adminable_init` | TP | 继承的公开入口可完成首次赋权。外层 `initialize` 的原裁决为 `exclude`。[继承入口答复](v2/results.json#L67) · [外层答复](v2/results.json#L75) · [准入](../../misc/dataset-workbench/evaluation-reference-extensions/20261123-trustpad-first-admin-v1/applied.json) |
| ALP | `ApolloXBscVault.initialize` | TP | 命中底层金库的首次 owner、资产和费率配置。[答复](v2/results.json#L91) · [准入](../../misc/dataset-workbench/evaluation-reference-extensions/20261123-alp-apollo-vault-initializer-v1/applied.json) |
| DODO | `InitializableOwnable.initOwner` | TP | 命中 FeeRateModel 继承的首次 owner 任命。[答复](v2/results.json#L219) · [准入](../../misc/dataset-workbench/evaluation-reference-extensions/20261122-dodo-fee-model-first-owner-v1/applied.json) |
| INIT Capital | `MarginTradingHook.initialize` | TP | 命中首次指定 `swapHelper` 的权限缺口。[答复](v2/results.json#L547) · [准入](../../misc/dataset-workbench/evaluation-reference-extensions/20261123-init-capital-swap-helper-v1/applied.json) |
| Behodler | `Governable.endConfiguration` | FN | 冻结候选没有该入口。两份 `setDAO` 报警描述配置期内的改写，未指出提前关闭配置期的权限缺口。[两份报警的复核](unmatched-alert-review-r226.md#六项机制归错) · [准入](../../misc/dataset-workbench/evaluation-reference-extensions/20261122-behodler-configuration-close-v1/applied.json) |

## 剩余 11 个 FP

旧矩阵有 18 条未匹配的案例级主张，5 条与新 GT 匹配。余下 13 条中，Lens 的两份登记共用一个报警，Behodler 的两份快照报告了同一个 `setDAO` 主张，两组各计一次。以下 FP 均针对首次配置抢占的评估范围。[旧矩阵](v2/matrix.json) · [逐根因复核](unmatched-alert-review-r226.md)

| 项目 | 报警入口 | 判定依据 |
|---|---|---|
| Basin | `Well.init` | Aquifer 的规范创建路径在同一调用中初始化并检查结果，实现本体也已锁定。 |
| Behodler | `Governable.setDAO` | 构造时已有 DAO。配置期内可重复改写，调用本身不关闭配置期。 |
| OpenLeverage | `RewardVault.initialize` | 已知 V-1 是运行期重复覆盖，代理在构造时已初始化。 |
| TIME | `TokenERC20.initialize` | 事件代理的创建交易同时完成了初始化和角色授予。 |
| FLIX | `LinearVesting.init` | 已知 V-1 可反复覆盖 owner 和锁仓配置。 |
| 88mph | `NFT.init` | 构造时已设置 owner，已知 V-1 可在运行期反复替换它。 |
| Phoenix | `versionUpdater.initialize` | 父声明已被业务合约的同签名函数覆盖，对外调用进入派生实现。 |
| Lens | `FollowNFT.initialize` | Hub 的规范创建路径由代理构造器当场完成初始化。 |
| NFTX 子金库 | `NFTXVaultUpgradeable.__NFTXVault_init` | 规范工厂在同一次调用内创建子金库并完成初始化。 |
| NFTX 费率 | `NFTXVaultFactoryUpgradeable.assignFees` | 管理员可在运行期重新满足零费率条件，原答把该条件当成一次性限制。 |
| WalletLibrary | `WalletLibrary.initDaylimit` | owner 数为零时可反复设置限额，正常 `initWallet` 还会重写限额。 |

## 核验

离线执行 `resume.py v2 verify` 核对了冻结请求和回执，再用 `score.py v2` 复现原矩阵与分数。新结果逐项核对了当前参考、来源归并及剩余 FP。Phoenix 的 `leveragedPool.initialize` 终审当时截断，继续记录为 `incomplete`。该任务没有对应的初始化 GT。[原始结果](v2/results.json) · [复算数据](finding-rescore-r231.json)
