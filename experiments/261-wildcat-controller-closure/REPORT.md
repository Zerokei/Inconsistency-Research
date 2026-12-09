# #170 补齐 Controller 实现后的复测

两个市场操作均进入终审，直接报警 **0/2 个操作、0/1 个根因**。原版在两处部署库调用上缺少函数体，补齐依赖后均已解析。终审现在能定位具体的汇编调用、鉴权写法和状态写回。沿用 #128、#130 的冻结结果，三个开发根因仍为 2/3。本轮仅重跑 #170。[两组回执](results.json) · [输入与预算](manifest.json)

| Market 操作 | 补依赖前 | 补依赖后 | 已定位的持久化效果 |
| --- | --- | --- | --- |
| `closeMarket()` | 候选 | 候选 | 设置 `state.isClosed = true`，同时清零利率和储备率，通过 `_writeState(state)` 写回 |
| `setMaxTotalSupply(uint256)` | 候选 | 候选 | 校验新上限至少等于现有供应量，写入 `state.maxTotalSupply` 并通过同一函数写回 |

## 补入了哪些实现

两组都使用 registry_version 254 中相同的三份目标源码，以及标准 Controller 部署该 Market 时的实例绑定。对照组逐字段复现了实验 260 的绑定组。补充组给 Controller 的 Solidity 编译器提供了同版本的 27 份导入源码，另复用原输入中的事件接口。总共解析了 29 份源码，包括 Controller 自身。编译器沿真实 import 路径解析原始字节及引用 ID，三个原始检测单元均取得带类型的 AST。导入只参与类型解析和调用遍历，检测目标范围与实验 260 相同。送入分析的内容为源码、编译用相对路径与实例图，未提供 GT、修复或预定的目标方法名。[登记附件](../../datasets/test_cases/wildcat-h3/description/assets/instance-binding-imports.json) · [输入接入](review_with_imports.py) · [原输入](../260-wildcat-controller-binding/REPORT.md)

| Controller 调用点 | 编译器解析到的实现 | 实现行为 |
| --- | --- | --- |
| `deployMarket` 第 350 行 | `LibStoredInitCode.calculateCreate2Address` 第 54 行 | 组装参数并取哈希，计算创建地址 |
| `deployMarket` 第 354 行 | `LibStoredInitCode.create2WithStoredInitCode` 第 99 行 | 两参数版本调用三参数版本，从已存代码复制初始化字节并执行 CREATE2 |

两个调用点均在回执的 `linked.compilation.library_calls` 中有调用行和定义行。原来的 `runtime holder helper implementation absent` 已消失。[Controller 调用点](../../datasets/test_cases/wildcat-h3/buggy/src/WildcatMarketController.sol#L350) · [部署库源码](../11-actaint-buggy-batch/contexts/20261030-v1/root-594d11e78a51826159f0/src/src/libraries/LibStoredInitCode.sol#L54)

## 终审仍缺的三项证明

1. **持权者能否发出目标调用。** 终审遍历 44 个函数或 modifier 实现。对每个目标，9 处已解析的外部调用都有不同的选择器。唯一未排除的位置在 `SafeTransferLib.safeTransferFrom` 的汇编块。源码第 185 行用 `mstore` 设置 ERC20 `transferFrom` 选择器，第 190 行的 CALL 从 `0x1c` 取 calldata。人工核对可识别该调用发出的选择器为 `0x23b872dd`，与关闭市场的 `0xc511ed5e` 和调整上限的 `0x3f3e4c11` 均不同。冻结终审将含 CALL 的汇编块保留为未知，未生成这一排除证明。[汇编](../11-actaint-buggy-batch/contexts/20261030-v1/root-594d11e78a51826159f0/src/__deps__/solady/utils/SafeTransferLib.sol#L180) · [终审规则](../258-holder-forwarding-proof/review.py#L52)
2. **身份检查是否必经。** 两个入口都先执行 `onlyController`。源码在占位符前执行 `if (msg.sender != controller) revert NotController();`。候选生成已定位这一行，终审的必经检查仅匹配它支持的 `require` 等式及内部调用写法，对这里的条件回滚返回未证明。[实际 modifier](../../datasets/test_cases/wildcat-h3/buggy/WildcatMarketConfig.sol#L2260) · [必经检查](../255-call-identity-final-review/review.py#L75)
3. **业务效果及其替代路径。** 两个入口都先改内存中的 `MarketState`，再由 `_writeState` 执行 `_state = state`。终审已看到字段及持久化写回，但它签发业务证明的规则要求直接给布尔状态变量赋字面值。两种结构体更新都超出了该规则，尚未生成排除等价效果写入和验证合法身份可完成操作的证明。[关闭市场](../../datasets/test_cases/wildcat-h3/buggy/WildcatMarketConfig.sol#L3290) · [调整供应上限](../../datasets/test_cases/wildcat-h3/buggy/WildcatMarketConfig.sol#L2805) · [写回](../../datasets/test_cases/wildcat-h3/buggy/WildcatMarketConfig.sol#L2572) · [效果规则](../258-holder-forwarding-proof/review.py#L125)

## 复现

检测规则、候选生成和终审仍使用实验 258 及其冻结依赖。补充组只替换 Controller 的源码解析入口，按原检测器的版本选择得到 Solidity 0.8.25，Market 仍用 0.8.20。输入文件在运行时通过清单核对 SHA-256。两组均在本地运行，每组限时 180 秒。此前开发样本的结果未用于选择本次报警。留出集与全库 FP 未评估。

```sh
uv run --offline python experiments/261-wildcat-controller-closure/run.py
(cd experiments/261-wildcat-controller-closure && shasum -a 256 -c SHA256SUMS)
```
