# 从同一次划拨识别账本的账户键

角色图原型从完整项目源码重新编译和求解后，**Vader #133 首次按登记根因命中**。旧版也会在 `Pools.lockUnits` 的扣减行报警，但它检查的是 caller 与资产地址 `token` 的关系。此次恢复出的扣款人是 `member`。按 registry_version 412 修订 2 和实验 313 的严格标准，独立 GT 从 **32/123 增至 33/123**，原有 32 项全部保留。[冻结统计与逐条证据](results.json)

## 同一份额的两个方向

| `Pools` 入口 | 源码中的扣方 → 加方 | 313 识别的扣方 | 314 检查的扣方 | 成功路径 / 缺少授权 | E1 判定 |
|---|---|---|---|---|---|
| `lockUnits` | `member → msg.sender` | `token` | `member` | SAT / SAT | 有风险，命中 #133 |
| `unlockUnits` | `msg.sender → member` | `token` | `msg.sender` | SAT / UNSAT | 本笔扣减无风险 |

两处都对 `mapTokenMember_Units[token][…]` 做等量加减。第一键固定同一种资产，第二键区分哪一方的份额被扣、哪一方收到份额。`lockUnits` 的成功路径允许 caller 与扣方 `member` 不同，且没有对应的扣款授权。`unlockUnits` 直接扣 caller 自己的份额。两个入口的执行宿主均由登记配置生成字节码。[案例合约第 746–754 行](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L746) · [项目回执，原项目第 180–186 行](runs/formal-c4-vader-2021-04-production-v2/01-solve.json.gz)

规则只作用于唯一配成对的两次写入。同一调用帧、同一成功路径、同一权益账本内，两次写入的数量相同，且只有一个地址索引不同。当这个索引的一端是本帧的 `msg.sender` 时，减记侧给出 source，加记侧给出 target。另一个入口、其他写入或这个账本的其他用法无需作证。配对有歧义时沿用原有主体选择。已识别的 allowance 独立用于判断扣款授权。[规则实现](local_accounts.py) · [25 个定向检查](test_local_accounts.py)

## 全项目回归

91 个登记场景的 100 份配置全部重新运行原版编译器、构图和 Z3。逐配置核对了编译产物与入口图的指纹。5,515 个入口均有源级 IR，其中 4,938 个取得宿主字节码。对 4,173 项授权义务实际执行 7,276 次入口内去重的 Z3 检查。主计分要求登记配置产出宿主字节码，且求解证据命中同一主体、操作和授权错误。[运行清单](manifest.json) · [计分与回放](evaluate.py)

| 独立 GT 范围 | 数量 | 313 严格命中 | 314 严格命中 |
|---|---:|---:|---:|
| 全部纳入项 | 123 | 32 | **33** |
| 先前判断可直接表达的根因 | 57 | 32 | **33** |
| 其中 E1 权益扣减 | 12 | 6 | **7** |

原先为 32 个严格命中和一个仅类型命中登记的 42 条证据，均通过操作、主体、公式、求解答复、宿主和源码指纹核对。计入原配置仅通过类型编译的 Maia #101 时，覆盖为 34/123，在直接项中为 34/57。#133 是本次规则的开发样本，独立留出集的增益尚未测量。[逐根因证据](results.json) · [313 的计分矩阵](../313-role-graph-project-solve/MATRIX.md)

全库共有六笔扣减改变了主体。Vader 占两笔。另四笔来自 Curves 的内部划拨，`transferCurvesToken` 和 `withdraw` 都扣 caller 自己的份额，本笔报警消失。`deposit` 和 `sellExternalCurvesToken` 中的扣方修正为当前合约，这两笔仍报风险。后两者沿用同一段先烧毁用户外部代币、再用内部份额兑付的代码，本次规则只恢复了账户。Curves 登记的两个根因关注配置授权，单独复核了这四处的归属。[Curves 划拨](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1695) · [兑付及内部调用](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1872) · [六笔差异复核](review.json)

原始风险义务从 2,572 降至 2,569，报风险的入口从 1,132 降至 1,130。`withdraw` 还有其他报警，所以三个扣减报警消失对应两个入口退出风险集合。七个既有合法操作对照重新核验，五个无风险，Connext 原生入池和 Safemoon `transferFrom` 两个既有误报仍在。全库逐报警的精确率未测。[七项对照回执](legal-operations.json.gz)

## 复核

在仓库根目录运行以下命令可只读核对输入、基线、每个配置的编译与图指纹、全部义务、GT 计分和差异裁决，并以 Z3 重放项目及分支对照的原始公式。

```sh
uv run --offline python experiments/314-role-graph-local-account-index/evaluate.py --replay
uv run --offline pytest -q experiments/314-role-graph-local-account-index/test_local_accounts.py
```

从源码独立重建可对 [detect.py](detect.py) 使用 `--output` 指定另一输出目录。默认处理全部项目，`--jobs formal-c4-vader-2021-04-production-v2` 单跑 Vader。合法对照另外使用 [check_controls.py](check_controls.py) 的 `--output` 写入指定文件。该轮修复位于 v1 角色图研究原型，正式 Scanner 发布版沿用自身的版本记录。
