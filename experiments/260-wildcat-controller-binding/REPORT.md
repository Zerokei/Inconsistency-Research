# #170 标准 Controller 的实例绑定复测

在 Wildcat 标准 Controller 创建 Market 的配置下，把 `Market.controller` 指向部署它的 Controller 实例作为输入。冻结的实验 258 对两个目标操作均接受了该绑定。两项皆为候选，业务级直接命中为 0/2 个操作、0/1 个本案根因。沿用实验 258 其余两案的结果，三个开发根因合计仍为 2/3。本次只复跑 #170。[完整结果](results.json) · [原实验](../258-holder-forwarding-proof/REPORT.md)

| 目标操作 | 移除实例图 | 提供实例图 | 终审裁决 |
| --- | --- | --- | --- |
| WildcatMarket.closeMarket | 由构造参数返回值推断 | 已登记的 Controller | 候选 |
| WildcatMarket.setMaxTotalSupply | 由构造参数返回值推断 | 已登记的 Controller | 候选 |

## 配置依据

标准 Controller 的 `deployMarket` 用 CREATE2 部署市场，Market 构造函数向当时的 `msg.sender` 调用 `getMarketParameters()`。Controller 返回 `parameters.controller = address(this)`。Market 把该值写入继承自 WildcatMarketBase 的 `public immutable controller`。这一部署路径成功时，实例关系成立，并在该 Market 部署后保持。登记依据是审计版本源码，未查询实际部署地址或区块。[Controller 部署](../../datasets/test_cases/wildcat-h3/buggy/src/WildcatMarketController.sol#L354) · [参数返回](../../datasets/test_cases/wildcat-h3/buggy/src/WildcatMarketController.sol#L243) · [Market 读取](../../datasets/test_cases/wildcat-h3/buggy/WildcatMarketConfig.sol#L2201) · [不可变字段赋值](../../datasets/test_cases/wildcat-h3/buggy/WildcatMarketConfig.sol#L2243) · [登记的 v1 图](../../datasets/test_cases/wildcat-h3/description/assets/instance-bindings.json)

registry_version 254 同时登记了声明校验所需的编译导入。文件来自实验 11 的 `root-594d11e78a51826159f0`，源树 SHA-256 为 `f84f9ac807083ab5b49522f2e196c48757f2790a5dd75ff5e2e77fd0baa5c240`。冻结树的 29 份 Solidity 源码中，Controller 和它的事件接口与案例源码字节一致。其余 27 份按 Solidity 导入路径收录于附件，供登记工具校验源码声明。Detector 仍只接收原三份源码。[冻结来源](../11-actaint-buggy-batch/plan.complete-v2.json) · [编译附件](../../datasets/test_cases/wildcat-h3/description/assets/instance-binding-imports.json)

## 终审依据

两个操作都已定位到 Market 内的状态写回。Controller 在冻结的 Detector 输入里仅完成语法解析，`deployMarket` 内 `LibStoredInitCode.calculateCreate2Address` 和 `LibStoredInitCode.create2WithStoredInitCode` 的实现均未解析。该版本据此保留了“持权者运行期辅助函数缺失”的证据缺口。函数名本身不足以证明库代码的调用行为，也不能据此认定存在转发路径。[第一个调用](../../datasets/test_cases/wildcat-h3/buggy/src/WildcatMarketController.sol#L350) · [第二个调用](../../datasets/test_cases/wildcat-h3/buggy/src/WildcatMarketController.sol#L354) · [终审条件](../258-holder-forwarding-proof/review.py#L350)

## 复现

两个输入使用同一版检测器和相同顺序的三份源码。检测端收到匿名源码单元和实例图，GT、修复、报告及登记校验所用附件均未进入输入。去掉图时，整个输出与实验 258 对本案的冻结记录完全相同。每组最多运行 180 秒，使用本地编译器，无模型调用。[清单](manifest.json) · [复核入口](run.py)

```sh
uv run --offline python experiments/260-wildcat-controller-binding/run.py
(cd experiments/260-wildcat-controller-binding && shasum -a 256 -c SHA256SUMS)
```
