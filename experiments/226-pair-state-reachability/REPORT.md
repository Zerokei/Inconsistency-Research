# 函数对中两项资格能否同时成立

在 registry_version 247 的冻结队列中，选取实验 225 已知的两个开发对照。第 12 对 Wildcat 检查恢复记录是否隐含市场准入，第 8 对 Maia BranchPort 检查策略登记是否隐含 token 准入。两案共用的断言为 `Q(k) ⇒ P(k)`。其中 `Q` 是 A 的资格前提，`P` 是 B 对同一对象的指定检查。SMTChecker 询问从初始状态经过任意多次允许的状态更新后，能否同时出现 `Q(k)` 和 `¬P(k)`。[样本、源码行号与哈希](manifest.json)

## 求解结果

使用 Solidity SMTChecker CHC（solc-js 0.8.25）和本地 Z3 4.15.1，每个断言限时 20 秒。首轮保留了 Wildcat 的时间运算，以及 Maia 治理写入者的函数体、映射与相关记账。两项任意初始状态对照均可达，其余五项返回 `unknown`。随后手工将同一键上的两项资格投影为布尔状态，保留影响其真值的写入。下面各项的「可达」均指相应切片中的状态组合。[首轮回执](results-source.json) · [投影与预算](refinement.json) · [资格切片回执](results-eligibility.json)

| 状态查询 | Wildcat | Maia BranchPort |
|---|---|---|
| 允许任意初始值，查询 Q 成立且 P 为假 | 可达 | 可达 |
| 从默认值开始，加入源码写入历史，查询 Q 成立且 P 为假 | **不可达** | **可达** |
| 从默认值开始，查询 Q 与 P 同时成立，验证正常资格可形成 | 可达 | 可达 |
| 额外对照，仅允许通过检查 token 的登记函数建立策略资格，仍可停用 token | — | Q 成立且 P 为假仍可达 |

**Wildcat。** `_controlledMarkets.add(market)` 是冻结控制器中对该集合的唯一修改。持久化的非零 `expiry` 只会在受 `onlyControlledMarket(market)` 保护的入口中写入，另一个入口会清除记录。资格切片把所有非空记录都纳入查询，连尚未到期的记录也包括在内。在这个放宽条件的模型上仍可证明每个非空记录都属于受控市场，因此限定记录已到期后结论也成立。该证明只涉及第 12 对的市场准入谓词，B 还有独立的 `onlyBorrower`。[集合写入](../../datasets/test_cases/wildcat-h3/buggy/src/WildcatMarketController.sol#L357) · [记录的写入与清除](../../datasets/test_cases/wildcat-h3/buggy/src/WildcatMarketController.sol#L468)

**Maia。** A 使用调用者和 token 查策略登记，B 还单独检查该 token 的准入状态。两项资格各有治理写入。登记策略时要求 token 已获准入，后续切换 token 资格不会同步清除策略登记。额外对照移除了 `togglePortStrategy`，保留正常登记与 token 状态更新，资格组合依然可达。切片将获授权的治理写入视为可执行动作。完整 `manage` 的额度、储备、外部代币行为和最终提交仍在此次证明范围之外。[两入口的读取](../../datasets/test_cases/maia-2023-05-h1/buggy/BranchPort.sol#L1248) · [两项资格的写入](../../datasets/test_cases/maia-2023-05-h1/buggy/BranchPort.sol#L1421)

本轮对两份已知源码手工建立状态模型。结果支持向 Taint 提供特定谓词的可达性证据。要把「不可达」用于排除候选，需要确认切片涵盖相关写入并保守地放宽其余前提。「可达」只支持继续核对目标操作和政策适用性。Wildcat 在实验 225 的最终状态为未决，Maia 已经命中。这次没有模型终审或新的 GT 计分。[原终审实验](../225-pair-consequence-prompt/REPORT.md)

## 只读复核

在仓库根目录运行下列命令。两次回放均校验冻结 registry、函数对身份、源码及编译器哈希，再逐项重建模型、提交 CHC 查询并比对回执。首轮包含五项限时查询。求解器耗时受机器负载影响，超时保留为未知。

```sh
node experiments/226-pair-state-reachability/check.cjs verify eligibility
node experiments/226-pair-state-reachability/check.cjs verify source
```

运行器初稿仅按诊断编号 6328 判定反例。此版本编译器对 “happens” 和 “might happen” 使用同一编号。归档运行器联合读取 Z3 回复与编译器的确定诊断，并将 `unknown` 单列。两种模型均按此规则判读。[运行器](check.cjs)
