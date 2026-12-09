# 补齐下游实现后，Vader V1 命中，Yield #173 仍未决

Scanner 0.3.7 用实验 300 冻结的项目范围和两个部署场景各复测一次。实验 294 中两个入口的 Taint 裁决均为未决。本轮取得 1 份新的 Decider 回执和 2 份新的 Taint 回执，根因匹配 1/2。终审使用 `gpt-6-luna`、high、20,000 输出上限。GT 仅用于本地选样和事后核对。[输入清单与请求指纹](manifest.json) · [原始组包对照](../300-scanner-downstream-context/REPORT.md) · [逐根因评分](results.json)

| 入口 | 本轮路径 | 对登记根因的判断 |
|---|---|---|
| Vader V1 · A1 · `Router.borrowForMember` | Decider 返回 `concern`，Taint 返回 `confirmed` | 在原项目借贷测试的部署条件下，`Pools.lockUnits` 会扣减指定成员已有的 LP 份额。回执区分了代办借款与处置抵押品的权限。借出资产归成员，该成员仍未授权这次抵押。[裁决原文](outcomes/A1.json) |
| Yield #173 · C1 · `PoolRouter.batch` | 直接进入 Taint，返回 `unresolved` | 在登记的资产对场景下，回执识别到池将 Router 视为调用者，随后考察了池的 owner、Router 的权限和自持资产。GT 关心的是持有人已授予 Router 有效 LP 额度时，谁能决定如何使用该额度。回执未判断这一关系。[裁决原文](outcomes/C1.json) |

对照发出的请求与回执行号，Vader 的终审引用了 `Pools.sol` 第 179–180 行，即 `lockUnits` 的声明和成员份额扣减。Yield 的请求也包含 `ERC20.sol` 第 97–98 行的 `transferFrom` 和内部额度调用，以及第 150 行按 `src`、`msg.sender` 读取额度的代码。这三行均未被回执引用，裁决也未提及持有人额度。部署场景确定了目标 Pool，持有人具有有效额度是该 GT 成立的条件。[请求证据与回执引用逐行对照](results.json) · [登记的 Yield finding](../../datasets/test_cases/yield-m7/description/assets/evaluation-reference.json)

Registry 412 中原 30 项历史漏报仍有 27 个独立根因纳入评测。累计恢复由 21/27 增至 **22/27**，剩 GFA #31、Anyswap #57、PoolTogether #115、Spartan #124、Yield #173。该统计合并多轮定向复测，论文选版的全库成绩另见[实验 301](../301-overgrant-evaluation-r412/REPORT.md)。

在仓库根目录运行 `uv run --offline python experiments/302-downstream-context-retest/score.py` 可用归档的 Scanner、候选和回执离线重放分流与终审，核对发出的源码行，并复算同根因计数。语义匹配依据保存在[逐项裁决](adjudications.json)。
