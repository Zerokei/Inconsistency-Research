# 新增九条 C1 调用目标报警的源码复核

实验 368 在 registry_version 412、cohort revision 2 的七配置回归中新增九条 C1 报警。九条都是 `dispatch target`。逐条以配置、宿主、入口及效果编号匹配冻结图，九个决定均有 caller 影响证据，均缺覆盖目标选择的 B。以下裁决只评价调用目标这一项义务。[报警差异](changes.json) · [冻结图](graphs.json.gz)

按项目审计场景有 **5/9 条 FP**。其中 3 条可在同一合约内证明，2 条使用 Backd 的协议组件关系。若要求实际部署实例也有独立证据，本次可以无条件确认的是前 3 条。其余 4 条各自保留目标选择问题，源码复核尚未确认越权后果。

| 入口与效果编号 | 实际发起的调用 | 判断及源码依据 |
|---|---|---|
| Stax `getReward` · 5 | L184 在 `rewardToken` 上执行 `transfer(staker, amount)` | **FP**。L181–184 要求同一 `(staker, rewardToken)` 的领取额度为正、清零后支付。L267–273 的累积只遍历协议已登记的奖励币，L177 把收款人固定为 staker。允许代为领取。 |
| Stax `notifyRewardAmount` · 8 | L222 在 `_rewardsToken` 上执行 `transferFrom(msg.sender, address(this), _amount)` | **FP**。L216 核对分发者，L218 限定奖励币，两个条件同时支配这次调用。 |
| Backd `BkdLocker.claimFees(address)` · 10 | L217 在 `_rewardToken` 上执行 `transfer(msg.sender, claimable)` | **FP**。L208–211 要求当前奖励币或历史奖励币。当前币和历史集合由构造与治理迁移维护。L213–217 消费 caller 在该币种的份额，支付给本人。 |
| Backd `FeeBurner.burnToTarget` · 5 | L70 在 `tokens_[i]` 上执行 `transferFrom(msg.sender, address(this), tokenBalance_)` | **保留**。付款人固定为 caller。L68 的余额来自 caller 自选的 token，无法独立证明该地址有资格作为 S 的调用目标。输出 LP 的注册检查约束另一个参数。 |
| 同入口 · 8 | L72 → L118 在 `tokens_[i]` 上执行 `approve(router, max)` | **保留**。spender 来自协议配置，token 目标仍来自输入数组。L117 的零额度条件检验已有 allowance，未检验 token 资格。 |
| 同入口 · 17 | L82 → L107 → L118 在 `targetPool_.getUnderlying()` 上执行 `approve(targetPool_, max)` | **协议场景 FP**。L52 由配置的 provider 查池，L53 由该池给出底层资产，输入数组里的 token 不能替换这一目标。与效果 8 虽同落在 L118，目标来源不同。 |
| 同入口 · 20 | L85 在 `targetLpToken_` 上执行 `transfer(msg.sender, received)` | **协议场景 FP**。L52 查的正是 L85 收到的同一 token 实参。项目的 `AddressProvider.getPoolForToken` 对未登记的键会回滚。 |
| Backd `PoolMigrationZap.migrate` · 3 | L54、L58 在 `oldPool_.getLpToken()` 上执行 `transferFrom(msg.sender, address(this), lpTokenAmount_)` | **保留**。旧池地址由 caller 传入，旧池自行给出 LP token，余额与零退出费检查依赖这两个外部对象。后续配置表限定新池，无法为旧池指定的 token 作证。 |
| 同合约 `migrateAll` · 3 | L40 逐项进入 `migrate`，最终仍是 L58 | **保留**。外层循环没有增加旧池登记检查。按冻结口径是第二条入口报警，所缺依据与上一条相同。 |

FeeBurner 的两个协议场景裁决采用该审计提交的正常接线。provider 由构造参数写入 immutable 字段。项目内的 `AddressProvider.addPool` 只允许工厂或治理登记 LP token 与池的对应关系，`getPoolForToken` 要求登记存在。这里验证的是协议源码中的授权链，未核实某个历史区块的构造参数。[FeeBurner](https://github.com/code-423n4/2022-05-backd/blob/2a5664d35cde5b036074edef3c1369b984d10010/protocol/contracts/tokenomics/FeeBurner.sol#L43-L85) · [登记入口](https://github.com/code-423n4/2022-05-backd/blob/2a5664d35cde5b036074edef3c1369b984d10010/protocol/contracts/AddressProvider.sol#L93-L105) · [强制查表](https://github.com/code-423n4/2022-05-backd/blob/2a5664d35cde5b036074edef3c1369b984d10010/protocol/contracts/AddressProvider.sol#L323-L326) · [迁移入口](https://github.com/code-423n4/2022-05-backd/blob/2a5664d35cde5b036074edef3c1369b984d10010/protocol/contracts/zaps/PoolMigrationZap.sol#L38-L63)

## Stax 的源码与图为什么得出不同结论

以下是原文件中决定本次调用的三行。L217 的金额条件另行保留在路径上。

```solidity
require(msg.sender == rewardDistributor, "not distributor");                       // L216
require(rewardData[_rewardsToken].lastUpdateTime != 0, "unknown reward token");   // L218
IERC20(_rewardsToken).safeTransferFrom(msg.sender, address(this), _amount);        // L222
```

构造函数 L52 设置分发者，L56–57 的 setter 只对 owner 开放。L70–74 的 `addReward` 也只对 owner 开放，并首次写入该币的登记标记。L208 更新已通过 L218 检查的币，L270 仅更新 `rewardTokens` 内的币。L222 经 `SafeERC20.sol` L35、L93 和 `Address.sol` L100 到达 L137 的底层调用。方法固定为 `transferFrom`，付款人为 U，收款人为 S，`Address.functionCall` 传入的原生币数额为零。caller 提供 token 和数量，本条 C1 只检查选择 token 的权限。[冻结的 Stax 源码](../303-scanner-037-full-rescan/sources/d6/d610cceae156861882459939958020b1b5afdf9c5a2e5e00dd27911fe38f3290.gz)

冻结输出为图 0、效果 8、决定边 2。操作的目标是 `A0 = _rewardsToken`。图中有 `PARTY(target)`、`BIND(scope)`、`DECIDES(target)` 三条边，`basis_sources = []`。路径上已有 `U == R1352` 和 `R1371[A0].lastUpdateTime != 0`。选择性检查还允许另一个同样已登记的 `A0_other`。所以 D 的含义成立，仍须为这个合法选择生成 B。

用原配置、编译器和回执对 Stax 做只读跟踪，重编得到的整份图与冻结导出相同。静态层成功恢复了 owner 对角色槽 1352 的维护，并将 L216 识别为该槽的地址相等检查。L216 是必经条件。接下来 `bind_policies` 对这种由另一角色维护的身份加了一项条件，要求同一守卫通过显式 `||` 同时准入委派者与获委派者。L216 只有 `msg.sender == rewardDistributor`，因此 `caller_policy_guards` 为空。L218 检查的是所选 token 的登记状态，当前路径也没有把它与 L70–74 的维护关系生成限定目标的 B。两行的 admission 回执均为 `missing_receipt`，即使补上肯定答案，现有绑定入口仍要求对应的静态证明。最后求解器收到的 B 集合为空。[委派过滤](../../Scanner/scanner/authorization/identity_policy.py#L228-L242) · [提议绑定](../../Scanner/scanner/authorization/semantic_front.py#L154-L172) · [图求解](../../Scanner/scanner/authorization/rule.py#L73-L93)

对这个 D，业务授权可以精确写成「协议任命的分发者，在本次奖励入金中，可从协议登记的奖励币中选择调用目标」。一条 B 即可同时带有身份与目标两个条件。
