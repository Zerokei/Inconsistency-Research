# 实验 355 · 奖励结算起点规则的跨项目回归

HPAY 和 TrustPad 各有一个账户结算基准写入，旧 Scanner 将其报为 E3 权益增记。冻结实验 354 的规则重新编译和求解，在两个项目识别出 **0/2 个结算起点，消掉 0/15 条目标误报**。同一份编译 IR 上关闭该规则，目标报警、操作数和风险位与开启时逐项相同。[逐入口事实、回执和裁决](results.json)

| 项目及实际写入 | 历史 E3 报警 | dev15 关闭规则 | dev15 开启规则 | 已移除 |
| --- | ---: | ---: | ---: | ---: |
| HPAY，MintableAutoCompundRelockBonus.sol 第 40 行 | 5 | 5 | 5 | 0 |
| TrustPad，LaunchpadLockableStaking.sol 第 413 行 | 10 | 10 | 10 | 0 |

分母是两个独立源码位置在不同入口产生的目标报警。FP 的裁决对象限定为该位置的“给账户新增权益”决定。其他写入、授权义务和整个函数的安全性分别评估。

## Backd 第 159 行实际触发的条件

1. 编译 AST 中，该 mapping 的显式读取须全部进入普通减法的右操作数。允许经用途可追踪的局部别名读取，以及对该格子直接赋值。
2. 同一调用帧和完全相同的守卫下，去掉事件后的两个连续效果必须是 `add`、`set`。每个写入须有唯一的类型化存储记录，执行期间的读写和取证缺口检查也须通过。
3. 加数须能还原为 `position[u] * (head - cursor[u])`，允许乘法换序及除以固定正数。四项存储声明各自独立，`head` 来自状态变量；份额、增记、起点都以同一个 caller 或入口地址参数为直接下标。后一次写入须把该 `head` 写入刚参与减法的同一格 `cursor[u]`。
4. 静态层把后一次写入标为 `checkpoint`，E3 据此跳过增记构图。第 156 行是否确实增记以及它是否有依据，是独立判断。规则没有读取项目名、函数名或行号。[字段用途](../../Scanner/scanner/storage_uses.cjs) · [结算绑定](../../Scanner/scanner/account_settlement.py) · [E3 构图](../../Scanner/scanner/authorization/extract.py)

## 两种未覆盖的实际写法

**HPAY** 的 modifier 先写 `rewards[account] = earned(account)`，再写 `userRewardPerTokenPaid[account] = rewardPerTokenStored`。BaseStaking.sol 第 86–87 行的 `earned` 返回本期应计额加原有 `rewards[account]`。因此第 39 行已经保留旧权益，第 40 行将下一次差额计算的起点推进到当前累计值。在五个报警入口，字段用途筛选成功，两次写入同帧同守卫，但第 39 行的 IR 操作为 `set`，后接的也是 `set`。规则在相邻效果检查处就退出。第 40 行回落到既有账本候选逻辑，五处均没有为该行调用增记 Decider。[主合约源码快照](../303-scanner-037-full-rescan/sources/e8/e890be7e768e533bbc48d89ff539fd8b0ac4d67bd203e9c554fa1c0be68ae9cc.gz)

**TrustPad** 的 `updateUserDebt` 写入 `userInfo[account].rewardDebt = getFixedAprPendingReward(account)`（源码经 `storage user` 别名写入）。第 385–389、438–440 行显示该字段在计算待领额时被减去。将其设为本账户当前的固定 APR 累计额，把本期未入账差额归零；此处的角色也可由调用方入口绑定复核。与 HPAY 的单位累计值不同，TrustPad 保存的是基于账户仓位和经过时间计算的收益额。取证中，格子为结构体 `field`，右值含 `choice`，而且债务字段还参与第 386 行的大小比较，未通过纯减法字段筛选。十个历史报警都保留，旧的单语句 Decider 回执均将这一写入判为增记。[主合约源码快照](../303-scanner-037-full-rescan/sources/9a/9ae28435eb57353ca7521fa5559449f26f0d456f1eb4b9b30aba86c72b40f3a2.gz)

## 取样与对照

样本来自 registry_version 412、修订 2。先在实验 344 的冻结 E3 报警中按收益、起点和债务等词检索源码，检查实际使用，再固定上述两种写法及其全部历史目标报警。两者均未进入实验 354 的开发和回归面板。HPAY 的多个质押基类通过 modifier 和奖励查询结算；TrustPad 的定时锁仓通过账户结构体、固定 APR 计算及单独的债务更新函数结算。二者和 Backd 的目标结算逻辑没有复用同一函数实现。本实验是针对这项规则的机制留出，两个项目此前已参加全量扫描。[冻结输入及编译器指纹](manifest.json)

用登记生产范围分别重编译，再把每个项目同一份 IR 交给 dev15 的完整五族管线求解两次，对照组仅取消 `bind_settlements`。历史列读取 dev10 的归档。HPAY 有 7 份、TrustPad 有 12 份所用模型回执从缓存取得，无新增在线调用，两项目均无编译诊断。TrustPad 的 E3 空数组路径有 4 个条件求值限制，两组一致，15 条目标报警均有实际可行的图决定。全项目报警在开关两组中也是 HPAY 各 32 条、TrustPad 各 39 条；本实验未裁决整体 precision。

复核命令为 `uv run --offline python experiments/355-checkpoint-holdout/run.py`，会在临时目录重新编译、做两次求解并与冻结结果逐项核对。
