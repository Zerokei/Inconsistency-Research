# 跨合约写入权限参照 Detector 的四案回测

registry_version 236 的四份已知开发快照共六个叶子合约、102 个纳入入口。程序仅从中性源码重新生成本地与跨合约候选。每合约前二共送审 6 对，完整找回 3/4 个机制、5/6 个目标入口；实验 196 的相同预算为 2/4、3/6。前一完整找回 2/4，放至前三完整找回 4/4，实际送审 8 对。这里要求命中指定入口、参照和权限对象，多入口机制要求全部命中。输出是供审查的授权差异。[冻结范围](manifest.json) · [评分](scores.json) · [基线](../196-guarded-write-pairs/REPORT.md)

| 机制 | A ← B | 196 名次 | 本版名次 | 源码裁决 |
|---|---|---:|---:|---|
| #7 Centrifuge | deposit ← withdraw；mint(uint256,address) ← redeem | 无、无 | 1、2 | 两侧由同一持久接收者转发，入金消费 receiver 的额度，出金消费 owner 的额度。B 在池入口检查 caller == owner，投影到 A 为 caller == receiver。资产数量、份额数量分别在两对中同名。第 3、4 名提供交叉参照。经理合约地址可经 file 更新，结果以源码中的匹配实现为条件。[池入口与配置](../../datasets/test_cases/centrifuge-m4/buggy/centrifuge-LiquidityPool.sol#L97) · [账本](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L885) |
| #89 INIT | updateOrder ← cancelOrder | 1 | 1 | 条款更新和撤单均由调用者选定订单，缺少该订单与调用者仓位的归属绑定。[源码](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3394) |
| #97 Maia | manage ← replenishReserves | 1 | 1 | 两端以 token 为键修改债务，A 已查策略资格，B 还查 token 当前准入。实际修复版加入相应条件。[修复版](../../datasets/test_cases/maia-2023-05-h1/fixed/src/ulysses-omnichain/BranchPort.sol#L415) |
| #171 yAxis | removeStrategy、addStrategy ← reorderStrategies | 2、3 | 2、3 | 两对均能对齐 vault 准入。首名 removeStrategy ← addStrategy 是 strategy 准入差异，对目标谓词计为未命中。[参照](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L215) |

全榜 11 对，其中池 4、MarginTradingHook 1、BranchPort 1、Controller 5，另两个合约为零。六对前二输出中五对同登记 A/B 及目标谓词相符，一对是 yAxis 的另一项准入。未对所有非目标差异独立定性为漏洞，未报告最终漏洞报警 precision。样本已参与规则开发，GT 覆盖矩阵未据此改版。[逐合约结果](rankings/)

## 实现边界

本地分支从源码启动实验 176、196 的冻结排序器。新增分支通过类型 AST 找到入口直接调用的持久合约变量，匹配快照中具有所需非只读接口签名和返回类型的唯一候选实现。沿被调合约的内部调用传播实参，将外调后的 msg.sender 映射为发起调用的合约，记录账本、键位置和写入行。两侧必须通过同一接收者字段，另一个独立入口自己的前置 caller 检查才可作为参照。不能唯一匹配时记录未决调用；仅有语法树的单元跳过跨合约分支。[Detector 入口](detect.cjs) · [效果传播](external.cjs)

A 侧的有界检查尝试在映射谓词为假时识别必经回滚，支持简单布尔组合、条件回滚及只读 helper。跨合约分支也检查稳定调用者与参数在外调后是否受到必经的回滚检查。复杂控制流、替代授权、外部回滚、具体链上绑定以及业务政策仍需审阅。本地分支沿用原先的识别范围。参数同名仅用来为跨合约候选打破排序并列；它本身不能证明金额单位相同。[谓词检查](guards.cjs) · [协议](protocol.md)

## 验证与重建

在仓库根目录运行以下命令。第一条核对源码、实现和结果哈希并按方向及目标谓词计分；第二条在临时目录重新运行 Detector，逐字节核对输出；第三条独立测试源码变体。

```sh
uv run --offline python experiments/202-intercontract-guarded-writes/run.py
uv run --offline python experiments/202-intercontract-guarded-writes/run.py --replay
uv run --offline python experiments/202-intercontract-guarded-writes/controls.py
```

在四份临时源码副本分别补上对应权限，原有的 4、1、1、2 对登记参照全部消失。Centrifuge 另外测试四种情形。缺失和歧义实现都转为未决，单加金额限制保留四对，单在 deposit 外调之后检查持有人只消去 deposit 的两对。所有变体均为验证构造，不代表项目方历史修复。[对照代码](controls.py)

单份中性源码可直接运行 `node experiments/202-intercontract-guarded-writes/detect.cjs <含 units.json 的目录>`。从冻结四案写入新目录使用 `run.py --rebuild <尚不存在的目录>`。
