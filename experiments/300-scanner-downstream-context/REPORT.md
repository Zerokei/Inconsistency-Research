# A1、C1 在送审前能拿到哪些下游代码

Scanner 0.3.7 在 Vader、Yield 的原审范围各运行两次，每个项目只改变是否提供实例场景。提供场景后，两个入口都取得了实验 294 终审时缺少的下游实现。预算为零次模型请求，结果衡量证据交付和下一审查阶段。数据登记版本为 410。[实验清单](manifest.json) · [逐调用点结果、源码摘录和请求指纹](results.json)

| 项目与入口 | 生产文件 | 家族静态候选数（仅源码 / 加场景） | 实验 294 终审源码行数 | 0.3.7 仅源码 | 0.3.7 加场景 |
|---|---:|---:|---:|---|---|
| Vader · A1 · `Router.borrowForMember` | 20 | 8 / 8 | 404 | 404 行，待补实例绑定 | 511 行，可交 Decider 分流 |
| Yield #173 · C1 · `PoolRouter.batch` | 34 | 2 / 2 | 47 | 54 行，能定位地址查询，缺少返回实例 | 608 行，可对登记资产对交 Taint 终审 |

**Vader。** 原审范围内，Router 第 390 行把成员地址传给 `lockUnits`。普通借贷测试的初始化代码给出了 `Router.POOLS → Pools`。Scanner 取到 Pools 第 179 行的具体方法和第 180 行对成员 LP 份额的扣减，A1 的 Decider 与 Taint 均收到该实现。这个入口还通过 `VADER.UTILS()` 查询估值合约，接口将估值方法声明为可写。测试第 52、55 行能够确认 Vader 和 Utils 的指向，组包据此带入 Utils 第 152 行的具体只读实现。上述实例关系限于测试完成初始化后的场景。[正常测试的初始化原文与指纹](../../datasets/test_cases/vader-h14/description/assets/audit-fixtures/lending-test-setup-r1.json) · [原审范围实例配置](../../datasets/test_cases/vader-h14/description/assets/audit-fixtures/lending-project-r1.json)

**Yield。** `PoolRouter.batch` 经缓存的结构体把目标传给第 121 行的低级调用。Scanner 追到 `findPool` 中的 `factory.getPool(base, fyToken)`，将该调用和登记元组对应的 Pool 关联起来。文档包含 Pool 继承的 `ERC20.transferFrom`（第 97 行）和内部额度检查对 `_allowance[src][msg.sender]` 的读取（第 150 行）。该约束只描述这一个本地资产对。具体指令由入口数据决定，静态组包保留方法的可选性。[项目场景](../../datasets/test_cases/yield-m7/description/assets/audit-fixtures/pool-project-r1.json) · [条件来源](../../datasets/test_cases/yield-m7/description/assets/audit-fixtures/pool-address-r1.json)

**缺实现对照。** Carrot #36 沿用实验 288 的归档组件和实例图。C1 在 `transReward` 第 1172 行确认 `pool` 的接收方，实例缺少历史实现，报告为 `missing_target_code`，审查停在 `incomplete_task_context`。在两个原审项目的无绑定对照中，Scanner 给出的原因均为 `missing_instance_binding`。[归档实例图](../../datasets/test_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/assets/instance-bindings.json)

在仓库根目录运行以下命令会核对输入指纹、读回实例配置、以相同范围重建五次静态扫描，检查模型关口并比对结果。GT 仅用于扫描完成后定位和检查证据。[实验 294 的原有裁决](../294-target-candidate-review/ROOTS.md)

```sh
uv run --offline python experiments/300-scanner-downstream-context/verify.py
```
