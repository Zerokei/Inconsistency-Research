# 实验 71 v3 · 保留同一入口的不同调用路径

**023 Chainge 登记的 ERC-20 分支已恢复。** 在 registry 203 同一批 94 个项目上，35 个候选入口的标识与 v2 逐项相同。原有 78 条证据均保留，新增 2 条，分别来自 Chainge 的 `swap` 和 `vaultInAndCall`。5 个直接 GT 现在均对上登记的入口、末端调用、选择器来源和业务分支。[逐项目比较](comparison.json) · [逐案匹配](evaluation.json)

## 023 在哪里丢失

在 v2 的遍历和结果汇总之间观察同一次 `swap` 分析，两条前缀均通过了已访问状态检查，也各自产生了一条到第 223 行的完整证据。最后的去重键只包含入口、末端调用和选择器来源。两条证据在这些字段上相同，`setdefault` 保留了先到的一条。[v2 的状态检查](../v2/flows.py#L261) · [v2 的结果去重](../v2/flows.py#L335)

| 同一入口的两条来路 | 按执行顺序的源码调用行 | v2 输出 | v3 主配置输出 |
|---|---|---|---|
| 原生资产分支 | 709 → 223 | 有 | 有 |
| GT 登记的 ERC-20 分支 | 723 → 196 → 223 | 缺失 | 有 |

第 709 行直接进入带金额的库函数。第 723 行先进入另一层包装，第 196 行以零值转入同一库函数。两条路径的末端都是第 223 行，选择器都能追溯到入口参数 `callData`。第 723 行的调用点和中间一帧是区分它们的证据。[两个入口分支](../../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/buggy/MainContractFlattened.sol#L707) · [中间包装](../../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/buggy/MainContractFlattened.sol#L196) · [末端调用](../../../datasets/test_cases/dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/buggy/MainContractFlattened.sol#L223)

## 保留多少证据

候选继续按项目、声明及入口实现去重。每个候选下分别保存已计算出的有序调用点、选择器和目标来源。调用帧带有登记源码内的字符偏移，同一行的两个调用也可以区分。主配置沿用 v2 的遍历规则。辅助函数、参数来源和调用数据摘要完全相同时，分析状态只记录首次到达的前缀。另跑一组对照，在同一深度上限内保留到达该状态的所有前驱，并从入选末端回溯不重复状态的路径。[静态实现](flows.py)

| 同一批 94 个项目 | v2 | v3 主配置，保留已算出的不同路径 | 对照，额外保留所有前驱 |
|---|---:|---:|---:|
| 去重候选入口 | 35 | 35 | 35 |
| 静态证据记录 | 78 | 80 | 128 |
| 单入口最多证据记录 | 10 | 10 | 26 |
| 对上登记调用及选择器来源的直接 GT | 5/5 | 5/5 | 5/5 |
| 同时对上登记业务分支 | 4/5 | 5/5 | 5/5 |

主配置新增的两条证据均挂在既有入口下。对照相较主配置多出 48 条，全部来自 Revert Lend 的 3 个既有入口，每个从 10 条增至 26 条。在这五个已知 GT 上，主配置已达到同样的登记分支覆盖，因此采用 80 条作为本次交付。证据记录按入口及具体登记源码单元计数。比较旧证据时保留调用位置、调用顺序、参数来源等全部既有字段，仅从新帧中投影掉 v2 未记录的字符偏移。[候选明细](results.json) · [差异与帧核验](comparison.json)

这里测量的是静态筛选和调用证据的保留。相同分析状态的其他来路仍可能被主配置合并。两个 `if` 分支若汇入同一个源码调用点，也不能仅由调用帧判定经过了哪个分支。复合项 056 仍只恢复转换器末端。七项既定对照中仍有两项带出登记的动态转发调用。[证据边界与对照](evaluation.json)

## 复现

使用实验 71 原有的源码哈希、范围、候选标识、选择器规则和事后评估。两组均先独立完成静态枚举，再读取 v2 的冻结证据和 GT。核验还把每个输出调用帧的字符偏移、行号及相邻帧的目标函数名对回登记源码。没有模型调用。[冻结清单](manifest.json) · [运行入口](run.py) · [回归用例](test_branch_paths.py)

在仓库根目录依次执行。前两步写临时中间文件，第三步只读复核两组 v3 结果与完整路径哈希。

```sh
uv run --offline python experiments/71-forwarding-census/census.py --check --staging /tmp/exp71-v1-paths.json
uv run --offline python experiments/71-forwarding-census/v2/run.py --check --baseline-staging /tmp/exp71-v1-paths.json --staging /tmp/exp71-v2-paths.json
uv run --offline python experiments/71-forwarding-census/v3/run.py --check --v2-staging /tmp/exp71-v2-paths.json
uv run --offline pytest -q experiments/71-forwarding-census/test_flows.py experiments/71-forwarding-census/v2/test_local_types.py experiments/71-forwarding-census/v3/test_branch_paths.py
```
