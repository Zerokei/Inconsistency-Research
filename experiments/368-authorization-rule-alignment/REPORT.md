# 授权规则与默认 Scanner 的六处对齐

实验 368 复用实验 367 的七份生产构建、编译器、源码范围和本地 Decider 回执。每份配置都由默认 Scanner 从源码重新编译、抽取、构图并求解，选择 C1、C2、E1、E2、E3。评估使用 registry_version 412、cohort revision 2。按「配置、Detector、入口文件及行号、宿主、函数签名、效果位置及编号、决定类型」逐项比对，并保留重复次数。[输入及实现指纹](manifest.json) · [逐报警差异](changes.json)

## 六项规则如何验收

| 规则 | 可区分的反例与结果 |
|---|---|
| 指令和执行目标分别检查 | caller 指定目标时，固定字节、常量 selector 和可解码的固定 ERC20 方法都保留目标 D。固定方法的金额参数变化不生成方法选择 D。caller 传入 selector 时，指令 D 的影响来源指向该参数。传入整段不透明 calldata 时分别检查指令和目标。 |
| 已确认的增记独立成项 | 在同一 mapping、同一帧内先扣后加，若资产键或数量来源不同，新增的收款人仍有自己的 D。确属同笔的直接转记还要求对侧唯一、路径一致，参与语义前端的两侧均有肯定回执。旧余额写回在判定转记前核验。 |
| 跨合约的市场决定 | 观察者与本次实例有绑定时，执行的市场和观察者登记的市场分别生成 D，携带上游查找、调用及下游写入位置。删除实例绑定后两项都不成立。反例使用编译后 IR 的最小结构，检验原来变量名遮蔽导致异常的分支。 |
| 本金付款的成功条件 | 对声明返回 bool 的转账，忽略结果、仅在失败时增记、检查另一笔转账都无法建立这笔款的授权。正确检查同次调用可以覆盖，写入后的必经检查也可以。可绕过的检查保留风险。识别的是成功路径上的付款依据，未验证余额差额或价值换算。 |
| 签发人与持有人的地址等式 | 在同一签名对象、同一资源下，两个不同编号的地址在当前路径上必相等时可覆盖。路径要求二者不同，或只有可选分支要求相等时，仍能求出缺口。 |
| 授权出处和作用位置分别保存 | 授权边及所引用事实可以登记守卫或授权写入的源文件、行及字节区间。效果位置另有标记。额度回归逐边核对两个位置，随后在 Talos 的生产构建上复核。 |

定向测试先于七配置扫描运行。Solidity 反例用固定的语义回答隔离静态抽取和图求解。签名等式直接在匿名图上求解。项目名、GT 和源码行号只用于测试或事后计分。[定向反例](../../Scanner/tests/test_authorization_rule_alignment.py) · [转记与授权取证对照](../../Scanner/tests/test_snapshot_writeback.py) · [规则总表](../../Scanner/AUTHORIZATION-RULES.md)

## 七份配置的报警

| 配置 | 入口数 | dev23 报警 | 保留 | 新增 | 移除 | dev24 报警 |
|---|---:|---:|---:|---:|---:|---:|
| Reward | 19 | 2 | 2 | 0 | 0 | 2 |
| StaxLPStaking | 15 | 25 | 25 | 2 | 0 | 27 |
| Backd | 126 | 25 | 25 | 7 | 0 | 32 |
| Maia DAO | 674 | 147 | 147 | 2 | 0 | 149 |
| Stader | 267 | 10 | 10 | 0 | 0 | 10 |
| Vader | 91 | 38 | 38 | 0 | 0 | 38 |
| P404 | 21 | 22 | 22 | 0 | 0 | 22 |
| **合计** | **1,213** | **269** | **269** | **11** | **0** | **280** |

有报警的入口从 159 个增至 164 个。九条新增 C1 均为调用目标选择，两条新增 E3 均为受益账户增记。

### 增量对应的源码

- **Backd** 的 C1 目标报警分别来自 `BkdLocker.claimFees(address)` 一条，`FeeBurner.burnToTarget(address[],address)` 四条，`PoolMigrationZap.migrate(address)` 和 `migrateAll(address[])` 各一条。四条 `burnToTarget` 对应不同调用效果。底层共同位置是 OpenZeppelin `Address.sol` L137。
- **Stax** 的 C1 目标报警来自 `StaxLPStaking.getReward(address,address)` 和 `notifyRewardAmount(address,uint256)` 各一条，也是 `Address.sol` L137 的包装调用。两项选择的都是由上层传入的 token 地址。源码中 `notifyRewardAmount` L216–218 同时要求指定的分发者及已登记的奖励 token。这说明保留目标 D 后，仍要检验已有依据能否覆盖它。这九条 C1 报警未做逐笔漏洞裁决。
- **Maia** 的两个 E3 报警来自 `bHermesGauges.transfer` 与 `bHermesVotes.transfer`，都进入同一份 Solmate 实现。L77 为 `balanceOf[msg.sender] -= amount`，L82 为 `balanceOf[to] += amount`。按本人处分规则，这两项均为 FP。两版冻结回执均含 L82 增记的肯定回答，均缺 L77 的扣减回答。旧版只看到同账本有减法就略过 L82，新版保留已确认的增记。可在两版扫描间逐项核对相同的请求、选择与缺回执状态。[逐项增减](changes.json) · [完整图和回执状态](graphs.json.gz)

## 同根因 GT 与 Talos

| GT | 原根因在新版报警的位置 |
|---|---|
| #31 | `Reward.setReward` 的权益增记。两份源码分别为 `BEP20Token.sol` L349 和 `contracts/Reward.sol` L134。 |
| #72 | `StaxLPStaking.migrateStake` 在 `StaxLPStaking.sol` L131 给迁移账户增记。 |
| #133 | `Pools.lockUnits` 在 `Pools.sol` L180 的来源扣减、L181 的转记去向均保留。 |

九个原配对入口共有 17 项决定、9 条报警。三个 GT 共对应上述五条报警。按旧版的源码、入口、操作与决定类型重新配对，位置和方向均一致。[同根因记录](results.json)

Talos 的 `transferFrom` 使用如下三行 Solidity。

```solidity
if (allowed != type(uint256).max) allowance[from][msg.sender] = allowed - amount; // L97
balanceOf[from] -= amount;                                                       // L99
// 在 unchecked 块内
balanceOf[to] += amount;                                                         // L104
```

L95 从 `allowance[from][msg.sender]` 读出 `allowed`。有限额度分支在 L97 做受检减法。无限额度分支复用同一次读取。L99 的「从谁扣」和 L104 的「记给谁」各有一条 `source allowance for caller`。在该入口的路径图 1 中，D 10 对应 B 11，D 21 对应 B 23。两条 B 的 `sources` 均直接收录 L97 两个字节区间 `[3287,3315)` 与 `[3317,3363)`，各自的支持事实也能追到该行。两项求解均为有依据，该入口三项决定共零报警。[可复核的边号和原始位置](results.json) · [九入口原始图](panel.json.gz)

## 复核与范围

两版在七份配置上的模型请求、选择、回执状态逐项相同，没有新模型请求。七份配置均含缺失的语义回执。统计单位是成功路径上的报警决定，按原报告去除与主路径重复的空数组分支。本轮没有测全量 123 个 GT 的覆盖率或全体报警的 precision。[逐配置结果](results.json)

从仓库根目录运行 `uv run --offline python experiments/368-authorization-rule-alignment/verify.py` 可校验快照、复算报警差异，并用冻结求解器重放七份配置的全部路径图，复核 GT 和 Talos 取证。重编七份项目使用实验 367 的同一份驱动 `uv run --offline python experiments/367-typed-authorization-graph/run.py <新工作目录>`，该驱动调用当前检出的 Scanner。复现实验 368 时使用本实验的 dev24 源码快照。对比两次重编的命令为 `uv run --offline python experiments/368-authorization-rule-alignment/evaluate.py <新版工作目录> <367工作目录> <新产物目录>`。[实现快照](scanner.tar.gz) · [验证记录](checkpoint.json)
