# 固定五个候选时，对齐对象和主体能找回哪些授权参照？

在实验 144 挑出的十个未覆盖 GT 上，按 ChiralDetector 论文重建的基线找到 **0/10** 个原定直接参照。基线增加对象和主体对齐后找到 **1/10** 个，即 INIT 的 `updateOrder ← cancelOrder`。两臂均选中 INIT 的两个建单入口作为更新的同伴，它们说明归属从何而来，但只有撤单实际执行了更新既有订单所需的归属比较。按“能从 B 直接迁移到 A 的检查”计，源码复核后的结果仍为 **0/10 对 1/10**。

## 范围与预算

- `registry_version=235`。采用[冻结登记快照](../114-counterparty-pairing-gt-scope/registry-235.json.gz)和[清单](manifest.json)中的十个独立案例快照。同一协议在多个案例中出现时，只读取各自登记的生产 Solidity 文件。共 13 份文件，9 份取得类型化 AST，4 份以语法 AST 处理。使用本地 Solidity 前端，不部署或调用合约。
- 完整案例包共生成 294 个可变状态的公开入口和 6,612 个不重复计序的候选对（在各自快照内计数）。每种方法每案取前 5，共 50 对。两臂重叠 38 对，实际语义复核 62 对。每案把去重后的候选按稳定哈希顺序交给同一位无工具模型，候选不带排名和组别。
- 排序输入只有生产源码。用稳定别名替换语义复核中的文件路径，保留原始 Solidity 标识和代码注释。排名、候选、提示词和请求正文哈希在加载评分对照前落盘。选样与实验设计者已知上文案例，因此结果属于开发集的源码盲入参比较；不能用于声称未知项目上的泛化效果。
- 基线依论文表 4 给存储读写、被调函数、名称关系、主体和资产流的近似、生命周期对象、分支后继六类事实等权。对齐版再加入同实例存储与索引来源、共同写入的状态、索引中出现的主体来源三项。保留完全相同的入口和并列分的哈希顺序；四层以内的本地调用和修饰器参与摘要。对象成员本身未成为独立评分键，键来源及角色部分由标识近似推断。两组共用这些近似的基础前端。
- 这是论文方法的实现对照。作者的精确权重、完整提示词和逐对原始数据在所读版本中未给出。本实验以可变状态外部入口为输出单位，没有独立枚举 view/quote 和所有 fork 子路径，也没有复现作者模型流水线。完整路径上的 helper、相关分支和可解析的调用仍提供配对特征。[论文 §4、§5.3](https://arxiv.org/html/2607.17987v1#S4)
- 预先固定主指标为每案前 5。表中第 6 名及以后只用于诊断漏检，均未作为该臂的候选送审。模型为 gpt-6-luna/high。十个首轮请求中，Maia 一次因 6,000 输出 token 上限未完成，保留原回执，只将该案上限放宽到 12,000 后完成。S01、S07 的源码引用附带了中文说明，原字符串格式校验失败；复算时提取所有声明的源码 ID，逐一校验，没有补造证据。另保留两次发送前 DNS 失败回执。
- 同案两组共用一个模型上下文，以统一标准标注候选。模型可以看到同案其他候选的源码，故不能把它对共有候选的判断解释为某一组独立作出的推理。直接迁移由主审再核对 B 自身实际执行的条件。分组和直接命中不依赖模型的自报置信度。

## 各登记函数对在整份榜单上的名次

箭头左端为目标 A，右端为参照 B。多目标按列出顺序分列排名。AurumNodePool 两个 B 均可作原报告对照，此处每个 A 取二者中的较好名次，精确到各组合的四项排名见 [score.json](score.json)。同一个底层问题的两个公开入口按一个 GT 计数。

| GT | A ← B | 论文重建 | 对象、主体对齐 |
|---|---|---:|---:|
| #20 AISPACE | `setSwapPairs ← setMarketAddress` | 35 | 35 |
| #21 AurumNodePool | `changeNodePrice`、`changeRewardPerNode ← setTeamFees / setMaxNodes` | 40、37 | 40、37 |
| #82 Ethena | `redeem`、`withdraw ← transferFrom` | 27、28 | 31、32 |
| #85 Gondi | `mergeTranches ← refinancePartial` | 113 | 40 |
| #89 INIT | `updateOrder ← cancelOrder` | 6 | **4** |
| #92 Lens M-03 | `unfollow ← processBlock` | 163 | 91 |
| #94 Lens M-08 | `approve ← transferFrom` | 9 | 7 |
| #97 Maia | `manage ← replenishReserves` | 62 | 32 |
| #129 TraitForge | `nuke ← listNFTForSale` | 83 | 92 |
| #171 yAxis | `addStrategy`、`removeStrategy ← reorderStrategies` | 31、35 | 25、29 |

| 观察单位 | 论文重建 | 对齐版 |
|---|---:|---:|
| 某个候选含目标 A 的案例 | 3/10 | 3/10 |
| 原定直接参照在前 5 的完整案例 | 0/10 | 1/10 |
| 前 5 中 B 有能消除登记根因的直接检查 | 0/10 | 1/10 |
| 语义模型判 applicable 的函数对 | 5/50 | 6/50 |
| 仅对已冻结榜单查看前 10 的原参照召回（未做额外语义送审） | 2/10 | 2/10 |

两组出现目标 A 的都是 Ethena、INIT、yAxis。第 10 名截断的同两项为 INIT 和 Lens M-08。上述比例只衡量十项回顾性参照的检索，不能用 5/50、6/50 或 1/50 作为 Detector 的漏洞 precision；部分提议针对登记外的其他行为，也没有全量负例。

## 哪些 B 的权限适用于 A？

- **原参照且可直接迁移，共 1 对。** INIT 的 `cancelOrder` 先查 `initPosIds[msg.sender][_posId]`，然后比较活动订单的 `order.initPosId`。更新也从调用者输入得到这两个对象，须服从同一归属条件。这条比较适用于所有者管理既有订单的路径，不影响独立的公开成交入口。[撤单和成交](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3251) · [更新](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3394)
- **同根因的间接证据，共 2 对。** 两臂都选出 `updateOrder ← addTakeProfitOrder / addStopLossOrder`。基线第 3、4，对齐版第 2、3。两个 B 均调用 `_createOrder`，分配新订单 ID 并将调用者仓位写入记录，说明该归属是如何建立的。它们从未接收独立指定的既有订单 ID。两端可共用的资产范围检查也无法消除 #89 的归属缺口。故统计为两个源码线索、一个目标根因，直接参照数为零。[两个建单入口](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3229) · [新订单绑定](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3360)
- **yAxis 的第一名解释了排序为什么会失败。** 两臂首选 `addStrategy / removeStrategy`。同一 vault 的同一策略集合、同一 strategist 管理者、相反数组操作，业务对应十分清楚。但这两个入口都没有参照中的 vault 准入条件。只能在第三个入口 `reorderStrategies` 看到对目标 vault 的治理检查。此次具体排序只把相关函数中的两两相似度计分，没有在整个对象的入口集合中选出掌握这项证据的第三个成员。[增加](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L101) · [删除](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L172) · [排序](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L224)
- **其余 3 个模型迁移提议均与十项目标错位。** AISPACE 对比两种转账的账户来源，Gondi 对比新贷款与旧贷款的借款人身份，Maia 对比策略新增和切换时的 token 准入。它们分别没有解决交易对配置、既有 tranche 的处置资格、储备使用时的 token 当前资格。Maia 还须区分启用和停用，Gondi 另有新旧借款人政策前提。保留原始意见，未将其登记为新漏洞或新增覆盖。[六个去重提议的裁决](adjudications.json)

所有 62 个实际候选的函数全签名、两臂名次和源码判断见 [PAIRS.md](PAIRS.md)。排序规则和筛法构造只在这十项上试过。单凭本次的 0 和 1，无法区分真实泛化收益与五个席位这一阈值的作用。

## 只读核验与重建

在仓库根目录运行 `uv run --offline python experiments/145-pair-retrieval/score.py`，核对冻结注册表与源码、两份完整榜单、两臂送审集合、请求哈希、补回回执、证据引用、排名和评分文件。所有原始推理回执在 `receipts/`。要从源码重建排名，运行 `node experiments/145-pair-retrieval/rank.cjs <新临时目录>`，逐文件与 `frozen/` 比较；依赖仓库实验 16、17 已安装的 solcjs 和实验 73、116 前端。评分核验不调用模型，也不重新判定人工的业务语义。实验文件保存在本工作区。
