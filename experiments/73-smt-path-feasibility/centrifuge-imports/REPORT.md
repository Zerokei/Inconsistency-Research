# Centrifuge M-04 同版本编译依赖与五条冻结路径复测

registry 205 为 Centrifuge 新登记了 `IERC4626.sol`。实验 71 原有的 5 条 Centrifuge 路径现在都能解析到原调用点，并提交给 SMTChecker。5 条均保留为“未知”，原因从源码无法编译变为提取的局部条件为空。[逐路径结果](results.json)

## 审计源码与依赖

M-04 原始提交于 2023-09-13，指向审计仓库 `src/LiquidityPool.sol`。该提交发出时，审计仓库 `main` 的最新提交为 `512e7a71ebd9ae76384f837204216f26380c9f91`。该版本的根合约与原登记文件逐字节相同，Git blob 为 `09d3a47cb71fcad0497e55c1f145ec71ad85ec0f`。四份依赖均以该提交的 Git 树核对。[原始 finding](https://github.com/code-423n4/2023-09-centrifuge-findings/issues/143) · [Code4rena 报告](https://code4rena.com/reports/2023-09-centrifuge#m-04-you-can-deposit-really-small-amount-for-other-users-to-dos-them) · [审计版根合约](https://github.com/code-423n4/2023-09-centrifuge/blob/512e7a71ebd9ae76384f837204216f26380c9f91/src/LiquidityPool.sol)

| 上游文件 | 登记材料如何提供 |
|---|---|
| `src/interfaces/IERC4626.sol` | 此次新增的原始接口，Git blob 为 `d7aeca99004fe4120ba05af245ee8e900f2ed2d3`。它进一步导入 `./IERC20.sol`。 |
| `src/interfaces/IERC20.sol` | 原登记 `InvestmentManager.sol` 第 4–88 行的展平段。 |
| `src/util/Auth.sol` | 同一文件第 89–119 行的展平段。 |
| `src/util/MathLib.sol` | 同一文件第 120–233 行的展平段。 |

使用 Solidity 0.8.21，分别以审计提交的四个原文件和登记源码解析出的四份依赖编译同一根合约，关闭会随源码路径、注释变化的 CBOR 元数据。8 个声明的 ABI、创建字节码和运行时字节码逐项一致，其中 `LiquidityPool` 的运行时字节码为 14,982 字节。原登记展平文件中的三段通过编译器的虚拟文件路径提供。四个上游原文件也均封存在补源事务中。[编译来源及哈希](../../../datasets/test_cases/centrifuge-m4/description/assets/compilation-imports.json) · [登记接口](../../../datasets/test_cases/centrifuge-m4/buggy/interfaces/IERC4626.sol) · [补源事务](../../../misc/dataset-workbench/source-supplement-runs/20261119-centrifuge-erc4626-import/applied.json)

## 五条路径为什么仍记为未知

| 冻结入口 | 调用点行号 | 到达调用点前的源码条件 |
|---|---:|---|
| `transferFrom(address,address,uint256)` | 296 | 函数体直接发起转发，成功状态在调用返回后检查。 |
| `transfer(address,uint256)` | 302 | 同上。 |
| `approve(address,uint256)` | 308 | 同上。 |
| `mint(address,uint256)` | 314 | 有 `auth` 修饰器，当前提取器未展开其谓词。 |
| `burn(address,uint256)` | 319 | 同上。 |

`auth` 的源码要求 `wards[msg.sender] == 1`。这两条路径的输出均记录了 `modifier_not_assumed`。另外三条的函数体在转发前没有分支。五次求解均返回空条件相容，按原来的计分规则记为未知。原报告 M-04 涉及的两个业务入口是 `deposit(uint256,address)` 和 `mint(uint256,address)`，表中的 `mint` 是不同的重载。这次复测衡量编译上下文和冻结路径的可解析性。[五个转发入口](../../../datasets/test_cases/centrifuge-m4/buggy/centrifuge-LiquidityPool.sol#L295) · [auth 修饰器](../../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L114) · [M-04 的业务入口](../../../datasets/test_cases/centrifuge-m4/buggy/centrifuge-LiquidityPool.sol#L141)

用这 5 条重测替换旧结果并沿用其余 87 条，92 条合计仍为 26 条不可达、38 条局部相容和 28 条未知。其中编译依赖导致的未知从 12 条降到 7 条，空条件从 16 条变为 21 条。这 7 条分别来自 ALP 5 条、Pickle 1 条和 PoolTogether Draw 1 条。[原 92 条结果](../run-3/evaluation.json) · [复测范围及冻结清单](manifest.json)

从仓库根目录运行以下命令，可只读核验登记源码及上游 Git blob，在两个编译输入上复查全部 ABI 和字节码，并用实验 73 冻结的提取器对同一批 5 条路径重新求解、逐项比对。

```sh
node experiments/73-smt-path-feasibility/centrifuge-imports/replay.cjs --check
```
