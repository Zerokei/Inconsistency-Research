# GymVaultsBank 与 TokenERC20 的多文件 AST 编译

实验 191 中缺少类型化 AST 的两份目标源码现已通过本地编译。实验 192 沿用 registry_version 237 的目标文件，读取各自归档的 Solidity Standard JSON 输入，保留原始文件名、编译设置和导入路径映射。两个归档的主文件均与登记的 `buggy/` 源码逐字节一致。编译器为两个项目原始构建使用的 `solc 0.8.12+commit.f00d7308`。模型请求为 0。[清单与哈希](manifest.json)

| 目标 | 原单文件流程 | 修复后的类型化 AST | 原始编译输入 |
|---|---|---|---|
| #15 GYM Network · GymVaultsBank | 8 条 import 解析错误 | [14 个文件，含主合约](GymVaultsBank.ast.json.gz) | [Sourcify 归档中的 stdJsonInput](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/description/assets/sourcify-bank-74fa4cf5.json) |
| TIME · TokenERC20 | 14 条 import 解析错误 | [38 个文件，含主合约](TokenERC20.ast.json.gz) | [实现合约 Standard JSON 输入](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/description/assets/callee/standard-input.json) |

TIME 旧流程按主文件的版本范围选择了 0.8.25。本次按实现合约元数据选用 0.8.12，并使用归档的 remappings 解析 thirdweb 和 OpenZeppelin 依赖。每个项目的压缩包均为 solc 的 `sources` 输出，保留文件 ID、原始字节位置、类型和声明 ID。[TIME 编译元数据](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/description/assets/callee/metadata.json)

## 复算与使用

在仓库根目录运行以下命令，可离线重编两个项目，并核对完整 AST 的 SHA-256、每个导入、目标合约的继承声明，以及 `initialize` 引用的跨文件 `initializer` 修饰器。该检查也将两个项目分别交给 190 的静态 Detector，只把登记的主合约列为业务目标。本轮验证范围到静态前端为止。[只读核验实现](verify.cjs)

```sh
node experiments/192-business-config-project-ast/verify.cjs
```

如需未压缩的编译结果，运行 `node experiments/192-business-config-project-ast/compile.cjs GymVaultsBank` 或将末尾参数改为 `TokenERC20`。JSON 写入标准输出。后续 Detector 运行可以导入 `compileProject(target)`，用返回的 `units` 调用 `analyze`。实验 191 的全库评分对应其原始单文件输入。[编译入口](compile.cjs) · [191 全库报告](../191-business-config-transfer-corpus/REPORT.md)
