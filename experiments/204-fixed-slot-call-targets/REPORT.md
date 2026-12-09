# 固定存储槽中的外部调用目标

实验 204 从实验 194 的静态规则接续，在 registry_version 237 的已知开发案例 #88 恢复了 `HolographOperator.init` 静态候选。使用 191 的源码哈希、solc 0.8.25 和该文件全部 22 个生产合约的范围。194 在该文件生成 0 个入口，204 生成 12 个入口、17 条字段证据。模型请求 0，额外入口的漏洞性质、全库召回和误报均待评估。[静态结果](static-results.json) · [范围与依赖](manifest.json)

| #88 的证据 | 行号 |
|---|---|
| `init(bytes initPayload)` 的第一个参数提供字节输入，`utilityToken` 取第 5 个解码分量 | [6578](../../datasets/test_cases/holograph-m1/buggy/ERC721H.sol#L6578) |
| `sstore(_utilityTokenSlot, utilityToken)` 写入固定槽 | [6588](../../datasets/test_cases/holograph-m1/buggy/ERC721H.sol#L6588) |
| 内部 getter 把同一槽的值赋给具名返回值 | [7441](../../datasets/test_cases/holograph-m1/buggy/ERC721H.sol#L7441) |
| 两处 `transferFrom` 的被调用合约地址来自该 getter | [7175](../../datasets/test_cases/holograph-m1/buggy/ERC721H.sol#L7175) · [7225](../../datasets/test_cases/holograph-m1/buggy/ERC721H.sol#L7225) |

## 规则边界

分析按 solc 的声明引用解析 Yul 实参。写入端支持直接地址形参、从字节形参解码的地址分量和未被重赋值的局部别名。输入依赖仅用于候选筛选。调用者鉴权仍沿用原控制流分析，已有 owner 门槛会随候选保留。[固定槽规则](fixed-slots.cjs) · [候选生成](detector.cjs)

读写只在同一存储实例上按完整的 256 位槽值匹配。槽可以是数值字面量，或赋值为数值字面量的 `uint256`、`bytes32` 常量。此版支持顺序 `sstore` 块，以及内部调用无参 getter、由单次 `sload` 赋给具名地址返回值的形式。动态槽、含分支的汇编和更复杂的 getter 留待其他规则处理。只有 getter 返回值用作外部调用目的地址才接上这条证据链。

## 复核

静态模块提供 `analyze(units)`。沿用 191 的单文件批次格式时，运行 `node experiments/204-fixed-slot-call-targets/front.cjs 98 99` 可只读生成该文件的候选及中性审阅包。实验 192 的多文件项目编译输入也可以直接传给静态模块。[批次入口](front.cjs)

运行 `node --test experiments/204-fixed-slot-call-targets/test.cjs experiments/194-struct-constructor-writes/test.cjs` 可只读验证。9 项测试通过，覆盖实际归档源码、正常入口、不同槽和不同实例、收款人、覆盖写以及有鉴权的合法配置。GymVaultsBank 和 190 的五个既有开发样本逐条对比 194，静态输出一致。[测试](test.cjs)
