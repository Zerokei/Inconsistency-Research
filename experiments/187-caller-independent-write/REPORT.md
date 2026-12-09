# ⑥-B 调用者身份与写入正常返回的源码证明

实验 187，registry_version 237。#113 的工厂初始化入口通过源码证明。固定调用前的状态、参数与外部代码环境，满足从源码提取的调用者无关条件时，任意 caller 都会执行候选赋值，外层入口正常返回，最终 feeDistributor 等于入口的第二个实参。编译器为 solc 0.8.4，求解器为 Z3 4.15.1。Decider 和终审调用均为 0。[逐项结果](result.json) · [实验清单](manifest.json)

| 查询 | #113 实测 | 解释 |
|---|---|---|
| 有效域内，执行选定写入，最终值等于参数且异于旧值，并正常返回 | SAT | 条件允许真实的字段变化，排除前提无解或只保留旧值时的空洞结论 |
| 有效域内，存在跳过该写入、回滚或返回时字段值不符的 caller | UNSAT | 对同一组状态、参数及代码环境，任意 caller 均满足目标性质 |
| 将涉及的初始存储都固定为零后，仍可满足第一项 | SAT | 新鲜存储是一个相容的初态；此项属于源码模型的可满足性检查 |

## 从任务到证明

187 的 prepare 入口重新调用实验 186 的 Task Builder，核对中性任务哈希，再将该任务的 state 交给源码检查器。检查器从固定源码重新编译，按生产实例、ABI 分派、声明位置、写入位置和参数序号绑定关系。输出保留原问题、源码和关系，在 Decider 输入的 state 下新增逐关系的 source_proofs。该入口只在本地准备请求。实验 186 的旧请求、路由与回执继续冻结。[流程入口](prepare.py) · [输入适配](stage.cjs)

令 D 为条件执行路径中与 caller 无数据或控制依赖的检查条件的合取。令 W 表示选定赋值确实被执行，所有相关 require、可能的回滚及 modifier 尾部检查均允许外层入口正常返回，最终字段值等于指定实参。Z3 分别检查 D ∧ W ∧ (旧值 ≠ 实参) 与 D ∧ ¬W。只有前者可满足且后者不可满足才给出 proved。D 内不含先验的“这个入口成功”假设。条件分支和回滚的编码沿编译器 AST 生成；内联调用、分支赋值与 modifier 的占位符前后代码共享当前存储。遇到求解未知或缺少语义时，入口保留。[源码解释和证明义务](checker.cjs) · [求解器接口](terms.cjs)

#113 的独立前提涉及初始化阶段、参数对应地址的代码存在性、非零配置地址及费用上限。两处 onlyOwner 调用均被纳入需证明的返回条件。源码在本次初始化内建立 owner，此后两个检查使用更新后的值。行号 1839 对应两次调用的同一 modifier 源码。候选赋值之后的 setFactoryFees 和外层 initializer 收尾也参与检查。[外层入口](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3349) · [候选写入](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3450) · [写后调用](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3387)

## 适用边界与核验

当前片段覆盖标量地址字段、直接参数来源、内部调用、支持的 modifier、分支和正常返回。extcodesize 读取固定环境中同一地址的代码大小。模型假定调用编码有效、调用值为零、gas 充足。真实部署是否出现未初始化窗口或父交易后来是否回滚，均不在该命题内。未建模的外部调用、一般内联汇编、循环、复合字段和提前返回等返回 unknown。可完成证明只说明入口的这一写入性质；本实验没有评测 Decider 得到这些证据后的决定。

只读复算与测试均从仓库根目录运行。

~~~sh
uv run --offline python experiments/187-caller-independent-write/prepare.py verify
node --test experiments/187-caller-independent-write/test.cjs
~~~

使用 prepare.py packet 可输出本地待审请求，prepare.py check 可单独输出求解结果。两者均不派发。十个合成对照覆盖重命名后的内部调用、已有身份门槛、写后回滚、全路径回滚、跳过写入、返回前覆盖字段、未支持的汇编、未调用的写入 helper、显式回滚和派生合约的虚函数覆盖。#113 是指定开发样本，本实验未测全库效果。
