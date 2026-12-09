# 实验 369 · 受维护角色可以决定本次操作的什么

Stax L216 生成了覆盖调用目标选择的 B。MinterProxyV2 的 controller 继续覆盖原来的发行、spender 和支出币种决定。真实收费代码与显式分支对照都没有把会员优惠解释成指定收款人的权限。9 个定向入口的 29 项 D 均保留，报警从 10 条降至 9 条，唯一消失的是 Stax 的已裁 FP。#31、#72、#133 的五处同根因见证均保留。[逐入口计数与图上证据](results.json)

| 验证入口 | D | dev24 报警 | dev25 报警 | 观察 |
|---|---:|---:|---:|---|
| Stax `notifyRewardAmount` | 1 | 1 | 0 | L216 的角色检查覆盖这次选择奖励币作为调用目标 |
| MinterProxyV2 `mintTo`、`vaultInAndCall` | 17 | 0 | 0 | L57 经 helper 展开为 owner 或 controller，两入口分别有 1、16 项决定 |
| 会员收费分支对照 `pay` | 2 | 2 | 2 | 两条路径都可指定收款人。免手续费路径的角色候选得到否定回执 |
| ShadowFi `transfer` | 3 | 1 | 1 | 名单只参与费率选择。L687 给 recipient 增记的 D 没有得到角色 B |
| GFA 两处 `setReward`、Stax `migrateStake`、Vader `lockUnits` | 6 | 6 | 6 | 5 处原 GT 见证逐位置保留，另外 1 条是同入口的其他报警 |

## Stax 的一条 B

```solidity
function setRewardDistributor(address _distributor) external onlyOwner {
    rewardDistributor = _distributor;                                      // L57
}

require(msg.sender == rewardDistributor, "not distributor");                  // L216
require(rewardData[_rewardsToken].lastUpdateTime != 0, "unknown reward token"); // L218
// ...
IERC20(_rewardsToken).safeTransferFrom(msg.sender, address(this), _amount);     // L222
```

静态层从宿主完整生产范围核验角色槽 1352 的写入者，识别 L57 由 owner 管理，并将 L216 的身份检查绑定到同一条成功路径上的调用。U 提供的 `_rewardsToken` 决定 L222 调用哪个币。Decider 收到包含 L218 的入口、维护函数、调用链、实际调用和决定位，确认这个角色可以在本次奖励入金中选择调用目标。匿名图的 `ALLOWS` 位于边 5，与 `DECIDES(target)` 使用相同操作和资源。两条支持事实是 `BIND(scope)` 和 `PARTY(operator)`，图上直接标出 L57、L216。L218 保留在成功路径上，当前实验没有独立验证奖励币登记表的维护。[源码档案与原报警](../368-authorization-rule-alignment/POSTHOC-C1.md) · [本次授权边、源码跨度和回执指纹](results.json)

## 手续费与权限在图上的差别

显式分支对照中，管理员维护 `members`。会员分支执行 `asset.transfer(to, amount)`，另一分支执行 `asset.transfer(to, amount - fee)`。对前一条转账，静态层同时证明名单由管理员维护、检查支配该分支的转账。Decider 看到两个分支后，对“会员能否凭此身份决定 to”给出 `no`。后一条路径没有正向会员检查。两个收款人决定各自求解，均保留报警。[可编译对照](FeeSchedule.sol) · [已登记的源码问题](requests.json)

ShadowFi L710 根据发方、收方是否免税以及是否已开盘确定费率。L686 计算到账数额，L687 对相同的 recipient 入账。费用条件没有支配这次收款人选择，静态层直接排除了该角色候选。为使真实账本决定进入两版图，补取 L684 扣减和 L687 增记两份肯定回执，两版共用。L687 的原报警仍在。这里验证的是收费名单的权限范围。[生产输入指纹](manifest.json) · [账本问题及锁定范围](fee-lock.json)

## 口径与复现

使用 registry_version 412、操作级 cohort 修订 2 的冻结源码索引。五份生产配置按完整宿主编译，额外编译一份最小对照合约，只计预选入口。两个 GFA 入口对应同一 GT。dev24 使用实验 368 的实现快照，两版的源码清单、编译器、配置和编译单元均逐配置相同。小面板补齐 19 个操作级问题，其中 18 个肯定、1 个否定，另有 2 个两版共用的账户写入问题。一共 21 份真实回执。其余位置复用先前的有效回执，面板外及其他语义问题仍可能缺回执。本轮不估算全库误报率。[实验清单](manifest.json) · [操作级问题](request-lock.json) · [账户写入问题](fee-requests.json)

下面的命令只读校验回执、实现指纹以及两版导出图，重新求解并核对每个 D。

```sh
uv run --offline python experiments/369-role-operation-authority/verify.py
```

从冻结的项目输入重编时，依次运行下面两个阶段。两个命令使用本地回执。

```sh
uv run --offline python experiments/369-role-operation-authority/regression.py before /tmp/scanner-369-replay
uv run --offline python experiments/369-role-operation-authority/regression.py after /tmp/scanner-369-replay
```
