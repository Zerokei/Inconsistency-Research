# 实验 71 v2 · 局部变量类型恢复复测

**94 个在研项目中，唯一新增的候选入口是 Maia 的 `VirtualAccount.payableCall`。** 旧版的 34 个入口全部保留，逐个比对后，它们的源码位置、调用路径和参数来源也一致。Maia 从 1 个候选增至 2 个，其余 93 个项目的候选集合相同。[入口增减](comparison.json) · [94 个项目的明细](results.json)

| 指标 | v1 | v2 |
|---|---:|---:|
| 去重候选入口 | 34 | 35 |
| 平均每项目候选数，含零 | 0.362 | 0.372 |
| 至少有一个候选的项目 | 13 | 13 |
| 单项目最大候选数 | 6 | 6 |
| 直接 GT 的登记入口、调用行及选择器来源均匹配 | 4/5 | 5/5 |
| 同时保留 GT 登记业务分支 | 3/5 | 4/5 |

## Maia 的证据

1. 第 1815 行独立声明 `PayableCall calldata _call;`。结构体声明给出了 `target` 的类型 `address` 和 `callData` 的类型 `bytes`。[局部声明](../../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1815) · [结构体声明](../../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L868)
2. 第 1817 行把入口数组的当前元素 `calls[i]` 赋给 `_call`。因此 `_call.target` 与 `_call.callData` 分别追溯到同一元素的两个字段。[赋值](../../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1817)
3. 第 1827 行对 `_call.target` 做普通调用，调用数据来自 `_call.callData`。v2 枚举出的路径对上冻结评估中的文件哈希、入口、调用行以及第 0 个参数的 `[*].callData`。同一入口实现在两个登记源码单元出现，按原口径计一次。[实际调用](../../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1827) · [逐案评估](evaluation.json)

## 修复范围

v1 从赋值号左边推测局部类型，遇到 `T x;` 随后 `x = expr;` 时会丢失 `T`。v2 从显式声明记录类型，在调用位置按变量的可见范围解析接收端。声明同时赋值和稍后赋值共用同一套逻辑。入口输入能否影响选择器继续由原有数据流规则判断。筛选阶段只读取登记源码及范围信息。定向测试覆盖改名后的结构体、两种声明写法、同名变量的作用域、接口同名方法、固定选择器与库扩展调用。[类型恢复实现](flows.py) · [回归用例](test_local_types.py)

023 Chainge 仍能对上登记入口、普通调用和选择器来源，原来的路径归并只保留了另一条业务分支。复合项 056 仍只保留转换器末端。七项指定对照中，入选的仍是两个受约束的动态转发入口。这里计量的是静态候选与证据覆盖，对实际漏洞的精确率没有作出测量。[冻结评估口径](../PROTOCOL.md) · [v1 报告](../REPORT.md) · [v2 评估](evaluation.json)

## 复现

使用 registry 203 的冻结清单。94 个项目共登记 153 个按项目和源码哈希去重的单元，实际参与入口枚举的有 149 个单元、160 条登记路径。两个版本使用相同的输入、普通调用筛选条件、入口去重键及事后评估。全程在本地运行，模型调用为零。[运行清单及哈希](manifest.json)

从仓库根目录运行以下命令。第一条核验 v1 冻结输入，第二条在临时目录重建 v1 的完整证据，第三条重新枚举 v2 并逐字节核对统计、评估、差异和完整证据哈希。

```sh
uv run --offline python experiments/71-forwarding-census/verify.py
uv run --offline python experiments/71-forwarding-census/census.py --check --staging /tmp/exp71-v1-paths.json
uv run --offline python experiments/71-forwarding-census/v2/run.py --check --baseline-staging /tmp/exp71-v1-paths.json
uv run --offline pytest -q experiments/71-forwarding-census/test_flows.py experiments/71-forwarding-census/v2/test_local_types.py
```
