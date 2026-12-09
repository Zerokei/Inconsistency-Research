# 实验 353 · 在成功路径上判断转账指令权

在实验 352 固定的 **15 条已裁转账误报**中，Scanner dev13 消掉 1 条，dev14 消掉 **5 条**，还有 10 条仍报。新增消掉的是 Rubicon 和 Spartan 各 2 条已裁报警。计入同配置其他报警，13 份配置从 **587 降到 581**，少 6 条，新增 0 条。同一面板原本命中的 12 个已登记 GT 均保留，包括 BancorNetwork #55。这里的分母是已审的账户额度转账样本，无法据此估算全库 precision。[同口径逐条对照](results.json) · [dev13 的适用范围](../352-transfer-rule-scope/REPORT.md)

| 配置 | dev13 | dev14 | 移除的决定 |
| --- | ---: | ---: | --- |
| Spartan | 107 | 103 | Pool 的扣减、去向，以及 Synth 的扣减、去向；这 4 条中有 2 条被抽入 15 条面板 |
| Rubicon | 46 | 44 | BathToken 的扣减和收方增记，均在面板内 |
| Backd | 61 | 61 | 上一版已覆盖 StakerVault 的同一笔转账 |
| 其余 10 份配置（含 #55） | 373 | 373 | 各配置的报警位置与决定类型均保留 |

## 修正的约束

Spartan 先调用内部转账，随后检查有限额度，检查失败会回滚之前的余额更新。Rubicon 在转账前检查并消费有限额度。两者的成功执行都要求具有足够的来源账户授权，无限额度是另一条授权路径。静态层现在沿扣账和成功退出所要求的控制流提取授权，并保留每一分支的条件。对较早 Solidity 的显式无符号整数转换，使用编译器已算出的整型常量及目标字宽恢复数值。这样可以识别 Rubicon 的无限额度分支。[Spartan 的源码顺序](../348-stratified-authorization-review/EVIDENCE.md#spartan) · [实现](../../Scanner/scanner/authorization/transfer_instruction.py)

扣减和增记可以分别在本地辅助函数中。判断是否只有一对余额写入时，只从当前路径排除已证明处于同一条件求值相反分支的写入，并保留可能同次执行的额外入账。一条可选检查、检查错误的 spender、不同数量和提前正常返回都有继续报警的对照；两条互斥转账路径及连续内部调用另用独立源码测试。真实面板的 6 条降幅来自上述两个项目，源码对照另计。[源码回归](../../Scanner/tests/test_snapshot_writeback.py)

## 剩余范围

10 条仍报的目标包括多账本或按手续费拆分的转账，也包括已经识别出转账两端但授权覆盖仍不完整的决定。以 LeetSwap 为例，来源本人及无限额度都可以跳过有限额度扣减；只把有限扣减分支连到图上仍会报警。SafeMoon 的一项账户余额经过多套内部记录计算。两者需要的证据不同。Backd 余下报警的最大集中点是奖励检查点，详见[按原句和入口计数的 61 条报警](../352-transfer-rule-scope/backd.json)。

## 回归口径

使用 registry_version 412 修订 2 的既有编译配置。对照实验 352 的 12 份配置并加入 BancorNetwork；按同一宿主、入口、源字节位置、操作数和决定类型对齐。3 份配置原有的部分编译组诊断与前版相同，15 条目标在两版均有对应的图决定。模型请求完全使用本地回执。对 GT 沿用已核过的根因见证，保留同一入口和实际报警操作，授权图有变化时重新求解。默认风险规则与提示词均沿用上一版。[输入与实现指纹](manifest.json)

从仓库根运行以下命令可重新编译、求解并比对冻结结果。实验命令加 `--rebuild` 会覆盖本次新版结果和运行归档。

```sh
uv run --offline python experiments/353-committed-transfer-authority/run.py
PYTHONPATH=Scanner uv run --offline pytest -q Scanner/tests
```

[前版运行归档](before.json.gz)由 dev13 对同一面板的实际输出构成，[新版运行归档](runs.json.gz)由 dev14 的 CLI 生成。在独立副本恢复 dev13 时，用 [original](original/) 下的同名文件覆盖 Scanner/scanner/authorization 中的三个文件，将包版本恢复为 1.0.0.dev13。
