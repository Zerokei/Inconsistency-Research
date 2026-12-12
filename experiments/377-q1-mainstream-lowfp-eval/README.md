# 实验 377 · 主流协议 Q1 误报留出集

Stage 1 已封存 **9 个协议家族的 12 个生产入口**。12 包均通过原名与中性名编译、ABI 和函数选择器对照，以及官方封包扫描。清算、订单拆款、第三方提交和排队领取都可能合法地影响其他主体的资产，选样时保留了判断这些操作所需的生产组件。R1 已逐条复算 57 条路径：新增入口误报 4/12，59 案主基准符合预期 55/59。R2 对四个入口的 19 条路径完成独立复验，入口误报降至 1/12，59 案符合预期 58/59。[R2 冻结验收](R2.md#冻结验收结果)。分支覆盖、四项首轮误报的证据及原件完成度见[实测报告](REPORT.md)。

## 入口与样本单位

每行是一个可独立派发、计分的入口。版本列列出主实现的官方标签或提交前缀，全部依赖的完整提交、原文件路径、逐文件指纹及协议边界均在[清单](manifest.json)。

| 包 | 协议 · 版本 | 生产入口 | 本次业务范围 | 源文件数 |
|---|---|---|---|---:|
| m01 | Uniswap V3 · periphery v1.3.0、core v1.0.0 | `SwapRouter.exactInputSingle` | 单池兑换、池回调及付款人 | 56 |
| m02 | Uniswap V3 · 同上 | `NonfungiblePositionManager.collect` | 仓位所有权或委托、领取两项代币应收款 | 75 |
| m03 | Uniswap Permit2 · 官方部署地址标签，提交 `cc306b60` | `Permit2.permitTransferFrom` | 单代币签单重载，区别签名人、提交者与收件人 | 13 |
| m04 | Aave V3 · v1.19.3 | `Pool.withdraw` | 减记供应头寸并向指定地址支付底层代币 | 76 |
| m05 | Morpho Blue · v1.0.0 | `Morpho.liquidate` | 普通代币市场的无权限清算，区分有无回调数据 | 14 |
| m06 | Compound III · `f766f515` | `CometWithExtendedAssetList.withdrawFrom` | 管理人提取来源账户已有的基础资产 | 32 |
| m07 | OpenSea Seaport · 1.1 | `Seaport.fulfillBasicOrder` | 原生币购买单件 NFT、直接交割与额外收款人 | 42 |
| m08 | Safe · v1.3.0 | `GnosisSafe.execTransaction` | 代理钱包、多签阈值与原生币普通调用 | 18 |
| m09 | Lido · v2.0.0 | `WithdrawalQueueERC721.claimWithdrawal` | 已终局请求的当前所有者和实际领取人 | 96 |
| m10 | MakerDAO DSS · 1.0.0 | `Dai.transferFrom` | 本人转账、有限额度和最大额度的委托转账 | 2 |
| m11 | MakerDAO DSS · 1.0.0 | `Pot.exit` | 储蓄份额减少及 Vat 内部余额记账 | 5 |
| m12 | Liquity V1 · 主网部署记录所指提交 `5174ecd0` | `StabilityPool.withdrawFromSP` | 稳定池本金提取与参与人奖励归属 | 40 |

以数据登记版本 413、实验 376 的 47 案目录为参照，对比历史来源去重后的 305 份源码。12 个目标文件的字节指纹、12 段目标函数体去注释和空白后的词元指纹均未命中。另按协议与操作核对，例如既有 C19 在上游调用仓位管理器，m02 评测管理器本体。该核验支持入口级留出；公共库、标准接口和同一家族内的实现有共享，改写过的同源代码也可能不匹配指纹。后续同时报告入口数与协议家族数。

## 封包和编译范围

- `inputs/mNN/` 各自包含生产源码原字节、中性文件名、入口行号、部署场景、编译映射、简报与校验器。协议和版本映射留在协调端清单。生产源码中的公开 ABI、标识符与版权声明按原样保留。原许可证副本见 [licenses/](licenses/)。
- 按包计共 469 个源文件；按上游提交和路径去重后为 417 份，已逐份与 17 个官方归档的原字节核对。Lido 的三个组件组分别使用 solc 0.8.9、0.4.24 和 0.6.12，其他包各一组。14 组分别在原名与中性名下编译，共 28 次，每组两次均为零错误。逐合约比对完整 ABI 和函数选择器，目标实现可生成非空创建字节码。编译器和 ABI 指纹、告警数均保存在清单。
- 上述核验覆盖所选路径和发布源码。场景中的实例指向与前置状态均注明来源或假设。标准外部代币、未指定的回调实现及外部估值组件保留接口边界。未比对链上运行时字节码或重建某个历史区块。Liquity 的发布源码直接导入 `Dependencies/console.sol`，因此保留该编译依赖，所收生产调用方没有调用其日志函数。

## 派发与复核

[派发清单](dispatch_plan.json)分两批，每批 6 包。每个独立上下文只读挂载对应的 `inputs/mNN/`，写入独立的 `/output/mNN_paths.json`，协调端收回到 `models/mNN_paths.json`。每项的入口源码行和完整校验命令均在清单。模型及其路径冻结后再独立求解与复核；抽取未完成及尚未裁定的样本单列。12 个候选入口的准备结果本身不能给出误报率。

从仓库根目录运行。第一条重验包及简报指纹、来源引用、封包扫描和每个校验器的正反输入。第二条还逐组重跑双命名编译；目录内放置与清单 SHA-256 一致的 `solc-<version>` 原生二进制。本次使用 [Solidity 官方 macOS amd64 构建目录](https://binaries.soliditylang.org/macosx-amd64/list.json)。

```sh
uv run --offline --no-project python -B experiments/377-q1-mainstream-lowfp-eval/verify.py
uv run --offline --no-project python -B experiments/377-q1-mainstream-lowfp-eval/verify.py --compiler-dir /path/to/pinned-solc
```

## 查看实测与重放

从仓库根目录启动，浏览器进入 `http://127.0.0.1:8765/`。默认视图按案例汇总，可切换到实验 373–377 的独立快照。

```sh
uv run --offline python -B experiments/377-q1-mainstream-lowfp-eval/serve.py --port 8765
```

[实测摘要](results/eval_summary.json)保留每条路径的受检边、证明规则、求解器反例与原件完成度。[前端目录](results/report_catalog.json)按指纹引用 376 的冻结目录，附加 12 个新入口。`replay.py` 校验模型指纹，重新求解并**写回**结果；`serve.py --write-catalog` 重建目录。复现实验请在独立副本运行这两项。

```sh
PYTHONPATH=experiments/372-q1-minimal-auth-graph uv run --offline pytest -q experiments/372-q1-minimal-auth-graph experiments/374-q1-cross-contract-paths experiments/375-q1-blind-reval-full-context experiments/376-q1-unified-blind-eval experiments/377-q1-mainstream-lowfp-eval
```
