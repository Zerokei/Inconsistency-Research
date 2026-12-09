# 加入实例事实后，授权图改变了什么

实验 327 的 18 个无同根因见证项中，实验 325 将 9 个归为跨合约关系缺口。按这 9 项的案例目录盘点，3 项有能读入当前 Scanner 的标准实例配置。对这 3 个项目按原源码、原编译设置重跑五族各两次，只切换实例配置。Scanner 验证并读回 6 条事实，3 对输出的完整授权图分别逐字节相等，也都与实验 327 的相应记录一致。**本轮新增同根因 GT 为 0。** registry_version 412 修订 2 的 57 项中，纯源码严格命中 37 项，加入 BabySwap 历史部署证据为 38 项，另有 Maia #101 一项只通过类型编译。[配对回执](pairs.json.gz) · [逐项结果](results.json)

| 项目 | 场景中实际可知的事实 | 项目入口 / 决定 | GT 入口决定 / 风险位 | 仍缺的关系 |
|---|---|---:|---:|---|
| PoolTogether #115 | 正常集成测试将拍卖合约的不可变 relayer 设为 Direct | 44 / 8 | 0 / 0 | 预期中继、实际消息来源及结算效果之间的授权关系。这份配置也没有给出 prizePool 的具体实例。 |
| Vader V1 成员抵押 | 正常借贷测试配置了 Router 的 Pools、Vader 及 Vader 的 Utils | 91 / 187 | 10 / 9 | 外层指令、下游扣减和同一成员抵押记账之间的成功路径。下游方法单独报警在既有根因 #133 计分。 |
| Yield #173 | 本地场景给出 Router 的工厂及一个有序资产对查询的 Pool | 153 / 68 | 4 / 3 | 动态指令选择的具体操作及该操作支用的授权。反转两个地址或仅替换第二地址后的两次读回均为 unknown。 |

风险位按指定入口已生成的决定计数。三项在实验 325 的同根因复核中均未命中，配对扫描还核对了全部决定、路径、依据、语义请求和前端问题。两种输入共用原 317 的离线回执策略，本轮新模型调用为零。实验 297 和 300 中的旧 A1、A2、C1 已观察到部分相同的项目关系，本文评估当前默认五族授权图。[PoolTogether 绑定来源](../297-pooltogether-direct-instance/REPORT.md) · [Vader 与 Yield 的场景来源](../300-scanner-downstream-context/REPORT.md)

## 能否只靠静态关系区分外层角色

在实验分支中，给定调用点的实例与登记阶段相同这一前提，遍历 3 个项目的类型化 IR。按宿主、字段声明、实例、实现源码哈希和完整方法签名匹配，输出下游的直接调用者及每个实参相对外层入口的来源。从帧和参数声明编号取角色。未能确定的实参保留未知；可能被捕获的失败、低级调用和仅类型兼容的候选实现跳过。按具体宿主实例分别记录。同一个源码位置可从多个入口到达。[角色绑定实现](frames.py)

| 冻结的真实入口 | 下游直接调用者 | 下游扣减账户对应的外层角色 |
|---|---|---|
| `Router.borrow(uint256,address,address)` | 当前 Router | 外层 caller |
| `Router.borrowForMember(address,uint256,address,address)` | 当前 Router | 外层参数 0 |

两条路径到达同一 Router.sol L390，调用同一实现的同一签名。已有下游源码图在 Pools.sol L180 把扣减账户识别为该函数的参数 2。两个入口对这个参数传入不同来源的角色，因此模型无需解释谁传入了该账户。对照保留了调用点条件与入口成功条件的 IR 引用，尚未把外层成功路径、下游授权依据和后续同成员记账一起求解。普通测试中的可写实例关系，也只在已记录的场景阶段成立。该观察继续单列为语义抽取进展。[逐调用点回执](results.json)

该投影在 Vader 得到 62 条按入口展开的调用记录，涉及 19 个不同的源码调用位置和方法组合。其余两项目均为 0，当前投影只追直接字段到类型化方法的调用。三个项目在移除绑定或移除可核验源码哈希后也均为 0。独立的构造对照只发送记事事件，对直接传参、局部别名、内部辅助函数、原始 caller 四种写法均恢复预期角色；相同类型的另一个字段、caller 选择的接收方以及捕获失败这三种情形均未提升为上述关系。更换合约名、受调方法、实例字段及参数名后结果一致。以上是抽取测试，未据此新增真实 TP 或 TN。[对照源码](Control.sol) · [对照验证](controls.py)

## 另外六项的实例材料

这六项在各自登记目录的 audit-fixtures 下均无该格式的中性配置。本轮查阅下列源码与已冻结的缺口记录，未为它们重跑 Scanner。目录盘点只回答现有配置是否可直接读入；单靠它不能推断其他部署资料是否存在，也不足以剔除 GT。

| 根因 | 源码已经说明什么 | 尚待连接的证据 |
|---|---|---|
| Centrifuge #7 | 管理器取自构造参数，配置函数可更新其指向。 | 调用发生时的管理器及其对同一用户领取额度的实际处理。[源码 L90、104](../../datasets/test_cases/centrifuge-m4/buggy/centrifuge-LiquidityPool.sol) |
| P404Token #44 | 构造函数接收 ERC721 地址并存入字段，转换分支使用该字段。 | 本场景的目标身份、底层资产处置及对应包装权益的接收方。[源码 L882、955](../../datasets/test_cases/dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report/buggy/MainContractFlattened.sol) |
| Decent #81 | owner 可设置 Executor，UTB 向字段实例提交执行指令。 | 指令来源和具体 Executor 执行之间的关系。[源码 L251、366](../../datasets/test_cases/decent-utb-m3/buggy/UTB.sol) |
| Maia #98 | 分支端构造函数接收远端地址，发送时连同消息数据和链 ID 使用。 | 消息源、载荷及接收端资产登记的同一性，以及两端的对应配置。[分支端 L160、1009](../../datasets/test_cases/maia-2023-05-h24/buggy/maia-BranchBridgeAgent.54a45beb.sol) |
| Maia #99 | 工厂代码的建池方法创建并登记具体池；Router 从构造参数取工厂，按 ID 缓存池。 | Router 持有的工厂与该代码的对应关系，以及这一次 ID 查找使用的池和资金角色。[源码 L4399、4452、4662](../../datasets/test_cases/maia-2023-05-h30/buggy/UlyssesRouter.sol) |
| Spartan #123 | DAO 可配置 BondVault，领取时向其传入项目选定的资产和成员。 | 该场景的金库对同一成员份额造成的效果。[源码 L474、636](../../datasets/test_cases/spartan-m3/buggy/Dao.sol) |

## 核验和复测

第一条只读核验保存的 6 份回执、既有结果、实例材料、编译 IR 和各自指纹，重新计算角色投影，并重新编译两组构造对照。第二条在一个新的指定目录重建六次完整项目扫描。第三条用指定目录的扫描结果重建本实验的归档与结果。

```sh
uv run --offline python experiments/328-instance-evidence-ablation/verify.py
uv run --offline python experiments/328-instance-evidence-ablation/run.py /tmp/scanner-328-replay
uv run --offline python experiments/328-instance-evidence-ablation/verify.py --freeze /tmp/scanner-328-replay
```

普通测试和本地查询给出的条件、历史部署事实、纯源码结论在计分时分别保留。生产 Scanner 的规则与提示词沿用 327 选版。[实验清单与输入指纹](manifest.json)
