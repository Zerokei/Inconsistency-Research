# 实验 166 · 单独补入同版本调用方能否恢复静态候选

复用 160 在开发与七项目对照之外冻结的两个历史阳性分支，registry_version 236。RabbitHole 注册包只有两个接收合约。逐字核对它们与审计提交的合约体后，仅加入同提交的生产文件 `contracts/QuestFactory.sol`。TrustPad 沿用注册输入。静态构建和默认分流代码均取自 149；GT 仅在输出之后定位相应分支。原始输入、生产文件和核对哈希见清单。[预登记与来源](manifest.json) · [160 的选样](../160-receiver-project-positive-controls/README.md)

| 输入 | 原始候选 | 目标候选 | 离线队列中的目标 |
|---|---:|---:|---:|
| TrustPad 注册输入 | 0 | 0 | 0 |
| RabbitHole 注册输入 | 0 | 0 | 0 |
| RabbitHole 补一个生产文件 | 1 | 1 | 1 |

补源后离线构建找到了已登记的 Receipt 入口，当时没有对应的 Decider 回执。按默认缺省行为，入口进入离线队列。随后实际调用 Decider 的结果另见实验 167。两个已知结果的项目用于检验漏失位置，不构成新盲测。[静态重建](results.json) · [在线裁决](../167-receiver-project-source-verdict/README.md)

```sh
UV_CACHE_DIR=/private/tmp/uv-cache node experiments/166-receiver-project-source-context/replay.cjs verify
```
