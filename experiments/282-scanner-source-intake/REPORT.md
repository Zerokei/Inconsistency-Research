# 实验 282 · Scanner 历史源码补充与范围验收

registry_version 405，Scanner 0.3.1。补充源码统一保存在[数据集输入库](../../datasets/scanner_inputs/README.md)，保持正式案例与待人工复核案例分开。实验 281 定位了只提供单案目录时的缺口，本轮实际抓取历史版本、恢复依赖，并逐包核查 Scanner 读到的生产声明。[原始盘点](../281-scanner-source-readiness/REPORT.md) · [逐案清单](CASES.md)

| 范围 | 已完成 | 尚有缺口 |
|---|---|---|
| 正式库，本轮涉及 27 案 | 23 个编译缺口案例均已打包；另补入 BabySwap 计奖端和 P404Token 底层 NFT，共 25 案。28 个包中 27 个有可扫描目标，1 个仅作编译上下文。 | Carrot Pool 和 LAND NFT Minter 仍缺历史原始 Solidity。保留原案的重建和证据标记。 |
| 待复核区，23 个链上事件 | 23 案全部完成编译验收。40 份登记文件逐字节对应历史输入。28 个包中 25 个有生产目标，3 个仅作上下文。 | 历史版本和部署证据按实例保留。Secured Finance 的源码绑定到官方 1.5.0 发行版，逐市场的事发配置仍待证。 |
| 待复核区，124 个 Code4rena 案例 | 45/45 组仓库与固定提交已取回，283 份登记源码逐项核对（含 3 份已登记的 BakerFi 裁剪）。115 案的全部导入闭合，其中 113 案通过编译和范围验收。另有 3 案发布了可独立使用的局部包。 | 9 案缺少可核实的历史依赖版本，另有 2 案的编译器文件待恢复。 |

可用于审计的输入有 **172 个包**，另有 4 个已编译的纯上下文包、9 个导入不全的包及 2 个待编译的包。多链部署和编译器不兼容的模块分别打包。9 个导入不全的包里，有 3 案另有局部包通过验收。各数字按包或案例各自统计。新版本没有调用 Detector 模型、调整 GT、变更人工复核身份或重算评测成绩。[逐包回执](../../datasets/scanner_inputs/r405/index.json)

## 自动拉取和补充

1. **正式库**复用实验 281 查证的审计提交、锁定依赖、历史 Standard JSON 和实例证据。同案尽量共同编译。TIME、ALP 及 PoolTogether Prize Pool 各有不相容的版本或配置，保留分别编译的包和关联记录。BabySwap 增加与历史部署核对的 SwapMining 和 BabyLibrary。P404Token 的构造参数绑定到底层 P404NFT，已取得两侧的 Sourcify 原始验证回执并核对实现。新增下游源码只作依赖。[正式库记录](formal-result.json) · [P404 原始验证记录](formal/)
2. **链上事件**按链、地址、部署和原编译元数据取回源文件。每个源码单元核对 Keccak-256，完整解析原导入与 remappings。SIR 新取得 35 个单元，UniLend 新取得 7 个，两案的登记源码均与编译输入逐字节匹配。UniLend 的虚拟单元名移除了开头的斜杠，原始路径一并记录。28 组输入有 739 个编译单元引用。[事件证据](events-result.json) · [两案原始响应](events/)
3. **Code4rena**按审计提交取得 Git 树，递归读取固定 gitlink 与 npm 包锁，使用同一版本的构建配置。具名导入、包完整性、登记源字节或裁剪前后的指纹都可追溯。构建过程只读取项目文件并运行独立编译器。[逐案导入及包路径](c4-result.json) · [45 组 Git 获取回执](c4/repo-fetch.json)

## 未完成的输入

| 项目 | 案例 | 已做的核对 |
|---|---:|---|
| Blackhole | 6 | 审计提交和已查父提交都缺少可用包锁。按项目留存的 Fuji 部署清单查找了 7 个候选地址，未取得可用的已验证源码。M-17 与 M-20 各有一个登记组件的导入闭合，已独立编译通过。 |
| Karak | 2 | 仓库内编译元数据对应另一版 Vault。其源哈希不匹配，且该次构建引用的两个项目文件在审计树中缺失。M-03 的 VaultLib 可单独使用。 |
| IQ AI | 1 | 找到了历史 Fraxtal 的 70 单元编译输入，但主文件与登记的审计源码不符。 |
| Ekubo | 2 | 两案全部导入闭合。原仓库 CI 指定 0.8.31-pre.1 和 Osaka，本机已有的 0.8.30 无法解析所用 Yul 内置函数。已锁定预发行编译器的官方 SHA-256；下载时官方站点和镜像发生 TLS 连接错误，取得完整文件后可直接重试。 |
| Carrot、LAND NFT | 各 1 | 已查历史部署地址及公开验证来源，保存未匹配或访问失败的查询记录。当前可取得的重建未加入生产目标。 |

上述 9 个 C4 依赖缺口对应的包、证据冲突及来源记录见[版本调查](c4/version-evidence.json)。Ekubo 指定特性的编译器背景见 [Solidity 发布说明](https://www.soliditylang.org/blog/2025/12/03/solidity-0.8.31-release-announcement/)。[Carrot 与 LAND 查询记录](formal/unrecovered-contexts.json)

Brix 原配置中的 solc 0.8.20 与 Cancun 不兼容。本轮使用同版本编译器和 Shanghai 取得类型树，保留原配置并在包中标明兼容性调整。此项验收限于源码静态分析。Ramses 的主项目有多个配置，本轮按仓库 README 指向的 Hardhat 配置使用 0.8.26/Cancun。[构建配置及来源](c4/resolution.json)

## 如何限制审计 scope

- **新增文件默认只作依赖。** 生产目标必须来自同案冻结登记，文件 SHA-256 相同，并显式列出可审计合约或库声明。代理、库与接口可以参与编译和取证。Scanner 读回的文件角色及编译后全部实际生产声明均与白名单逐项比对。
- **检查展平文件内部。** 继承原登记的仅依赖段，校验整份文件、原始段路径、段字节哈希、行号和声明。未分类测试段触发人工范围复核。Pickle 和 TIME 的公开复现保持排除。BakerFi 登记的裁剪继续使用已验证的裁剪字节。[既有范围约定](../../datasets/AGENTS.md)
- **按原审证据处理名称例外。** LoopFi 的 `src/vendor/AuraVault.sol` 位于审计提交的 `scope.txt` 第 30 行。仅对此案、该源码哈希和 `AuraVault` 声明保留目标资格。THORWallet 的两份 npm 源码留作依赖。GTE 的项目库依原审范围保留明确的生产库声明。[LoopFi 复核记录](scope-exceptions.json)
- **导出依据成功回执。** 源码原字节按 SHA-256 去重。纯上下文、缺导入、范围未核和编译未通过的包无法从正式导出入口启用。导出后的 Scanner 命令须同时传入项目目录、显式范围配置与对应编译器。[使用方法](../../datasets/scanner_inputs/README.md)

## 复核与恢复

从仓库根目录运行。离线检查会重新读取内容对象；`--fresh` 对全部当前完整输入重新编译，`--index` 将结果另存。遇到仍缺编译器的包会输出阻塞回执。测试覆盖展平测试段、必要测试依赖和含 Mock 声明的文件能否成为独立目标。

```sh
uv run --offline python experiments/282-scanner-source-intake/test_scope.py
uv run --offline python experiments/282-scanner-source-intake/inputs.py verify --fresh --index /tmp/scanner282-index.json
uv run --offline python experiments/282-scanner-source-intake/coverage.py > /tmp/scanner282-cases.md
```

日常导出只依赖已保存的对象、登记源码和本地工具链。新机器需要恢复实验 16、17 的历史 solc-js；其余官方发行版的下载入口为 `fetch_compilers.py`，逐个校验 [Solidity 发行指纹](compilers.json)。当 Ekubo 编译器可用后，再运行 `inputs.py verify` 可更新当前索引。重做原始获取的入口为 [C4 固定提交](c4/fetch.py)、[锁定 npm 包](c4/packages.py)、[C4 组包](c4.py)、[事件核对](events.py)及[正式库组包](formal.py)。完全重做历史来源调查还需对应的冻结上游材料和缓存。对已持久化的源码包做编译验收无需再次拉取这些上游仓库。
