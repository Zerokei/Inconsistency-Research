# 实验 241 · 鉴权误拒的自动放行证据

registry_version 252 的三个指定开发案例都提取到一项独立放行证据。#100、#129 直接报告局部鉴权误拒，#128 留在候选。两份 TraitForge 输入的源码逐字节相同，实例绑定不同。三案都参与过规则讨论，结果衡量这次实现能否重现人工判断。

| 案例 | 公开函数数 | 可从入口静态到达的鉴权点数 | 解析的外部调用点数 | 提取的许可 | 裁决 |
|---|---:|---:|---:|---|---|
| #100 Maia M-19 | 186 | 20 | 0 | 到期后任何人可以续押 | 直接报 |
| #128 TraitForge H-06 | 115 | 30 | 2 | 每次换代须由 NFT 合约调用初始化 | 候选 |
| #129 TraitForge M-17 | 115 | 30 | 11 | 同一 NFT 的 burn 谓词允许基金作为执行方 | 直接报 |

“可到达”一列按本工具生成的静态调用图和已识别 guard 去重。数量涵盖展平文件内的依赖。按三个指定根因逐项核对，两条直接报警分别命中 #100 和 #129，TP 2、Other_TP 0、FP 0、FN 1。开发样本上直接报警的 Precision 为 2/2，Recall 为 2/3。候选单列 1 项。留出项目和全库误报率未测。

## 判定和隔离

准备进程校验冻结清单和文件哈希，向分析子进程传一份匿名源码和经投影的实例图。节点保留类型和稳定的包内身份，边保留声明合约、字段和目标。编译单元名统一为 `Input.sol`。GT、修复、报告、部署脚本、case ID、目标函数、函数行号、每案的 `Allow_E` 均未传入。[输入清单](manifest.json) · [准备入口](run.py)

规则先收集公开入口经内部调用或 modifier 可达的主体检查，并从绑定解析外部调用。三种提取模板分别读取含操作名的时态策略注释、与必经子调用相符的阶段职责说明、同一对象上的下游权限谓词。主体、操作、参数、阶段、策略原文和位置都由输入产生。拒绝提示可以辅助对齐检查职责。直接报需要在同一局部状态中满足入口到 guard 的路径前提和独立许可，且原 guard 的放行式为假。未求出见证保留候选；模型遇到不支持的前缀时记录原因。[判据](protocol.md) · [实现](detector.py)

这里的见证以已有的正常业务对象为起点。解释器处理一部分 Solidity 语句、modifier 和跨帧调用，在有限取值中查找赋值。业务历史、后续交易执行、外部支付结果不属于局部证明范围。评论模板和参数对齐条件由已知开发问题启发，未评估同义改写和跨项目泛化。

## 逐案证据

### #100 Maia

工具从注释抽出主体 `anyone`、入口 `restakeToken`、条件 `block time is after the end time of the incentive`。调用图把该入口的第三个实参 `true` 传到 `_unstakeToken` 的 `isNotRestake`。对一个已存入、已有 stake 的头寸，起始时刻 43200 与 `_stakeToken` 的时间归一化和写入一致。计算所得 `endTime=648000`，见证时刻为 648001。非 owner 遇到 `NotCalledByOwner`，只把调用者换回该头寸 owner，原检查即通过。[入口传参](../../datasets/test_cases/maia-2023-05-m19/buggy/UniswapV3Staker.sol#L9975) · [声明与 guard](../../datasets/test_cases/maia-2023-05-m19/buggy/UniswapV3Staker.sol#L10006) · [stake 写入](../../datasets/test_cases/maia-2023-05-m19/buggy/UniswapV3Staker.sol#L10121)

### #128 TraitForge H-06

工具将 `triggered each gen-increment` 与 `_incrementGeneration` 对齐，在该阶段找到直接调用 `entropyGenerator.initializeAlphaIndices()`。结合绑定，外部帧的 sender 是 NFT，目标的 owner 是部署账户，故 `owner() == _msgSender()` 为假。尚缺的是在同一状态中从公开入口走到换代点的前缀见证。两条 mint 路径都在带参数的白名单 modifier 停止，forge 路径停在未绑定的 `IEntityForging` 类型读取。静态调用边存在，三次具体前缀尝试均未抵达目标，判候选。[阶段职责与 modifier](../../datasets/test_cases/traitforge-h6/buggy/EntropyGenerator.sol#L3808) · [换代条件与调用](../../datasets/test_cases/traitforge-h6/buggy/EntropyGenerator.sol#L4682) · [登记绑定](../../datasets/test_cases/traitforge-h6/description/assets/instance-bindings.json)

### #129 TraitForge M-17

工具从 `NukeFund.nftContract` 解析到 NFT 实例，沿相同 `tokenId` 读到 `TraitForgeNft.burn` 的可执行谓词。展开后，面向基金的全局授权查的是 `isApprovedForAll(owner, spender)`，其中 spender 为基金。在入口 guard 中查的是 `isApprovedForAll(msg.sender, address(this))`。错误提示将该前置检查的职责限定为验证基金具备 NFT 授权。调用者另受入口第一个 guard 检查。[入口两道检查](../../datasets/test_cases/traitforge-m17/buggy/NukeFund.sol#L4032) · [burn 的权限](../../datasets/test_cases/traitforge-m17/buggy/NukeFund.sol#L4479) · [底层权限定义](../../datasets/test_cases/traitforge-m17/buggy/NukeFund.sol#L1978)

以一枚已存在且成熟的 NFT 为业务前提，从空批准集合枚举公开 `(address,bool)` setter 的调用。第 17 组得到 owner 分别给调用者和基金设置全局授权、该 token 无单独批准的状态。入口的调用者鉴权通过，成熟条件通过，切换调用帧后的 burn 鉴权也通过。目标 guard 却按调用者查询其是否批准基金，结果为假。该报警只定位这道前置鉴权，未解释后续全部金额计算、burn 副作用或转账。[原始运行记录](results.json)

## 对照

| 内存中对输入所做的变换 | #100 | #128 | #129 |
|---|---|---|---|
| 去掉普通 `//` 注释，保留 NatSpec、块注释和字符串 | 无放行证据 | 无放行证据 | 仍直接报 |
| 去掉实例图 | 原包无图 | 无对齐证据 | 无对齐证据 |
| 将指向部署账户的边改指该实例唯一的入站调用合约 | 不适用 | 仍提取回调职责，guard 通过，排除 | 不适用 |

最后一行是人为构造的合法配置对照。所有变换只作用于分析包，数据集绑定保持原样。[对照回执](controls.json)

## 复核

在实验目录使用以下命令。前两条会重新运行离线分析并逐字节核对已存回执。省略 `--check` 会重建对应回执。依赖为 Python、Node 和仓库实验 73 引用的本地 solc 包，本次三个输入均使用 solc 0.8.25。

```sh
uv run --offline python run.py --check
uv run --offline python run.py --controls --check
shasum -a 256 -c SHA256SUMS
```
