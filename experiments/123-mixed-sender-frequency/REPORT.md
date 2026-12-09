# 实验 123 · 两种调用者身份读取的共现频率

使用 registry 235 和实验 119 的 99 个源码包、160 条源文件记录。函数体口径要求同一函数体或修饰器体直接出现 `msg.sender` 和零参数调用 `_msgSender()` 或 `msgSender()`。合约口径允许两者位于同一合约声明的不同函数。两档均排除这两个身份辅助函数自身的实现，遵循已登记的依赖段范围。函数、修饰器和合约按包内源码声明计数。继承、调用边、等价别名及内联汇编中的 caller 不展开。源码包频率仅代表这份含已知问题的研究语料。[数据入口和哈希](manifest.json)

同一函数体或修饰器体内混用的有 10 处，来自 4/99 个源码包（4.0%）；同一合约声明内混用的有 14 份声明，来自 12/99 个包（12.1%）。54 个通过词法预筛的文件均取得 AST。Holograph 一包占了 10 个同体候选中的 6 个。观察支持将同体混用作为低工作量预筛，不能据此计算阳性预测值。[实测计数](results.json)

## 两个已知根因

- Holograph M-01 的源码包有 6 个同体候选、3 个合约候选。相关的 `onlyOwner` 修饰器先区分直接调用者，再选择直接身份或还原身份。要对上登记根因，还需要核对上游实际如何传递已认证的用户。候选数量不能按命中数计。[修饰器](../../datasets/test_cases/holograph-m1/buggy/ERC721H.sol#L9389) · [hook 路径](../../datasets/test_cases/holograph-m1/buggy/ERC721H.sol#L12664)
- TIME V-1 的源码包两档均为零。其外层转发、批处理和身份还原分布在不同声明中。直接共现这一硬条件漏掉该登记目标。[批处理](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/buggy/MulticallUpgradeable.sol#L23) · [身份还原](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/buggy/ERC2771ContextUpgradeable.sol#L30)

## 只读复算

在仓库根目录运行 `node experiments/123-mixed-sender-frequency/count.cjs`。程序对照冻结的源码包清单与源码哈希，用已有 Solidity 前端检查语法树，输出总数及解析缺口。带一个冻结清单中的 project_id 可核对单包。只含两种拼写之一的文件不可能产生同体或同一声明的共现，可跳过语法树解析。本次仅测工作量，未对全部候选逐个判定授权正确性。
