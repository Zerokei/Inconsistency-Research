# 5 个恢复静态候选的 GT，终审命中 4 个

Scanner 0.3.6 对实验 295 恢复、尚待终审的 9 份候选运行了各 Detector 的正常流程。8 份报警确认了登记根因，按 GT 去重为 **4/5**。开发阶段曾列为目标的 4 项全部恢复，其中 3 项由原目标 Detector 检出。额外复测的 Vader H-19 在 C2 终审未决。[逐候选裁决、入口和回执路径](results.json) · [终审原文](outcomes.json)

| GT | 项目范围内的入口 | 同根因结果 | 终审实际指出的权限问题 |
| --- | --- | --- | --- |
| NOVO #29 | `NovoNFT.initialize`，第 1823 行 | B1、B2、B3 命中 | 首次调用者成为 owner 并配置 `novo`。B1 指出首次配置权，B2 把该写入连到 `getReward` 的调用者检查，B3 指出后续外部调用信任这个地址。三个报警计一个根因。[GT](../../datasets/test_cases/dc-bsc-0xa0787daad6062349f63b7c228cbfd5d8a3db08f1-01-report/description/assets/evaluation-reference.json) |
| ALP · Apollo Vault 首设 | `ApolloXBscVault.initialize`，第 27 行 | B1、B3 命中 | 底层代理尚未初始化时，首次调用者能取得 owner 并配置资产。B3 区分了实现本体的构造锁和代理自己的初始化状态。[GT](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/description/assets/evaluation-reference.json) |
| DODO · FeeRateModel 首任 owner | `FeeRateModel.initOwner`，第 44 行，继承自 `InitializableOwnable` | B2 命中 | B2 把公开入口对 `_OWNER_` 的首次写入连到 `onlyOwner` 的鉴权读取，识别出初始 owner 的任命权。原目标 B1 的候选仍只有 `DVM.init`。[GT](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/description/assets/evaluation-reference.json) |
| WalletLibrary #169 | `WalletLibrary.initWallet`（第 219 行）和 `initMultiowned`（第 107 行） | B1 两个入口命中，计一个 GT | 两份候选的生产声明都在库本体。`m_numOwners == 0` 时，外层入口经内层函数把调用者写为首位 owner 并设置多签门槛。回执确认了控制权的首次写入，历史部署窗口和依赖钱包失效的后果未被独立验证。[GT](../../datasets/test_cases/wallet-v1/description/assets/evaluation-reference.json) |
| Vader V1 H-19 | `Vault.harvest`，第 101 行 | C2 未决，GT 未命中 | C2 检查 `synth.TOKEN()` 对估值和全局权重的影响。H-19 关心会员对该 synth 的领奖资格。会员已有总权重时，合约仍按所选资产的 `lastTime` 计算奖励，即使该会员从未存入过这项资产、对应时间默认为零。回执未指出这两个条件。[GT](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) · [C2 回执](receipts/b746689fc257266b2e7090cce8a69e0ce4bbf02e81d31da505087415e234eef0/1436da710c2b752e4ce1df2fbbbce4c419272859243ce92b3b60d7575bb8e727.json) |

本轮四项命中均针对源码允许的未初始化状态。NOVO、Apollo、DODO 的历史快照确定了实例关系，首次配置前是否曾对外开放仍需单独证实。WalletLibrary 的生产目标为库声明，代理钱包代码只作依赖。Vader 使用原审的 20 份生产源码和已验证兼容的 Hardhat 2.8.3，原项目没有锁定该依赖版本。C2 的终审包包含奖励计算读取时间和会员权重的两处源码，未包含存款时设置该时间的函数体。[输入与静态候选](../295-project-input-recovery/REPORT.md) · [冻结候选](queue.json)

## 原 30 项漏报进展

原 30 项中的 LAND #91 已排除，重复登记的 #116 已并入七月 #117。现行清单保留其中 28 项。实验 294 恢复 17 项，本轮再恢复 4 项，累计 **21/28**。剩余 7 项中，GFA #31、Carrot #36、Anyswap #57、Spartan #124、Yield #173 和 Vader V1 的 LP 抵押已有终审记录，均未命中登记根因。PoolTogether #115 在八月完整审计范围仍未生成目标候选。Vader H-19 在原 30 项之外，在本轮 5 项中单列。21/28 衡量这批历史漏报的定向恢复情况。[实验 294 逐项结果](../294-target-candidate-review/ROOTS.md) · [#115 静态对照](../297-pooltogether-direct-instance/REPORT.md) · [现行论文全库成绩](../298-overgrant-evaluation-r409/REPORT.md)

## 请求与核验

本轮冻结 registry_version 410，GT 使用 `overgrant-r409` 的纳入清单。选样取实验 295 已恢复的登记入口，扣除实验 294 已审根因，沿用原静态报告中的生产范围、编译配置和证据包。GT 描述仅在本地核对。B3 的两份分流回执均为 `concern`，随后进入 Taint。另七份直达 Taint。两份分流和九份终审回执均为本轮新取得，终审使用 `gpt-6-luna`、high、20,000 输出上限。[实验清单](manifest.json) · [逐候选根因判据](adjudications.json)

在仓库根目录运行以下命令可从归档的 Scanner 0.3.6 离线重放两次分流和九次终审，核对请求与回执指纹，再用保存的语义裁决复算逐项计分和 21/28 的历史对照。

```sh
uv run --offline python experiments/299-recovered-candidate-review/verify.py
```
