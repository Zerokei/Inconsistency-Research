# C1、C2 离线验收

从仓库根目录执行源码重建。使用已安装的本地 Solidity 编译器和 Z3。脚本核对源码、范围及历史编译上下文指纹，从源码提取候选，并用精确请求指纹导入本地历史回执。模型调用为零。

```sh
UV_CACHE_DIR=/private/tmp/pair-uv uv run --offline python Scanner/validation/identity-forward.py . --output /private/tmp/scanner-identity-forward.json
```

使用 `--detectors C1`、`--detectors C2` 或 `--input` 缩小范围。`--input 'TIME /'` 核验一个 C1 真实入口，`--input 'Pickle Finance'` 同时覆盖一个 C2 确认和两项同项目排除对照。

[逐输入、逐路径和逐请求结果](identity-forward-results.json)

## C2 外部合约身份

定稿终审是实验 94 的 v28。实验 97 把同一批入口用于通用提示词对照，随后保留 v28 作为默认版本。工作台引用的实验 97 报告是对照及后续评分出处。Scanner 根据源码重建实验 88 的关系、90 的地址组、86 的源码范围与实验 92 的修饰器上下文，再按 v28 构造请求。

实验 94 的 registry_version 204 中，44 个源码文件、40 个项目的 126 个入口全部重建。关系、分组、源码包、修饰器上下文及其纳入条件逐项一致，126 个请求与回执均精确匹配。Pickle 的 `ControllerV4.swapExactJarForJar` 第 1122 行重建出 21 条关系，任务 `80907581bfb71de9a142` 离线确认为 `confirmed`。同项目的 `ControllerV4.yearn` 第 1075 行和 `StrategyBase.withdraw` 第 140 行保留排除裁决。

## C1 受托调用

静态与可达性沿用实验 71 v4/v5 和增强 SMT，终审沿用实验 108。基线包含 11 个项目和 30 个入口，按历史 registry_version 204/205 复核源码证据，按 217 核对终审输入。源码相同的实现副本合入同一入口，所有通过 SMT 的路径按固定顺序构造观察锚点，保留每条路径的证明状态。用历史完整的 ALP、Pickle 编译上下文以及 Centrifuge 的已登记依赖完成本地编译。

82/82 个待判路径和 56/56 个条件可达路径的位置及身份与历史一致。30/30 个入口的源码包和观察锚点逐字节一致。普通终审的 28 个请求和回执全部精确匹配，含 8 个确认、11 个排除、9 个未决。

实验 108 的 Yield 任务 `d786e044647a8ae926a3` 还需要绑定的模拟配置及下游实现，Carrot 任务 `e16a5a78f294440c343f` 还需要带来源的历史执行观察。单纯源码即可重建两案的基础包。另用公开 CLI 提供 Yield 本地实例绑定后，第 5968 行的实现、附加证据和请求均与 108 相同，复用历史回执确认为 `confirmed`。29/30 份完整请求现可离线重放。Carrot 的基础包、执行观察指纹和存档请求已核对，独立工具只凭源码无法恢复当次链上观察。

从仓库根目录运行 `uv run --offline --project Scanner python Scanner/validation/fixture.py .` 可单独复现这份附加证据。Yield 的请求指纹为 `327d9e013004680d58ffc5ed6c8413ef82e3664f62bbec0d469befd3bd8337ca`。

TIME 的 `Forwarder.execute` 第 358 行从归档源码重建出任务 `2f1ced9afac27242af24`，普通 108 请求精确复用回执，结论为 `confirmed`。使用该次保存回执验证的行号为 350、352、355、358、363、367、368。

公开命令行通过本地缓存重放了 TIME 和 Pickle 的确认回执。Pickle 同文件的其他入口缺少已导入的回执，文件级报告状态为 `incomplete`，命中的入口保留确认裁决。
