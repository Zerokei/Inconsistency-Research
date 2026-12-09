# 实验 71 v4 · 按接口签名连接跨合约调用

在原有公开入口范围内，94 个项目的候选从 **35 增至 37**。两个新增入口都在 Decent UTB。其一是 081 的 `receiveFromBridge`，其二是带收费与签名修饰器的 `swapAndExecute`。现在能够从原入口追到同版本执行器的普通调用，并在图上保留执行器的配置条件。[逐项目结果](results.json) · [逐路径核对](evaluation.json)

## 候选增量来自哪里

| 登记源码与算法 | 可独立计数的入口范围 | 候选入口 | 含零项目均值 | 结构路径 |
|---|---|---:|---:|---:|
| registry 203，v3 单文件 | 原范围 | 35 | 0.372 | 80 |
| registry 203，v4 接口匹配 | 原范围 | 35 | 0.372 | 80 |
| registry 204，v3 单文件 | 含新增执行器 | 37 | 0.394 | 86 |
| **registry 204，v4 接口匹配** | **原范围，执行器仅提供调用上下文** | **37** | **0.394** | **92** |
| registry 204，v4 接口匹配 | 含新增执行器 | 39 | 0.415 | 98 |

只补源码并沿用 v3，新增的是执行器自身的两个 `execute` 重载。从 UTB 的两个业务入口看到末端调用，需要同时具备执行器源码与接口匹配。另 93 个项目的候选及路径计数与基线相同。原 35 个入口、80 条完整记录逐条保留，原五个直接 GT 均能对上登记业务分支。081 为本次单列的已知案例。[原评估口径](../PROTOCOL.md) · [基线及 081 核对](evaluation.json)

匹配规则在 34 个项目的 201 个接口调用位置找到兼容方法体，其中 6 个项目的 31 个位置至少有一个实现在另一个登记文件。大部分匹配没有同时满足本 Detector 对入口参数和末端普通调用选择器的要求。计数单位为调用位置，多个兼容实现只计一次。这次 94 项目的结果衡量候选工作量，新增 GT 证据来自一个项目。[各项目接口匹配数](results.json)

## 081 的完整路径

两个入口参数贯穿了同一条有序调用链。`target` 成为末端调用的接收地址，`payload` 提供调用数据及其前四字节。跨合约帧保存了 `executor`、六参数 ABI 签名、实参顺序、接口和实现的位置，以及 `conditional_abi_match`。六参数重载在执行器第 28 行转调七参数重载，末参数固定为零。[UTB 入口](../../../datasets/test_cases/decent-utb-m3/buggy/UTB.sol#L534) · [执行器重载](../../../datasets/test_cases/decent-utb-m3/buggy/src/UTBExecutor.sol#L19)

| 分支 | UTB 内部调用 | UTB 调用接口 | 执行器调用重载 | 执行器末端 | 源码条件 |
|---|---:|---:|---:|---:|---|
| 原生币 | 541 | 366 | 28 | 52 | 两端都要求 `tokenOut == address(0)` |
| ERC‑20 | 541 | 376 | 28 | 70 | 两端都要求非零代币地址，且 `extraNative == 0` |

从 `receiveFromBridge` 枚举出 6 条结构路径。上表两条的分支条件相容。另 4 条中有 2 条混淆了原生币和 ERC‑20 分支，另 2 条终止在要求 `extraNative > 0` 的第 65 行。判定来自枚举后的源码复核，Detector 保留了全部 6 条结构记录。[六条逐项裁决](evaluation.json) · [两处接口调用](../../../datasets/test_cases/decent-utb-m3/buggy/UTB.sol#L364) · [执行器分支](../../../datasets/test_cases/decent-utb-m3/buggy/src/UTBExecutor.sol#L50)

UTB 的 owner 通过 `setExecutor` 配置地址。要在部署中走通上表路径，该地址须指向这个实现，执行器的 `onlyOwner` 还须允许 UTB 调用。冻结材料未绑定部署地址、链上状态或实际执行。另一个新增入口 `swapAndExecute` 使用相同的转发结构，其 `retrieveAndCollectFees` 修饰器是后续授权判断应读取的区别。[地址配置](../../../datasets/test_cases/decent-utb-m3/buggy/UTB.sol#L251) · [正常业务入口](../../../datasets/test_cases/decent-utb-m3/buggy/UTB.sol#L331)

## 输入与复现

新增源码取自 081 原登记的审计提交 `011f62059f3a0b1f3577c8ccd1140f0cf3e7bb29`，Git blob 为 `38c3f8a1a7afa4b439aab9337b35e6e22644c95e`。工作台将 registry 更新至 204，并将原参考中错指收费修饰器的 `_swapAndExecute` 坐标校正至 UTB 第 357–385 行。原 finding 身份为 `decent-utb-m3 / M-03`。94 个项目原有 149 个合格的项目源码单元、160 条登记路径，本轮增加 1 个单元和 1 条路径。[补源事务](../../../misc/dataset-workbench/source-supplement-runs/20261119-decent-utb-executor/applied.json) · [冻结清单](manifest.json)

静态匹配比较可解析的接口重载、规范化 ABI 入参和返回类型。没有实现、类型未解析或重载仍有歧义的调用保持未解析。一个签名匹配多个实现时保留各分支。实例来自可配置地址时给出绑定条件。扫描沿用 v3 的 16 跳上限，采用词法类型和参数来源分析。代理、动态装载、未登记源码和完整分支可行性仍在这次测量之外。模型调用为零。[复测协议](PROTOCOL.md) · [逐帧证据包](paths.json.gz)

从仓库根目录执行以下只读复核。第一条重跑 94 个项目并逐字节比较枚举结果，第二条核对冻结源码、原 80 条证据的指纹及 081 的逐帧裁决。

```sh
uv run --offline python experiments/71-forwarding-census/v4/run.py --check
uv run --offline python experiments/71-forwarding-census/v4/evaluate.py --check
uv run --offline pytest -q experiments/71-forwarding-census/v4/test_interfaces.py
```
