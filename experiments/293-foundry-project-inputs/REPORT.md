# PoolTogether 七月原审依赖修复与 #168 复测

Scanner 0.3.5 的 E3 在原审生产范围里恢复了 **#168 的一个静态候选**，位于 `vault/src/Vault.sol` 第 394 行的 `Vault.mintYieldFee(uint256,address)`。原审 14 个生产文件的范围和字节逐一相同，solc 版本相同。变化发生在检测前的项目输入准备。registry_version 为 405，本次只运行 E3 静态阶段。[复测结果](results.json) · [输入和工具指纹](manifest.json)

## 为什么会漏

比赛提交 `63a22c6` 把 Claimer、PrizePool、TwabController、Vault 登记为四个 Git 子模块。各自的 `foundry.toml`、`remappings.txt` 和嵌套 gitlink 共同决定一个导入指向哪一份文件。实验 284 的构建取到了全部生产目标，却从比赛顶层导出了一份空映射。原审代码有 41 处导入未找到，共 19 个不同的导入名。Vault 在范围内，E3 当时无法取得其完整类型信息。[原范围和缺失导入](../284-scanner-audit-scope/formal-c4/evidence/pooltogether-july/provenance.json)

新的输入准备器在四个构建的固定提交中分别用 Forge 生成实际导入映射，从每个原审文件递归读取被导入的 Solidity。每个文件都核对 Git 仓库、提交、仓库内路径和 blob。只有同一版本的文件在各自构建内绑定了相同的依赖，才合为一份。这样，Claimer 和 Vault 对 PrizePool 的导入都落在原审范围的 `prize-pool/src/PrizePool.sol`。随后用 solc 检查每个子项目的类型树和导入声明指向的源码单元，再对合并项目完整核验一次。[通用准备入口](../../misc/dataset-workbench/foundry_project.py) · [编译器导入核验](../../misc/dataset-workbench/foundry_imports.cjs)

合并结果有 **14 份生产文件、56 份编译依赖、177 条导入关系**。生产文件仍使用实验 284 冻结的清单。PrizePool 的源码显式导入 Forge Std 的 `console2.sol`，它是唯一进入该包的 Forge Std 文件，角色为编译依赖。测试和 mock 均未进入包。此次使用 Forge 1.4.4 重建导入设置，三个原始子项目明确指定 solc 0.8.17，Claimer 自身没有固定 solc，也在该版本上通过编译。[项目包及逐文件出处](../../datasets/scanner_inputs/r405/projects/pooltogether-july/provenance.json)

## 同一 Scanner 上的四组对照

| 原审目录中提供的输入 | 未解析导入 | 取得类型信息的生产文件 | E3 全部静态候选 | 对应 #168 的入口 |
|---|---:|---:|---:|---:|
| 旧归档 | 41 | 2/14 | 0 | 0 |
| 只补依赖源码，沿用旧映射 | 41 | 2/14 | 0 | 0 |
| 只给修复后的映射，沿用旧源码 | 34 | 2/14 | 0 | 0 |
| 依赖源码和映射一并补齐 | 0 | 14/14 | 16 | 1 |

只补文件时，旧映射仍无法把导入解析到新增文件所在目录。只补映射时，已经在原审范围的部分同项目导入可以解析，余下 34 处所需的源码仍缺。补齐两者后，另外 56 份依赖也全部取得类型信息。16 个候选的运行时合约都是 Vault，其中 5 个继承入口的声明位置位于依赖文件。本次没有调用 Decider 或 Taint，正式 TP、FP 和 Recall 继续使用相应的冻结评测。[四组输入及逐阶段计数](results.json)

按实验 292 的相同口径，之前 30 个开发阶段命中、正式复扫未确认的 GT 中，曾在项目级对照生成相应静态入口的数量从 22 增至 **23**。此前三项兼容依赖对照仍沿用实验 292 的版本说明。[上轮基数与定义](../292-preaudit-miss-triage/REPORT.md)

## 使用与复核

新的项目评测按 registry 405 的[当前项目索引](../../datasets/scanner_inputs/r405/projects/index.json)选择 `formal-c4-pooltogether-july`。在仓库根目录执行以下命令即可导出冻结输入并单独扫描 E3。导出目录和扫描输出均使用新目录。

```sh
uv run --offline python misc/dataset-workbench/foundry_project.py export formal-c4-pooltogether-july --output /tmp/pooltogether-july-audit
(cd Scanner && uv run --offline python -m scanner scan /tmp/pooltogether-july-audit/project \
  --audit-scope /tmp/pooltogether-july-audit/scope.txt --config /tmp/pooltogether-july-audit/build.json \
  --solc-js ../experiments/17-generic-expansion-validation/environment/solcjs/node_modules/solc-0-8-17 \
  --detectors E3 --static-only --output /tmp/pooltogether-july-e3)
```

`uv run --offline python experiments/293-foundry-project-inputs/retest.py` 从本地归档复算四组对照，核对 registry、编译器、70 个源码单元的实际导入、审计范围和结果指纹，不需要 Forge、网络或模型。

交付时在第二个干净检出目录重建了项目包，四份产物逐字节一致。仓库回归共 386 项测试、35 个子测试，全部通过，其中三项覆盖跨组件共用依赖的定位、导入记录不符时的导出与重试、以及测试合约的范围边界。

若要从上游 Git 对象重新构造同一包，清单的 `audit_pin` 和 `library_pins` 给出全部提交。研究环境可用实验 282 的 `c4/fetch.py` 将这些提交取到实验 284 的本地 Git 缓存，再用本实验的 `checkout.py <新检出目录>` 检出固定快照。运行以下准备命令。普通已按 gitlink 检出的仓库也可作为输入；Git 检出与有效配置只用于重建。[来源提交与 Forge 发行指纹](manifest.json)

```sh
uv run --offline python misc/dataset-workbench/foundry_project.py prepare /path/to/verified-checkout \
  --audit experiments/284-scanner-audit-scope/formal-c4/evidence/pooltogether-july \
  --forge /path/to/forge --solc-js experiments/17-generic-expansion-validation/environment/solcjs/node_modules/solc-0-8-17 \
  --output /tmp/pooltogether-july-package
```
