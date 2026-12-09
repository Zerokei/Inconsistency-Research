# 实验 351 · 谁能指示这笔账内转账

Scanner 1.0.0.dev13 在 Backd 的原始配置上从 63 条报警降到 61 条。消掉的是 StakerVault.transferFrom 同一笔转账的两条报警。BancorNetwork 仍报 7 条，#55 同根因决定的完整指纹一致。[逐项结果](results.json)

| Backd 源码 | 此处的操作 | 谁能指示这次操作 | dev12 → dev13 |
| --- | --- | --- | --- |
| L168 · `balances[src] = srcTokens.uncheckedSub(amount)` | 扣来源账户 | `src` 本人，或通过 L154 额度检查的代理 | 报 → 消 |
| L169 · `balances[dst] = balances[dst] + amount` | 同一笔余额记给 `dst` | 有权代表 `src` 转账的 caller 可指定 `dst` | 报 → 消 |

成功路径上，L149–154 给本人分支设置无限额度，代理分支读取 `_allowances[src][msg.sender]`，两者都要通过额度检查。dev12 已在源码证据中配对 L168 和 L169，记录来源、去向和数量。新版把代表来源账户发出指令的依据连到两端。将匿名图分别限制为 caller 等于和不等于 src 后独立求解，两个分支都可行，两条决定在两个分支上均有授权覆盖。L165 外部调用后的余额版本仍记为未知；本轮判断的问题是 caller 是否有权指示这笔转账。L230 的独立扣减报警保留。[上一版的原始源码与两个决定](../350-snapshot-debit-writeback/REPORT.md#backd-的两个决定)

抽取只使用执行宿主自己的余额账本、同一路径的一扣一增和实际账户键。本人依据绑定到来源账户；代理依据还要求同宿主授权表中先前授予该 caller 的额度通过本次检查。分支中的额度依据只覆盖实际读取该授权的分支。数值相同的其他账户、另一种资产或外部代币给包装合约的额度无法据此授权 caller。该规则判断单次转账的指令权；有限额度多次使用后的余额核算属于独立问题。[默认抽取实现](../../Scanner/scanner/authorization/transfer_instruction.py)

## 验证

同一组两行余额写入配以七种不同守卫。本人、正确代理两个对照均消警。无守卫、错误来源、错误代理、无关数量、可绕过额度的分支五个对照均继续报警。#55 使用实验 350 冻结的真实入口和决定复核，重解仍为可行风险。两份真实配置的原有其他报警位置均保留，复用已有回执，线上模型请求为 0。本次范围是 registry_version 412 修订 2 中登记的两份原始编译配置。[输入与指纹](manifest.json) · [完整图与扫描结果](runs.json.gz) · [源码对照](../../Scanner/tests/test_snapshot_writeback.py)

在仓库根目录运行以下命令会在临时目录重新编译、求解和校验冻结结果。实验脚本加 `--rebuild` 会覆盖本次运行归档与计分文件。

```sh
uv run --offline python experiments/351-ledger-transfer-instruction/run.py
PYTHONPATH=Scanner uv run --offline pytest -q Scanner/tests/test_snapshot_writeback.py
```

在独立副本恢复 dev12 时，使用 [original](original/) 下的 extract.py、pipeline.py 覆盖 Scanner/scanner/authorization 同名文件，移出 transfer_instruction.py，包版本恢复为 1.0.0.dev12。输入、模型、提示词和匿名图求解规则的指纹均可按清单复核。
