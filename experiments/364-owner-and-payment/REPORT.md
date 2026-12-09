# 实验 364 · owner 权限域与付款人的受益人选择

在 registry_version 412、修订 2 的实验 363 面板上重编十份生产配置。HERMES 的增记与发行、Stader 的原生币代存均保留受保护决定，新增的授权依据使这三条决定消警。两种模式都消掉十条已裁 FP。

| 扫描模式 | 原报警 → 本版 | 消掉旧 FP | 引入 FP | 本版 TP / FP | 报警级 precision | 独立根因 recall |
|---|---:|---:|---:|---:|---:|---:|
| 默认 | 37 → 33 | 10 | 6 | 7 / 26 | 18.9% → 21.2% | 3/3 |
| `--semantic-first` | 31 → 24 | 10 | 3 | 7 / 17 | 22.6% → 29.2% | 3/3 |

同一受保护效果上的不同决定分别计报警。#31 在两份配置以及展平文件和独立源码中共四条，#72 一条，#133 的扣账与收方转记两条。逐决定按入口、效果编号、源码位置、决定类型和操作数配对。异源留出的两个入口计入分母。本轮沿用既有裁决，额外核查本版新出现的报警。全库 123 个根因的 dev20 指标尚未测量。[冻结输入与预算](manifest.json) · [基线逐项裁决](../363-semantic-first/POSTHOC-METRICS.md) · [逐项变化](results.json)

## 两项依据

**owner 的权限域。** HERMES 的 `mint(account, amount)` 先进入 modifier，后者调用的 helper 仅在 `caller() == sload(固定槽)` 时放行。编译器给出常量声明、槽值、拒绝分支和调用目标。Scanner 核对该槽由构造路径设置、运行期可达入口对槽的维护均有守卫，再将入口身份连到本合约的两个决定。外部账户的扣款保留账户本人的授权义务。只有源码同时支持本地供应量、同笔余额扣减及对应销毁事件时，本版才把此类扣减认作发行人的销毁操作。两期 hToken Branch 的发行、HERMES、Maia 的发行和九月 hToken Root 的销毁共消掉九条 FP。

**付款人的受益人选择。** Stader 的 `depositFor(receiver)` 执行 `balances[receiver] += msg.value`。U 付款到 S，同一次增记明确读取该本金，所以 U 对这一次的 T 有选择权。转账意图、账本键、路径以及本金与写入操作数的关系构成可复查证据。受益人可以与付款人不同。已有独立绑定的外部收款路径继续生效，单凭先后顺序的自收款不再覆盖后续所有增记。两项依据共用原图求解器，没有新增模型问题。[规则总表](../../Scanner/AUTHORIZATION-RULES.md)

## 收紧付款证明后出现的 FP

| 入口及行号 | 默认 / 语义先行 | 源码与裁决 |
|---|---:|---|
| StaxLPStaking.stake，131 | 1 / 1 | `stakeFor` 将调用者的质押代币转到 S，随后按同一金额增加质押余额。内部 modifier 遍历奖励币并更新其他账户记录，当前通用单笔付款证明在此停止。正常入金，FP。 |
| StaxLPStaking.stake，269、270、272、273 | 4 / 1 | 269、270 更新每种奖励币的累计值与时间，273 推进账户结算基准。272 按旧质押余额计算已赚取奖励并记回原账户。只有 272 在语义先行模式产生决定。四处均为 FP；本次质押的本金无法证明这些历史收益或辅助写入已获授权。 |
| Backd AmmGauge.stakeFor，112 | 1 / 1 | 同一代币在 `safeTransferFrom` 前后两次读取 S 的余额，把实际收到的差额记给指定账户。本版未将两次外部余额读与夹在中间的转入绑定。合法的按实收额入账，FP。 |

Stax 的正常 `stake` 与 #72 的 `migrateStake` 会到达同一行 131。这两个入口分开计分。其余旧 FP 的裁决沿用 363。重复抵扣、未绑定的外部手续费，以及第三方账户决定均没有从新规则取得依据。[源码输入索引](manifest.json) · [边界对照](../../Scanner/tests/test_owner_and_payment.py)

## 重建与核验

从仓库根运行下列命令。第一步按冻结来源恢复生产文件和编译器，用两种模式调用正式 Scanner。第二步写入面板和结果。两步均使用实验 363 的回执，新增请求预算为零。最后一步只读重算已归档的图，并与配对结果比对。

```sh
uv run --offline python experiments/364-owner-and-payment/regression364.py /tmp/panel364-rebuild
uv run --offline python experiments/364-owner-and-payment/evaluate.py --rebuild /tmp/panel364-rebuild
uv run --offline python experiments/364-owner-and-payment/evaluate.py
```

两种模式的决定位、源码依据及匿名图保存在[面板归档](panel.json.gz)。本版的实现随[Scanner 快照](scanner.tar.gz)保存。固定槽证明按通常的存储哈希不碰撞假设工作。动态槽、无法绑定的实现和可能改写身份的委托执行会阻止形成这项证明。普通 Solidity 与 Yul 仍有本版未识别的等价写法。

Scanner 定向套件通过 79 项测试及 48 个子测试，仓库测试通过 389 项及 35 个子测试。新增对照覆盖可被公开改写或覆写的身份、方向相反的守卫、第三方扣款、付款人指定另一受益人、定比换算、独立收费、正常入金另付手续费、重复使用本金和转出的原生币。
