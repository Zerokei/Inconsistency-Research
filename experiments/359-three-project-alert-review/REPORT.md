# 实验 359 · 三个项目剩余的 48 条报警

逐一还原 dev17 最终报告的 48 个报警行，覆盖 17 个入口、22 个不同的底层源码位置。按每条报警实际声称的受保护决定复核，**41 条可以用源码确认是 FP，2 条命中完整登记根因，1 条指出登记根因中的真实授权缺口，1 条是登记外的扣款来源风险，3 条证据不足**。判断一条付款报警时，只评估它指向的扣款人或收款人决定。同一函数里的其他缺陷单独计算。[逐行裁决、源码语句和图中依据](rows.json) · [输入及计分口径](manifest.json)

| 项目 | 报警 | FP | 完整 GT | GT 中的授权缺口 | 登记外风险 | 证据不足 |
|---|---:|---:|---:|---:|---:|---:|
| Munchables | 5 | 4 | 1 | 0 | 0 | 0 |
| LiquidXv2Zap | 12 | 8 | 1 | 0 | 1 | 2 |
| TrustPad | 31 | 29 | 0 | 1 | 0 | 1 |
| 合计 | 48 | 41 | 2 | 1 | 1 | 3 |

## 41 条明确 FP 怎样产生

每行只归入一个主因。有些管理员入口同时写了收益基准，表中优先按已经覆盖整个入口的鉴权归类。行号使用实验 358 的编译源码；源码链接定位到仓库中同一段代码的展平版本。

| 主因 | Munchables | LiquidXv2Zap | TrustPad | 合计 | 图里缺了什么 |
|---|---:|---:|---:|---:|---|
| 入口已限制调用身份 | 0 | 0 | 14 | **14** | 成功路径已有 owner 或 admin，授权依据只认 owner |
| 本次入账、交付或转换已有资金或同账户权益支持 | 4 | 6 | 4 | **14** | 缺原生币出资、同账户权益消费或业务输出与账户的对应关系 |
| 已有仓位的收益结算 | 0 | 0 | 6 | **6** | 将此前就可按公式计算的余额记回，图把这一步当作独立授益 |
| 写入的是时间或结算基准 | 0 | 0 | 4 | **4** | 角色键识别正确，字段写入被解释为直接增加可兑现权益 |
| caller 的选项已由协议限定 | 0 | 2 | 1 | **3** | 工厂按键选实例或名单成员资格没有完整覆盖对象决定 |

### 1. 入口的角色条件只接了一半 · 14 条

```solidity
modifier onlyOwnerOrAdmin() {
    require(
        owner() == _msgSender() ||
            hasRole(DEFAULT_ADMIN_ROLE, _msgSender()),
        "Adminable: caller is not the owner or admin"
    );
    _;
}
```

14 张原图的成功路径都保留了这个 OR，名为 `role check` 的 B 仅在 `U == R419` 时生效。`withdrawToken` 向调用者转账、`unlock` 清指定用户的锁定时间，都由同一个入口条件授权。逐图诊断发现，否定完整守卫时，14 条路径全部不可行。只强制原图里的 owner 分支成立，14 条仍报警，说明图内也没有把这一处分开的 getter 和身份符号等同起来。把完整守卫作为本项 chooser 的条件依据后，14 条路径仍可行，风险位全部变为否。这是对已识别 modifier 的条件绑定实验，普通的业务 OR 不能因此取得授权效力。[modifier 源码](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L1988) · [求解复核](verify.py)

| TrustPad 管理入口 | 报警的业务位置 | 条数 |
|---|---|---:|
| `withdrawToken` | L447 管理员回收 token | 1 |
| `updateDepositLockStartAdmin` | L387 截零、L389 结算、L546 写日期、L413 更新基准 | 4 |
| `batchSyncLockStatus` | L387、L389 | 2 |
| `batchFixateRewardsBefore` | L387、L389 | 2 |
| `batchFixateDebtAfter` | L413 | 1 |
| `unlock` | L387、L389、L546、L413；L546 在这个入口写零，被报成 debit | 4 |

### 2. 同一次业务中的付款、扣账与收款断开 · 14 条

**Munchables 的 4 条分成两对。** `lock` 和 `lockOnBehalf` 都把本次出资记入锁仓数量。两张 E3 图已有 ERC-20 的付款依据。把原图分别限制到 `_tokenContract != 0`，两张图均可行且无风险。限制到 `_tokenContract == 0`，两张图均报警；在该分支再要求 `msg.value != _quantity`，两张图均不可行。实际漏接的是原生币分支已经支付的 `msg.value`。这项结论针对当前两张报警图，无需假定所有 ERC-20 运行行为相同。[入金检查](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2756) · [转入与记账](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2805)

```solidity
if (_tokenContract == address(0)) {
    if (msg.value != _quantity) revert ETHValueIncorrectError();
}
// 两个入口都到达的写入
lockedToken.quantity += _quantity;
```

另外两条在 `unlock` 的原生币和 ERC-20 支付。两条分支共用 `lockedTokens[msg.sender][_tokenContract]` 的余额检查、到期检查及 `lockedToken.quantity -= _quantity`，最后都只向本人付款。代存的 L382 则重写受益人的行权期限，独立命中 #110。[解锁源码](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2833) · [#110 登记](../../datasets/test_cases/munchables-h1/description/assets/evaluation-reference.json)

**LiquidXv2Zap 的 6 条**分别是 `deposit` 两种余币退款、直接交付 LP、给篮子增记 LP，以及 `withdraw` 的 token 与原生币两种兑付。加池退回的两笔差额沿用同一个 `account`，本次 router 产出的 LP 也沿用该账户。ERC-20 入金分支从 `account` 出资，原生币分支由提交人出资并指定受益账户。退出时，同一账户提供 LP 或被扣篮子份额，退出所得仍给该账户。按角色流转口径，源码能解释这 6 个输出的归属。是否有权发起扣款，是另一个 D。L191 是共享库落点，三个 deposit 付款报警的业务调用点实际分别是 L549、L552、L428。[加池输出](../../datasets/test_cases/liquidx-v1/buggy/MainContractFlattened.sol#L428) · [退出分支](../../datasets/test_cases/liquidx-v1/buggy/MainContractFlattened.sol#L445)

**TrustPad 的 4 条**是 `withdraw` 先扣本人的本金再支付净额 1 条，`claim` 受金库可付余额影响的两个付款分支 2 条，`stakePendingRewards` 把本人的未领奖励转为本金 1 条。最后一个入口确实增加本金，对应的授权依据是同账户刚消耗的旧权益。[提取本金](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L2258) · [奖励实际交付与扣减](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L2307)

```solidity
uint256 amount = user.pendingRewards;
user.pendingRewards = 0;
user.amount += amount;
```

[同账户再质押](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L2326)

### 3. 实际收益写入与辅助字段写入 · 6 + 4 条

```solidity
uint256 totalPending = user.pendingRewards + getFixedAprPendingReward(account);
if (totalPending < user.rewardDebt) {
    user.pendingRewards = 0;
} else {
    user.pendingRewards = totalPending - user.rewardDebt;
}
```

TrustPad 的 `pendingRewards(_user)` 在读取时就按“原余额 + 本账户已计收益 − 原基准”计算。L389 的非截零分支把这项值持久化；图记录了肯定的“权益增记”回执，却没有表达旧仓位已支持这项入账。6 个入口分别为 `deposit`、`withdraw`、`claim`、`stakePendingRewards`、`upPool`、`receiveUpPool`。迁入时这个更新发生在写新日期、增加本金之前。另有 4 条 L389 报警来自管理员入口，已计在第一组。L387 的截零分支需要单独判定。[实际结算](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L2365) · [可领额读取](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L2423)

其余 4 条的字段用途就识别错了。L248、L346 的 `depositLockStart[account] = block.timestamp` 和迁入时 L546 的 `depositLockStart[account] = lockStart` 记录计时起点，三者都以 `ledger classification` 进入增记决定。迁入时 L413 的 `user.rewardDebt = getFixedAprPendingReward(account)` 凭单句语义回执进入增记决定；此字段在可领额公式中作减项。这些写入可以改变将来的领取条件，尤其迁入的日期来源确实重要。将它们一律视作“给 A0 增记”会掩盖应受保护的具体决定。[基准更新](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L2396) · [实际图中记录的语义来源](rows.json)

### 4. 参数选择受已配置实例或名单约束 · 3 条

LiquidXv2Zap 的两个 `getReserves()` 都在 `pair = factory.getPair(token0,token1)` 返回的实例上执行。caller 选择币对，pair 由已配置 factory 给出；换 factory 需通过配置者身份检查。按本研究的协议指定角色信任边界，不能把“可选币对键”直接当作“可任意指定证明合约”。这两个 C2 决定的 B 为空。[工厂查询与两个分支](../../datasets/test_cases/liquidx-v1/buggy/MainContractFlattened.sol#L516) · [配置入口](../../datasets/test_cases/liquidx-v1/buggy/MainContractFlattened.sol#L589)

TrustPad 的 `upPool(targetPool)` 遍历管理员设置的 `higherPools`，命中一项才允许批准 spender。实际图保留了 `unknown_48(poolAllowed)`，对象依据只认 `targetPool == higherPools[0]`。源码授权的是名单中的任一成员。[遍历与批准](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L2454) · [名单写入](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L2535)

## 另外 7 条怎样定性

| 报警行 | 数量 | 结论 |
|---|---:|---|
| Munchables `lockOnBehalf` L382、LiquidXv2Zap `deposit` 业务 L409 | 2 | 分别命中登记的行权期限 #110、付款来源 #95。给同一受益人的数量增记或退款均已另评。 |
| TrustPad `receiveUpPool` L519 | 1 | 确实识别出 #17 的旧池证明来源缺少认证。实际图从该查询连到 L546 的锁仓起点写入。登记根因还包括迁入时旧本金核债与随后增加本金的顺序，按已冻结的完整根因口径单列。 |
| LiquidXv2Zap `withdraw` 业务 L447 | 1 | caller 可指定被扣 LP 的账户。非零篮子分支有本人或 operator 的检查，直接收 LP 分支没有相同的入口授权。产出返给原账户不能证明其同意发起退出。这是登记外的源码风险；#95 登记的是 `deposit`。 |
| LiquidXv2Zap `deposit` L408、L410 | 2 | 同一个输入 token 在转入前后提供余额。本项目的 factory 绑定只能解释配对池，不能认证这个输入 token。现有证据不足以证明自报余额能独立导致未授权的背书或入账，图只追到对 L573 的数据依赖。 |
| TrustPad `receiveUpPool` L387 | 1 | 入口可传入账户，截零分支会改其旧 pending。仅凭“累计额小于 rewardDebt”无法确认某个可达状态里是否清除了仍可恢复的旧权益。#17 登记的原本金为零情形在 L382–383 就返回，不能替这条扣减报警作证。 |

[#95 登记](../../datasets/test_cases/liquidx-v1/description/assets/evaluation-reference.json) · [#17 登记](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/description/assets/evaluation-reference.json) · [此前的逐根因计分说明](../313-role-graph-project-solve/MATRIX.md)

**核验范围。** 固定 registry_version 412 修订 2、实验 358 的最终指纹与三份登记配置，取默认 CLI 实际发出的报警。逐条匹配冻结的基线加差集，并核对源码字节区间、业务调用栈、D 的对象、图内 B 与同版本登记材料。运行 `uv run --offline python experiments/359-three-project-alert-review/verify.py` 可校验档案、复算 48 张原图及 48 次诊断求解。复算能验证图内事实，业务含义由上述源码复核给出。本轮没有重新扫描、调用模型或调整 Scanner 和 GT 清单。
