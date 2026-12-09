# 346 · 用本人额度的实际消费解释同次付款

Scanner 1.0.0.dev11 在 Maia DAO 2023-05 将报警从 **208 条降至 156 条**。逐条按入口、操作和授权决定对照，消掉的正是实验 345 已人工确认的 52 条 FP。原来的 26 条账本增记和 26 条付款目的地报警对应 13 个入口中的 26 次结算，其中 bHermes 消掉 24 条，vMaia 消掉 28 条。[人工裁决](../345-maia-dev10-fp-review/decisions.json) · [实际图和报告行](runs.json.gz) · [差异及 GT 见证](results.json)

| Maia 的报告行 | dev10 | dev11 | 减少 |
|---|---:|---:|---:|
| E2 付款等目的地决定 | 79 | 53 | 26 |
| E3 增记与发行等决定 | 92 | 66 | 26 |
| C1、C2、E1 合计 | 37 | 37 | 0 |
| **合计** | **208** | **156** | **52** |

余下 156 条沿用实验 345 的逐条裁决，含 127 条明确 FP、6 条需绑定实例、22 条证据不足和 1 条人工核对与 #99 同根因的 LP 发行报警。原来的 `349/1` 仍由 Scanner 报出并在新图上求解为风险；#99 在实验 344 冻结的 47 个命中之外单列。

## 源码如何形成依据

`bHermes.claimWeight` 的 modifier 在成功路径上约束 `amount + userClaimedWeight[msg.sender] <= balanceOf[msg.sender]`。父合约把此次 `amount` 加入同一账户的同一计数，并让已配置的 `gaugeWeight` 支付给 `msg.sender`。E3 据此识别已用量累计，E2 为这笔付款的收款人决定生成 `consumed account quota` 依据。两个位置都能从图报告的 `quota_evidence` 追到上界检查、存储写和付款的源码区间。[Maia 源码位置](../345-maia-dev10-fp-review/REPORT.md) · [静态抽取](../../Scanner/scanner/authorization/quota.py) · [依据进入授权图的位置](../../Scanner/scanner/authorization/extract.py)

同一抽取也接受“检查剩余额度，随后扣减”的表示。输入来自编译器声明、账户键、操作数引用和路径条件，适用于内部函数、modifier 和本地库。要求同一调用者的单账户键、同一次消费和付款的数量来源一致、支付资产取自此次调用中未重写的状态声明。数量引用用于区分两次操作所属的付款；图只接收离散的授权依据。原有匿名求解器和 Decider 提示词沿用原指纹。[清单及指纹](manifest.json)

这里采用了用户选定的粗粒度假设。若合约只给所有人相同的每日调用上限，额度记录、扣减和付款仍可能完全满足这组条件。构造对照中的固定上限也会被接受。仅凭这些证据无法推出业务上的领取资格、历史入金，或证明额度与资产的经济等价。此次专项覆盖同量来源的付款；换币、拆分兑付及独立领取资格仍需其他证据。

## 实际回归

使用 registry_version 412、清单修订 2。按冻结见证选择覆盖 dev10 所有 47 个已命中根因的配置，另纳入 Maia，共 38 份。五个检测族从原始源码和原编译器重新执行，Centrifuge 使用原部署配对。按源码同根因重新定位报告行并重解图；面板的 66 份既有见证全部保留，涵盖 **47/47 个根因**。Maia 以外 37 份配置没有报告行增减。整个面板 **1451 → 1399 条**，减少 52 条，新增 0 条。不同的 Decider 请求由 327 降到 323，本轮全部从冻结回执读取，缺失 0。其余 62 份配置未复测；100 份配置的最近全量实测仍为 dev10 的 2742 条。[冻结的全量基线](../344-dev10-full-retest/REPORT.md) · [面板选择及输入](manifest.json)

源码对照用两套字段命名编译。检查了剩余量直接扣减、已用量累计、同一结构体的不同字段，以及收款人、额度持有人、上界或支付数量错配等情况。重复付款时，只有第一笔能使用这份消费依据。允许绕过的守卫、可跳过的写入、调用内补额度或重置、间隔外调、可选资产和读取已改动的数量也有独立对照。[可执行测试](../../Scanner/tests/test_quota_settlement.py)

## 核验与复现

在仓库根目录执行。第一条只读验证冻结产物并重新求解见证。第二条是快速源码对照。第三条用新的临时目录从源码重跑一份 Maia 配置，去掉 `--profile` 即执行清单中的 38 份配置。

```sh
uv run --offline python experiments/346-account-quota-settlement/score.py
uv run --offline pytest -q Scanner/tests/test_quota_settlement.py
uv run --offline python experiments/346-account-quota-settlement/run.py /tmp/scan346-replay --profile formal-c4-maia-2023-05--1
```

需要复现 dev10 时，在独立的 dev11 副本中以 [original](original/) 的两个同名文件覆盖 `Scanner/scanner/authorization/` 下的版本，移除其中新加的 `quota.py`，将 Scanner 的包版本与锁文件版本复原为 `1.0.0.dev10`。按实验 344 的 manifest 核对 Scanner 实现指纹。
