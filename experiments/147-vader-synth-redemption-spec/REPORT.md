# Vader 竞赛版 Synth 赎回的协议语义

**建议重开实验 142 中 `vader-burnsynth-output-asset` 这一项的人工复核。** 项目文档把销毁 Synth 的底层结算限定为移出池子的基础资产；整笔交易可以通过后续兑换把普通代币交付用户。此次补上了与 Router 实现独立的业务语义依据，尚无同版本独立材料确认本项具体违规兑付或经济后果。实验 142 的冻结 FP 和 registry_version 235 的 GT 沿用原裁决。同一函数的余额受益权属于另一条已经结案的 FP。[原报警分级](../143-receiver-fp-gt-review/REPORT.md) · [此前人工裁决](../11-actaint-buggy-batch/results/20261103-vader-burnsynth-human-fp-v1/review.json)

## 哪个版本的资料能证明什么

登记来源指向竞赛提交 `3041f20c920821b89d01f652867d5207d18c8703`（2021-04-22）。逐字对齐了所用的 Pools 赎回函数、Utils 的 BASE 定义与本地展平源码。[登记来源](../../datasets/test_cases/vader-h14/description/assets/source-records.json) · [竞赛提交](https://github.com/code-423n4/2021-04-vader/commit/3041f20c920821b89d01f652867d5207d18c8703)

| 证据 | 与本项有关的结论 |
|---|---|
| 竞赛前固定白皮书，4 月 8 日，第 2 页 | 明确 Anchor 池以 VADER 结算，Asset 池以 USDV 为基础资产。竞赛提交中的项目 README 第 22 行列出同样的配对；独立工具函数 `Utils.isBase` 也只识别这两个资产。4 月 8 日版只用来确认池型与基础资产的对应关系。[白皮书](<https://github.com/vetherasset/vaderprotocol-whitepaper/blob/f6e9187e2f93f0898ba279a3a7b87ac95d60bf14/Vader%20Protocol%20Whitepaper%20V2.pdf>) · [项目 README](https://github.com/code-423n4/2021-04-vader/blob/3041f20c920821b89d01f652867d5207d18c8703/vader-protocol/README.md#L19-L28) · [Utils](https://github.com/code-423n4/2021-04-vader/blob/3041f20c920821b89d01f652867d5207d18c8703/vader-protocol/contracts/Utils.sol#L57-L61) |
| 竞赛 README 引用的设计文档，Synthetic Assets 一节 | 明确描述了销毁 Synth、按比例删除流动性份额、移出基础资产三个动作。这段表述也出现在 **4 月 29 日**固定白皮书第 4 页，距竞赛结束一天。Google 文档可编辑；只能由 PDF 确认该表述最迟已在 4 月 29 日归档。[竞赛时的文档链接](https://github.com/code-423n4/2021-04-vader/blob/3041f20c920821b89d01f652867d5207d18c8703/README.md#L13-L16) · [设计文档](https://docs.google.com/document/d/1O10Pay1ZjBJwEjeHulp924-Cuustjatl7OoH-sGkDs8/edit) · [4 月 29 日白皮书](<https://github.com/vetherasset/vaderprotocol-whitepaper/blob/03440bd37e244581864893ba06d9ca547ba84fd1/Vader%20Protocol%20Whitepaper%20V2.pdf>) |
| 竞赛原提交的实现注释、接口与项目方正式答复 | Pools 注释描述销毁 Synth 以获得 BASE，接口的返回值名为 `outputBase`。项目方在 #126 明确认可公开销毁并兑回 BASE。该提交的无效裁决针对公开调用；答复没有讨论直接选择第三种付款资产的权利。[Pools](https://github.com/code-423n4/2021-04-vader/blob/3041f20c920821b89d01f652867d5207d18c8703/vader-protocol/contracts/Pools.sol#L154-L166) · [接口](https://github.com/code-423n4/2021-04-vader/blob/3041f20c920821b89d01f652867d5207d18c8703/vader-protocol/contracts/interfaces/iPOOLS.sol#L13) · [项目方答复](https://github.com/code-423n4/2021-04-vader-findings/issues/126#issuecomment-830602412) |

## 原测试实际断言了什么

对固定提交 `vader-protocol/test/` 下的 11 个测试文件作静态阅读与检索，未执行测试或构造新用例。

| 测试 | 输入与实际断言 | 解释边界 |
|---|---|---|
| `Swap from Synth to Base` | 测试请求 Anchor Synth 兑 VADER；断言用户 Synth 从 160 降至 80，池的基础资产储备从 1250 降至 1165，配对代币储备仍为 1000。 | 支持 BASE 腿和配对代币储备的区分。此用例没有断言用户 VADER 余额增加了 85。[第 99–127 行](https://github.com/code-423n4/2021-04-vader/blob/3041f20c920821b89d01f652867d5207d18c8703/vader-protocol/test/9_synths.js#L99-L127) |
| `Swap from Synth to token` | 用户的 Asset Synth 从 127 降至 77，用户的普通 Anchor 代币从 920 增至 970；两个用户余额都有显式断言。 | 用户可通过完整交易得到非 BASE 代币。该测试调用组合兑换入口，没有断言底层销毁步骤可直接选同一代币付款。[第 160–169 行](https://github.com/code-423n4/2021-04-vader/blob/3041f20c920821b89d01f652867d5207d18c8703/vader-protocol/test/9_synths.js#L160-L169) |
| 直接调用的覆盖情况 | 11 个文件均没有直接引用 `burnSynth`。 | 未找到用普通代币作为底层销毁输出、并断言它应成功或应拒绝的直接测试。[测试目录](https://github.com/code-423n4/2021-04-vader/tree/3041f20c920821b89d01f652867d5207d18c8703/vader-protocol/test) |

**裁决范围。** 有依据重开的主张是底层兑付资产的范围，不是公开赎回本身，也不是用户最终不得持有第三种代币。当前证据支持查验普通代币储备的权益是否会因错误结算受到影响；实际损害、正式 GT 以及权限家族归属均未获得新裁决。原竞赛没有测试某个输入，也不能单独用作发生错误兑付的证据。

[清单](manifest.json)记录版本、原文件 SHA-256、测试清单、对应断言和离线核验范围。可用原提交逐文件核对哈希；Google 文档的现行导出仅作为辅助证据，关键文字另有固定版 PDF。
