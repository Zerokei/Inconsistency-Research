# 实验 220 · 第三方直接扣款的单家族 IR

本轮选定家族③，验证两个独立问题。第一，源码是否在本合约的同质化代币或份额账本中扣减了一个可能独立于发起人的账户？第二，本次扣减具有什么授权依据？实验覆盖实验 69 已登记的 6 个机制、7 个目标入口、10 个合法动作对照，另有 1 个业务层边界。重新编译使用 registry_version 247 的登记源码，模型和链上请求均为零。[冻结清单](manifest.json) · [历史作用域](../69-token-debit-census/oracle.md)

## 统一的候选

每个候选都使用同一 `kind = direct_debit`。设 C 为入口的直接调用者，S 为执行入口的合约，H 为实际写入的地址键，L 为 S 对外展示账户余额所读取的账本。对某条入口路径，若源码显示 `L[H] ← L[H] − q`、删除或清零该账户，且 H 没有直接绑定为 C，产生一条候选。能沿内部调用返回值确认为 C 的本人扣款另留源码锚点。C 与 H 的等式门禁属于下一阶段。反射换算和路径合并保留不确定性。[抽取器](extract.cjs) · [候选接口](direct_debit.py)

每条记录都有持有人、发起人、资产合约、余额槽及 getter 证据、扣减量和单位、操作、调用帧、路径条件和写入位置。以 Reaper 的 `redeem` 为例，源码 L1388 将局部变量 `accountBalance` 的旧值减去 `amount` 后写回。IR 沿入口绑定恢复了实际账户与份额数。下表取自同一条候选。[完整候选](candidates.json)

| kind | caller | asset.host | ledger.slot | holder | amount.text | amount.units | operation |
|---|---|---|---|---|---|---|---|
| direct_debit | msg.sender | ReaperVaultV2 | _balances[owner] | owner | shares | token | subtract |

`token` 表示该账本公开余额的计量单位，在 Reaper 即金库份额。反射账本的 `getter_conversion_input` 保留换算前数量。条件表达式无法还原单一扣减量时，`amount.kind=unknown`，`branch_values` 保留各分支写回值与对应条件。旧版 218 IR 缺少宿主 getter 盘点时会标注 `legacy_ir_balance_role` 和 `unverified`；本次 18 个入口全部使用重编译的 getter 证据。

## 授权核对

- 本人与持有人绑定时，保留等式成立的路径条件。对 `tx.origin`，需要与入口直接调用者绑定的显式证据。
- 额度须来自宿主实际公开的 allowance 账本。对可证明的单次扣款，核对额度的两个键、数量、单位、检查、消费及执行顺序。合并分支须逐臂满足本人、匹配的无限额度、或足额且已消费的额度。遇到重复扣款、未解析调用或截断时，独立额度证明保守退出。
- 结构化报警表示命中了缺少匹配授权的规则。对签名、角色、清算、部分路径或单位换算缺乏充分依据时输出待核。复核文件绑定完整 IR 与候选快照的哈希，候选被删除或替换会被拒绝。[逐项授权结果](reviews.json)

## 开发回归

| GT | 指定扣款行是否入队 | 入口授权判断 | 证据及缺口 |
|---|---|---|---|
| #16 ShadowFi | 2/2 | 报警 | 两个分支都扣入口参数 `account` 的余额。 |
| #28 NOVO | 1/1 | 待核 | 找到 `sender` 的反射扣款；还有其他用途的额度写入，展开也达到预算上限。 |
| #41 SafeMoon | 1/1 | 报警 | 指定行 L1547 按反射单位扣款，待核。L1527、L1584 按代币单位扣同一 `from`，均命中已登记的同一根因。 |
| #76 Reaper | 2/2 个入口 | 均报警 | `redeem` 和 `withdraw` 都从 `owner` 的份额扣减。前者的量来自 `shares`，后者来自 `previewWithdraw(assets)`。 |
| #142 USDV | 1/1 | 待核 | 扣款账户为 `tx.origin`，展开达到预算上限。 |
| #143 Vader | 1/1 | 待核 | 区分了 `tx.origin` 与 `msg.sender`。当前规则将函数中的调用者比较送审，其非零检查不能证明持有人授权。 |

指定扣款行及账户全部对齐，静态保留 **7/7 个入口、6/6 个机制**。严格限定历史指定行时，3/7 个入口报警。按仓库的入口裁决口径，#41 的两个同根因分支合并计一次，得到 **4 TP、0 Other_TP、0 FP、3 FN、0 待裁决报警**，开发入口 Precision 为 4/4，Recall 为 4/7。按机制去重是 3/6。#142 和 #143 共用实现设计，#76 两个入口共用一个机制。[逐项计分](evaluation.json) · [#41 同根因复核](sibling-adjudication.json)

10 项合法动作中，2 项本人扣款在入队前排除，2 项由额度证明放行，6 项留待复核，报警 0。六项待核分别为 ShadowFi、SafeMoon、USDV 和 Vader 的正常代扣、SafeMoon 的角色入口、RToken 的清算。另测的 PoolRouter 业务入口没有产生本地直接扣款候选。18 个入口共导出 40 条路径效果。这里的对照按具体动作计数，同一项目可能也有 GT。这组样本已用于开发，全库 Precision 和新增覆盖尚无本轮测量。[计分明细](evaluation.json)

## 复算与使用

从仓库根目录执行以下命令。回放会重编译 18 个固定入口，校验源码、生产范围、编译器及实现哈希，然后逐字节比对候选、授权结果与评估。若要导出到新目录，可给回放加 `--output-dir`。

```sh
uv run --offline --no-sync python experiments/220-direct-debit/replay.py
uv run --offline --no-sync pytest -q experiments/220-direct-debit/test_debit_queue.py
```

给定一份 218 IR 或包含 `ir` 的 JSON，可以单独保存候选并检查授权。若要复算本轮增强的 getter 与单位证据，使用上面的源码回放。以下命令以 #16 已保存的旧 IR 演示兼容接口。

```sh
ir=experiments/218-function-semantics/results/016-shadowfi.json
selector=experiments/220-direct-debit/direct_debit.py
uv run --offline --no-sync python "$selector" select "$ir" > /tmp/shadowfi-debit-queue.json
uv run --offline --no-sync python "$selector" review "$ir" --candidates /tmp/shadowfi-debit-queue.json
```
