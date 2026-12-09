# SMTChecker 配对试验

实验 117 的 59 个首轮入口中，有 6 个可用以下三项局部断言复核。用归档的 solc-js 0.8.25 和本机 Z3 4.15.1 完成 8 次 CHC 查询。保留每个投影中登记的事实时，4/4 个断言得到证明。每组删去一项来源或配置前提后，4/4 个保留为未知。实验 118 的实际自动筛减仍增加 0 个。[输入与证据位置](smt-inputs.json) · [冻结结果](smt-results.json)

| 配对 | 对应首轮任务 | 证明范围 | 弱化时省略的事实 |
|---|---:|---|---|
| 固定授权配置 | 0，合成对照 | 调用者等于获准身份 | 配置与获准身份相等 |
| 自有余额扣减 | 2，Decent 的 `DcntEth` 和 `ERC20` | 直接转账的扣减账户等于调用者 | `_msgSender` 返回调用者 |
| 委托额度与扣减账户 | 2，同一源码的 `DcntEth` 和 `ERC20` | 成功扣减所用的额度属于该账户及当前调用者，且额度覆盖扣减金额 | 检查的额度主体与扣减账户相同 |
| 自行放弃角色 | 2，Yield 的 `FYToken` 和 `Join` | 发生成员状态写入时，只能撤销调用者自身的成员资格 | 入口要求账户等于调用者 |

检查沿用实验 73 的断言构造，复用实验 74 的冻结文件校验。对每项局部命题，把所登记的事实与命题的否定作为到达断言的条件。只有编译器明确报告该断言安全才记为证明。Decent 的额度模型保留了无限额度与有限额度两条分支。Yield 的命题作用于发生写入的路径，成员原先已无此角色时可以正常返回。[断言构造](../73-smt-path-feasibility/check.cjs) · [Decent 转账入口](../../datasets/test_cases/decent-bridge-h1/buggy/DcntEth.sol#L1223) · [Decent 额度检查](../../datasets/test_cases/decent-bridge-h1/buggy/DcntEth.sol#L1434) · [Yield 角色撤销](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L394)

这些关系来自人工选择的源码义务及投影。验证结论限于投影中的主体和判据，实际部署绑定、上游业务职责、完整状态转移及调用链仍待复核。因继承复用，6 个入口对应 3 个源码投影，每个投影只查询一次。弱化组的不充分证据统一记为未知。求解器只向编译器传递证明所需的状态，保存产物仅包含裁决、理由、投影哈希与查询计数。

在仓库根目录可独立复跑，工具版本与源码哈希均会核对。默认输出到标准输出，或在末尾指定一个新文件作为输出。使用测试命令可同时重算并核对冻结 JSON。

```sh
node experiments/118-source-authorization-screening/smt.cjs
node --test experiments/118-source-authorization-screening/smt.test.cjs
```
