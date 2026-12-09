# 已绑定收款方的专项回归

同一批已审核的 4 个生产入口，使用实验 318 的离散资金流语义，加上针对具体增记的收款方依据后，**两处原有的目标增记报警完全消失，按整个入口统计有一个入口清空 E3 报警**。其余两项只在有证据的分支消警。以首次严格命中的 33 个历史根因和 317 新增的 #13、#31 作回归，**35/35 保留**。报告范围为已选定写入及 E3 授权主张，未重新评估整个协议的安全性。[逐条 Z3 回执和反证对照](results.json)

## 消除了什么

比较组共用编译图、查询和 Z3。基线只采信在该写入之前、同一成功路径上用户付给 self 的资金流。实验组额外使用已人工核对的源码关系，只供指定编译版本、调用帧、增记操作和角色匹配。两组沿用实验 318 对 ERC-20 转账意图的抽象。下面的整写入计数要求成功路径可行且越权公式不可满足。

| 入口 | 本次增记的独立收款依据 | 实际结果 |
|---|---|---|
| Behodler · FlanBackstop.purchasePyroFlan | 本币种配置的 flanLP 和 pyroFlanLP 同时担当两次付款的实际接收方和后续两次 LP mint 的调用对象；最后才为 caller 铸 PyroFlan。任意一条付款的接收方换成无关符号，都无法放行。 | 最后给 caller 铸币的第 112 行消警。第 86、92、110 行是其他发行，仍有 E3 报警。两次 transferFrom 的布尔返回值未检查，结论以 318 的转账边语义为条件。 |
| Lybra · EUSDMiningIncentives.purchaseOtherEarnings | EUSD 购买分支将用户付款给配置的 configurator，检查该次转账返回值，向同一实例调用 distributeRewards，然后给买方铸 esLBR。 | EUSD 分支从风险转为无风险；另一分支烧毁买方 LBR，没有给外部收款角色转账，本轮仍报。整行和整入口均未计为消除。 |
| Vader · Router.addLiquidity | 两笔付款的角色均须匹配后续 addLiquidity 的实际 POOLS，且每个本金字段分别来自其自身 moveTokenToPools 的返回值。用调用参数来源区分两条账目，不做价值或数量等价比较。 | 各本金字段的两种 transferFrom 支路均消警；transferTo 在冻结 IR 中只有普通外调，缺少付款人到 POOLS 的转入边，保留报警。整入口仍报。存款时间戳不使用出资凭据。 |
| Vader · Vader.upgrade | 先核验指定 VETHER 从 caller 向 burnAddress 转账的返回值，再由同一入口给 caller 铸币。 | 余额写入和发行两个义务均消警，二者同在第 142 行，是一个目标位置。入口全部 E3 报警清空。 |

四个入口全部 E3 风险义务 **12 → 9**，按源码位置去重为 **11 → 9**，有 E3 报警的入口 **4 → 3**。以上已审核的降幅为两处 FP（Behodler 最终给买方的增记、Vader 升级给买方的增记）；未对残留报警一概作 FP 裁决。另做收紧证据的敏感性对照，对 Behodler 不将未校验返回值的转账当作出资凭据，对 Router 只采信实收余额差分支。此时风险义务 **12 → 10**、源码位置 **11 → 10**，仍只有 Vader.upgrade 一个入口清空。Lybra 和 Router 的路径结果只计在各自入口内；分支收益不与整写入收益相加。

## 手续费与本金

MintableAutoCompundRelockBonus.stake 的两笔外部支付都是手续费。与四入口相同的外部收款规则单独运行时，三条原 E3 报警均保留。真正的本金是 caller 转给 self，但它位于 _balances 增记之后。额外只对这个源码位置按成功退出检查已审核的后置 safeTransferFrom：本金增记报警消失；屏蔽两笔手续费证据，结果相同；反过来保留两种手续费并要求相应分支实际可行、仅屏蔽本金凭据，增记重新报风险。该对照在图上屏蔽证据，没有修改生产源码。[扣费](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L3013) · [本金转入](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L2833)

## TP 和范围

对 315 正例清单的 38 个生产入口重新求解，核对相同操作 ID、账本主体或调用操作数、位置和可行风险答复。原投影、self 基线、加绑定后的 42 条既有证据均保留，覆盖 33 个有宿主字节码的根因和一个仅类型编译的 Maia #101。另用 317 的真实回执和追加写入前端重新求解 13 笔，保留两个此前不在 33 项内的 E3 根因 #13、#31；9 项独立面板的合法写入仍只有一处误报。35 项是两个开发回归集合的并集，不能换算成全库新测 Recall。5 个专项入口按实验 319 固定，未新增模型调用，也未变更正式 Scanner 的选版。[历史正例清单](../315-role-graph-regression/positive-reference.json) · [角色基线](../318-role-only-credit-funding/REPORT.md)

源码绑定属于人工给定、由程序核对的局部证据。输入锁限定源文件哈希、宿主、入口、IR 指纹及相关帧和操作数；未知构建不会取得这类凭据。没有建立从陌生项目自动发现收款角色的规则，也没有做链上到账验证。实验回放使用原配置的编译产物，无需重新编译或调用模型。研究脚本、清单与回执保存在当前实验目录，基线产物位于所引冻结实验中。

在仓库根目录运行以下命令，重新求解并逐项核验回执、范围、分支与手续费对照。源码与求解实现见[实验程序](regression.py)和[输入指纹](manifest.json)。

```sh
uv run --offline python experiments/320-credit-bound-payee-regression/verify.py
```
