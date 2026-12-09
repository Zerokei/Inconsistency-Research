# 实验 143 · 8 个 FP 中有没有漏标的 GT

按 registry_version 235 的冻结 GT、实验 142 的 8 个 FP 根因和[未匹配报警裁决规则](../../misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md#未匹配报警的快速裁决)，本次找到 **0 个有同版本原始资料确认、应立即补录的 GT**。其中 1 项有较强源码依据，4 项缺少资金归属或有效配置的事实，3 项已有直接的设计说明或人工裁决。此分级是复核优先级。家族评估仍为 10 TP、8 FP、1 FN、1 Other_TP，Precision 55.6%，开发 GT Recall 90.9%。[完整上轮结果](../142-receiver-taint-output-budget/results.json)

## 逐根因核对

| 分级 | 项目、入口和报警主张 | 对漏标 GT 的判断 |
|---|---|---|
| 优先核查 | Vader · `Pools.burnSynth` 的**输出资产选择** | 正常 Router 根据协议规则选定 BASE。接收端按基础资产账本扣账，却按调用参数决定实际付出的资产。这一差异对调用者自己提供的 Synth 也成立。项目方对正常兑付的说明明确为拿回 BASE。原审计 H-11、H-13 确认另外两个入口的**输入**资产校验问题；未找到对本入口**输出**错配的同根确认。能优先列为疑似漏标，家族归属还取决于职责是 Router 授权还是接收端的资产校验。[Router](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2553) · [接收端](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L722) · [项目方对兑付的说明](https://github.com/code-423n4/2021-04-vader-findings/issues/126#issuecomment-830602412) · [同版原审计](https://code4rena.com/reports/2021-04-vader) |
| 条件未证 | Spartan · `Pool.addForMember` 把他人入金记给指定 LP | 正常 Router 同笔转入与铸份额。原审计 L-34 中，项目方指出普通交易排序不能插入其中，同时就另一个 `sync` 入口接受了防御性修改。尚缺一笔按协议仍归特定出资人、又会跨调用留在池内的款项。[源码](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L1782) · [原审计 L-34 及项目方答复](https://code4rena.com/reports/2021-07-spartan#l-34-attacker-can-trigger-pool-sync-leading-to-user-fund-loss) |
| 条件未证 | Loopring · `UniswapTokenSeller.sellToken` 的**剩余余额收款权** | 部署资料支持收款参数初始为零。Vault 的正常销售同笔转入并兑换；登记 V-1 的收益来自定价，缺少一笔归属协议且可被另一次调用消费的 Seller 余额。两版 Taint 重复同一主张，未补上资金归属证据。[实例](../../datasets/test_cases/dc-eth-0x4b89f8996892d137c3de1312d1dd4e4f4ffca171-01-report/description/assets/seller-provenance.json) · [V-1](../../datasets/test_cases/dc-eth-0x4b89f8996892d137c3de1312d1dd4e4f4ffca171-01-report/description/assets/evaluation-reference.json) |
| 条件未证 | Vader · `Pools.addLiquidity` 把已有资产差额记给所选 LP | #119 的无入金主张被裁为无效；#317 的第三方代加流动性影响涉及事件和用户界面。两者均未确认本次报警所指的第三方既有收益权。模型也承认经 Router 仍会使用相同的余额差。[源码](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L635) · [#119](https://github.com/code-423n4/2021-04-vader-findings/issues/119) · [#317](https://github.com/code-423n4/2021-04-vader-findings/issues/317) |
| 条件未证 | Vader · `Vader.redeemToMember` 省略成熟度记录的后写入 | 两个入口写入 `lastBlock` 的差异存在。H-02 记录同版延迟默认为零、当时 DAO 缺少调用设置函数的能力，项目方说明原意是初始化为一。正延迟生效时值得区分两条路径；在已记录配置下，省略该写入不能进一步削弱时序约束。M-17 属于余额归属问题。[封装入口](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3113) · [原审计 H-02](https://code4rena.com/reports/2021-04-vader#h-02-flash-attack-mitigation-does-not-work-as-intended-in-usdvsol) |
| 有直接反证或既有裁决 | Loopring · `UniswapTokenSeller.sellToken` 的**输出币种必须为 LRC** | 登记源码的 `ITokenSeller` 规范明确由参数确定买入币种。Vault 的 LRC 规则适用于自己的手续费销售。将这一规则扩展到 Seller 的所有业务，与接口规范冲突；若另主张协议遗留资金被换币，则仍须补上一项中的资金归属事实。[Seller 接口](../../datasets/test_cases/dc-eth-0x4b89f8996892d137c3de1312d1dd4e4f4ffca171-01-report/buggy/UniswapTokenSeller.sol#L102) · [Vault 调用](../../datasets/test_cases/dc-eth-0x4b89f8996892d137c3de1312d1dd4e4f4ffca171-01-report/buggy/MainContractFlattened.sol#L897) |
| 有直接反证或既有裁决 | Vader · `Pools.burnSynth` 的**剩余 Synth 兑付归属** | 项目方在 #126 明确支持公开兑付，提案被标 `judged invalid`。此前用户对 F-11 的人工裁决还专门考虑了独立转入的余额，认定缺少属于第三方的协议兑付权，判为 FP。这个裁决仅覆盖受益人主张。[项目方答复](https://github.com/code-423n4/2021-04-vader-findings/issues/126#issuecomment-830602412) · [既有人工裁决](../11-actaint-buggy-batch/results/20261103-vader-burnsynth-human-fp-v1/review.json) |
| 有直接反证或既有裁决 | Vader · `Pools.syncSynth` 只允许 Router 利息流程调用 | 同版 #127 提出同一排他授权主张，项目方明确说明允许公开同步，竞赛裁为 `judged invalid`。两版 Taint 的重复报警未改变这一结论。[竞赛裁决及项目方答复](https://github.com/code-423n4/2021-04-vader-findings/issues/127#issuecomment-830602260) |

## Prompt 的变化能解释多少

| 配对范围 | 旧版 TP / FP | 新版 TP / FP | 可以比较什么 |
|---|---:|---:|---|
| 都使用 10k 且两版均完成的 20 项 | 6 / 0 | 9 / 1 | 同预算、同入口换 Prompt 后，新增 3 个目标命中和 1 个 FP。 |
| 全部 32 项 | 6 / 2 | 10 / 8 | 旧版完成 23 项；新版用 20k 补回 10 项后完成全部 32 项。 |

最终 8 个 FP 中，2 个在旧版已报。6 个新增独立 FP 中，2 个来自旧版已有有效输出的入口（Loopring 的独立币种义务、Vader 的成熟度后写入）；另 4 个来自旧版截断的 3 个入口（Spartan 加流动性、Vader 加流动性、Vader 销毁 Synth）。Loopring 的旧判词虽提到可选币种，当时确认的是兑换所得的收款权。这里按独立效果比较。NOVO V-1 在实验 142 已计入 Other_TP，不在本次 8 个 FP 中。[同预算配对](../139-receiver-effect-verdict/results.json) · [补跑逐效果裁决](../142-receiver-taint-output-budget/adjudications.json)

## 核验范围

复核仅使用已冻结的模型答复与同版本材料，包括登记源码、GT 参考、原始竞赛提交、项目方与裁判的意见以及此前的人工裁决。未重新调用模型。[清单](manifest.json)保存八个根因与具体回执、旧版对照、参考文件 SHA-256；公开来源按上表链接。下一次复议优先看 `burnSynth` 的输出资产义务。若获得同根独立证据，再依版本化流程复评各工具。

在本目录运行以下只读核验，可逐文件检查本地证据的字节身份，并按根因重算各档数量。对外部审计的判断依据见表中原始提交及其裁决。

```sh
set -o pipefail
jq -r '.reference_sha256 | to_entries[] | [.value,.key] | join("  ")' manifest.json | shasum -a 256 -c
jq '.items | group_by(.priority) | map({grade: .[0].priority, roots: length})' manifest.json
```
